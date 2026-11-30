"""RC-90 (section A.71): the concise run digest, observation only.

One short block printed at the very end of a run's log and job summary, so a
reader (or Claude Code) needs nothing else from the log: the section counts,
the technology titles, how long each stage took and how often Google News
rate-limited Search. It is projected from the finished result and the same
RunTrace; it recomputes no decision and cannot change the run's outcome.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .contracts import CategoryId
from .report_service import FORMAL_REPORT_SECTIONS

DIGEST_BEGIN = "===== RUN DIGEST ====="
DIGEST_END = "===== END RUN DIGEST ====="
TECHNOLOGY_SECTION = dict(FORMAL_REPORT_SECTIONS)[CategoryId.TECHNICAL_DEVELOPMENT]
# The formal run and the recall-only technology test mode (RC-90 item 3).
FORMAL_MODE = "FORMAL"
TECHNOLOGY_TEST_MODE = "TECHNOLOGY_TEST"
_COUNT_KEYS = (
    ("search_plan", "search_requests"),
    ("normalized_candidates", "candidates"),
    ("evidence_results", "evidence_results"),
    ("scope_results", "scope_results"),
    ("event_identity_records", "event_identity_records"),
    ("technical_gaps", "technical_gaps"),
)


# RC-90 (section A.71, user decision 2026-11-30): how a worker setting is judged,
# per 100 candidates against Run 45641734970 (536 candidates). Any one over its
# limit is a clear increase in rate limiting or site blocking. Observation only:
# the digest states the comparison, the worker setting is changed by a person
# or by the follow-up the user defined, never by the pipeline.
WORKER_CHECK_BASELINE_CANDIDATES = 536
WORKER_CHECK_LIMITS = (
    # (label, limit per 100 candidates, baseline per 100)
    ("evidence_http_429", 1.0, 0.19),
    ("evidence_http_403", 11.0, 7.3),
    ("maiagent_failed_after_retry", 0.5, 0.19),
    ("evidence_gaps", 3.7, 1.87),
    ("scope_gaps", 6.7, 3.36),
)
_MAIAGENT_GAP_KINDS = ("TRANSIENT_FAILURE_AFTER_RETRY", "NON_TRANSIENT_PROVIDER_FAILURE")


def worker_check_values(result: Any) -> dict[str, int]:
    """The raw counts the worker check compares (a projection of the result).

    Google News link-resolution gaps are Evidence gaps too, but resolution is
    serial whatever the worker count, so they are listed apart and are not in
    ``evidence_gaps`` (nor in ``maiagent_failed_after_retry``).
    """

    stage_counts = dict(getattr(result, "stage_counts", {}) or {})
    statuses = dict(getattr(result, "evidence_http_status_distribution", None) or {})
    signatures = dict(getattr(result, "technical_gap_signature_distribution", None) or {})
    link_gaps = by_stage_link = 0
    maiagent_failed = 0
    for signature, count in signatures.items():
        parts = signature.split(":")
        stage, kind, failure = (parts + ["", "", "", ""])[0], (parts + ["", "", "", ""])[2], parts[-1]
        if "LINK_RESOLUTION" in signature:
            link_gaps += count
            if stage == "Evidence":
                by_stage_link += count
        elif kind in _MAIAGENT_GAP_KINDS:
            maiagent_failed += count
    return {
        "candidates": int(stage_counts.get("normalized_candidates", 0)),
        "evidence_http_429": int(statuses.get("429", 0)),
        "evidence_http_403": int(statuses.get("403", 0)),
        "maiagent_failed_after_retry": maiagent_failed,
        "evidence_gaps": int(stage_counts.get("technical_gaps_evidence", 0)) - by_stage_link,
        "scope_gaps": int(stage_counts.get("technical_gaps_scope", 0)),
        "link_resolution_gaps": link_gaps,
    }


def _worker_check_line(result: Any) -> str:
    values = worker_check_values(result)
    candidates = values["candidates"]
    if candidates <= 0:
        return "worker_check: no candidates (not comparable)"
    parts, over = [], []
    for label, limit, baseline in WORKER_CHECK_LIMITS:
        rate = values[label] * 100 / candidates
        flag = rate > limit
        if flag:
            over.append(label)
        parts.append(f"{label}={values[label]} ({rate:.2f}/100 limit {limit:g} base {baseline:g}{' OVER' if flag else ''})")
    return (
        f"worker_check (candidates={candidates}, base 536): " + " ".join(parts)
        + f" | over={','.join(over) or 'none'} | link_resolution_gaps={values['link_resolution_gaps']} (listed, not judged)"
    )


def _distribution(values: Mapping[str, int]) -> str:
    return ",".join(f"{key}={values[key]}" for key in sorted(values)) or "none"


def _minutes(milliseconds: int) -> str:
    return f"{milliseconds / 60000:.1f}"


def build_run_digest(
    result: Any,
    *,
    stage_elapsed_ms: Mapping[str, int],
    total_elapsed_ms: int,
    run_mode: str = FORMAL_MODE,
    maiagent_attempts: Mapping[str, Mapping[str, int]] | None = None,
) -> str:
    """Return the digest text (plain lines between the two markers)."""

    lines = [DIGEST_BEGIN]
    period = f"{result.period_start.isoformat()}..{result.period_end.isoformat()}"
    lines.append(f"status={result.status.value} period={period} mode={run_mode}")
    report = getattr(result, "final_report", None)
    sections = {} if report is None else {section.category: section for section in report.sections}
    counts = [f"{title}={len(sections[title].events) if title in sections else 0}" for _id, title in FORMAL_REPORT_SECTIONS]
    total = 0 if report is None else len(report.events)
    lines.append(f"report_items={total if report is not None else 'NO_REPORT'} | " + " ".join(counts))
    technology = sections.get(TECHNOLOGY_SECTION)
    lines.append(f"{TECHNOLOGY_SECTION} titles:")
    if technology is None or not technology.events:
        lines.append("  (none)")
    else:
        # Title and the formal source link (the same projection the report shows).
        for index, event in enumerate(technology.events, start=1):
            url = getattr(getattr(event, "metadata", None), "source_url", "") or "(no source url)"
            lines.append(f"  {index}. {event.headline} | {url}")
    stages = " ".join(f"{stage}={_minutes(value)}" for stage, value in stage_elapsed_ms.items())
    lines.append(f"stage_minutes: {stages or 'none'} total={_minutes(total_elapsed_ms)}")
    classes = dict(getattr(result, "search_failure_class_distribution", None) or {})
    retries = getattr(result, "search_rate_limit_retries", None)
    lines.append(
        f"search_429: retried={0 if retries is None else retries} "
        f"failed_after_retry={classes.get('RATE_LIMIT', 0)}"
    )
    stage_counts = dict(getattr(result, "stage_counts", {}) or {})
    # MaiAgent HTTP attempts by stage (OK and each failure class; a retried
    # transient failure is one failed attempt plus the retry).
    attempts = {stage: dict(counts) for stage, counts in (maiagent_attempts or {}).items()}
    total_attempts = sum(sum(counts.values()) for counts in attempts.values())
    by_class: dict[str, int] = {}
    for counts in attempts.values():
        for outcome, count in counts.items():
            if outcome != "OK":
                by_class[outcome] = by_class.get(outcome, 0) + count
    lines.append(
        f"maiagent: attempts={total_attempts} ok={total_attempts - sum(by_class.values())} "
        f"failed={_distribution(by_class)} by_stage="
        + (",".join(f"{stage}={sum(counts.values())}" for stage, counts in attempts.items()) or "none")
    )
    # Errors per stage: disclosed technical gaps, plus Search failures and
    # Validation FAILs.
    errors = {
        key.removeprefix("technical_gaps_"): value
        for key, value in stage_counts.items()
        if key.startswith("technical_gaps_")
    }
    if getattr(result, "search_failure_count", None):
        errors["search_failures"] = result.search_failure_count
    if stage_counts.get("validation_failed"):
        errors["validation_failed"] = stage_counts["validation_failed"]
    lines.append(f"stage_errors: {_distribution(errors)}")
    # Site blocking: publisher pages answering 403 or 429, and Google News link
    # resolutions still rate-limited after their retry.
    statuses = dict(getattr(result, "evidence_http_status_distribution", None) or {})
    signatures = dict(getattr(result, "technical_gap_signature_distribution", None) or {})
    link_429 = sum(count for signature, count in signatures.items()
                   if "LINK_RESOLUTION" in signature and signature.endswith("HTTP_429"))
    lines.append(
        f"site_blocking: evidence_http_403={statuses.get('403', 0)} evidence_http_429={statuses.get('429', 0)} "
        f"link_resolution_429_gaps={link_429}"
    )
    lines.append(_worker_check_line(result))
    lines.append(
        "counts: " + " ".join(f"{label}={stage_counts[key]}" for key, label in _COUNT_KEYS if key in stage_counts)
    )
    lines.append(DIGEST_END)
    return "\n".join(lines) + "\n"


__all__ = [
    "DIGEST_BEGIN",
    "DIGEST_END",
    "FORMAL_MODE",
    "TECHNOLOGY_TEST_MODE",
    "build_run_digest",
]
