"""CI Mutation Quality Gate script (mutmut + custom business-rule operators)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Enforce mutation testing quality gates.")
    parser.add_argument("--min-score", type=float, default=90.0, help="Minimum mutmut kill %.")
    args = parser.parse_args()

    for cache_path in (Path("mutants"), Path(".mutmut-cache")):
        if cache_path.exists():
            if cache_path.is_dir():
                shutil.rmtree(cache_path)
            else:
                cache_path.unlink()

    mutmut_bin = str(Path(sys.executable).parent / "mutmut")
    run_proc = subprocess.run([mutmut_bin, "run"], check=False)
    if run_proc.returncode != 0:
        print("ERROR: mutmut run failed.", file=sys.stderr)
        sys.exit(run_proc.returncode)

    res_proc = subprocess.run(
        [mutmut_bin, "results", "--all", "true"],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = res_proc.stdout.splitlines()
    killed = sum(1 for line in lines if ": killed" in line)
    survived = sum(1 for line in lines if ": survived" in line)
    total = killed + survived
    if total == 0:
        print("ERROR: No mutants evaluated by mutmut.", file=sys.stderr)
        sys.exit(1)

    score = (killed / total) * 100.0
    print(f"mutmut score: {killed}/{total} ({score:.2f}%) | threshold >= {args.min_score:.2f}%")
    if score < args.min_score:
        print(
            f"GATE FAILED: mutmut score {score:.2f}% is below threshold {args.min_score:.2f}%.",
            file=sys.stderr,
        )
        sys.exit(1)

    custom_proc = subprocess.run([sys.executable, "scripts/team/custom_mutator.py"], check=False)
    if custom_proc.returncode != 0:
        print("GATE FAILED: one or more custom business-rule mutants survived.", file=sys.stderr)
        sys.exit(1)

    print("MUTATION QUALITY GATE PASSED.")


if __name__ == "__main__":
    main()
