from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import analyze, parse_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="flakyguard",
        description="Find flaky tests by comparing JUnit/TestNG XML reports from repeated runs.",
    )
    parser.add_argument("reports", nargs="+", help="XML reports or directories of XML reports (non-recursive)")
    parser.add_argument("--min-runs", type=int, default=3, help="minimum runs before a test can be called flaky (default 3)")
    parser.add_argument(
        "--top",
        type=int,
        metavar="N",
        help="show only the N highest flake scores (default: show all)",
    )
    parser.add_argument("--json", action="store_true", help="output JSON instead of a table")
    parser.add_argument("--fail-on-flaky", action="store_true", help="exit 1 if any flaky test is found (for CI gates)")
    parser.add_argument(
        "--sort", choices=("score", "name", "fails"), default="score",
        help="table order: highest score (default), alphabetical name, or most failures",
    )
    args = parser.parse_args(argv)
    if args.top is not None and args.top < 1:
        parser.error("--top must be 1 or greater")

    reports = []
    for argument in args.reports:
        directory = Path(argument)
        if directory.is_dir():
            files = sorted(path for path in directory.glob("*.xml") if path.is_file())
            if not files:
                parser.error(f"No XML reports found in {directory}")
            reports.extend(str(path) for path in files)
        else:
            reports.append(argument)

    results = []
    for path in reports:
        results.extend(parse_report(path))

    report = analyze(results, min_runs=args.min_runs)
    flaky = [r for r in report if r["flaky"]]

    if args.json:
        print(json.dumps({"flaky": flaky, "all": report}, indent=2))
    else:
        shown = flaky if args.top is None else flaky[: args.top]
        if not flaky:
            print(f"No flaky tests found across {len(reports)} report(s).")
        else:
            print(f"{'FLAKE':<7}{'PASS':<6}{'FAIL':<6}TEST")
            if args.sort == "name":
                shown.sort(key=lambda row: row["name"])
            elif args.sort == "fails":
                shown.sort(key=lambda row: row["fails"], reverse=True)
            for r in shown:
                print(f"{r['flake_score']:<7}{r['passes']:<6}{r['fails']:<6}{r['name']}")
            if len(shown) < len(flaky):
                print(
                    f"\nShowing top {len(shown)} of {len(flaky)} flaky test(s) "
                    f"out of {len(report)} tracked."
                )
            else:
                print(f"\n{len(flaky)} flaky test(s) out of {len(report)} tracked.")

    return 1 if (args.fail_on_flaky and flaky) else 0


if __name__ == "__main__":
    sys.exit(main())
