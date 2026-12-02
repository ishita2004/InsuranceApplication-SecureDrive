"""Run every AI evaluation, print a scorecard and write JSON reports.

Usage:
    python scripts/run_evals.py                         # rules mode (CI baseline, free)
    AI_PROVIDER=anthropic python scripts/run_evals.py   # Claude mode (costs money; needs credentials)
    python scripts/run_evals.py --update-baseline --reason "added 5 hail cases"
"""

import argparse
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("shared", "services/claim-service", "services/fraud-service", "services/document-service",
            "tests/ai-evals"):
    sys.path.insert(0, str(ROOT / sub))

import eval_harness as h  # noqa: E402

from insurance_shared.ai import DEFAULT_MODEL, build_llm_client  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--update-baseline", action="store_true")
    parser.add_argument("--reason", default="", help="required with --update-baseline")
    args = parser.parse_args()
    if args.update_baseline and not args.reason:
        parser.error("--update-baseline requires --reason (baseline changes need a documented justification)")

    logging.disable(logging.WARNING)
    llm = build_llm_client(os.environ.get("AI_PROVIDER", "rules"), os.environ.get("AI_MODEL", DEFAULT_MODEL))
    failed = False
    header = f"{'agent':<22}{'mode':<7}{'acc':>7}{'prec':>7}{'p95 ms':>9}{'halluc':>8}{'regress':>9}{'$/1k':>9}  gates"
    print(header)
    print("-" * len(header))
    for name, runner in h.RUNNERS.items():
        report = runner(llm)
        path = h.write_report(report)
        if args.update_baseline:
            h.save_baseline(report, args.reason)
            report.metrics.update(h.regression_check(report))
        problems = h.gate_failures(report)
        failed |= bool(problems)
        m = report.metrics
        print(f"{name:<22}{report.mode:<7}{m['accuracy']:>7.3f}{m['macro_precision']:>7.3f}"
              f"{m['latency_ms']['p95']:>9.2f}{m['hallucinations']:>8}{m['regression_failures']:>9}"
              f"{m['cost_usd']['per_1k_calls']:>9.4f}  {'PASS' if not problems else 'FAIL: ' + '; '.join(problems)}")
        if m["failed_case_ids"]:
            print(f"{'':<22}failed cases: {', '.join(m['failed_case_ids'])}  (report: {path.relative_to(ROOT)})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
