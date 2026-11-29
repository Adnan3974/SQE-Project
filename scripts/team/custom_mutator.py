"""Custom business-rule mutation operators for app/services/loan_service.py (Section 2).

Applies targeted semantic mutations tied to our four Circulation business rules (BR-01..BR-04),
executes the team white-box unit tests against each mutant in an isolated copy/backup,
restores the source file safely, and reports killed vs. survived custom mutants.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

TARGET_FILE = Path("app/services/loan_service.py")
REPORT_FILE = Path("reports/team/custom_mutation_results.json")


@dataclass
class CustomOperator:
    operator_id: str
    business_rule: str
    description: str
    target: str
    replacement: str


CUSTOM_OPERATORS: list[CustomOperator] = [
    CustomOperator(
        operator_id="OP-BR1-A",
        business_rule="BR-01 (Max Active Loans Boundary)",
        description="Mutate active loan limit comparison from '>=' to '>' (allows 6th loan).",
        target="if active_loans >= settings.max_active_loans:",
        replacement="if active_loans > settings.max_active_loans:",
    ),
    CustomOperator(
        operator_id="OP-BR1-B",
        business_rule="BR-01 (Max Renewals Boundary)",
        description="Mutate renewal limit comparison from '>=' to '>' (allows 3rd renewal).",
        target="if loan.renewals >= MAX_RENEWALS:",
        replacement="if loan.renewals > MAX_RENEWALS:",
    ),
    CustomOperator(
        operator_id="OP-BR2-A",
        business_rule="BR-02 (Membership Expiry Condition)",
        description="Mutate membership expiry check '<' -> '<=' (rejects on exact expiry date).",
        target="if expires_at is not None and expires_at < today:",
        replacement="if expires_at is not None and expires_at <= today:",
    ),
    CustomOperator(
        operator_id="OP-BR3-A",
        business_rule="BR-03 (Terminal Returned State Guard)",
        description="Weaken return guard boolean operator from 'or' to 'and'.",
        target="if loan.status == LoanStatus.RETURNED or loan.returned_at is not None:",
        replacement="if loan.status == LoanStatus.RETURNED and loan.returned_at is not None:",
    ),
    CustomOperator(
        operator_id="OP-BR4-A",
        business_rule="BR-04 (FIFO Reservation Queue Priority)",
        description="Bypass FIFO head-of-queue ownership check by replacing '!=' with '=='.",
        target="if queue and queue[0].member_id != member_id:",
        replacement="if queue and queue[0].member_id == member_id:",
    ),
    CustomOperator(
        operator_id="OP-BR4-B",
        business_rule="BR-04 (Late Return Fine Threshold)",
        description="Introduce 1-day grace period by mutating 'late_days > 0' to 'late_days > 1'.",
        target="if late_days > 0:",
        replacement="if late_days > 1:",
    ),
]


def run_custom_mutations(test_cmd: list[str]) -> dict[str, object]:
    original_src = TARGET_FILE.read_text(encoding="utf-8")
    results: list[dict[str, object]] = []
    killed = 0

    try:
        for op in CUSTOM_OPERATORS:
            if op.target not in original_src:
                raise RuntimeError(
                    f"Operator {op.operator_id} target snippet not found: {op.target}"
                )
            mutated_src = original_src.replace(op.target, op.replacement, 1)
            TARGET_FILE.write_text(mutated_src, encoding="utf-8")

            proc = subprocess.run(
                test_cmd,
                capture_output=True,
                text=True,
                check=False,
            )
            status = "KILLED" if proc.returncode != 0 else "SURVIVED"
            if status == "KILLED":
                killed += 1
            results.append(
                {
                    **asdict(op),
                    "status": status,
                    "exit_code": proc.returncode,
                }
            )
            print(f"[{status}] {op.operator_id} ({op.business_rule}): {op.description}")
    finally:
        TARGET_FILE.write_text(original_src, encoding="utf-8")

    total = len(CUSTOM_OPERATORS)
    score = round((killed / total) * 100.0, 2) if total else 0.0
    summary = {
        "target_file": str(TARGET_FILE),
        "total_custom_mutants": total,
        "killed": killed,
        "survived": total - killed,
        "custom_mutation_score_pct": score,
        "mutants": results,
    }
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Custom mutation score: {killed}/{total} ({score}%) -> {REPORT_FILE}")
    return summary


if __name__ == "__main__":
    pytest_bin = sys.executable.replace("python", "pytest")
    if not Path(pytest_bin).exists():
        pytest_bin = ".venv/bin/pytest"
    out = run_custom_mutations([pytest_bin, "-q", "tests/team/unit/test_loan_service_whitebox.py"])
    if out["survived"] != 0:
        sys.exit(1)
