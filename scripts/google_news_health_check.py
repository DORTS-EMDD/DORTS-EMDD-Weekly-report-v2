"""Run the six-probe Google News RSS operational health check (RC-72 rule)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from weekly_report.google_news_rss_provider import (  # noqa: E402
    GoogleNewsRssDiagnostic,
    GoogleNewsRssProvider,
)
from weekly_report.production_runner import (  # noqa: E402
    HEALTH_MIN_SUCCESS_COUNT,
    GoogleNewsHealthCheck,
)
from weekly_report.region_registry import RegionRegistry  # noqa: E402


# Observation only: the safe shape of each failed probe response (status, host,
# path, redirect target, whether it is Google's /sorry page, media type; never a
# body or query string), keyed by plan item. It takes part in no decision.
_OBSERVED: dict[str, GoogleNewsRssDiagnostic] = {}


def _record(diagnostic: GoogleNewsRssDiagnostic) -> None:
    _OBSERVED[diagnostic.plan_item_id] = diagnostic


def _print_attempt(number: int, result) -> None:
    print(f"attempt={number}")
    print(f"plan_item_count={result.plan_item_count}")
    print("probe_ordinals=" + ",".join(str(item) for item in result.probe_ordinals))
    for probe in result.probes:
        failure = probe.technical_failure_class or ""
        observed = _OBSERVED.pop(probe.plan_item_id, None)
        shape = "" if observed is None else f" response={observed.response_shape}"
        print(
            f"ordinal={probe.ordinal} market={probe.market_id} profile={probe.language_profile} "
            f"intent={probe.intent} status={probe.status} failure_class={failure}{shape}"
        )
    print(
        f"aggregate_status={result.status} success_count={result.success_count} "
        f"failure_count={result.failure_count}",
        flush=True,
    )


def main(argv: list[str] | None = None) -> int:
    # RC-96: the probes come from the plan of the period this job will report.
    # An empty value means the default (selected mode, the last complete week).
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period-start", default="")
    parser.add_argument("--period-end", default="")
    parser.add_argument("--region-mode", default="")
    args = parser.parse_args(argv)
    check = GoogleNewsHealthCheck(
        RegionRegistry.from_file(),
        GoogleNewsRssProvider(diagnostic_sink=_record),
        region_mode=args.region_mode or "selected",
        period_start=args.period_start,
        period_end=args.period_end,
    )

    def wait(seconds: float) -> None:
        print(
            f"health_gate=RETRY rule=at_least_{HEALTH_MIN_SUCCESS_COUNT}_success_and_only_RATE_LIMIT_failures "
            f"wait_seconds={int(seconds)}",
            flush=True,
        )
        time.sleep(seconds)

    gate = check.run_gated(sleep=wait, observe=_print_attempt)
    print(f"health_gate_status={'PASS' if gate.passed else 'FAIL'} attempts={len(gate.attempts)}")
    return 0 if gate.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
