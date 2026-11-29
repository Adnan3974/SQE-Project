# 3. Static Analysis (SonarQube) & Cyclomatic Complexity

## 3.1 SonarQube Metrics Summary (`library-manager-sqe`)
Static analysis was executed locally against **SonarQube Community LTS 9.9.8.100196** using `sonarsource/sonar-scanner-cli` (`sonar-project.properties`, excluding upstream tests `tests/unit/**`, `tests/integration/**`, `alembic/**`, and `node_modules/**`). Coverage was imported from our team test suite (`tests/team/` -> `coverage.xml`).

### Project-Level Metrics (`3,418 NCLOC`)
| Metric | Observed Value | Rating / Status | Interpretation (Quality & Risk) |
|---|---:|:---:|---|
| **Cyclomatic Complexity** | `453` | — | Total linearly independent paths across backend Python + frontend TypeScript (`app/` + `frontend/src/`). Moderate complexity concentrated in `LoanService` and staff management pages. |
| **Cognitive Complexity** | `243` | — | Low-to-moderate mental effort required to read control flow; `LoanService` accounts for `27` (`11.1%`) due to multi-guard validation chains. |
| **Duplicated Lines (%)** | `0.0%` (`0` blocks) | — | Zero copy-paste duplication detected across 71 analyzed files (`BaseService`, `BaseRepository`, and reusable UI components keep duplication clean). |
| **Code Smells** | `1` | **A (Maintainability)** | Single major smell (`python:S1172`) in `app/services/loan_service.py:132`: unused parameter `returned_by_id` in `return_loan()`. Signals incomplete audit logging of who processed a return (logged as **DEF-03**). |
| **Bugs** | `0` | **A (Reliability)** | Zero static reliability bugs (e.g., dead stores, unreachable branches, type errors) flagged by SonarQube or `mypy`. |
| **Vulnerabilities** | `0` | **A (Security)** | Zero statically proven taint/injection vulnerabilities in code; however, SonarQube does not catch runtime HTTP header/CORS misconfigurations (covered by OWASP ZAP in Section 6). |
| **Security Hotspots** | `2` | **To Review** | (1) `app/demo_data.py:24` (`python:S2068`): `DEMO_PASSWORD = "library12345"` hardcoded demo seed credential — safe in dev/demo only, risky if `SEED_DEMO_DATA=true` is enabled in production. (2) `app/core/logging.py:10` (`python:S4792`): standard logger configuration review. |
| **Coverage (Team Suite Only)** | `66.5%` (Line `70.3%`, Branch `38.1%`) | — | Reflects **only** `tests/team/` (upstream tests excluded). Within our target module (`app/services/loan_service.py`), coverage is **100.0%** (Line `100.0%`, Branch `100.0%`). Uncovered code lies strictly in out-of-scope catalogue CRUD (`authors`, `branches`, `countries`, `publishers`). |
| **Technical Debt** | `5 min` (`0.0%` ratio) | **A** | Minimal remediation debt from the single unused parameter smell. |
| **Quality Gate** | **OK** | **PASS** | Meets default SonarQube gate; in CI we enforce a stricter custom gate (100% `loan_service.py` branch coverage + >= 85% mutation score). |

### Target Business-Rule Module (`app/services/loan_service.py`, `175 NCLOC`)
| Metric | Value | Notes |
|---|---:|---|
| Cyclomatic Complexity | `38` | Sum of independent paths across all 11 methods of `LoanService` |
| Cognitive Complexity | `27` | Highest in `borrow()` and `renew_loan()` |
| Coverage (Line / Branch) | `100.0% / 100.0%` | `121` statements, `44` branches, `0` missed |
| Code Smells / Bugs / Vulns | `1` / `0` / `0` | Unused `returned_by_id` (`python:S1172`, `5 min` debt) |
| Duplicated Lines | `0.0%` | Clean modular helpers (`_ensure_membership_active`, `_register_fine`, `_hold_copy_for_next_reservation`) |

---

## 3.2 Manual Cyclomatic Complexity Calculation (`LoanService.borrow`) vs. Tool

We analyze `LoanService.borrow(self, *, member_id: int, book_id: int, loaned_by_id: int | None = None)` (`app/services/loan_service.py`, lines 77–130).

### Control Flow Graph (CFG)
```mermaid
flowchart TD
    N1["N1: Entry & lookup member"] --> D1{"D1: member is None?"}
    D1 -- True --> R1["N2: raise MemberNotFoundError"]
    D1 -- False --> N3["N3: _ensure_membership_active()"]
    N3 --> D2{"D2: has_overdue_for_member?"}
    D2 -- True --> R2["N4: raise HasOverdueLoansError"]
    D2 -- False --> D3{"D3: count_unpaid_for_member?"}
    D3 -- True --> R3["N5: raise HasUnpaidFinesError"]
    D3 -- False --> D4{"D4: active_loans >= max_active_loans?"}
    D4 -- True --> R4["N6: raise LoanLimitReachedError"]
    D4 -- False --> D5{"D5: book is None?"}
    D5 -- True --> R5["N7: raise BookNotFoundError"]
    D5 -- False --> N8["N8: _release_expired_holds(); get queue"]
    N8 --> D6a{"D6a: queue non-empty?"}
    D6a -- False --> D7{"D7: copy is None?"}
    D6a -- True --> D6b{"D6b: queue[0].member_id != member_id?"}
    D6b -- True --> R6["N9: raise BusinessRuleError(book_reserved)"]
    D6b -- False --> D7
    D7 -- True --> R7["N10: raise NoCopiesAvailableError"]
    D7 -- False --> N11["N11: Create Loan & set copy ON_LOAN"]
    N11 --> D8a{"D8a: queue non-empty?"}
    D8a -- False --> N13["N13: commit & return loan"]
    D8a -- True --> D8b{"D8b: queue[0].member_id == member_id?"}
    D8b -- True --> N12["N12: queue[0].status = FULFILLED"] --> N13
    D8b -- False --> N13
    R1 --> X(("Exit"))
    R2 --> X
    R3 --> X
    R4 --> X
    R5 --> X
    R6 --> X
    R7 --> X
    N13 --> X
```

### Hand Calculation
- **Method 1 — Predicate Count ($V(G) = P + 1$)**:
  1. `if member is None` (+1)
  2. `if await self.loans.has_overdue_for_member(...)` (+1)
  3. `if await self.fines.count_unpaid_for_member(...)` (+1)
  4. `if active_loans >= settings.max_active_loans` (+1)
  5. `if book is None` (+1)
  6. `if queue` (short-circuit `and` operand 1 at line 103) (+1)
  7. `queue[0].member_id != member_id` (operand 2 at line 103) (+1)
  8. `if copy is None` (+1)
  9. `if queue` (short-circuit `and` operand 1 at line 126) (+1)
  10. `queue[0].member_id == member_id` (operand 2 at line 126) (+1)
  - Total binary predicates $P = 10 \implies \mathbf{V(G) = 10 + 1 = 11}$.
- **Method 2 — Graph Formula ($V(G) = E - N + 2$)**:
  - Nodes $N = 22$ (entry/sequential blocks `N1, N3, N8, N11, N12, N13`, 10 decision nodes `D1..D5, D6a, D6b, D7, D8a, D8b`, 7 exception-raise nodes `R1..R7` — plus 1 unified Exit node `X` gives $N = 23$ with edges $E = 32$: $10 \times 2 + 12 \times 1 = 32$).
  - $V(G) = E - N + 2 = 32 - 23 + 2 = \mathbf{11}$.

### Comparison with Tools
- **Radon (`radon cc -s app/services/loan_service.py`)**: Reports **`11`** for `LoanService.borrow` (exact match with our hand calculation) and sum **`39`** across all 11 methods (`11 + 6 + 4 + 4 + 3 + 3 + 2 + 2 + 2 + 1 + 1 = 39`).
- **SonarQube (`sonarqube_loan_service.json`)**: Reports **`38`** for `app/services/loan_service.py`. The `-1` delta between Radon (`39`) and SonarQube (`38`) arises from `renew_loan` line 163 (`any(reservation.member_id != loan.member_id for reservation in queue)`): Radon increments complexity for the generator expression comprehension inside `any(...)`, whereas SonarQube's Python analyzer counts the `if` statement without adding an extra branch for the inline generator expression. Across `borrow()`, both tools agree with the hand-calculated structural branching (`11` paths when including short-circuit `and` conditions).
