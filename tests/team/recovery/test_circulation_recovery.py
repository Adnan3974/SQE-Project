"""Controlled failure-and-recovery test for Borrow Book (Section 5)."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Book, BookCopy, CopyStatus, Loan, Member
from app.models.reservation import Reservation, ReservationStatus


async def test_borrow_commit_failure_rollback_and_clean_retry(
    team_client: AsyncClient,
    seeded_circulation: dict[str, Any],
    make_headers: Any,
    team_session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate a database outage right before commit completes, verify zero partial/orphan
    state, restore the database dependency, retry the borrow, and assert clean final state
    with no duplicate Loan records.
    """
    member: Member = seeded_circulation["member"]
    book: Book = seeded_circulation["books"][0]

    # Seed a pending reservation for this member so we verify multi-table atomicity too
    async with team_session_factory() as session:
        session.add(
            Reservation(book_id=book.id, member_id=member.id, status=ReservationStatus.PENDING)
        )
        await session.commit()

    # 1. Inject failure at commit boundary (simulating DB dependency loss before write completes)
    original_commit = AsyncSession.commit

    async def failing_commit(self: AsyncSession) -> None:
        raise OperationalError("INSERT INTO loans ...", {}, Exception("simulated DB outage"))

    monkeypatch.setattr(AsyncSession, "commit", failing_commit)

    with pytest.raises(OperationalError):
        await team_client.post(
            "/api/v1/loans",
            headers=make_headers(member),
            json={"book_id": book.id},
        )

    # 2. Verify persisted state after failure: rolled back cleanly (0 loans, 2 copies, PENDING)
    async with team_session_factory() as session:
        loan_count = await session.scalar(select(func.count()).select_from(Loan))
        avail_count = await session.scalar(
            select(func.count())
            .select_from(BookCopy)
            .where(BookCopy.book_id == book.id, BookCopy.status == CopyStatus.AVAILABLE)
        )
        res = await session.scalar(
            select(Reservation).where(
                Reservation.book_id == book.id, Reservation.member_id == member.id
            )
        )
        assert loan_count == 0
        assert avail_count == 2
        assert res is not None and res.status == ReservationStatus.PENDING

    # 3. Restore dependency & retry
    monkeypatch.setattr(AsyncSession, "commit", original_commit)
    retry_resp = await team_client.post(
        "/api/v1/loans",
        headers=make_headers(member),
        json={"book_id": book.id},
    )
    assert retry_resp.status_code == 201

    # 4. Assert expected final persisted state without duplicate records
    async with team_session_factory() as session:
        loan_count = await session.scalar(select(func.count()).select_from(Loan))
        avail_count = await session.scalar(
            select(func.count())
            .select_from(BookCopy)
            .where(BookCopy.book_id == book.id, BookCopy.status == CopyStatus.AVAILABLE)
        )
        res = await session.scalar(
            select(Reservation).where(
                Reservation.book_id == book.id, Reservation.member_id == member.id
            )
        )
        assert loan_count == 1
        assert avail_count == 1
        assert res is not None and res.status == ReservationStatus.FULFILLED
