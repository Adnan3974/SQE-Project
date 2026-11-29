"""Fast, isolated PostgreSQL fixtures for team API and recovery tests."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import date, timedelta

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

import app.models
from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    Author,
    Book,
    BookCopy,
    Branch,
    CopyStatus,
    Country,
    Member,
    MemberRole,
    Publisher,
)

_SCHEMA_INITIALIZED = False
_DEMO_PASSWORD_HASH = hash_password("library12345")


@pytest_asyncio.fixture
async def team_engine() -> AsyncIterator[AsyncEngine]:
    global _SCHEMA_INITIALIZED
    engine = create_async_engine(settings.test_database_url, poolclass=NullPool)
    async with engine.begin() as conn:
        if not _SCHEMA_INITIALIZED:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
            _SCHEMA_INITIALIZED = True
        else:
            table_names = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
            await conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def team_session_factory(
    team_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=team_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def team_client(
    team_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncClient]:
    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with team_session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def seeded_circulation(
    team_session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, object]:
    """Seed deterministic members, branches, books, and physical copies."""
    async with team_session_factory() as session:
        country = Country(name="Pakistan", iso_code="PK")
        session.add(country)
        await session.flush()

        publisher = Publisher(name="Editorial Test", website="https://example.org")
        branch = Branch(
            name="Central Branch", address="Main St 1", city="Islamabad", country_id=country.id
        )
        author = Author(name="Test Author", country_id=country.id)
        session.add_all([publisher, branch, author])
        await session.flush()

        books: list[Book] = []
        for idx in range(1, 8):
            book = Book(
                isbn=f"97800000000{idx:02d}",
                title=f"Circulation Book {idx}",
                publication_year=2020 + (idx % 4),
                language="es",
                pages=200 + idx * 10,
                publisher_id=publisher.id,
                authors=[author],
            )
            books.append(book)
        session.add_all(books)
        await session.flush()

        copies: list[BookCopy] = []
        for idx, book in enumerate(books, start=1):
            count = 1 if idx in (6, 7) else 2
            for c_idx in range(count):
                status = CopyStatus.LOST if idx == 7 else CopyStatus.AVAILABLE
                copies.append(
                    BookCopy(
                        inventory_code=f"TEAM-{idx:02d}-{c_idx + 1}",
                        book_id=book.id,
                        branch_id=branch.id,
                        status=status,
                        acquired_at=date.today() - timedelta(days=30),
                    )
                )
        session.add_all(copies)

        member = Member(
            email="team.member@library.dev",
            hashed_password=_DEMO_PASSWORD_HASH,
            full_name="Team Member",
            role=MemberRole.MEMBER,
        )
        other_member = Member(
            email="team.other@library.dev",
            hashed_password=_DEMO_PASSWORD_HASH,
            full_name="Other Member",
            role=MemberRole.MEMBER,
        )
        inactive_member = Member(
            email="team.inactive@library.dev",
            hashed_password=_DEMO_PASSWORD_HASH,
            full_name="Inactive Member",
            role=MemberRole.MEMBER,
            is_active=False,
        )
        expired_member = Member(
            email="team.expired@library.dev",
            hashed_password=_DEMO_PASSWORD_HASH,
            full_name="Expired Member",
            role=MemberRole.MEMBER,
            is_active=True,
            membership_expires_at=date.today() - timedelta(days=2),
        )
        librarian = Member(
            email="team.librarian@library.dev",
            hashed_password=_DEMO_PASSWORD_HASH,
            full_name="Team Librarian",
            role=MemberRole.LIBRARIAN,
        )
        session.add_all([member, other_member, inactive_member, expired_member, librarian])
        await session.commit()

        return {
            "books": books,
            "member": member,
            "other_member": other_member,
            "inactive_member": inactive_member,
            "expired_member": expired_member,
            "librarian": librarian,
        }


@pytest_asyncio.fixture
def make_headers() -> Callable[[Member], dict[str, str]]:
    def _headers(m: Member) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(m.id)}"}

    return _headers
