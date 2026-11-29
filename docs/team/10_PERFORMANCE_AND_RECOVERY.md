# 9. Performance Load Testing & Failure-Recovery Assessment

## 9.1 Operation Under Test & Pre-Test SLA Targets
- **Selected Operation**: `GET /api/v1/loans?page=1&size=20` (authenticated list-loans read used by `MyLoansPage` and `StaffLoansPage` after every Borrow, Renew, and Return action).
- **Pre-Test Limits (Justified)**:
  - **Response Time (`p95`)**: `<= 500 ms` — Library circulation UI screens poll `/api/v1/loans` after every borrow/return mutation; interactive responsiveness requires 95% of requests to complete within half a second under concurrent desk/patron traffic.
  - **Unexpected Failure Rate**: `< 1.0%` (`http_req_failed rate < 0.01`) — Read operations against PostgreSQL should not experience connection timeouts, 5xx errors, or auth failures under steady load.

---

## 9.2 Test Environment (`reports/team/perf_env.txt`)
- **CPU**: Intel Core i5-6200U @ 2.30 GHz (4 logical CPUs)
- **Memory**: 7.5 GiB RAM (4.0 GiB Swap)
- **OS / Runtime**: Ubuntu 24.04 (`Linux 7.0.0-44-generic x86_64`), Python 3.12.7, FastAPI + Uvicorn (`http://127.0.0.1:8001`), PostgreSQL 16 (`postgres:16-alpine` on localhost:5432), Grafana k6 (`grafana/k6:latest`)
- **Starting Data**: Identical freshly migrated and seeded database (`alembic upgrade head && python -m scripts.seed`) across all 4 runs.

---

## 9.3 Grafana k6 OSS Load Test Results (`tests/team/perf/k6_circulation.js`)
Each configuration (`1 VU` and `5 VUs`) ran **twice** for **65 seconds** at full target concurrency (`>= 60s` steady-state measurement window):

| Run | VUs | Duration | Total Requests | Throughput (RPS) | Avg (ms) | Median (ms) | **p95 (ms)** | Max (ms) | Unexpected Failures (%) | Target Met? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| **1 VU — Run 1** | 1 | 65s | 516 | 7.86 req/s | 26.09 | 22.21 | **51.20** | 569.09 | **0.00%** (`0/516`) | **PASS** |
| **1 VU — Run 2** | 1 | 65s | 537 | 8.18 req/s | 21.29 | 18.01 | **45.77** | 580.40 | **0.00%** (`0/537`) | **PASS** |
| **5 VUs — Run 1** | 5 | 65s | 2,550 | 39.07 req/s | 26.59 | 16.30 | **86.52** | 252.10 | **0.00%** (`0/2550`) | **PASS** |
| **5 VUs — Run 2** | 5 | 65s | 2,607 | 39.78 req/s | 23.92 | 16.02 | **67.67** | 414.09 | **0.00%** (`0/2607`) | **PASS** |

### Interpretation Against Targets
- **Latency**: Observed `p95` was `45.77–51.20 ms` at 1 VU and `67.67–86.52 ms` at 5 VUs — **5.8× to 10.9× faster** than the `500 ms` SLA limit. Increasing concurrency 5× scaled throughput cleanly from `~8.0 RPS` to `~39.4 RPS` (near-linear 4.9× scaling) with only a modest `+26 ms` `p95` increase.
- **Reliability**: `0` failed requests out of `6,210` total HTTP requests (`0.00%` < `1.0%` SLA limit), and `100.00%` of k6 response checks passed across all 4 runs.

---

## 9.4 Controlled Failure-and-Recovery Test (`tests/team/recovery/test_circulation_recovery.py`)
- **Scenario**: Member with an active `PENDING` reservation initiates state-changing `POST /api/v1/loans` (`book_id=1`).
- **Fault Injection**: Monkeypatched `AsyncSession.commit` to raise `sqlalchemy.exc.OperationalError("simulated DB outage")` right before transaction commit completes.
- **Observed Post-Failure Persisted State**:
  - `Loan` table count: **`0`** (no orphan/partial loan persisted).
  - `BookCopy` (`AVAILABLE`) count: **`2`** (copy status did not remain stuck as `ON_LOAN`).
  - `Reservation` status: **`PENDING`** (not prematurely marked `FULFILLED`).
- **Recovery & Retry**: Restored `AsyncSession.commit`, retried `POST /api/v1/loans` (`HTTP 201 Created`).
- **Observed Post-Recovery Persisted State**:
  - `Loan` table count: **`1`** (zero duplicate loans).
  - `BookCopy` (`AVAILABLE`) count: **`1`** (`1` copy transitioned cleanly to `ON_LOAN`).
  - `Reservation` status: **`FULFILLED`**.
