# 8. Defensive Security Assessment

## 8.1 Attack Surface & Routes in Scope
| Layer | Route / Component | Data Handled | Auth / Role Required |
|---|---|---|---|
| **UI Routes** | `/login`, `/register`, `/`, `/books/:id` | Credentials, JWT (`localStorage`), book catalogue | Public (borrow button gated on auth) |
| **UI Protected** | `/loans`, `/reservations`, `/account` | Own loans, renewals, returns, member profile | `ProtectedRoute` + JWT Bearer |
| **UI Staff** | `/staff/loans`, `/staff/fines`, `/staff/*` | All members' loans, returns, fines, catalogue | `StaffRoute` (`librarian` / `admin`) |
| **API Auth** | `POST /api/v1/auth/login`, `/register`, `GET /me` | Email, Argon2 password hash, HS256 JWT | Public (`login`/`register`), Bearer (`/me`) |
| **API Circulation** | `GET/POST /api/v1/loans`, `GET /loans/{id}`, `POST /loans/{id}/return`, `/renew`, `/overdue/refresh` | `Loan`, `BookCopy`, `Fine`, `Reservation` | Bearer (`CurrentMember` scoped; `StaffMember` for cross-member / `/overdue/refresh`) |

---

## 8.2 Automated Role-Based Access Matrix (`tests/team/e2e/circulation.spec.ts`)
Executed via Playwright (`reports/team/security_access_matrix_results.json`): **7 / 7 access decisions verified**.

| Check ID | Role | Action | Expected Result | Observed Result | Evidence |
|---|---|---|---|---|---|
| **SEC-RBAC-01** | `member` | Borrow available copy for self on `/books/1` | Allowed (`201` + confirmation) | Allowed (`Préstamo creado.` shown) | `security_access_matrix_results.json` |
| **SEC-RBAC-02** | `member` | Navigate directly to `/staff/loans` | Denied (redirected out) | Redirected to `http://127.0.0.1:5173/` | `StaffRoute` + Playwright |
| **SEC-RBAC-03** | `member` | `POST /api/v1/loans/{other_id}/return` (IDOR) | Denied (`403 Forbidden`) | `HTTP 403` | `app/api/v1/routers/loans.py:79-80` |
| **SEC-RBAC-04** | `member` | `POST /api/v1/loans/overdue/refresh` | Denied (`403 Forbidden`) | `HTTP 403` | `StaffMember` dependency (`deps.py:62`) |
| **SEC-RBAC-05** | `librarian` | Access `/staff/loans` and return another member's loan | Allowed (`200` + confirmation) | Returned loan on `/staff/loans` | `security_access_matrix_results.json` |
| **SEC-RBAC-06** | `public` | `POST /api/v1/auth/register` with `role: "admin"` | Mass-assignment blocked (`member`) | Created with `role: "member"` | `AuthService.register` (`forced_role=MEMBER`) |
| **SEC-RBAC-07** | `librarian` | `POST /api/v1/fines/999999/waive` (admin-only) | Denied (`403 Forbidden`) | `HTTP 403` | `AdminMember` dependency (`deps.py:63`) |

---

## 8.3 OWASP ZAP Passive Scan & Source-Corroborated Security Controls
Playwright executed all 11 browser workflow tests through **OWASP ZAP 2.17.0** (`ghcr.io/zaproxy/zaproxy:stable`) in passive proxy mode (`127.0.0.1:8090`), exporting `reports/team/zap_passive_alerts.json` (`87` alert instances) and `reports/team/zap_passive_report.html`.

### Passive Findings Summary
| Risk | Alert (CWE) | Occurrences | Sample URL | Corroboration & Recommended Fix |
|---|---|---:|---|---|
| **Medium** | Cross-Domain Misconfiguration (`CWE-264`) | 2 | `/api/v1/auth/login` | `app/core/config.py:25` sets `cors_origins = ["*"]` and `app/main.py:55-61` attaches `CORSMiddleware(allow_origins=settings.cors_origins)`. Replace `"*"` with explicit origin allowlist in `.env`/production. (**DEF-06**) |
| **Medium** | Content Security Policy Header Not Set (`CWE-693`) | 3 | `http://127.0.0.1:5173/login` | Neither Vite dev server nor FastAPI `RequestContextMiddleware` (`app/core/middleware.py`) emits `Content-Security-Policy`. Add strict CSP headers via reverse proxy / FastAPI security middleware. (**DEF-07**) |
| **Medium** | Missing Anti-clickjacking Header (`CWE-1021`) | 3 | `http://127.0.0.1:5173/login` | `X-Frame-Options: DENY` / CSP `frame-ancestors 'none'` not emitted on responses. Add `X-Frame-Options: DENY`. (**DEF-07**) |
| **Low** | X-Content-Type-Options Header Missing (`CWE-693`) | 61 | Static & API responses | Missing `X-Content-Type-Options: nosniff` in middleware/reverse proxy. Add `nosniff` header. (**DEF-07**) |
| **Low** | Timestamp Disclosure - Unix (`CWE-497`) | 1 | Vite dev bundle | Dev-only bundled timestamp in Vite dev server; negligible in production build. |
| **Info** | Sensitive Information in URL (`CWE-598`) / Comments (`CWE-615`) | 1 / 10 | `/?token=...`, `/@react-refresh` | Vite HMR dev-server WebSocket token (`?token=...`), not application auth JWT. |

### Verified Security Controls (Source Review)
1. **Session & Token Storage Control (`frontend/src/api/client.ts:4,27-37` & `app/api/deps.py:27-44`)**:
   - The application is a stateless JWT Bearer API (no session cookies used, so CSRF cookies are not exposed). However, storing JWTs in `localStorage` (`TOKEN_KEY = 'library-manager.token'`) means any XSS flaw could exfiltrate tokens (elevating the importance of adding CSP `DEF-07`).
   - On the server side (`app/api/deps.py:41-43`), `get_current_member` queries PostgreSQL on every request and rejects deactivated users immediately (`not member.is_active`), mitigating the stateless JWT revocation gap.
   - Passwords use Argon2 (`pwdlib.PasswordHash.recommended()` in `app/core/security.py:12`).
   - Production startup validator (`app/core/config.py:64-73`) blocks startup if `ENVIRONMENT=production` with default `SECRET_KEY`.
2. **Authorization & Mass-Assignment Controls (`app/api/deps.py:50-67`, `app/services/auth_service.py:22-24`)**:
   - Centralized FastAPI role dependencies (`CurrentMember`, `StaffMember`, `AdminMember`) + explicit ownership checks in `loans.py` (`lines 25, 70, 79, 89`) prevent IDOR across `member` accounts, and `AuthService.register` forces `MemberRole.MEMBER`.

---

## 8.4 Open-Source Dependency Audit (`pip-audit` & `npm audit`)
| Ecosystem | Tool & Scope | Packages Checked | Findings | Impact & Recommendation |
|---|---|---:|---|---|
| **Python Backend** | `pip-audit -f json` (`reports/team/pip_audit.json`) | **94** packages (e.g., `fastapi 0.165.0`, `sqlalchemy 2.1.9`, `pyjwt 2.15.1`, `argon2-cffi 25.1.0`, `pydantic 2.14.4`) | **0 known vulnerabilities** | Verified clean baseline; run `pip-audit` regularly in CI to catch newly disclosed CVEs. |
| **Frontend JS/TS** | `npm audit --json` (`reports/team/npm_audit.json`) | **57** frontend deps (`react`, `react-router-dom`, `@tanstack/react-query`, `vite 8.3.5`, `tailwindcss`) + dev/test tools | **0 vulnerabilities** (`critical: 0, high: 0, moderate: 0, low: 0`) | Verified clean; keep `package-lock.json` pinned and run `npm audit` on dependency updates. |
