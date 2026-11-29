"""White-box unit, branch, MCC, and MC/DC tests for app.services.loan_service."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.core.exceptions import (
    BookNotFoundError,
    BusinessRuleError,
    HasOverdueLoansError,
    HasUnpaidFinesError,
    InactiveMemberError,
    LoanAlreadyReturnedError,
    LoanLimitReachedError,
    LoanNotFoundError,
    MemberNotFoundError,
    NoCopiesAvailableError,
    RenewalLimitReachedError,
)
from app.models.book_copy import CopyStatus
from app.models.fine import Fine, FineStatus
from app.models.loan import Loan, LoanStatus
from app.models.reservation import ReservationStatus
from app.repositories.book_repository import BookRepository
from app.repositories.copy_repository import CopyRepository
from app.repositories.fine_repository import FineRepository
from app.repositories.loan_repository import LoanRepository
from app.repositories.member_repository import MemberRepository
from app.repositories.reservation_repository import ReservationRepository
from app.services.loan_service import MAX_RENEWALS, LoanService


def make_service() -> tuple[LoanService, list[object]]:
    """Build a LoanService backed by isolated AsyncMock repositories and fake AsyncSession."""
    added: list[object] = []

    class FakeSession:
        def add(self, obj: object) -> None:
            if getattr(obj, "id", None) is None:
                obj.id = 101  # type: ignore[attr-defined]
            added.append(obj)

        commit = AsyncMock()
        rollback = AsyncMock()

    session = FakeSession()
    svc = LoanService(session)  # type: ignore[arg-type]

    svc.loans = SimpleNamespace(
        list_paginated=AsyncMock(return_value=([], 0)),
        get_detailed=AsyncMock(return_value=None),
        has_overdue_for_member=AsyncMock(return_value=False),
        count_active_for_member=AsyncMock(return_value=0),
        get_overdue_active=AsyncMock(return_value=[]),
    )
    svc.copies = SimpleNamespace(get_available_copy=AsyncMock(return_value=None))
    svc.books = SimpleNamespace(get_detailed=AsyncMock(return_value=None))
    svc.members = SimpleNamespace(get=AsyncMock(return_value=None))
    svc.fines = SimpleNamespace(
        count_unpaid_for_member=AsyncMock(return_value=0),
        get_by_loan=AsyncMock(return_value=None),
    )
    svc.reservations = SimpleNamespace(
        get_pending_for_book=AsyncMock(return_value=[]),
        get_expired_pending=AsyncMock(return_value=[]),
    )
    return svc, added


def active_member(
    member_id: int = 1,
    *,
    is_active: bool = True,
    expires_at: date | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(id=member_id, is_active=is_active, membership_expires_at=expires_at)


def make_loan(
    loan_id: int = 10,
    *,
    member_id: int = 1,
    book_id: int = 5,
    status: LoanStatus = LoanStatus.ACTIVE,
    due_date: date | None = None,
    returned_at: date | None = None,
    renewals: int = 0,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=loan_id,
        copy_id=7,
        member_id=member_id,
        loan_date=date.today() - timedelta(days=5),
        due_date=due_date if due_date is not None else date.today() + timedelta(days=9),
        returned_at=returned_at,
        status=status,
        renewals=renewals,
        copy=SimpleNamespace(id=7, book_id=book_id, status=CopyStatus.ON_LOAN),
    )


# --------------------------------------------------------------------------- #
# 1. Statement & Branch Coverage for Query / Borrow / Return / Renew / Overdue
# --------------------------------------------------------------------------- #
class TestLoanServiceStatementAndBranch:
    def test_constructor_wires_all_repositories_with_session(self) -> None:
        fake_session = SimpleNamespace()
        svc = LoanService(fake_session)  # type: ignore[arg-type]
        assert svc.session is fake_session
        assert isinstance(svc.loans, LoanRepository) and svc.loans.session is fake_session
        assert isinstance(svc.copies, CopyRepository) and svc.copies.session is fake_session
        assert isinstance(svc.books, BookRepository) and svc.books.session is fake_session
        assert isinstance(svc.members, MemberRepository) and svc.members.session is fake_session
        assert isinstance(svc.fines, FineRepository) and svc.fines.session is fake_session
        assert (
            isinstance(svc.reservations, ReservationRepository)
            and svc.reservations.session is fake_session
        )

    async def test_list_loans_delegates_exact_arguments(self) -> None:
        svc, _ = make_service()
        sample = [make_loan()]
        svc.loans.list_paginated.return_value = (sample, 1)

        items, total = await svc.list_loans(
            offset=5, limit=10, member_id=1, status=LoanStatus.ACTIVE, overdue=True
        )
        assert items == sample
        assert total == 1
        svc.loans.list_paginated.assert_awaited_once_with(
            offset=5,
            limit=10,
            member_id=1,
            status=LoanStatus.ACTIVE,
            overdue=True,
            today=date.today(),
        )

    async def test_get_loan_found_and_not_found(self) -> None:
        svc, _ = make_service()
        expected = make_loan(loan_id=42)
        svc.loans.get_detailed.return_value = expected
        assert await svc.get_loan(42) is expected
        svc.loans.get_detailed.assert_awaited_once_with(42)

        svc.loans.get_detailed.return_value = None
        with pytest.raises(LoanNotFoundError) as exc:
            await svc.get_loan(999)
        assert str(exc.value) == "Loan 999 does not exist."

    async def test_borrow_member_not_found_raises(self) -> None:
        svc, _ = make_service()
        svc.members.get.return_value = None
        with pytest.raises(MemberNotFoundError) as exc:
            await svc.borrow(member_id=99, book_id=1)
        svc.members.get.assert_awaited_once_with(99)
        assert str(exc.value) == "Member 99 does not exist."

    async def test_borrow_rejects_overdue_member(self) -> None:
        svc, _ = make_service()
        svc.members.get.return_value = active_member(member_id=3)
        svc.loans.has_overdue_for_member.return_value = True
        with pytest.raises(HasOverdueLoansError) as exc:
            await svc.borrow(member_id=3, book_id=1)
        svc.loans.has_overdue_for_member.assert_awaited_once_with(3, date.today())
        assert str(exc.value) == "The member has overdue loans and cannot borrow new books."

    async def test_borrow_rejects_unpaid_fines(self) -> None:
        svc, _ = make_service()
        svc.members.get.return_value = active_member(member_id=4)
        svc.fines.count_unpaid_for_member.return_value = 1
        with pytest.raises(HasUnpaidFinesError) as exc:
            await svc.borrow(member_id=4, book_id=1)
        svc.fines.count_unpaid_for_member.assert_awaited_once_with(4)
        assert str(exc.value) == "The member has unpaid fines and cannot borrow new books."

    @pytest.mark.parametrize(
        "active_count", [settings.max_active_loans, settings.max_active_loans + 1]
    )
    async def test_borrow_rejects_at_or_above_max_active_loans_br01(
        self, active_count: int
    ) -> None:
        svc, _ = make_service()
        svc.members.get.return_value = active_member(member_id=5)
        svc.loans.count_active_for_member.return_value = active_count
        with pytest.raises(LoanLimitReachedError) as exc:
            await svc.borrow(member_id=5, book_id=1)
        svc.loans.count_active_for_member.assert_awaited_once_with(5)
        assert str(exc.value) == f"The member already has {settings.max_active_loans} active loans."

    async def test_borrow_book_not_found_raises(self) -> None:
        svc, _ = make_service()
        svc.members.get.return_value = active_member()
        svc.loans.count_active_for_member.return_value = settings.max_active_loans - 1
        svc.books.get_detailed.return_value = None
        with pytest.raises(BookNotFoundError) as exc:
            await svc.borrow(member_id=1, book_id=404)
        svc.books.get_detailed.assert_awaited_once_with(404)
        assert str(exc.value) == "Book 404 does not exist."

    async def test_borrow_no_available_copies_raises(self) -> None:
        svc, _ = make_service()
        svc.members.get.return_value = active_member()
        svc.books.get_detailed.return_value = SimpleNamespace(id=5, title="Rayuela")
        svc.copies.get_available_copy.return_value = None
        with pytest.raises(NoCopiesAvailableError) as exc:
            await svc.borrow(member_id=1, book_id=5)
        svc.copies.get_available_copy.assert_awaited_once_with(5)
        assert str(exc.value) == "There are no available copies of 'Rayuela'."

    async def test_borrow_releases_expired_holds_and_succeeds_without_queue(self) -> None:
        svc, added = make_service()
        svc.members.get.return_value = active_member(member_id=1, expires_at=date.today())
        svc.books.get_detailed.return_value = SimpleNamespace(id=5, title="El Aleph")
        copy = SimpleNamespace(id=20, book_id=5, status=CopyStatus.AVAILABLE)
        svc.copies.get_available_copy.return_value = copy
        stale_res = SimpleNamespace(id=77, member_id=8, status=ReservationStatus.PENDING)
        svc.reservations.get_expired_pending.return_value = [stale_res]
        expected_loan = make_loan(loan_id=101)
        svc.loans.get_detailed.return_value = expected_loan

        result = await svc.borrow(member_id=1, book_id=5, loaned_by_id=2)

        assert result is expected_loan
        svc.reservations.get_expired_pending.assert_awaited_once_with(date.today())
        svc.reservations.get_pending_for_book.assert_awaited_once_with(5, lock=True)
        svc.loans.get_detailed.assert_awaited_once_with(101)
        svc.session.commit.assert_awaited_once()
        assert stale_res.status == ReservationStatus.EXPIRED
        assert copy.status == CopyStatus.ON_LOAN
        assert len(added) == 1 and isinstance(added[0], Loan)
        created = added[0]
        assert created.copy_id == 20
        assert created.member_id == 1
        assert created.loaned_by_id == 2
        assert created.loan_date == date.today()
        assert created.due_date == date.today() + timedelta(days=settings.loan_period_days)
        assert created.status == LoanStatus.ACTIVE

    async def test_return_loan_on_time_no_fine_and_no_reservation(self) -> None:
        svc, added = make_service()
        loan = make_loan(loan_id=10, due_date=date.today())
        svc.loans.get_detailed.return_value = loan

        res = await svc.return_loan(10, returned_by_id=2)

        assert res is loan
        assert res.status == LoanStatus.RETURNED
        assert res.returned_at == date.today()
        assert res.copy.status == CopyStatus.AVAILABLE
        assert added == []
        svc.reservations.get_pending_for_book.assert_awaited_once_with(5)
        svc.session.commit.assert_awaited_once()
        assert svc.loans.get_detailed.await_count == 2

    async def test_return_loan_one_day_late_boundary_creates_exact_fine(self) -> None:
        svc, added = make_service()
        loan = make_loan(loan_id=12, due_date=date.today() - timedelta(days=1))
        svc.loans.get_detailed.return_value = loan
        svc.fines.get_by_loan.return_value = None

        await svc.return_loan(12)
        svc.fines.get_by_loan.assert_awaited_once_with(12)
        assert len(added) == 1
        fine = added[0]
        assert isinstance(fine, Fine)
        assert fine.loan_id == 12
        assert fine.amount == Decimal("0.50")
        assert fine.reason == "1 day(s) overdue"
        assert fine.status == FineStatus.PENDING

    async def test_return_loan_late_creates_fine_and_respects_existing_fine_guard(self) -> None:
        svc, added = make_service()
        loan = make_loan(loan_id=10, due_date=date.today() - timedelta(days=4))
        svc.loans.get_detailed.return_value = loan
        svc.fines.get_by_loan.return_value = None

        await svc.return_loan(loan.id)
        assert len(added) == 1
        fine = added[0]
        assert isinstance(fine, Fine)
        assert fine.loan_id == 10
        assert fine.amount == Decimal("2.00")
        assert fine.reason == "4 day(s) overdue"
        assert fine.status == FineStatus.PENDING

        # Branch: existing fine already present -> do not add duplicate fine
        added.clear()
        loan2 = make_loan(loan_id=11, due_date=date.today() - timedelta(days=2))
        svc.loans.get_detailed.return_value = loan2
        svc.fines.get_by_loan.return_value = SimpleNamespace(id=55)
        await svc.return_loan(loan2.id)
        assert added == []

    async def test_renew_loan_rejects_returned(self) -> None:
        svc, _ = make_service()
        svc.loans.get_detailed.return_value = make_loan(loan_id=10, status=LoanStatus.RETURNED)
        with pytest.raises(LoanAlreadyReturnedError) as exc:
            await svc.renew_loan(10)
        assert str(exc.value) == "Loan 10 has already been returned."

    async def test_renew_loan_rejects_at_max_renewals_br01(self) -> None:
        svc, _ = make_service()
        svc.loans.get_detailed.return_value = make_loan(renewals=MAX_RENEWALS)
        with pytest.raises(RenewalLimitReachedError) as exc:
            await svc.renew_loan(10)
        assert str(exc.value) == f"A loan can only be renewed {MAX_RENEWALS} times."

    async def test_renew_loan_rejects_overdue(self) -> None:
        svc, _ = make_service()
        svc.loans.get_detailed.return_value = make_loan(
            renewals=0, due_date=date.today() - timedelta(days=1)
        )
        with pytest.raises(HasOverdueLoansError) as exc:
            await svc.renew_loan(10)
        assert str(exc.value) == "Overdue loans cannot be renewed; return the book first."

    async def test_renew_loan_rejects_when_reserved_by_another_member(self) -> None:
        svc, _ = make_service()
        svc.loans.get_detailed.return_value = make_loan(member_id=1, book_id=5, renewals=1)
        svc.reservations.get_pending_for_book.return_value = [SimpleNamespace(member_id=2)]
        with pytest.raises(BusinessRuleError) as exc_info:
            await svc.renew_loan(10)
        svc.reservations.get_pending_for_book.assert_awaited_once_with(5)
        assert exc_info.value.code == "book_reserved"
        assert exc_info.value.status_code == 409
        assert (
            str(exc_info.value) == "The title is reserved by another member and cannot be renewed."
        )

    async def test_renew_loan_succeeds_even_with_own_reservation_only(self) -> None:
        svc, _ = make_service()
        loan = make_loan(loan_id=10, member_id=1, renewals=MAX_RENEWALS - 1, due_date=date.today())
        svc.loans.get_detailed.return_value = loan
        svc.reservations.get_pending_for_book.return_value = [SimpleNamespace(member_id=1)]

        res = await svc.renew_loan(loan.id)
        assert res is loan
        assert res.renewals == MAX_RENEWALS
        assert res.due_date == date.today() + timedelta(days=settings.loan_period_days)
        svc.session.commit.assert_awaited_once()
        assert svc.loans.get_detailed.await_count == 2

    async def test_refresh_overdue_empty_and_non_empty(self) -> None:
        svc, _ = make_service()
        svc.loans.get_overdue_active.return_value = []
        assert await svc.refresh_overdue() == 0
        svc.loans.get_overdue_active.assert_awaited_once_with(date.today())
        svc.session.commit.assert_not_awaited()

        overdue_loans = [make_loan(loan_id=1), make_loan(loan_id=2)]
        svc.loans.get_overdue_active.return_value = overdue_loans
        assert await svc.refresh_overdue() == 2
        assert all(item.status == LoanStatus.OVERDUE for item in overdue_loans)
        svc.session.commit.assert_awaited_once()


# --------------------------------------------------------------------------- #
# 2. Critical Module: Complete MCC & MC/DC Pairs on LoanService Decisions
# --------------------------------------------------------------------------- #
class TestLoanServiceMCCAndMCDC:
    """Covers all feasible combinations in the MCC tables and MC/DC independence pairs."""

    @pytest.mark.parametrize(
        ("is_active", "expires_at", "should_pass", "expected_msg"),
        [
            (True, date.today() + timedelta(days=10), True, None),
            (True, date.today(), True, None),
            (
                False,
                date.today() + timedelta(days=10),
                False,
                "This account has been deactivated.",
            ),
            (
                True,
                date.today() - timedelta(days=1),
                False,
                "This membership has expired.",
            ),
            (True, None, True, None),
            (False, None, False, "This account has been deactivated."),
            (
                False,
                date.today() - timedelta(days=5),
                False,
                "This account has been deactivated.",
            ),
        ],
    )
    def test_d1_membership_active_mcc_mcdc(
        self,
        is_active: bool,
        expires_at: date | None,
        should_pass: bool,
        expected_msg: str | None,
    ) -> None:
        member = active_member(is_active=is_active, expires_at=expires_at)
        if should_pass:
            LoanService._ensure_membership_active(member, date.today())
        else:
            with pytest.raises(InactiveMemberError) as exc:
                LoanService._ensure_membership_active(member, date.today())
            assert str(exc.value) == expected_msg

    def test_d1_missing_attributes_defaults(self) -> None:
        with pytest.raises(InactiveMemberError) as exc:
            LoanService._ensure_membership_active(SimpleNamespace(), date.today())
        assert str(exc.value) == "This account has been deactivated."
        # Active member without membership_expires_at attribute passes safely
        LoanService._ensure_membership_active(SimpleNamespace(is_active=True), date.today())

    @pytest.mark.parametrize(
        ("queue_member_id", "expect_error", "expect_fulfilled"),
        [
            (None, False, False),
            (99, True, False),
            (1, False, True),
        ],
    )
    async def test_d2_borrow_reservation_queue_mcc_mcdc(
        self, queue_member_id: int | None, expect_error: bool, expect_fulfilled: bool
    ) -> None:
        svc, _ = make_service()
        svc.members.get.return_value = active_member(member_id=1)
        svc.books.get_detailed.return_value = SimpleNamespace(id=5, title="Ficciones")
        copy = SimpleNamespace(id=3, book_id=5, status=CopyStatus.AVAILABLE)
        svc.copies.get_available_copy.return_value = copy

        reservation = None
        if queue_member_id is not None:
            reservation = SimpleNamespace(
                id=12, member_id=queue_member_id, status=ReservationStatus.PENDING
            )
            svc.reservations.get_pending_for_book.return_value = [reservation]
        else:
            svc.reservations.get_pending_for_book.return_value = []

        svc.loans.get_detailed.return_value = make_loan(loan_id=101, member_id=1)

        if expect_error:
            with pytest.raises(BusinessRuleError) as exc_info:
                await svc.borrow(member_id=1, book_id=5)
            assert exc_info.value.code == "book_reserved"
            assert exc_info.value.status_code == 409
            assert (
                str(exc_info.value)
                == "This title is reserved for another member in the waiting queue."
            )
        else:
            await svc.borrow(member_id=1, book_id=5)
            if expect_fulfilled:
                assert reservation is not None
                assert reservation.status == ReservationStatus.FULFILLED

    @pytest.mark.parametrize(
        ("status", "returned_at", "should_reject"),
        [
            (LoanStatus.RETURNED, date.today(), True),
            (LoanStatus.RETURNED, None, True),
            (LoanStatus.ACTIVE, date.today(), True),
            (LoanStatus.OVERDUE, None, False),
        ],
    )
    async def test_d3_return_guard_mcc_mcdc(
        self, status: LoanStatus, returned_at: date | None, should_reject: bool
    ) -> None:
        svc, _ = make_service()
        loan = make_loan(loan_id=10, status=status, returned_at=returned_at, due_date=date.today())
        svc.loans.get_detailed.return_value = loan

        if should_reject:
            with pytest.raises(LoanAlreadyReturnedError) as exc:
                await svc.return_loan(loan.id)
            assert str(exc.value) == "Loan 10 has already been returned."
        else:
            res = await svc.return_loan(loan.id)
            assert res.status == LoanStatus.RETURNED

    @pytest.mark.parametrize(
        ("existing_expiry", "has_queue", "expect_updated"),
        [
            (None, False, False),
            (None, True, True),
            (date.today() + timedelta(days=1), True, False),
        ],
    )
    async def test_d4_hold_copy_for_next_reservation_mcc_mcdc(
        self, existing_expiry: date | None, has_queue: bool, expect_updated: bool
    ) -> None:
        svc, _ = make_service()
        loan = make_loan(due_date=date.today())
        res_item = SimpleNamespace(id=88, member_id=2, expires_at=existing_expiry)
        svc.reservations.get_pending_for_book.return_value = [res_item] if has_queue else []

        await svc._hold_copy_for_next_reservation(loan, date.today())

        if expect_updated:
            assert res_item.expires_at == date.today() + timedelta(
                days=settings.reservation_hold_days
            )
        elif has_queue:
            assert res_item.expires_at == existing_expiry
