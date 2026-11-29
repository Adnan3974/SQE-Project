# 7. Use Case Specifications, E2E Automation, Usability & Accessibility

## 7.1 Use Case Specifications (4 Use Cases — 2 per Member)

### UC-1 (Adnan Ali, `24I-3129`): Borrow an Available Book
- **Actor**: Authenticated `member` (or `librarian`/`admin`).
- **Preconditions**: User is authenticated; target book (`Book #1`) has `available_copies >= 1`; member is active, unexpired, has `< 5` active loans, `0` overdue loans, `0` pending fines, and no competing head-of-queue reservation.
- **Main Flow**:
  1. Member opens `/books/1` (`BookDetailPage`).
  2. Clicks **"Pedir préstamo"**.
  3. System invokes `POST /api/v1/loans` (`{ book_id: 1 }`) and displays **"Préstamo creado. Revisa la fecha de devolución en 'Mis préstamos'."**
- **Alternative Flows**:
  - **Alt-1**: Member searches catalogue on `/` (`#search`), clicks **"Buscar"**, selects matching book card to reach `/books/1`, and borrows.
  - **Alt-2**: When all copies are checked out (`available_copies === 0`), UI replaces **"Pedir préstamo"** with **"Reservar"** (`POST /api/v1/reservations`).
- **Exception Flows**:
  - **Exc-1**: Unauthenticated visitor clicks **"Ingresar para pedir"** -> redirected to `/login`; zero loans created.
  - **Exc-2**: Member already holds `MAX_ACTIVE_LOANS = 5` -> UI displays `"The member already has 5 active loans."`; `available_copies` remains unchanged.
- **Postconditions**: `Loan` created (`status = active`, `due_date = today + 14d`); `Book.available_copies` decremented by 1; loan appears on `/loans`.

### UC-2 (Adnan Ali, `24I-3129`): Renew an Active Loan
- **Actor**: Authenticated `member` (own loan) or `librarian` (any active loan).
- **Preconditions**: An `active` non-overdue loan exists with `renewals < 2`.
- **Main Flow**:
  1. Member navigates to `/loans` (`MyLoansPage`).
  2. Clicks **"Renovar"** on an active loan.
  3. System invokes `POST /api/v1/loans/{id}/renew` and displays **"Préstamo #id renovado hasta el ..."**.
- **Alternative Flows**:
  - **Alt-1**: Member performs a 2nd renewal (`Renovaciones: 2`), further updating `due_date`.
  - **Alt-2**: Librarian navigates to `/staff/loans`, filters `Activos`, and clicks **"Renovar"** on a member's loan.
- **Exception Flows**:
  - **Exc-1**: Member clicks **"Renovar"** when `renewals == 2` -> UI displays `"A loan can only be renewed 2 times."`; `renewals` stays `2` after page reload.
  - **Exc-2**: Another member holds a `pending` reservation for the title -> UI displays `"The title is reserved by another member and cannot be renewed."`.
- **Postconditions**: `Loan.renewals` incremented by 1 (max 2); `Loan.due_date` updated to `today + 14d`.

### UC-3 (Emaan Hassan, `24I-3082`): Return a Borrowed Book
- **Actor**: Authenticated `member` (own loan) or `librarian` (any loan).
- **Preconditions**: Active or overdue `Loan` exists (`status != returned`).
- **Main Flow**:
  1. Member opens `/loans`.
  2. Clicks **"Devolver"** on the target loan.
  3. System invokes `POST /api/v1/loans/{id}/return` and displays **"Préstamo #id devuelto."**.
- **Alternative Flows**:
  - **Alt-1**: Librarian opens `/staff/loans`, filters `Activos`, and returns a member's loan on their behalf.
  - **Alt-2**: Librarian filters `/staff/loans` by `Devueltos` (`returned`) to audit completed returns.
- **Exception Flows**:
  - **Exc-1**: Repeated return attempt on an already-returned loan -> rejected with HTTP `422` (`LoanAlreadyReturnedError`); `available_copies` does not double-increment.
  - **Exc-2**: Plain `member` navigates directly to `/staff/loans` -> `StaffRoute` denies access and redirects out of staff panel.
- **Postconditions**: `Loan.status = returned`; `Book.available_copies` incremented by 1; if returned after `due_date`, single `pending` `Fine` created.

### UC-4 (Emaan Hassan, `24I-3082`): Authenticate & Register for Circulation Access
- **Actor**: Unauthenticated user / registered `member` / `librarian`.
- **Preconditions**: Application is running with seeded users.
- **Main Flow**:
  1. User opens `/login`, enters valid credentials (`#email`, `#password`), and submits **"Entrar"**.
  2. System stores JWT and redirects to `/`.
- **Alternative Flows**:
  - **Alt-1**: User clicks demo quick-fill button (**"Bibliotecario"**) on `/login` and submits to access **"Panel"**.
  - **Alt-2**: New user opens `/register`, fills `#full_name`, `#email`, `#password`, clicks **"Crear cuenta y entrar"**, and is auto-logged in with role `member`.
- **Exception Flows**:
  - **Exc-1**: Invalid password on `/login` -> displays `"Incorrect email or password."` error alert; user remains on `/login`.
  - **Exc-2**: Unauthenticated visit to protected `/loans` -> `ProtectedRoute` redirects to `/login`.
- **Postconditions**: Authenticated session reflects exact user role; unauthorized routes remain blocked.

**Automation**: All 4 use cases + 2 usability/keyboard task tests + RBAC access checks executed via Playwright (`tests/team/e2e/circulation.spec.ts`): **11 / 11 passed (31.4s)**.

---

## 7.2 Automated Usability & Keyboard Navigation Tasks
1. **Task 1 (WF-1 Borrow Error-Recovery)**: Member at `MAX_ACTIVE_LOANS = 5` attempts to borrow `Book #4` on `/books/4`. Application renders clear actionable error (`"The member already has 5 active loans."`). After returning 1 active loan, re-clicking **"Pedir préstamo"** displays **"Préstamo creado."**.
2. **Task 2 (WF-2 Return + Pure Keyboard Navigation)**: On `/login`, Playwright verifies `Tab` focus order (`#email` -> `#password` -> `Entrar` submit button) and submits with `Enter`; on `/loans`, focuses **"Devolver"** and submits with `Enter`, confirming **"Préstamo #id devuelto."**.

---

## 7.3 Lighthouse & `@axe-core/playwright` Audit (Before vs. After Fix)

### Deduplicated Findings Across Circulation Screens (Baseline)
| Finding ID | Tool(s) | Screen(s) | Element / Selector | Severity / Impact | User Impact | Proposed / Applied Fix |
|---|---|---|---|---|---|---|
| **A11Y-01** | Lighthouse + axe-core (`color-contrast`) | `catalogue` (`/`), `book_detail` (`/books/1`), `my_loans` (`/loans`), `login` (`/login`) | `.text-slate-400` on `#ffffff` (`BookCard`, `BookDetailPage`, `MyLoansPage`); `code` in `LoginPage` | **Serious** (`2.56:1` < `4.5:1`) | Low-vision users cannot reliably read publication years, ISBNs, page counts, or renewal counts. | Replace `text-slate-400` with `text-slate-600` (`#475569`, `7.59:1` contrast). **Fixed in `BookCard.tsx` (`catalogue` screen)**. |
| **A11Y-02** | Lighthouse + axe-core (`heading-order`) | `catalogue` (`/`) | `a[href$="books/1"] h3` directly under `<h1>` | **Moderate** | Screen-reader users navigating by headings encounter a skipped `<h2>` level, breaking document outline. | Change card title from `<h3>` to `<h2>` in `frontend/src/components/BookCard.tsx`. **Fixed**. |
| **A11Y-03** | Lighthouse SEO (`robots-txt`) | All SPA routes | `/robots.txt` | Minor (SEO) | Missing `robots.txt` causes SPA fallback to return `index.html` (`200 text/html`), failing crawler validation. | Add `frontend/public/robots.txt` (`User-agent: *\nAllow: /`) — logged as low-priority backlog item. |

### Before vs. After Comparison (Fixed Screen: `CataloguePage` / `BookCard.tsx`)
| Screen | Metric | Before Fix | After Fix (`BookCard.tsx`) | Delta |
|---|---|---:|---:|---:|
| **`/` (`catalogue`)** | **axe-core violations** | `2` (`color-contrast`, `heading-order`) | **`0`** | **`-2` (100% resolved)** |
| **`/` (`catalogue`)** | **Lighthouse Accessibility** | `92` | **`100`** | **`+8` pts** |
| **`/` (`catalogue`)** | **Lighthouse Best Practices / SEO** | `100 / 91` | `100 / 91` | Unchanged |
| `/books/1` (`book_detail`) | axe / LH Accessibility | `1` / `93` | `1` / `93` | Untouched (scoped fix to 1 screen) |
| `/loans` (`my_loans`) | axe / LH Accessibility | `1` / `93` | `1` / `93` | Untouched (logged in defect log) |
| `/login` (`login`) | axe / LH Accessibility | `1` / `93` | `1` / `93` | Untouched (logged in defect log) |
