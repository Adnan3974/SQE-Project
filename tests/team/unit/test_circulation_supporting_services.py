"""White-box unit & branch tests for FineService and ReservationService."""

from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import (
    BookNotFoundError,
    BusinessRuleError,
    ConflictError,
    FineNotFoundError,
    InactiveMemberError,
    MemberNotFoundError,
    ReservationLimitReachedError,
    ReservationNotFoundError,
)
from app.models.fine import FineStatus
from app.models.reservation import ReservationStatus
from app.services.fine_service import FineService
from app.services.reservation_service import MAX_PENDING_RESERVATIONS, ReservationService


def make_fine_service() -> FineService:
    session = SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock(), add=lambda _: None)
    svc = FineService(session)  # type: ignore[arg-type]
    svc.fines = SimpleNamespace(
        list_paginated=AsyncMock(return_value=([], 0)),
        get_detailed=AsyncMock(return_value=None),
    )
    return svc


def make_reservation_service() -> ReservationService:
    session = SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock(), add=lambda _: None)
    svc = ReservationService(session)  # type: ignore[arg-type]

    async def fake_add(obj: object) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = 501  # type: ignore[attr-defined]

    svc.reservations = SimpleNamespace(
        list_paginated=AsyncMock(return_value=([], 0)),
        get_detailed=AsyncMock(return_value=None),
        get_pending_for_member=AsyncMock(return_value=None),
        count_pending_for_member=AsyncMock(return_value=0),
        get_expired_pending=AsyncMock(return_value=[]),
        add=AsyncMock(side_effect=fake_add),
    )
    svc.books = SimpleNamespace(get_detailed=AsyncMock(return_value=None))
    svc.members = SimpleNamespace(get=AsyncMock(return_value=None))
    return svc


class TestFineServiceWhitebox:
    async def test_list_fines_and_not_found(self) -> None:
        svc = make_fine_service()
        assert await svc.list_fines(offset=0, limit=10) == ([], 0)
        with pytest.raises(FineNotFoundError):
            await svc.get_fine(99)

    async def test_pay_fine_allowed_and_disallowed(self) -> None:
        svc = make_fine_service()
        fine = SimpleNamespace(id=1, status=FineStatus.PENDING, paid_at=None)
        svc.fines.get_detailed.return_value = fine
        paid = await svc.pay_fine(1)
        assert paid.status == FineStatus.PAID
        assert paid.paid_at == date.today()

        with pytest.raises(BusinessRuleError):
            await svc.pay_fine(1)

    async def test_waive_fine_allowed_and_disallowed(self) -> None:
        svc = make_fine_service()
        fine = SimpleNamespace(id=2, status=FineStatus.PENDING)
        svc.fines.get_detailed.return_value = fine
        waived = await svc.waive_fine(2)
        assert waived.status == FineStatus.WAIVED

        with pytest.raises(BusinessRuleError):
            await svc.waive_fine(2)


class TestReservationServiceWhitebox:
    async def test_list_and_get_not_found(self) -> None:
        svc = make_reservation_service()
        assert await svc.list_reservations(offset=0, limit=10) == ([], 0)
        with pytest.raises(ReservationNotFoundError):
            await svc.get_reservation(99)

    async def test_create_reservation_branches(self) -> None:
        svc = make_reservation_service()
        with pytest.raises(MemberNotFoundError):
            await svc.create_reservation(member_id=1, book_id=1)

        svc.members.get.return_value = SimpleNamespace(
            id=1, is_active=False, membership_expires_at=None
        )
        with pytest.raises(InactiveMemberError):
            await svc.create_reservation(member_id=1, book_id=1)

        svc.members.get.return_value = SimpleNamespace(
            id=1, is_active=True, membership_expires_at=date.today() - timedelta(days=1)
        )
        with pytest.raises(InactiveMemberError):
            await svc.create_reservation(member_id=1, book_id=1)

        svc.members.get.return_value = SimpleNamespace(
            id=1, is_active=True, membership_expires_at=date.today() + timedelta(days=1)
        )
        svc.books.get_detailed.return_value = None
        with pytest.raises(BookNotFoundError):
            await svc.create_reservation(member_id=1, book_id=1)

        svc.books.get_detailed.return_value = SimpleNamespace(id=1, available_copies=0)
        svc.reservations.get_pending_for_member.return_value = SimpleNamespace(id=10)
        with pytest.raises(ConflictError):
            await svc.create_reservation(member_id=1, book_id=1)

        svc.reservations.get_pending_for_member.return_value = None
        svc.reservations.count_pending_for_member.return_value = MAX_PENDING_RESERVATIONS
        with pytest.raises(ReservationLimitReachedError):
            await svc.create_reservation(member_id=1, book_id=1)

        svc.reservations.count_pending_for_member.return_value = 0
        svc.books.get_detailed.return_value = SimpleNamespace(id=1, available_copies=2)
        with pytest.raises(BusinessRuleError):
            await svc.create_reservation(member_id=1, book_id=1)

        svc.books.get_detailed.return_value = SimpleNamespace(id=1, available_copies=0)
        created = SimpleNamespace(id=501, status=ReservationStatus.PENDING)
        svc.reservations.get_detailed.return_value = created
        res = await svc.create_reservation(member_id=1, book_id=1)
        assert res is created

    async def test_cancel_expire_and_hold_window(self) -> None:
        svc = make_reservation_service()
        pending = SimpleNamespace(id=3, status=ReservationStatus.PENDING)
        svc.reservations.get_detailed.return_value = pending
        cancelled = await svc.cancel_reservation(3)
        assert cancelled.status == ReservationStatus.CANCELLED

        with pytest.raises(BusinessRuleError):
            await svc.cancel_reservation(3)

        assert await svc.expire_stale(date.today()) == 0
        stale = [SimpleNamespace(id=4, status=ReservationStatus.PENDING)]
        svc.reservations.get_expired_pending.return_value = stale
        assert await svc.expire_stale(date.today()) == 1
        assert stale[0].status == ReservationStatus.EXPIRED
        assert svc.hold_window_start(date(2026, 11, 1)) == date(2026, 11, 4)
