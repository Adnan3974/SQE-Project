"""Wait for SonarQube CE task completion and enforce strict quality gate thresholds."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request


def api_get(url: str, token: str) -> dict:
    req = urllib.request.Request(url)
    import base64

    auth = base64.b64encode(f"{token}:".encode()).decode("ascii")
    req.add_header("Authorization", f"Basic {auth}")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify SonarQube Quality Gate & thresholds.")
    parser.add_argument("--host", default="http://127.0.0.1:9000")
    parser.add_argument("--token", required=True)
    parser.add_argument("--project", default="library-manager-sqe")
    parser.add_argument("--min-loan-coverage", type=float, default=100.0)
    args = parser.parse_args()

    # Wait for pending compute engine tasks to finish
    for _ in range(45):
        ce = api_get(f"{args.host}/api/ce/activity?component={args.project}&ps=1", args.token)
        tasks = ce.get("tasks", [])
        if tasks and tasks[0].get("status") in {"SUCCESS", "FAILED", "CANCELED"}:
            if tasks[0]["status"] != "SUCCESS":
                print(f"Sonar CE task failed: {tasks[0]}", file=sys.stderr)
                sys.exit(1)
            break
        time.sleep(2)

    qg = api_get(
        f"{args.host}/api/qualitygates/project_status?projectKey={args.project}", args.token
    )
    qg_status = qg["projectStatus"]["status"]
    print(f"SonarQube Quality Gate status: {qg_status}")

    proj_measures = api_get(
        f"{args.host}/api/measures/component?component={args.project}"
        "&metricKeys=bugs,vulnerabilities,code_smells,duplicated_lines_density,coverage",
        args.token,
    )["component"]["measures"]
    proj_map = {m["metric"]: float(m["value"]) for m in proj_measures}

    loan_measures = api_get(
        f"{args.host}/api/measures/component?component={args.project}:app/services/loan_service.py"
        "&metricKeys=coverage,branch_coverage,bugs,vulnerabilities",
        args.token,
    )["component"]["measures"]
    loan_map = {m["metric"]: float(m["value"]) for m in loan_measures}

    print(f"Project metrics: {proj_map}")
    print(f"LoanService metrics: {loan_map}")

    failures: list[str] = []
    if qg_status != "OK":
        failures.append(f"Quality Gate status is {qg_status} (expected OK)")
    if proj_map.get("bugs", 1) > 0:
        failures.append(f"Bugs={proj_map.get('bugs')} > 0")
    if proj_map.get("vulnerabilities", 1) > 0:
        failures.append(f"Vulnerabilities={proj_map.get('vulnerabilities')} > 0")
    if proj_map.get("duplicated_lines_density", 100) > 3.0:
        failures.append(f"Duplication={proj_map.get('duplicated_lines_density')}% > 3.0%")
    if loan_map.get("branch_coverage", 0) < args.min_loan_coverage:
        actual_cov = loan_map.get("branch_coverage")
        failures.append(f"LoanService branch coverage={actual_cov}% < {args.min_loan_coverage}%")

    if failures:
        print("SONARQUBE GATE FAILED: " + "; ".join(failures), file=sys.stderr)
        sys.exit(1)

    print("SONARQUBE QUALITY GATE PASSED.")


if __name__ == "__main__":
    main()
