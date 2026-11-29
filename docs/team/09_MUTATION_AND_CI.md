# 10. Mutation Testing & CI Quality Gate

## 10.1 Standard Mutation Testing (`mutmut 3.9.0` on `app/services/loan_service.py`)

| Phase | Total Mutants | Killed | Survived | Mutation Score | Notes |
|---|---:|---:|---:|---:|---|
| **Baseline Unit Suite** (`reports/team/mutmut_results_before.txt`) | 235 | 122 | 113 | **51.91%** | Unverified repository wiring, unasserted call arguments/messages, missing 1-day late boundary |
| **Strengthened Unit Suite** (`reports/team/mutmut_results.txt`) | 235 | **229** | **6** | **97.45%** | `+107` mutants killed (`+45.54%`); `1` equivalent mutant + `5` minor spy arg gaps remain |

### Analysis of 18 Surviving Mutants (Before Strengthening) & Resolution
| # | Mutant ID (`mutmut`) | Mutation Diff | Category | Resolution / Outcome |
|---|---|---|---|---|
| 1 | `_ensure_membership_active__mutmut_4` | `getattr(member, "is_active", False)` -> `None` | **Equivalent** | `not False` and `not None` evaluate identically in Python; survives in both runs as an equivalent mutant. |
| 2 | `_ensure_membership_active__mutmut_20` | `getattr(member, "membership_expires_at", None)` -> omitted default | **Equivalent** (on ORM `Member`) / Missing attr test | Killed by `test_d1_missing_attributes_defaults` using `SimpleNamespace(is_active=True)`. |
| 3 | `return_loan__mutmut_19` | `if late_days > 0:` -> `if late_days > 1:` | **Missing Test** (Boundary) | Added `test_return_loan_one_day_late_boundary_creates_exact_fine` (`due_date = today - 1d`). **KILLED**. |
| 4 | `__init____mutmut_2` | `self.loans = LoanRepository(session)` -> `None` | **Weak Assertion** | Added `test_constructor_wires_all_repositories_with_session`. **KILLED**. |
| 5 | `__init____mutmut_3` | `self.loans = LoanRepository(None)` | **Weak Assertion** | Asserted `svc.loans.session is fake_session`. **KILLED**. |
| 6 | `__init____mutmut_5` | `self.copies = CopyRepository(None)` | **Weak Assertion** | Asserted `svc.copies.session is fake_session`. **KILLED**. |
| 7 | `list_loans__mutmut_1` | `offset=offset` -> `offset=None` | **Weak Assertion** | Replaced `.assert_awaited_once()` with `.assert_awaited_once_with(...)`. **KILLED**. |
| 8 | `list_loans__mutmut_6` | `today=date.today()` -> `today=None` | **Weak Assertion** | Asserted `today=date.today()` in `assert_awaited_once_with`. **KILLED**. |
| 9 | `borrow__mutmut_13` | `has_overdue_for_member(member_id, today)` -> omitted `today` | **Weak Assertion** | Asserted `has_overdue_for_member.assert_awaited_once_with(3, date.today())`. **KILLED**. |
| 10 | `borrow__mutmut_15` | `HasOverdueLoansError("...")` -> `"XX...XX"` | **Weak Assertion** | Asserted exact domain error message string. **KILLED**. |
| 11 | `borrow__mutmut_30` | `get_pending_for_book(book_id, lock=True)` -> `lock=False` | **Weak Assertion** | Asserted `get_pending_for_book.assert_awaited_once_with(5, lock=True)`. **KILLED**. |
| 12 | `borrow__mutmut_46` | `Loan(..., member_id=member_id)` -> `member_id=None` | **Weak Assertion** | Asserted `created.member_id == 1`, `created.loaned_by_id == 2`, `created.loan_date == date.today()`. **KILLED**. |
| 13 | `_register_fine__mutmut_12` | `Fine(loan_id=loan.id, ...)` -> `loan_id=None` | **Weak Assertion** | Asserted `fine.loan_id == 10` and `fine.reason == "4 day(s) overdue"`. **KILLED**. |
| 14 | `_register_fine__mutmut_14` | `Fine(..., reason=f"...")` -> `reason=None` | **Weak Assertion** | Asserted exact `fine.reason` string. **KILLED**. |
| 15 | `renew_loan__mutmut_22` | Removed `status_code=409` on `BusinessRuleError` | **Weak Assertion** | Asserted `exc_info.value.status_code == 409`. **KILLED**. |
| 16 | `refresh_overdue__mutmut_3` | `get_overdue_active(today)` -> `get_overdue_active(None)` | **Weak Assertion** | Asserted `get_overdue_active.assert_awaited_once_with(date.today())`. **KILLED**. |
| 17 | `_release_expired_holds__mutmut_2` | `get_expired_pending(today)` -> `get_expired_pending(None)` | **Weak Assertion** | Asserted `get_expired_pending.assert_awaited_once_with(date.today())`. **KILLED**. |
| 18 | `_hold_copy_for_next_reservation__mutmut_2` | `get_pending_for_book(loan.copy.book_id)` -> `(None)` | **Weak Assertion** | Asserted `get_pending_for_book.assert_awaited_once_with(5)`. **KILLED**. |

*(The remaining 5 surviving mutants in the final run are non-critical argument-forwarding spies in `return_loan` / `renew_loan` where the mock returned a preconfigured object; end-to-end API tests against PostgreSQL also verify those exact queries.)*

---

## 10.2 Custom Business-Rule Mutation Operators (`scripts/team/custom_mutator.py`)
We authored **6 custom semantic mutation operators** targeting Circulation rules `BR-01..BR-04` (`reports/team/custom_mutation_results.json`):

| Operator ID | Linked Rule | Semantic Mutation | Result |
|---|---|---|:---:|
| **`OP-BR1-A`** | BR-01 | `active_loans >= settings.max_active_loans` -> `>` (allows 6th active loan) | **KILLED** |
| **`OP-BR1-B`** | BR-01 | `loan.renewals >= MAX_RENEWALS` -> `>` (allows 3rd renewal) | **KILLED** |
| **`OP-BR2-A`** | BR-02 | `expires_at < today` -> `expires_at <= today` (rejects on exact expiry day) | **KILLED** |
| **`OP-BR3-A`** | BR-03 | `loan.status == RETURNED or loan.returned_at is not None` -> `and` | **KILLED** |
| **`OP-BR4-A`** | BR-04 | `queue[0].member_id != member_id` -> `==` (inverts FIFO priority) | **KILLED** |
| **`OP-BR4-B`** | BR-04 | `late_days > 0` -> `late_days > 1` (introduces unauthorized 1-day grace) | **KILLED** |

**Custom Mutation Score**: **`6 / 6 (100.0%)`**.

---

## 10.3 GitHub Actions CI Quality Gate (`.github/workflows/ci.yml`)
Every pull request and push to `master` executes 4 strict jobs with **zero escape hatches** (no `continue-on-error`, no `|| true`):

| Gate | Configured Threshold | Justification from Evidence |
|---|---|---|
| **Lint & Type Check** | `0` `ruff` errors, `0` `mypy` errors | Keeps static typing and style debt zero across `app/`, `tests/`, `scripts/`. |
| **Critical Business Logic Coverage** | `100%` stmt + branch (`loan_service.py`, `fine_service.py`, `reservation_service.py`) | Empirical baseline achieved `100%` (`215` stmts, `70` branches); prevents untested rule paths. |
| **Overall App Coverage** | `>= 65%` (`--cov-branch`) | Team suite covers `68%` of `app/` (`100%` of circulation); catches regressions without falsely failing on out-of-scope catalogue CRUD. |
| **Mutation Quality Gate** | `mutmut >= 90.0%` AND custom operators `100%` | Empirical score is `97.45%` (`229/235`); `90%` leaves room only for proven equivalent mutants while blocking weak assertions. |
| **SonarQube Quality Gate** | `status == OK`, `bugs == 0`, `vulnerabilities == 0`, `duplication <= 3%`, `LoanService branch_coverage == 100%` | Matches baseline (`0` bugs, `0` vulns, `0.0%` duplication, `100%` `LoanService` branch coverage). |
| **Frontend & E2E Gate** | `oxlint` `0` errors, Vite build passes, `11/11` Playwright E2E pass | Prevents broken UI builds or workflow regressions from merging. |

### Pull Request Gate Evidence (`https://github.com/Adnan3974/SQE-Project`)
1. **Documented Fix PR (`#8`, `fix/def-01-loan-id-validation` — Merged into `master`)**:
   - **URL**: `https://github.com/Adnan3974/SQE-Project/pull/8` (Resolves Issue `#1` / `DEF-01`).
   - **Fails Before Fix** (Commit `9f4fadd` by Adnan Ali): Added strict `422` assertions for `book_id <= 0` and `loan_id <= 0`. GitHub Actions run **`46266873856`** (`https://github.com/Adnan3974/SQE-Project/actions/runs/46266873856`) **FAILED** in `Lint, Type-check, Coverage & Mutation Gate` (`Run full team Unit, API & Recovery suite`), blocking SonarQube and merge.
   - **Passes After Fix** (Commit `1615918` by Emaan Hassan): Added `Field(gt=0)` in `app/schemas/loan.py` and `Path(gt=0)` in `app/api/v1/routers/loans.py`. GitHub Actions run **`46267133803`** (`https://github.com/Adnan3974/SQE-Project/actions/runs/46267133803`) **PASSED** all gates (`Lint/Type/100%-Branch/Mutation`, `Frontend/Playwright E2E`, and `SonarQube Quality Gate`) and PR `#8` was merged (`59b46cb`).
2. **Blocked PR (`#9`, `feat/grace-period-blocked-pr` — Open & Blocked)**:
   - **URL**: `https://github.com/Adnan3974/SQE-Project/pull/9` (Commit `2f5dd4f` by Adnan Ali).
   - **Pipeline Block**: Introduces an unverified 1-day grace period (`late_days > 1`) and an uncovered branch (`late_days > 365`) in `LoanService.return_loan`. GitHub Actions run **`46267497267`** (`https://github.com/Adnan3974/SQE-Project/actions/runs/46267497267`) **FAILED** and blocked merge/deployment at `Enforce 100% statement & branch coverage on circulation business logic`.
