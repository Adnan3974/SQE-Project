# 6. Automated Test Data Generation & API / Integration Testing

## 6.1 OpenAPI Specification & Automated Generator (`scripts/team/generate_test_data.py`)
- **Primary Spec**: `docs/team/openapi-circulation.yaml` (`6` circulation endpoints: `GET /api/v1/loans`, `POST /api/v1/loans`, `GET /api/v1/loans/{loan_id}`, `POST /api/v1/loans/{loan_id}/return`, `POST /api/v1/loans/{loan_id}/renew`, `POST /api/v1/loans/overdue/refresh`).
- **Generator Output**: `tests/team/datagen/generated_cases.json`, directly consumed by `tests/team/api/test_circulation_api.py` via `@pytest.mark.parametrize`.
- **Generated Coverage**:
  - **Equivalence Partitioning (EP)**: Valid in-range, invalid below-min, invalid above-max, invalid type (`"not_an_int"` / `"not_a_bool"`), invalid/null required field, and every valid/invalid enum (`active`, `returned`, `overdue`, `"invalid_status"`), with one invalid value per test case.
  - **3-Point BVA**: `min - 1`, `min`, `min + 1`, `max - 1`, `max`, `max + 1` on every integer input (`page`, `size`, `member_id`, `book_id`, `loan_id`).

### Effect of Modifying Two Constraints (`openapi-circulation-modified.yaml`)
We modified two constraints and re-ran the generator into `tests/team/datagen/generated_cases_modified.json`:
1. **`GET /api/v1/loans` query param `size`**: narrowed from `[1, 100]` to `[5, 50]`.
   - 3-point BVA shifted from `[0, 1, 2, 99, 100, 101]` to **`[4, 5, 6, 49, 50, 51]`**; EP `valid_in_range` sample shifted from `50` to **`27`**.
2. **`LoanCreate.book_id` (`POST /api/v1/loans`)**: narrowed from `[1, 1000000]` to `[1, 500]`.
   - 3-point BVA upper boundary shifted from `[999999, 1000000, 1000001]` to **`[499, 500, 501]`**; EP `valid_in_range` sample shifted from `500000` to **`250`**.

---

## 6.2 State Transitions Tested (`tests/team/api/test_circulation_api.py`)
| Entity | State | Allowed Transition Tested | Disallowed Transition Tested |
|---|---|---|---|
| `Loan` | `(none)` | `-> ACTIVE` (`POST /loans` -> 201) | Borrow at limit (`>= 5`), overdue, or unpaid fine -> 422 |
| `Loan` | `ACTIVE` | `-> RETURNED` (`POST /loans/{id}/return` -> 200), `-> OVERDUE` (`/overdue/refresh`), `renewals + 1` (`/renew`) | `renewals >= 2` (`MAX_RENEWALS`) -> 422; renew while reserved -> 409 |
| `Loan` | `OVERDUE` | `-> RETURNED` (`POST /loans/{id}/return` -> 200 + Fine) | `OVERDUE -> RENEW` -> 422 |
| `Loan` | `RETURNED` | *(Terminal)* | `RETURNED -> RETURNED` -> 422; `RETURNED -> RENEW` -> 422 |
| `BookCopy` | `AVAILABLE` | `-> ON_LOAN` (on borrow) | Borrow when `0` available copies (`LOST`/all `ON_LOAN`) -> 409 |
| `BookCopy` | `ON_LOAN` | `-> AVAILABLE` (on return) | Double-borrow of same single copy -> 409 |

---

## 6.3 Endpoint Weaknesses Discovered During API Testing
1. **DEF-01 — Missing lower-bound (`gt=0`) schema validation on IDs** (`app/schemas/loan.py`, `app/api/v1/routers/loans.py`): `LoanCreate.book_id`, `LoanCreate.member_id`, and path parameter `loan_id` accept `0` and negative integers (e.g., `-1`), passing Pydantic validation and hitting PostgreSQL only to return `404 Not Found` (or `200 []` on `GET /loans?member_id=-1`) instead of `422 Unprocessable Entity`.
2. **DEF-02 — Unbounded `page` query parameter in pagination** (`app/core/pagination.py:16`): `page` has `ge=1` with no upper bound (`le=...`). Requesting `?page=1001` or `?page=999999999` succeeds with `200 OK` and causes an expensive `OFFSET` scan in PostgreSQL.
3. **DEF-03 — Unused `returned_by_id` audit parameter** (`app/services/loan_service.py:132`): `loans.py:81` passes `returned_by_id=current.id`, but `LoanService.return_loan` ignores it (no column on `Loan`), losing staff auditability of returns (also flagged by SonarQube `python:S1172`).
4. **DEF-04 — Non-idempotent `POST /api/v1/loans` on multi-copy titles**: When a title has >= 2 available copies, two identical retried `POST /api/v1/loans` calls create two active loans for the same member unless an idempotency key or per-member active-title guard is enforced.
5. **DEF-05 — `renew_loan` resets `due_date` from `today` and skips membership-expiry check** (`app/services/loan_service.py:151-173`): Renewing early truncates remaining days (`today + 14d` instead of `due_date + 14d`) and does not call `_ensure_membership_active`.
