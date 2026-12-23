"""Thin command-line entrypoint for the V2 production runner."""

from __future__ import annotations

import argparse
from dataclasses import is_dataclass, replace
from datetime import date
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from weekly_report.contracts import DiscoveryIntent, RegionMode  # noqa: E402
from weekly_report.delivery import DeliveryStatus  # noqa: E402
from weekly_report.production_runner import (  # noqa: E402
    COMPOSITION_STAGE,
    ProductionRunner,
    ProductionRunStatus,
    failure_result,
    resolve_period,
)
from weekly_report.debug_service import execution_trace  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one Weekly-report V2 production report")
    parser.add_argument("--period-start", type=date.fromisoformat)
    parser.add_argument("--period-end", type=date.fromisoformat)
    parser.add_argument(
        "--region-mode",
        choices=tuple(mode.value for mode in RegionMode),
        default=RegionMode.SELECTED.value,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="write the formal report as Markdown and PDF plus the run summary and selection audit",
    )
    # RC-90 (section A.71): recall-test only. Search plans only the technology
    # intent (its OR-group family and the trade press family); the result is a
    # test, never a formal report, and is refused when live email is enabled.
    parser.add_argument(
        "--technology-test-mode",
        action="store_true",
        help="recall test only: search the technology intent and trade press, never a formal run",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    with execution_trace() as trace:
        code = _main(argv, trace)
        trace.outcome(code in (0, 2), partial=code == 2)
        return code


def _main(argv: list[str] | None = None, trace=None) -> int:
    args = build_parser().parse_args(argv)
    if args.technology_test_mode and os.environ.get("LIVE_EMAIL_SEND", "0").strip() != "0":
        # RC-90: the technology test mode can never send the formal email.
        print("status=CONFIGURATION_FAILURE failure_class=TechnologyTestModeWithLiveEmail "
              "diagnostic=the technology test mode requires LIVE_EMAIL_SEND=0")
        return 1
    stage = COMPOSITION_STAGE
    try:
        resolve_period(args.period_start, args.period_end)
        runner = ProductionRunner.from_environment()
        stage = "application"
        result = runner.run(
            region_mode=args.region_mode,
            period_start=args.period_start,
            period_end=args.period_end,
            **({"search_intents": (DiscoveryIntent.TECHNOLOGY,)} if args.technology_test_mode else {}),
        )
    except Exception as exc:
        # RC-96: only a configuration problem is CONFIGURATION_FAILURE; every
        # failure takes the normal path below, so run_summary.txt is written.
        result = failure_result(
            exc,
            stage=stage,
            region_mode=args.region_mode,
            period_start=args.period_start,
            period_end=args.period_end,
        )
    print(result.summary(), flush=True)
    for line in getattr(result, "language_format_lines", tuple)():
        print(line, flush=True)
    delivery = getattr(result, "delivery_result", None)
    delivery_status = None if delivery is None else delivery.status.value
    if args.output_dir is not None:
        _write_run_digest(args.output_dir, result, trace, args.technology_test_mode)
        failures = _write_outputs(args.output_dir, result)
        if failures:
            handed_off = delivery_status in (DeliveryStatus.SENT.value, DeliveryStatus.DUPLICATE.value)
            result = _with_output_failures(args.output_dir, result, failures, handed_off)
            if not handed_off:
                return 1
    if delivery_status == DeliveryStatus.FAILED.value:
        # The report exists but was not delivered; automation must not look green.
        return 1
    if result.complete:
        return 0
    # Artifact produced with disclosed technical gaps: not a complete success.
    return 2 if result.successful else 1


def _with_output_failures(directory: Path, result, failures: tuple[str, ...], handed_off: bool):
    """RC-96 (section A.77): disclose local files that could not be written.

    After the handoff (SENT, or DUPLICATE for an earlier one) the report was
    produced and delivered, so the run is SUCCESS_WITH_TECHNICAL_GAPS (exit 2),
    never a delivery failure. Otherwise the files are the only product: exit 1.
    """

    if is_dataclass(result):
        gapped = handed_off and result.successful
        result = replace(
            result,
            output_failures=failures,
            **({"status": ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS} if gapped else {}),
        )
    print(result.summary(), flush=True)
    _attempt("run_summary", lambda: _write_summary(directory, result))
    return result


def _attempt(name: str, action) -> tuple[str, ...]:
    """Run one output step; its failure is reported by type and never raised."""

    try:
        action()
    except Exception as exc:  # noqa: BLE001 - a local file must not hide the run's outcome
        print(f"{name}=FAILED failure_class={type(exc).__name__}")
        return (f"{name}:{type(exc).__name__}",)
    return ()


def _write_summary(directory: Path, result) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "run_summary.txt").write_text(result.summary() + chr(10), encoding="utf-8")


def _write_run_digest(directory: Path, result, trace, technology_test_mode: bool) -> None:
    """RC-90 (observation only): the concise digest the workflow prints last."""

    from weekly_report.run_digest import FORMAL_MODE, TECHNOLOGY_TEST_MODE, build_run_digest

    try:
        text = build_run_digest(
            result,
            stage_elapsed_ms={} if trace is None else trace.stage_elapsed_ms(),
            total_elapsed_ms=0 if trace is None else trace.elapsed_ms(),
            run_mode=TECHNOLOGY_TEST_MODE if technology_test_mode else FORMAL_MODE,
            maiagent_attempts={} if trace is None else trace.maiagent_attempts(),
        )
    except Exception as exc:  # noqa: BLE001 - observation must not change the outcome
        text = f"run_digest=UNAVAILABLE failure_class={type(exc).__name__}\n"

    def write() -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "run_digest.txt").write_text(text, encoding="utf-8")

    _attempt("run_digest", write)


def _write_outputs(directory: Path, result) -> tuple[str, ...]:
    """Write every output file on its own; return the ones that failed (NAME:ExceptionType)."""

    from weekly_report.pdf_renderer import pdf_filename, report_pdf

    written: dict[str, str] = {}
    failures: list[str] = []

    def write(name: str, file_name: str, action) -> None:
        failed = _attempt(name, action)
        failures.extend(failed)
        if not failed:
            written[name] = file_name

    write("run_summary", "run_summary.txt", lambda: _write_summary(directory, result))
    audit = getattr(result, "selection_audit", None)
    if audit is not None:
        # Observer-only projection of every candidate's path (RC-31).
        write("selection_audit", "selection_audit.json", lambda: (directory / "selection_audit.json").write_text(
            json.dumps(audit, ensure_ascii=False, indent=1, sort_keys=False) + chr(10), encoding="utf-8"
        ))
    artifact = result.final_report
    if artifact is not None:
        markdown = f"{artifact.report_id}.md"
        write("report_markdown", markdown, lambda: (directory / markdown).write_text(artifact.content, encoding="utf-8"))
        # RC-96: the bytes Delivery attached, rendered once per artifact.
        pdf = pdf_filename(artifact)
        write("report_pdf", pdf, lambda: (directory / pdf).write_bytes(report_pdf(artifact)))
    # Section S: a debug file is reported when it fails but never changes the exit code.
    _attempt("debug_artifacts", lambda: _write_debug_artifacts(directory, result, written))
    return tuple(failures)


def _write_debug_artifacts(directory: Path, result, written: dict[str, str]) -> None:
    """Section S: Developer Debug and Engineering Summary, observation only.

    Both come from the same result and RunTrace; a failure to build them is
    recorded in the file and never changes the run's outcome or exit code.
    """

    from weekly_report.debug_service import (
        DEBUG_ARTIFACT_VERSION,
        build_developer_debug,
        build_engineering_summary,
        debug_artifact_names,
    )

    try:
        debug_name, summary_name = debug_artifact_names(result.period_end)
    except Exception as exc:  # noqa: BLE001 - observation must not change the outcome
        print(f"debug_artifacts=UNAVAILABLE failure_class={type(exc).__name__}")
        return
    files = {**written, "developer_debug": debug_name, "engineering_summary": summary_name}
    for name, build in ((debug_name, build_developer_debug), (summary_name, build_engineering_summary)):
        try:
            content = build(result, files=files)
        except Exception as exc:  # noqa: BLE001 - observation must not change the outcome
            content = {"version": DEBUG_ARTIFACT_VERSION, "unavailable": type(exc).__name__}
        (directory / name).write_text(
            json.dumps(content, ensure_ascii=False, indent=1, sort_keys=False) + chr(10), encoding="utf-8"
        )


if __name__ == "__main__":
    raise SystemExit(main())
