# 4. White-Box Unit Testing, Coverage, MCC & MC/DC Analysis

## 4.1 Statement & Branch Coverage (`tests/team/unit/`)
Using `pytest-cov` (`--cov-branch`) on our isolated white-box unit suite (`tests/team/unit/test_loan_service_whitebox.py` and `tests/team/unit/test_circulation_supporting_services.py` — 40 unit tests total):

| Module | Statements | Missed | Branches | Partial Branches | Stmt + Branch Coverage |
|---|---:|---:|---:|---:|---:|
| `app/services/loan_service.py` | 121 | 0 | 44 | 0 | **100%** |
| `app/services/fine_service.py` | 32 | 0 | 6 | 0 | **100%** |
| `app/services/reservation_service.py` | 62 | 0 | 20 | 0 | **100%** |
| **Total Circulation Business Logic** | **215** | **0** | **70** | **0** | **100%** |

### Justification of Uncovered Code Outside Circulation Scope
When running `tests/team/` across the entire `app/` package (`2,177` statements, `294` branches), overall coverage is `68%` (`66.5%` in SonarQube). Uncovered modules fall strictly into three non-circulation categories out of our selected test scope:
1. **Other-Module CRUD Services/Routers/Repositories** (`author`, `branch`, `country`, `publisher`, `book`, `copy`, `member`, `reference_service.py`): Out of scope for Circulation workflows (not modified or tested by team scope).
2. **Startup/CLI Bootstrap (`app/demo_data.py`, `app/core/logging.py`, `app/db/session.py`)**: Tested functionally via live `scripts/seed.py` and `uvicorn` startup rather than mocked unit tests.
3. **Production-Only Config Guards (`app/core/config.py:68-73`)**: Enforces `SECRET_KEY` strength only when `ENVIRONMENT=production`; verified analytically in Section 6 (Security Review).

---

## 4.2 Complete MCC Tables & Derived MC/DC Pairs (`LoanService`)

### Decision D1: Membership Active Gate (`_ensure_membership_active`, lines 189–194)
Conditions:
- $C_1$: `member.is_active == True`
- $C_2$: `member.membership_expires_at is not None`
- $C_3$: `member.membership_expires_at < today` (short-circuits when $C_2 = F$)
- Outcome: `Allowed = C1 AND (NOT C2 OR NOT C3)` (i.e., rejected if `NOT C1` or `(C2 AND C3)`).

#### Complete MCC Truth Table (D1)
| Row | $C_1$ (`is_active`) | $C_2$ (`expires_at != None`) | $C_3$ (`expires_at < today`) | Outcome | Feasibility | Covered By Test |
|---|---|---|---|---|---|---|
| 1 | T | T | F | **Allowed** | Feasible | `test_d1_membership_active_mcc_mcdc[True-future-True]` |
| 2 | T | T | T | **Rejected** (`InactiveMemberError`) | Feasible | `test_d1_membership_active_mcc_mcdc[True-past-False]` |
| 3 | T | F | * (N/A) | **Allowed** | Feasible | `test_d1_membership_active_mcc_mcdc[True-None-True]` |
| 4 | F | T | F | **Rejected** (`InactiveMemberError`) | Feasible | `test_d1_membership_active_mcc_mcdc[False-future-False]` |
| 5 | F | T | T | **Rejected** (`InactiveMemberError`) | Feasible | `test_d1_membership_active_mcc_mcdc[False-past-False]` |
| 6 | F | F | * (N/A) | **Rejected** (`InactiveMemberError`) | Feasible | `test_d1_membership_active_mcc_mcdc[False-None-False]` |

*(Rows where $C_2 = F$ collapse $C_3$ because `expires_at < today` is unreachable when `expires_at is None`.)*

#### Minimal MC/DC Independence Pairs (D1)
- **$C_1$ independence**: **Row 1 (`T, T, F -> Allowed`) vs. Row 4 (`F, T, F -> Rejected`)** ($C_2, C_3$ held constant).
- **$C_3$ independence**: **Row 1 (`T, T, F -> Allowed`) vs. Row 2 (`T, T, T -> Rejected`)** ($C_1, C_2$ held constant).
- **$C_2$ independence**: **Row 2 (`T, T, T -> Rejected`) vs. Row 3 (`T, F, N/A -> Allowed`)** ($C_1$ held `T`; flipping $C_2$ from `T` to `F` disables expiration check and flips outcome).

---

### Decision D2: Borrow Reservation Priority (`borrow`, line 103 & line 126)
Decision: `if queue and queue[0].member_id != member_id:`
- $A$: `bool(queue)` (non-empty reservation queue)
- $B$: `queue[0].member_id != member_id` (first reservation belongs to another member; unreachable when $A = F$)

| Row | $A$ (`queue`) | $B$ (`head != member_id`) | Outcome | Covered By Test |
|---|---|---|---|---|
| 1 | F | * (N/A) | **Allowed**, no reservation fulfilled | `test_d2_borrow_reservation_queue_mcc_mcdc[None-False-False]` |
| 2 | T | T | **Rejected** (`409 book_reserved`) | `test_d2_borrow_reservation_queue_mcc_mcdc[99-True-False]` |
| 3 | T | F | **Allowed**, reservation `FULFILLED` | `test_d2_borrow_reservation_queue_mcc_mcdc[1-False-True]` |

- **MC/DC Pairs**: $A$: **Row 1 vs. Row 2**; $B$: **Row 2 vs. Row 3**.

---

### Decision D3: Return Terminal-State Guard (`return_loan`, line 136)
Decision: `if loan.status == LoanStatus.RETURNED or loan.returned_at is not None:`
- $C_1$: `loan.status == LoanStatus.RETURNED`
- $C_2$: `loan.returned_at is not None`

| Row | $C_1$ | $C_2$ | Outcome | Covered By Test |
|---|---|---|---|---|
| 1 | T | T | **Rejected** (`LoanAlreadyReturnedError`) | `test_d3_return_guard_mcc_mcdc[RETURNED-today-True]` |
| 2 | T | F | **Rejected** (`LoanAlreadyReturnedError`) | `test_d3_return_guard_mcc_mcdc[RETURNED-None-True]` |
| 3 | F | T | **Rejected** (`LoanAlreadyReturnedError`) | `test_d3_return_guard_mcc_mcdc[ACTIVE-today-True]` |
| 4 | F | F | **Allowed** (transitions to `RETURNED`) | `test_d3_return_guard_mcc_mcdc[OVERDUE-None-False]` |

- **MC/DC Pairs**: $C_1$: **Row 2 (`T, F -> Rejected`) vs. Row 4 (`F, F -> Allowed`)**; $C_2$: **Row 3 (`F, T -> Rejected`) vs. Row 4 (`F, F -> Allowed`)**.

---

### Decision D4: Hold Assignment on Return (`_hold_copy_for_next_reservation`, line 218)
Decision: `if queue and queue[0].expires_at is None:`
- $A$: `bool(queue)`
- $B$: `queue[0].expires_at is None`

| Row | $A$ | $B$ | Outcome | Covered By Test |
|---|---|---|---|---|
| 1 | F | * | No hold expiry set | `test_d4_hold_copy_for_next_reservation_mcc_mcdc[None-False-False]` |
| 2 | T | T | Sets `expires_at = today + 3d` | `test_d4_hold_copy_for_next_reservation_mcc_mcdc[None-True-True]` |
| 3 | T | F | Preserves existing `expires_at` | `test_d4_hold_copy_for_next_reservation_mcc_mcdc[tomorrow-True-False]` |

- **MC/DC Pairs**: $A$: **Row 1 vs. Row 2**; $B$: **Row 2 vs. Row 3**.
