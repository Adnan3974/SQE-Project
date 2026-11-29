# 1. System Under Test, Environment Setup & Test Scope

## 1.1 Upstream Repository & Baseline Reference
- **System Name**: Library Manager (Web-based Library Management Information System)
- **Upstream GitHub URL**: `https://github.com/tmko33/library-manager`
- **Team GitHub URL**: `https://github.com/Adnan3974/SQE-Project`
- **License**: MIT License (`LICENSE`)
- **Baseline Commit Hash**: `ed5a427` (`Merge pull request #8 from tmko33/feat/staff-panel`, tagged `baseline-ed5a427`)
- **Technology Stack**:
  - **Backend**: Python 3.12, FastAPI 0.115+, SQLAlchemy 2.0 (async), Alembic, PostgreSQL 16, Pydantic v2, PyJWT + Argon2 (`pwdlib`)
  - **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query
- **Group Members & Section**:
  - **Section**: C
  - **Member 1**: Adnan Ali (`24I-3129`, GitHub: `Adnan3974`, `i243129@isb.nu.edu.pk`)
  - **Member 2**: Emaan Hassan (`24I-3082`, GitHub: `pixelpisher2024`, `eshahzad2022@gmail.com`)

---

## 1.2 Reproducible Setup, Start, Seed & Reset Commands

### Prerequisites
- Python 3.12 (`python3 -m venv .venv`)
- Node.js 22+ (`npm`)
- Docker (for PostgreSQL 16)

### Installation
```bash
git clone https://github.com/Adnan3974/SQE-Project.git
cd SQE-Project
cp .env.example .env

# Python backend + test tools
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]" mutmut pip-audit pyyaml radon requests jsonschema

# Frontend + Playwright / axe-core / Lighthouse
cd frontend
npm ci
npm install --no-save @playwright/test @axe-core/playwright lighthouse
npx playwright install chromium
cd ..
```

### Start Database & Application
```bash
# Start PostgreSQL 16 (creates both 'library' and 'library_test' via docker/init-test-db.sql)
docker run -d --name library-db \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=library \
  -p 5432:5432 \
  -v "$(pwd)/docker/init-test-db.sql:/docker-entrypoint-initdb.d/init-test-db.sql:ro" \
  postgres:16-alpine

# Apply schema migrations
.venv/bin/alembic upgrade head

# Seed deterministic synthetic data
.venv/bin/python -m scripts.seed

# Start FastAPI backend (Terminal 1)
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# Start React/Vite frontend (Terminal 2)
cd frontend && npm run dev -- --host 127.0.0.1 --port 5173
```

### Seeded Demo Accounts (`app/demo_data.py`)
| Role | Email | Password |
|---|---|---|
| `admin` | `admin@library.dev` | `library12345` |
| `librarian` | `librarian@library.dev` | `library12345` |
| `member` | `member@library.dev` | `library12345` |

### Reset Between Runs
```bash
# Reset dev database cleanly to baseline seed
.venv/bin/alembic downgrade base
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed
```
*(Note: `tests/conftest.py` and `tests/team/` automatically drop and recreate all tables in `library_test` per test module/case for isolated repeatable runs.)*

---

## 1.3 Selected Module & Two Related Workflows

**Module**: **Circulation / Lending** (`app/services/loan_service.py`, `app/api/v1/routers/loans.py`, `frontend/src/pages/BookDetailPage.tsx`, `MyLoansPage.tsx`, `StaffLoansPage.tsx`)

| Workflow | Starting Condition | User Action | Expected Outcome | Shared Records Read / Changed |
|---|---|---|---|---|
| **WF-1: Borrow Book (Create Loan)** | Authenticated active member (or librarian lending on behalf of a member); book exists with at least 1 `AVAILABLE` physical copy; member has `< 5` active loans, 0 overdue loans, 0 pending fines, and no competing head-of-queue reservation. | Member clicks **"Pedir préstamo"** on `/books/{id}` (or submits `POST /api/v1/loans` with `{ "book_id": id, "member_id": optional }`). | `Loan` created (`status = active`, `due_date = today + 14d`, `renewals = 0`); `BookCopy.status` changes `available -> on_loan`; if member held head-of-queue `Reservation`, its `status` changes `pending -> fulfilled`. | **Reads**: `Member`, `Book`, `Reservation` queue, `Fine`, `Loan` active count, `BookCopy`. **Changes**: creates `Loan`, updates `BookCopy.status`, updates `Reservation.status`. |
| **WF-2: Return & Renew Loan** | Authenticated member (for own loan) or staff (for any loan); an existing `Loan` is in `active` or `overdue` state (`returned_at IS NULL`). | User clicks **"Renovar"** (`POST /api/v1/loans/{id}/renew`) or **"Devolver"** (`POST /api/v1/loans/{id}/return`) on `/loans` or `/staff/loans`. | **Renew**: if `renewals < 2`, not overdue, and no other member has pending reservation, `due_date = today + 14d` and `renewals += 1`. **Return**: `loan.status = returned`, `returned_at = today`, `BookCopy.status` changes `on_loan -> available`; if `today > due_date`, creates `Fine(status=pending, amount=late_days*0.50)`; if reservation queue non-empty, sets `expires_at = today + 3d` on head reservation. | **Reads**: `Loan` (from WF-1), `BookCopy`, `Reservation` queue, `Fine`. **Changes**: updates `Loan`, restores `BookCopy.status`, inserts `Fine` (which WF-1 reads to block future borrows), updates `Reservation.expires_at`. |

---

## 1.4 Functional Requirements (>= 8 across both workflows)

### Workflow 1 — Borrow Book
- **FR-01**: An authenticated member or staff user shall be able to borrow an available copy of an existing book (`POST /api/v1/loans`), transitioning the copy to `on_loan` and creating an `active` loan with `due_date = loan_date + 14 days`.
- **FR-02**: Only `librarian` or `admin` roles may create a loan on behalf of another `member_id`; a plain `member` supplying a different `member_id` shall receive `403 Forbidden`.
- **FR-03**: The system shall reject borrowing if the member is inactive or expired (`403`), has any overdue loan (`422`), has any unpaid fine (`422`), or has reached `MAX_ACTIVE_LOANS = 5` (`422`).
- **FR-04**: The system shall reject borrowing if the book has no `available` copies (`409`) or if another member is first in the FIFO `pending` reservation queue (`409`), and shall mark a matching member's head reservation as `fulfilled`.

### Workflow 2 — Return & Renew Loan
- **FR-05**: An authenticated loan owner or staff member shall be able to view loan details (`GET /api/v1/loans/{id}`) and list loans (`GET /api/v1/loans`), with plain members scoped strictly to their own loans.
- **FR-06**: An active or overdue loan shall be returnable via `POST /api/v1/loans/{id}/return`, transitioning `Loan.status` to `returned`, recording `returned_at = today`, and restoring `BookCopy.status` to `available`.
- **FR-07**: Returning a loan past its `due_date` (`late_days > 0`) shall automatically create exactly one `pending` `Fine` equal to `late_days * 0.50`, without creating duplicate fines on any edge case.
- **FR-08**: Returning a loan while a `pending` reservation exists for the book shall assign a 3-day hold expiry (`today + 3 days`) to the first pending reservation if not already set.
- **FR-09**: An active, non-overdue loan with `renewals < 2` and no competing member reservations shall be renewable via `POST /api/v1/loans/{id}/renew`, incrementing `renewals` by 1 and resetting `due_date = today + 14 days`.
- **FR-10**: Staff (`librarian`/`admin`) shall be able to run `POST /api/v1/loans/overdue/refresh` to transition active loans past `due_date` to `overdue`; plain members shall receive `403 Forbidden`.

---

## 1.5 Four Core Business Rules (Test Basis)
1. **BR-01 (Boundary / Numerical Limit)**:
   - A member may hold at most `MAX_ACTIVE_LOANS = 5` concurrent active/overdue loans (`active_loans >= 5` rejects borrow with `LoanLimitReachedError`, HTTP 422).
   - A loan may be renewed at most `MAX_RENEWALS = 2` times (`loan.renewals >= 2` rejects renewal with `RenewalLimitReachedError`, HTTP 422).
2. **BR-02 (Multi-Condition Boolean Decision)**:
   - Membership active check (`_ensure_membership_active`): member is permitted iff `member.is_active == True` AND `(member.membership_expires_at is None OR member.membership_expires_at >= today)`; otherwise `InactiveMemberError` (HTTP 403).
   - Borrow eligibility gate: borrowing is permitted iff member has NO overdue loans AND NO unpaid (`pending`) fines AND `< 5` active loans AND (reservation queue is empty OR `queue[0].member_id == member_id`).
3. **BR-03 (State Transition Rule)**:
   - `Loan.status` transitions: `ACTIVE -> RETURNED` (via return), `ACTIVE -> OVERDUE` (via overdue refresh), `OVERDUE -> RETURNED` (via return). `RETURNED` is terminal: neither `return_loan` nor `renew_loan` is allowed once `loan.status == RETURNED or loan.returned_at is not None` (`LoanAlreadyReturnedError`, HTTP 422).
   - Coupled `BookCopy.status` transition: `AVAILABLE -> ON_LOAN` on borrow, `ON_LOAN -> AVAILABLE` on return.
4. **BR-04 (FIFO Queue Priority & Late Fine Calculation)**:
   - On return with `late_days = max(0, (today - loan.due_date).days) > 0`, a `Fine` is created with `amount = late_days * 0.50` (`Decimal`, quantized to `0.01`) and `status = pending`, which subsequently blocks `FR-03` borrows until paid/waived.
   - Reservation queue is FIFO (`created_at, id`); expired holds (`expires_at < today`) are released (`pending -> expired`) before checking `queue[0]`.

---

## 1.6 User Roles & Permission Differences
| Role | Capabilities in Scope | Restricted From |
|---|---|---|
| **`member`** (`member@library.dev`) | Browse books, borrow for self (`member_id` omitted or self), list/view/renew/return **own** loans only, view own fines. | Borrowing on behalf of another member (`403`), viewing/returning/renewing another member's loan (`403`), running `/loans/overdue/refresh` (`403`), accessing `/staff/*` routes or paying/waiving fines (`403`). |
| **`librarian` / `admin`** (`librarian@library.dev`, `admin@library.dev`) | All member actions PLUS borrow on behalf of any `member_id`, list/view/return/renew **any** member's loan, flag overdue loans (`POST /loans/overdue/refresh`), pay fines (`POST /fines/{id}/pay`), manage books/copies/members (`admin` also waives fines). | Unauthenticated access (`401`); invalid business states still rejected (`409`/`422`). |
