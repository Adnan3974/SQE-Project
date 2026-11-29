# 2. Test Plan, Estimation, Risk Register & Exit Criteria

## 2.1 Test Plan (ISO/IEC/IEEE 29119-3 Aligned)

### Scope
- **In Scope**: Circulation / Lending module (`app/services/loan_service.py`, `app/api/v1/routers/loans.py`, `app/schemas/loan.py`, `app/repositories/loan_repository.py`, `copy_repository.py`, `reservation_repository.py`, `fine_repository.py`), and the corresponding frontend pages (`BookDetailPage.tsx`, `MyLoansPage.tsx`, `StaffLoansPage.tsx`, `LoginPage.tsx`, `Layout.tsx`).
- **Out of Scope**: Catalogue authoring/CRUD (`authors`, `publishers`, `countries`, `branches`) except as seeded test prerequisites. Upstream tests (`tests/unit/`, `tests/integration/`) are excluded from team coverage/pass claims and kept separate from `tests/team/`.

### Test Approach by Risk Level
| Risk Level (Score = L × I) | Depth & Required Techniques |
|---|---|
| **Critical / High (15–25)** | 100% statement + branch coverage, complete MCC & MC/DC pairs, custom business-rule mutation operators + `mutmut`, full API EP + 3-point BVA + cross-workflow DB read-back + idempotency checks, Playwright E2E + security RBAC + failure/recovery test. |
| **Medium (8–14)** | API EP & BVA, Playwright use-case alternative & exception flows, OWASP ZAP passive scan, `pip-audit`/`npm audit`, Lighthouse & axe-core audits, k6 load runs (1 VU & 5 VUs). |
| **Low (1–7)** | Smoke tests, Ruff/Mypy static checks, build verification. |

### Roles & Area Ownership (Equal Split — 2 Members)
| Member | Roll No. | Primary Owned Areas | Shared Responsibilities |
|---|---|---|---|
| **Adnan Ali** (`Adnan3974`) | `24I-3129` | Area 1 (SonarQube static analysis & cyclomatic complexity, white-box unit tests + MCC/MC-DC, `mutmut` + custom mutation operators, GitHub Actions CI quality gate) + Area 3a (Use Cases UC-1 & UC-2, Usability & Accessibility via Playwright + Lighthouse + axe-core + UI fix) | Test Plan, Risk Register, Defect RCA #1, Progress & Completion Report |
| **Emaan Hassan** (`pixelpisher2024`) | `24I-3082` | Area 2 (OpenAPI spec, automated EP/3-point BVA generator & constraint-change diff, API & integration tests, state transitions, endpoint weakness review) + Area 3b (Use Cases UC-3 & UC-4, Defensive Security via Playwright RBAC + OWASP ZAP passive + `pip-audit`/`npm audit`, Performance & Recovery via Grafana k6 + fault injection) | Three-Point Estimation, Traceability Matrix, Defect RCA #2, Weekly Progress & GQM |

### Test Environment & Test Data
- **Backend**: FastAPI (`uvicorn`) on `http://127.0.0.1:8000`, Python 3.12 (`.venv`).
- **Database**: PostgreSQL 16 (`postgres:16-alpine` on port 5432); `library` for E2E/k6/ZAP, `library_test` (auto-recreated per module/case) for unit/API/recovery tests.
- **Frontend**: React/Vite on `http://127.0.0.1:5173`, Chromium via Playwright.
- **Synthetic Data**: Deterministic seed (`scripts/seed.py`: 4 books × 3 copies = 12 copies, 2 branches, 3 roles) + generated EP/BVA datasets (`tests/team/datagen/generated_cases.json`).

### Schedule & Milestones
| Phase | Target Window | Key Deliverables |
|---|---|---|
| M1: Baseline & Scope | Week 1 (Days 1–2) | Repo baseline `ed5a427`, scope, FRs, business rules, seeded Postgres |
| M2: Static & White-Box | Week 1 (Days 3–5) | SonarQube analysis, manual CFG/V(G), unit + MCC/MC-DC tests (100% stmt/branch) |
| M3: OpenAPI, API & Mutation | Week 2 (Days 1–3) | OpenAPI generator, EP/BVA API tests, `mutmut` + custom operators, CI quality gate PRs |
| M4: E2E, Usability, Security, Perf | Week 2 (Days 4–6) | 4 Use Cases, Lighthouse/axe-core before-after, ZAP + audits, k6 + recovery |
| M5: Defect RCA & Closure | Week 2 (Day 7) | GitHub Issues, 5 Whys + Fishbone, GQM metrics, Completion Report & Release Gate |

### Entry, Exit, Suspension & Resumption Criteria
- **Entry Criteria**: Baseline commit `ed5a427` builds cleanly; Alembic migrations apply to `library` & `library_test`; `scripts/seed` succeeds; all 10 FRs and 4 BRs reviewed.
- **Suspension Criteria**: Database container unreachable, migration failure, > 30% smoke test failure blocking downstream E2E/API execution, or CI runner outage.
- **Resumption Criteria**: Root cause resolved, clean DB reset (`alembic upgrade head && python -m scripts.seed`), smoke checks green.
- **Exit Criteria (Measurable — >= 3, at least 2 tied to highest risks)**:
  1. **EC-1 (Functional / Risk PR-01, PR-02)**: 100% statement and branch coverage on `app/services/loan_service.py`, 100% pass rate on all team unit, MCC/MC-DC, API (EP/BVA/state-transition/cross-workflow), and E2E use-case tests, and >= 85% mutation score on `loan_service.py`.
  2. **EC-2 (Security / Risk PR-04, PR-05)**: 100% pass rate on automated RBAC matrix checks across `member` and `librarian`/`admin`; zero Critical/High exploitable findings unmitigated in OWASP ZAP passive scan and `pip-audit`/`npm audit` (or documented risk & fix issue logged).
  3. **EC-3 (Performance & Recovery / Risk PR-06, PR-07)**: `p95 <= 500 ms` and unexpected failure rate `< 1.0%` across repeated 60-second Grafana k6 runs (1 VU and 5 VUs), plus verified zero-duplicate atomic rollback/recovery on simulated DB failure.
  4. **EC-4 (Usability & Accessibility / Risk PR-08)**: Zero critical/serious `@axe-core/playwright` violations on the remediated screen and verified before-vs-after Lighthouse Accessibility improvement.

---

## 2.2 Three-Point Effort Estimation (PERT: $E = \frac{O + 4M + P}{6}$, $\sigma = \frac{P - O}{6}$)

| Area | Optimistic $O$ (hrs) | Most Likely $M$ (hrs) | Pessimistic $P$ (hrs) | PERT Estimate $E$ (hrs) | Std Dev $\sigma$ |
|---|---:|---:|---:|---:|---:|
| Scope, Setup & Baseline | 2.0 | 3.0 | 5.0 | 3.17 | 0.50 |
| SonarQube & Manual CFG/V(G) | 2.5 | 4.0 | 6.5 | 4.17 | 0.67 |
| White-Box Unit, MCC & MC/DC | 5.0 | 7.0 | 11.0 | 7.33 | 1.00 |
| OpenAPI Spec & Test Data Generator | 3.0 | 4.5 | 7.0 | 4.67 | 0.67 |
| API & Integration Testing | 4.0 | 6.0 | 9.0 | 6.17 | 0.83 |
| Mutation Testing & CI Quality Gate | 4.0 | 6.5 | 10.0 | 6.67 | 1.00 |
| Use Cases, Playwright & Accessibility | 4.5 | 6.5 | 9.5 | 6.67 | 0.83 |
| Security (RBAC, ZAP, Dependency Audit) | 3.0 | 4.5 | 7.0 | 4.67 | 0.67 |
| Performance (k6) & Recovery Testing | 3.0 | 4.5 | 7.5 | 4.75 | 0.75 |
| Test Management, RCA & Final Report | 3.0 | 5.0 | 8.0 | 5.17 | 0.83 |
| **Total** | **34.0** | **51.5** | **80.5** | **53.44** | **—** |

*(Actual effort will be recorded and compared against PERT estimates in Section 8: Test Completion Report.)*

---

## 2.3 Risk Register (8 Product Risks + 2 Project Risks on 5×5 Matrix)

Scale: Likelihood $L \in [1..5]$, Impact $I \in [1..5]$, Score $= L \times I$ (Low: 1–7, Medium: 8–14, High: 15–19, Critical: 20–25).

| ID | Type | Risk Description | L | I | Score | Level | Mapped Technique & Depth | Linked Exit Criterion |
|---|---|---|---:|---:|---:|---|---|---|
| **PR-01** | Product | Business-rule bypass on loan limits (`MAX_ACTIVE_LOANS=5`, `MAX_RENEWALS=2`), overdue/unpaid-fine blocks, or FIFO reservation priority allows invalid lending. | 4 | 5 | 20 | **Critical** | 100% stmt/branch unit tests, full MCC & MC/DC on `LoanService`, custom mutation operators (`OP-BR1..3`), API rule-rejection + DB read-back. | EC-1 |
| **PR-02** | Product | Corrupted state transitions between `Loan` (`active/overdue/returned`), `BookCopy` (`available/on_loan`), and `Reservation` (`pending/fulfilled/expired`) leave copies permanently locked or double-loaned. | 4 | 5 | 20 | **Critical** | State-transition matrix tests (all allowed + disallowed transitions), cross-workflow read-back, recovery rollback test. | EC-1, EC-3 |
| **PR-03** | Product | Weak API schema validation (e.g., `LoanCreate.book_id <= 0` accepted by Pydantic, `returned_by_id` unused) causes ambiguous 404/500 responses instead of 422 or loses audit trail. | 4 | 4 | 16 | **High** | OpenAPI-driven EP & 3-point BVA on all path/query/body inputs; endpoint weakness audit + GitHub Issues. | EC-1 |
| **PR-04** | Product | Broken role-based access control (IDOR / privilege escalation) lets a `member` view, renew, return, or borrow on behalf of another member or trigger `/overdue/refresh`. | 3 | 5 | 15 | **High** | Playwright RBAC matrix (>= 4 allowed/denied checks) + API negative auth tests (`401`/`403`). | EC-2 |
| **PR-05** | Product | Missing HTTP security headers, wildcard CORS (`*`), or vulnerable dependencies expose SPA/API clients to XSS, clickjacking, or token abuse. | 4 | 4 | 16 | **High** | OWASP ZAP passive scan during live Playwright workflows + `pip-audit` + `npm audit` + source corroboration (`app/main.py`). | EC-2 |
| **PR-06** | Product | Repeated/retried requests or mid-transaction DB errors create duplicate `Loan` or duplicate `Fine` records. | 3 | 5 | 15 | **High** | Repeated-request API idempotency tests + controlled DB commit failure & retry recovery test. | EC-3 |
| **PR-07** | Product | Latency spike or connection exhaustion under concurrent circulation requests degrades response times beyond `p95 <= 500 ms`. | 3 | 4 | 12 | **Medium** | Grafana k6 OSS load tests (1 VU and 5 VUs, 2×60s runs each) measuring p95, RPS, and failure rate. | EC-3 |
| **PR-08** | Product | UI accessibility barriers (missing skip links, low color contrast, unlabeled controls/SVGs, unclear error guidance) prevent keyboard-only or assistive-tech users from completing workflows. | 4 | 3 | 12 | **Medium** | Playwright keyboard-navigation & error-recovery task tests + Lighthouse & `@axe-core/playwright` before/after fix. | EC-4 |
| **PJ-01** | Project | Local toolchain / runtime drift (Node 18 vs Vite/Lighthouse Node 22, Docker permission/startup delays for PostgreSQL, SonarQube, ZAP) blocks automated execution. | 3 | 4 | 12 | **Medium** | Pinned local Node 22 runtime, Dockerized Postgres/SonarQube/ZAP scripts, reproducible `SETUP_AND_SCOPE.md`. | EC-1..EC-4 |
| **PJ-02** | Project | CI quality gate misconfiguration or accidental escape hatches allows regressions or uncovered business logic to merge unnoticed. | 2 | 4 | 8 | **Medium** | Strict `.github/workflows/ci.yml` without `continue-on-error` or `|| true`, validated via one blocked PR and one passing fix PR. | EC-1 |
