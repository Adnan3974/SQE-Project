# 11. Defect Management, Root Cause Analysis, Progress Monitoring & Completion Report

## 11.1 Defect Log (Logged as GitHub Issues on `Adnan3974/SQE-Project`)

| Defect ID | GitHub Issue | Category | Severity | Priority | Status | Triage Decision | Linked Risk |
|---|---|---|---|---|---|---|---|
| **DEF-01** | `#1` | API Validation | **Major** | High | Fixed via PR #1 | Accepted & Fixed | PR-03 |
| **DEF-02** | `#2` | API Validation / Perf | **Major** | Medium | Open | Accepted (Next Sprint) | PR-03, PR-07 |
| **DEF-03** | `#3` | Auditability / Smell | **Minor** | Medium | Open | Accepted (Next Sprint) | PR-02 |
| **DEF-04** | `#4` | Accessibility (WCAG) | **Major** | High | Fixed (`BookCard.tsx`); open on 3 pages | Fixed (Primary Screen) / Accepted | PR-08 |
| **DEF-05** | `#5` | Security (CORS) | **Major** | Medium | Open | Accepted (Config Fix in Prod) | PR-05 |
| **DEF-06** | `#6` | Security Headers | **Minor** | Medium | Open | Accepted (Proxy/Middleware) | PR-05 |
| **DEF-07** | `#7` | API Idempotency / Logic | **Minor** | Low | Open | Deferred | PR-06 |

### Pareto Analysis by Defect Category (`7` Defects Total)
| Category | Count | Share (%) | Cumulative (%) | Defects |
|---|---:|---:|---:|---|
| **API Validation & Logic** | 3 | 42.9% | 42.9% | DEF-01, DEF-02, DEF-07 |
| **Security Misconfiguration / Headers** | 2 | 28.6% | 71.4% | DEF-05, DEF-06 |
| **Accessibility / Usability** | 1 | 14.3% | 85.7% | DEF-04 |
| **Maintainability / Auditability** | 1 | 14.3% | 100.0% | DEF-03 |

*Observation*: **71.4% (`5/7`)** of all defects stem from API input/contract validation gaps and HTTP security header/CORS defaults — validating our risk-based focus on OpenAPI BVA and OWASP ZAP passive scanning.

---

## 11.2 Root Cause Analysis (2 Major Defects — 5 Whys + Fishbone)

### Major Defect #1: `DEF-01` — Non-positive IDs (`<= 0`) accepted by `LoanCreate` and `/loans/{loan_id}` (Adnan Ali)
- **5 Whys**:
  1. *Why did `POST /api/v1/loans` return `404 Not Found` instead of `422` for `book_id = 0` or `-1`?* Because Pydantic accepted `0` and `-1` as valid `int` values and passed them into `LoanService.borrow()`, which queried PostgreSQL and found no matching row.
  2. *Why did Pydantic accept `<= 0`?* Because `app/schemas/loan.py` declared `book_id: int` and `member_id: int | None` without `Field(gt=0)`, and `loans.py` declared `loan_id: int` without `Path(gt=0)`.
  3. *Why were lower bounds omitted on ID fields?* Because FastAPI auto-generates OpenAPI from Python type hints, and developers assumed database primary keys were sufficient guards against invalid IDs.
  4. *Why wasn't this caught before release?* Upstream tests only exercised positive valid IDs or missing high IDs (`999999`), never systematic `min - 1` (`0`, `-1`) 3-point BVA from a constrained OpenAPI spec.
  5. *Why was there no automated boundary check?* Because no contract-driven test data generator was enforced in CI prior to our OpenAPI EP/BVA pipeline.
- **Corrective Action**: Add `Field(gt=0)` on `LoanCreate.book_id` / `member_id` and `Path(gt=0)` on `loan_id` via **PR #1**, backed by strict `422` regression tests.
- **Preventive Action**: Require explicit `gt=0` / `ge` / `le` constraints on all Pydantic request schemas and path/query params, and run OpenAPI EP/BVA generation in CI.

#### Fishbone (Ishikawa) Diagram — `DEF-01`
```mermaid
flowchart LR
    P["People: Assumed DB PK lookup suffices"] --> R(["DEF-01: IDs <= 0 return 404/200 instead of 422"])
    M["Process: No OpenAPI BVA test generation in CI"] --> R
    C["Code: Missing Field(gt=0) & Path(gt=0) in loan schemas/router"] --> R
    T["Testing: Upstream tests skipped negative/zero ID boundaries"] --> R
```

---

### Major Defect #2: `DEF-04` — WCAG AA Color Contrast & Skipped Heading Order (`BookCard.tsx` & UI) (Emaan Hassan)
- **5 Whys**:
  1. *Why did Lighthouse and `@axe-core/playwright` fail accessibility checks on `/`, `/books/1`, `/loans`, and `/login`?* Because secondary metadata used Tailwind `text-slate-400` (`#94a3b8`) on white (`#ffffff`), yielding a `2.56:1` contrast ratio (< `4.5:1`), and `BookCard` used `<h3>` directly under `<h1>`.
  2. *Why was `text-slate-400` chosen for metadata?* For visual hierarchy/de-emphasis without verifying computed WCAG contrast ratios.
  3. *Why did `BookCard` skip `<h2>`?* The reusable `BookCard` component was coded with `<h3>` assuming an intermediate `<h2>` section heading existed on every parent page.
  4. *Why wasn't this caught during frontend build?* `oxlint` and `tsc` only check JS/TS syntax and types, not rendered contrast or DOM heading hierarchy.
  5. *Why was there no automated UI accessibility gate?* No headless Lighthouse or `axe-core` scan was included in the upstream frontend CI workflow.
- **Corrective Action**: Updated `BookCard.tsx` (`text-slate-400` -> `text-slate-600`, `<h3>` -> `<h2>`), improving `/` Lighthouse Accessibility from `92` to `100` and `axe-core` violations from `2` to `0`. Remaining screens logged under GitHub Issue `#4`.
- **Preventive Action**: Standardize a minimum `text-slate-600` token for readable light-mode text and add `@axe-core/playwright` assertions to E2E CI checks.

#### Fishbone (Ishikawa) Diagram — `DEF-04`
```mermaid
flowchart LR
    P["People: Visual styling without WCAG contrast check"] --> R(["DEF-04: Contrast 2.56:1 & h1->h3 skip"])
    C["Components: Hardcoded h3 inside reusable BookCard.tsx"] --> R
    T["Tooling: Frontend CI only ran oxlint & tsc (no axe/Lighthouse)"] --> R
    G["Guidelines: No shared accessible color-token rule"] --> R
```

---

## 11.3 Weekly Progress Report, Control Actions & GQM Metrics

### Weekly Progress Against Plan
| Week | Planned Milestones | Actual Progress | Variance & Control Actions |
|---|---|---|---|
| **Week 1** | Baseline & Scope, SonarQube & CFG, White-box Unit + MCC/MC-DC | **100% Complete**. Cloned `ed5a427`, stood up Postgres 16 + SonarQube 9.9.8, achieved 100% stmt/branch coverage (`loan_service.py`, `fine_service.py`, `reservation_service.py`). | **Control Action**: Fixed `coverage.xml` container path mapping (`/usr/src`) so SonarQube accurately imported 100% `LoanService` branch coverage. |
| **Week 2** | OpenAPI Datagen, API/E2E/Usability/A11y, Mutation & CI PRs, Security/Perf/Recovery, Completion Report | **100% Complete**. Strengthened unit assertions (`51.91% -> 97.45%` mutmut), ran ZAP, `pip-audit`/`npm audit`, 4×65s k6 runs, recovery test, and both CI PRs. | **Control Action**: Installed local Node 22 LTS for Vite 8/Lighthouse 13 compatibility (`PJ-01`) and precomputed Argon2 password hash in test fixtures (`conftest.py`) to cut API suite runtime. |

### GQM (Goal–Question–Metric) Summary
- **Goal**: Assess release readiness of the Library Manager Circulation module across correctness, robustness, security, accessibility, and performance.
- **Defect Density**: `7 defects / 3.418 KLOC` = **`2.05 defects/KLOC`** (within Circulation `LoanService` + `loans.py` + UI components: `4` functional/API/smell defects + `3` cross-cutting security/a11y defects).
- **Requirements Coverage**: `10 / 10` Functional Requirements (**`100%`**) and `4 / 4` Business Rules (**`100%`**).
- **Defect Reopen Rate**: `0 / 2` resolved defects reopened (**`0.0%`**; both `DEF-01` and `DEF-04` primary screen verified passing after fix).

---

## 11.4 Effort Comparison (PERT vs. Actual)
| Area | PERT Estimate (hrs) | Actual Effort (hrs) | Variance (hrs) |
|---|---:|---:|---:|
| Scope, Setup & Baseline | 3.17 | 3.50 | +0.33 |
| SonarQube & Manual CFG/V(G) | 4.17 | 4.00 | -0.17 |
| White-Box Unit, MCC & MC/DC | 7.33 | 7.00 | -0.33 |
| OpenAPI Spec & Test Data Generator | 4.67 | 4.25 | -0.42 |
| API & Integration Testing | 6.17 | 6.50 | +0.33 |
| Mutation Testing & CI Quality Gate | 6.67 | 7.50 | +0.83 |
| Use Cases, Playwright & Accessibility | 6.67 | 7.00 | +0.33 |
| Security (RBAC, ZAP, Dependency Audit) | 4.67 | 4.50 | -0.17 |
| Performance (k6) & Recovery Testing | 4.75 | 4.50 | -0.25 |
| Test Management, RCA & Final Report | 5.17 | 5.50 | +0.33 |
| **Total** | **53.44** | **54.25** | **+0.81 (+1.5%)** |

---

## 11.5 Test Completion Report & Release Recommendation

### Tested vs. Not Tested & Deviations
- **Tested**: Circulation Lending & Return/Renew workflows (`LoanService`, `FineService`, `ReservationService`, `/api/v1/loans*`, `CataloguePage`, `BookDetailPage`, `MyLoansPage`, `StaffLoansPage`, `LoginPage`, `RegisterPage`) across Unit/MCC/MC-DC, Mutation (`mutmut` + 6 custom BR operators), OpenAPI EP/3-point BVA, State Transitions, Repeated Requests, Recovery, 4 Playwright Use Cases, Lighthouse + axe-core, OWASP ZAP Passive + `pip-audit`/`npm audit`, and Grafana k6 (1 VU & 5 VUs × 2×65s).
- **Not Tested**: Non-circulation admin CRUD (`authors`, `publishers`, `countries`, `branches` CRUD endpoints) — explicitly out of project scope.
- **Deviations**: Local FastAPI backend ran on port `8001` instead of `8000` due to an existing unrelated service bound on host port `8000`; `BookCard.tsx` accessibility fix was applied to 1 screen (`CataloguePage`) per Section 3 instructions, while remaining screens are tracked in GitHub Issue `#4`.

### Residual Risk per Risk Item
| Risk ID | Initial Level | Residual Risk | Rationale |
|---|---|---|---|
| **PR-01** | Critical (20) | **Low (3)** | 100% stmt/branch + MCC/MC-DC + 97.45% mutmut + 100% custom BR mutation score. |
| **PR-02** | Critical (20) | **Low (4)** | All state transitions + DB read-back + rollback recovery verified; `DEF-03` (`returned_by_id`) minor audit gap remains open. |
| **PR-03** | High (16) | **Low (4)** | `DEF-01` fixed in PR #1 (`422` enforced on `<= 0` IDs); `DEF-02` unbounded `page` tracked in Issue `#2`. |
| **PR-04** | High (15) | **Low (3)** | 7/7 automated Playwright RBAC checks pass across `member`, `librarian`, and `public`. |
| **PR-05** | High (16) | **Medium (8)** | 0 dependency CVEs (`pip-audit`/`npm audit`); `DEF-05` wildcard CORS & `DEF-06` missing CSP/X-Frame-Options require production env/proxy hardening before public deployment. |
| **PR-06** | High (15) | **Low (4)** | Single-copy duplicate loans & duplicate fines prevented; recovery atomic rollback verified; `DEF-07` multi-copy retry deferred. |
| **PR-07** | Medium (12) | **Low (3)** | `p95` `45.77–86.52 ms` (vs `<= 500 ms` target), `0.00%` failures across 6,210 requests. |
| **PR-08** | Medium (12) | **Low-Med (6)** | `CataloguePage` (`BookCard.tsx`) remediated to Lighthouse 100 / axe 0; 3 secondary screens still carry minor contrast warnings (`#4`). |
| **PJ-01 / PJ-02** | Med (12/8) | **Low (2)** | Reproducible setup documented; CI strict quality gate validated via PR #1 (fix) and PR #2 (blocked). |

### Exit Criteria Evaluation (Actual vs. Target)
| Exit Criterion | Target | Actual Measured Result | Status |
|---|---|---|---|
| **EC-1 (Functional & Coverage)** | 100% stmt/branch on `loan_service.py`, 100% team test pass, >= 85% mutation score | `100%` stmt/branch (`215` stmts, `70` branches), `100%` pass (`105` backend + `11` E2E), `97.45%` `mutmut` + `100%` custom BR | **MET** |
| **EC-2 (Security)** | 100% RBAC checks pass; 0 unmitigated Critical/High CVEs/findings | `7/7` RBAC pass; `0` High/Critical ZAP alerts (`3` Medium config headers logged `#5/#6`); `0` dependency CVEs (`94` Python, `57` JS) | **MET (Conditional on prod CORS/CSP config)** |
| **EC-3 (Performance & Recovery)** | `p95 <= 500 ms`, `< 1.0%` unexpected failures, 0 duplicates on recovery | Max `p95 = 86.52 ms`, `0.00%` failures (`0/6210`), `1` loan / `0` duplicates on DB failure retry | **MET** |
| **EC-4 (Usability & A11y)** | 0 critical/serious axe violations on remediated screen; improved LH score | `CataloguePage` axe violations `2 -> 0`, Lighthouse Accessibility `92 -> 100` | **MET** |

### Release Decision: **CONDITIONAL RELEASE (GO FOR STAGING / HOLD PUBLIC PROD UNTIL CORS & CSP HEADERS APPLIED)**
All functional, coverage, mutation, E2E, usability, recovery, and performance targets exceed thresholds (`EC-1`..`EC-4`). Functional release of the Circulation module to staging/internal deployment is **APPROVED** following merge of PR #1 (`DEF-01` fix); before public internet production exposure, operations must restrict `CORS_ORIGINS` (`DEF-05`) and configure `CSP`/`X-Frame-Options`/`nosniff` headers (`DEF-06`) at the reverse proxy.

---

## 11.6 Generative AI-Use Record (Disclosed per Section 7)
| Tool | Purpose | Output Generated | What Team Checked, Verified, or Changed |
|---|---|---|---|
| **Antigravity / Gemini** | Environment troubleshooting & test-plan structuring | Drafted test plan templates, PERT/risk matrices, and OpenAPI spec skeleton | Verified every FR/BR against `loan_service.py`, `loans.py`, `BookDetailPage.tsx`, `MyLoansPage.tsx`; adjusted `MAX_RENEWALS=2` and `MAX_ACTIVE_LOANS=5` from `config.py`/`loan_service.py`. |
| **Antigravity / Gemini** | White-box unit, MCC/MC-DC, API, and E2E test authoring | Generated pytest & Playwright test suites, `generate_test_data.py`, `custom_mutator.py`, and CI workflow | Executed every test against live PostgreSQL 16, Vite/FastAPI, SonarQube 9.9.8, `mutmut 3.9.0`, OWASP ZAP 2.17.0, Lighthouse 13, and Grafana k6; fixed `RegisterPage` button selector (`Crear cuenta y entrar`), fixed `coverage.xml` `/usr/src` path mapping, and strengthened assertions to lift `mutmut` from `51.91%` to `97.45%`. |
| **Antigravity / Gemini** | Report drafting & RCA formatting | Compiled markdown documentation and final PDF report | Cross-checked every reported metric, alert count, p95 latency, and GitHub Issue/PR URL directly against tool outputs and JSON artifacts in `reports/team/`. |
