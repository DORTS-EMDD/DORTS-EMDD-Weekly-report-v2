"""Single production execution seam for the V2 report application.

This module composes the already-authoritative V2 owners and exposes only a
small, secret-free result for the CLI, Streamlit, and deployment diagnostics.
It deliberately contains no Search, Evidence, classification, or report
policy of its own.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
import json
import os
import time
from types import MappingProxyType
from typing import Any, Protocol

from .google_news_links import GoogleNewsLinkResolver
from .category_semantic_provider import build_maiagent_category_classifier
from .debug_service import event_identity_projection, evidence_projection, execution_trace, technical_gap_signature
from .selection_audit import SELECTION_AUDIT_VERSION, build_selection_audit
from .classifier import Classifier
from .contracts import (
    CategoryId,
    DiscoveryIntent,
    ReportabilityReason,
    SemanticProviderConfigurationFailure,
    EvidenceResult,
    EvidenceState,
    RegionMode,
    SearchAttemptResult,
    SearchPlan,
    SearchPlanItem,
    SearchProviderId,
    SearchTerminalStatus,
)
from .delivery import DeliveryLedgerAccess, DeliveryReceipt, DeliveryService, ReleaseRequest
from .delivery_ledger import GitHubContentsLedgerStore
from .evidence_service import EvidenceService
from .event_identity import EventIdentity
from .link_safety import LinkSafetyResult, LinkSafetyService
from .report_options import EmailOperationsMode, ReportOptions, report_options
from .maiagent_event_identity_provider import build_maiagent_event_identity_provider
from .gmail_smtp import (
    GmailSmtpConfigurationError,
    build_gmail_smtp_sender,
    load_delivery_values,
    parse_recipient_target,
)
from .google_news_rss_provider import (
    GoogleNewsRssDiagnostic,
    GoogleNewsRssDiagnosticReason,
    GoogleNewsRssProvider,
)
from .maiagent_evidence_metadata_provider import build_maiagent_evidence_metadata_extractor
from .maiagent_reportability_provider import build_maiagent_reportability_provider
from .maiagent_scope_provider import build_maiagent_scope_provider
from .maiagent_semantic_judge_provider import build_maiagent_semantic_judge
from .maiagent_taxonomy_provider import build_maiagent_taxonomy_provider
from .maiagent_transport import MaiAgentJsonHttpTransport
from .maiagent_validation_provider import build_maiagent_validation_provider
from .ordering import Ordering
from .region_registry import RegionRegistry
from .report_application import (
    LinkResolutionAcceptance,
    ReportApplication,
    ReportApplicationResult,
    SearchRuntimeAcceptance,
    build_report_application,
)
from .report_service import FinalReportArtifact, LinkSafetyActionKind, ReportService, SourceExclusionReason
from .report_workflow import build_report_workflow
from .scope_classifier import ScopeClassifier
from .search_executor import SEARCH_PACING_SECONDS, SEARCH_RATE_LIMIT_RETRY_SECONDS, SearchExecutor
from .search_planner import SearchPlanner, plan_for_period
from .temporal_rule import TemporalRule
from .writer import ReportWriter
from .validator import LanguageFormatOutcome, LanguageFormatRecord, Validator


PRODUCTION_METADATA_MODEL = "GPT-OSS-120B"
HEALTH_PROBE_COUNT = 6
# RC-72 (section A.53, user decision 2026-11-19): at least four of the six
# probes succeed and every failure is Google News rate limiting (HTTP 429);
# otherwise wait 45 minutes and run the whole set once more.
HEALTH_MIN_SUCCESS_COUNT = 4
HEALTH_TOLERATED_FAILURE_CLASS = "RATE_LIMIT"
HEALTH_RETRY_WAIT_SECONDS = 45 * 60


class ProductionConfigurationError(RuntimeError):
    """Production configuration was not complete enough to compose V2."""


def _delivery_configuration(
    environ: Mapping[str, str] | None,
) -> tuple[DeliveryService, str | None]:
    """Compose the sole DeliveryService with an explicit Gmail opt-in."""

    values = load_delivery_values(environ)
    raw_live = values.get("LIVE_EMAIL_SEND")
    live_value = "" if raw_live is None else str(raw_live).strip()
    if live_value not in {"", "0", "1"}:
        raise ProductionConfigurationError("LIVE_EMAIL_SEND must be 0 or 1")
    live_email_send = live_value == "1"

    raw_recipient = values.get("DEFAULT_RECIPIENTS")
    recipient = raw_recipient.strip() if isinstance(raw_recipient, str) and raw_recipient.strip() else None
    if live_email_send:
        if recipient is None:
            raise ProductionConfigurationError(
                "LIVE_EMAIL_SEND requires DEFAULT_RECIPIENTS"
            )
        try:
            # Validate the target before composition so a live run cannot reach
            # SMTP with an ambiguous or malformed authorized recipient.
            parse_recipient_target(recipient)
            sender = build_gmail_smtp_sender(values)
        except GmailSmtpConfigurationError as exc:
            raise ProductionConfigurationError("Gmail SMTP configuration unavailable") from exc
        # RC-55 (section A.39): live email needs the shared handoff ledger; no
        # entry point sends without it.
        process = os.environ if environ is None else environ
        repository = str(values.get("DELIVERY_LEDGER_REPOSITORY") or "").strip()
        token = str(values.get("DELIVERY_LEDGER_TOKEN") or "").strip()
        secret = str(values.get("DELIVERY_LEDGER_KEY") or "")
        try:
            ledger = DeliveryLedgerAccess(
                GitHubContentsLedgerStore(repository, token), secret.encode("utf-8")
            )
        except (TypeError, ValueError) as exc:
            raise ProductionConfigurationError("delivery ledger configuration unavailable") from exc
        release = None
        release_period = str(values.get("DELIVERY_RELEASE_PERIOD") or "").strip()
        release_claims = str(values.get("DELIVERY_RELEASE_CLAIMS") or "").strip()
        if release_period or release_claims:
            try:
                release = ReleaseRequest.parse(
                    release_period,
                    release_claims,
                    # A scheduled run never releases.
                    manual=str(process.get("GITHUB_EVENT_NAME", "")).strip() != "schedule",
                    actor=str(process.get("GITHUB_ACTOR", "") or "local"),
                )
            except ValueError as exc:
                raise ProductionConfigurationError("delivery release input is malformed") from exc
        audit = {
            "github_run_id": str(process.get("GITHUB_RUN_ID", "") or ""),
            "github_run_attempt": str(process.get("GITHUB_RUN_ATTEMPT", "") or ""),
        }
        return (
            DeliveryService(sender=sender, live_email_send=True, ledger=ledger, release=release, audit=audit),
            recipient,
        )

    # Missing Gmail credentials are intentionally irrelevant while staged.
    return DeliveryService(live_email_send=False), recipient


class ProductionRunStatus(StrEnum):
    SUCCESS = "SUCCESS"
    # RC-6: the formal artifact was produced, but some subjects were left
    # unfinished by technical failures and are disclosed; not a complete success.
    SUCCESS_WITH_TECHNICAL_GAPS = "SUCCESS_WITH_TECHNICAL_GAPS"
    TECHNICAL_FAILURE = "TECHNICAL_FAILURE"
    CONFIGURATION_FAILURE = "CONFIGURATION_FAILURE"
    APPLICATION_FAILURE = "APPLICATION_FAILURE"


@dataclass(frozen=True, slots=True)
class SearchFailureDiagnostic:
    """Safe deployment-level projection of one authoritative failed attempt."""

    ordinal: int
    plan_item_id: str
    market_id: str
    language_profile: str
    intent: str
    query_family_id: str
    terminal_status: str
    technical_failure_class: str
    reason_code: str
    http_status: int | None = None

    def __post_init__(self) -> None:
        if isinstance(self.ordinal, bool) or not isinstance(self.ordinal, int) or self.ordinal < 1:
            raise ValueError("SearchFailureDiagnostic ordinal must be positive")
        for field_name in (
            "plan_item_id",
            "market_id",
            "language_profile",
            "intent",
            "query_family_id",
            "terminal_status",
            "technical_failure_class",
            "reason_code",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"SearchFailureDiagnostic requires {field_name}")
        if self.http_status is not None and (
            isinstance(self.http_status, bool)
            or not isinstance(self.http_status, int)
            or not 100 <= self.http_status <= 599
        ):
            raise ValueError("SearchFailureDiagnostic http_status must be a valid HTTP status")


class _SearchFailureDiagnosticCollector:
    """Per-run passive provider observation channel."""

    def __init__(self) -> None:
        self._items: dict[str, GoogleNewsRssDiagnostic] = {}
        # Observation only: the latest observation per item, so a request that was
        # rate limited and then retried shows how its retry (the final attempt) failed.
        self._latest: dict[str, GoogleNewsRssDiagnostic] = {}

    def clear(self) -> None:
        self._items.clear()
        self._latest.clear()

    def record(self, diagnostic: GoogleNewsRssDiagnostic) -> None:
        if not isinstance(diagnostic, GoogleNewsRssDiagnostic):
            return
        # One SearchPlanItem is attempted once.  Keeping the first observation
        # avoids an observer becoming an alternative source of truth if a
        # caller reuses the provider outside the normal runner path.
        self._items.setdefault(diagnostic.plan_item_id, diagnostic)
        self._latest[diagnostic.plan_item_id] = diagnostic

    def snapshot_latest(self) -> Mapping[str, GoogleNewsRssDiagnostic]:
        return dict(self._latest)

    def snapshot(self) -> Mapping[str, GoogleNewsRssDiagnostic]:
        return dict(self._items)


def _search_failure_projection(
    result: ReportApplicationResult,
    diagnostics: Mapping[str, GoogleNewsRssDiagnostic] | None,
) -> tuple[int, Mapping[str, int], Mapping[str, int], Mapping[str, int], tuple[SearchFailureDiagnostic, ...]]:
    """Project safe failure facts from the authoritative Search result."""

    item_by_id = {item.plan_item_id: (ordinal, item) for ordinal, item in enumerate(result.plan.items, 1)}
    class_distribution: dict[str, int] = {}
    reason_distribution: dict[str, int] = {}
    status_distribution: dict[str, int] = {}
    details: list[SearchFailureDiagnostic] = []
    for attempt in result.execution.attempt_results:
        if attempt.status is not SearchTerminalStatus.TECHNICAL_FAILURE:
            continue
        failure_class = str(attempt.technical_failure_class or "UNKNOWN")
        class_distribution[failure_class] = class_distribution.get(failure_class, 0) + 1
        diagnostic = diagnostics.get(attempt.plan_item_id) if diagnostics is not None else None
        reason_code = (
            str(diagnostic.reason_code)
            if diagnostic is not None
            else GoogleNewsRssDiagnosticReason.UNKNOWN.value
        )
        reason_distribution[reason_code] = reason_distribution.get(reason_code, 0) + 1
        if diagnostic is not None and diagnostic.http_status is not None:
            status_key = str(diagnostic.http_status)
            status_distribution[status_key] = status_distribution.get(status_key, 0) + 1
        ordinal, item = item_by_id.get(attempt.plan_item_id, (None, None))
        if item is None or ordinal is None:
            # SearchExecutionResult normally guarantees this cannot occur.  A
            # malformed test double must not make the observer authoritative.
            continue
        details.append(
            SearchFailureDiagnostic(
                ordinal=ordinal,
                plan_item_id=item.plan_item_id,
                market_id=item.market_id,
                language_profile=item.language_profile,
                intent=item.intent.value,
                query_family_id=item.query_family_id,
                terminal_status=attempt.status.value,
                technical_failure_class=failure_class,
                reason_code=reason_code,
                http_status=None if diagnostic is None else diagnostic.http_status,
            )
        )
    return (
        sum(class_distribution.values()),
        dict(class_distribution),
        dict(reason_distribution),
        dict(status_distribution),
        tuple(details),
    )


def _search_failure_response_projection(
    result: ReportApplicationResult,
    diagnostics: Mapping[str, GoogleNewsRssDiagnostic] | None,
) -> dict[str, int]:
    """Observation only: how many failed requests had each safe response shape."""

    distribution: dict[str, int] = {}
    if diagnostics is None:
        return distribution
    for attempt in result.execution.attempt_results:
        if attempt.status is not SearchTerminalStatus.TECHNICAL_FAILURE:
            continue
        diagnostic = diagnostics.get(attempt.plan_item_id)
        if diagnostic is None:
            continue
        shape = diagnostic.response_shape
        distribution[shape] = distribution.get(shape, 0) + 1
    return distribution


def _evidence_projection(result: ReportApplicationResult) -> dict[str, Any]:
    return evidence_projection(result.evidence_results)


def _gap_projection(result: ReportApplicationResult) -> dict[str, Any]:
    """Which subject each TechnicalGap names and why, from the result already produced."""

    gaps = tuple(getattr(result, "technical_gaps", ()) or ())
    run = getattr(result, "event_identity_run", None)
    return {
        "technical_gap_signature_distribution": dict(Counter(technical_gap_signature(gap) for gap in gaps)),
        "event_identity_diagnostic_distribution": (
            event_identity_projection(run)["event_identity_diagnostic_distribution"] if run is not None else {}
        ),
        "event_identity_unconfirmed_distribution": (
            event_identity_projection(run)["event_identity_unconfirmed_distribution"] if run is not None else {}
        ),
        "event_identity_excerpt_limits": (getattr(run, "proposal_excerpt_limits", "") or None) if run is not None else None,
        "event_identity_confirmed_pairs": (
            event_identity_projection(run)["event_identity_confirmed_pairs"] if run is not None else {}
        ),
        "event_identity_python_candidates": (
            event_identity_projection(run)["event_identity_python_candidates"] if run is not None else {}
        ),
    }


def _selection_audit(result: ReportApplicationResult, start: date, end: date) -> dict[str, Any]:
    """The observer-only selection audit; a failure to project it never affects the run."""

    try:
        return build_selection_audit(result, period_start=start, period_end=end)
    except Exception as exc:  # noqa: BLE001 - observation must not change the outcome
        return {"audit_version": SELECTION_AUDIT_VERSION, "unavailable": type(exc).__name__}


@dataclass(frozen=True, slots=True)
class ProductionRunResult:
    """Secret-free mechanical result consumed by all production shells."""

    status: ProductionRunStatus
    period_start: date
    period_end: date
    region_mode: RegionMode
    stage_counts: Mapping[str, int]
    final_report: FinalReportArtifact | None = None
    delivery_result: DeliveryReceipt | None = None
    failure_stage: str | None = None
    failure_class: str | None = None
    diagnostic: str | None = None
    search_failure_count: int | None = None
    search_failure_class_distribution: Mapping[str, int] = field(default_factory=dict)
    search_failure_reason_distribution: Mapping[str, int] = field(default_factory=dict)
    search_failure_http_status_distribution: Mapping[str, int] = field(default_factory=dict)
    # Observation only: the safe shape of each failed response (status, host,
    # path, redirect target, whether it is Google's /sorry page, media type).
    search_failure_response_distribution: Mapping[str, int] = field(default_factory=dict)
    search_failure_details: tuple[SearchFailureDiagnostic, ...] = ()
    # RC-88: requests whose first attempt was RATE_LIMIT and were retried once.
    search_rate_limit_retries: int | None = None
    evidence_ready_count: int | None = None
    evidence_rejected_count: int | None = None
    evidence_reject_reason_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_rejection_gate_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_reason_gate_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_http_status_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_transport_error_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_content_type_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_principal_document_status_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_page_kind_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_source_provenance_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_canonical_related_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_body_available_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_factual_substance_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_semantic_relation_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_semantic_response_validation_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_metadata_extraction_status_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_candidate_hostname_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_resolved_hostname_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_redirect_hop_count_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_host_transition_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_rejection_signature_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_acquisition_latency_bucket_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_acquisition_path_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_acquisition_final_endpoint_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_acquisition_redirect_consistency_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_acquisition_initial_hostname_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_acquisition_failing_endpoint_hostname_distribution: Mapping[str, int] = field(default_factory=dict)
    evidence_source_provenance_mismatch_distribution: Mapping[str, int] = field(default_factory=dict)
    technical_gap_signature_distribution: Mapping[str, int] = field(default_factory=dict)
    event_identity_diagnostic_distribution: Mapping[str, int] = field(default_factory=dict)
    event_identity_unconfirmed_distribution: Mapping[str, int] = field(default_factory=dict)
    # RC-32: Event Identity excerpt limits used by the grouping request.
    event_identity_excerpt_limits: str | None = None
    # Section A.33: confirmed pairs by the nomination that proposed them.
    event_identity_confirmed_pairs: Mapping[str, int] = field(default_factory=dict)
    # RC-79: Python candidate pairs (PAIRS) and how many ended in one Event (SAME).
    event_identity_python_candidates: Mapping[str, int] = field(default_factory=dict)
    # RC-83: the run-level Google News link-resolution gate (STATUS, LINKS,
    # FAILED, RETRIED and, after a retry, FAILED_AFTER_RETRY and WAIT_SECONDS).
    link_resolution_gate: Mapping[str, Any] = field(default_factory=dict)
    # RC-93 (section A.74): the pre-delivery Safe Browsing check (status with
    # checked/flagged counts, or UNCHECKED with a reason); empty when not run.
    link_safety: Mapping[str, Any] = field(default_factory=dict)
    # RC-94 (section A.75): operations_em_kept / operations_em_dropped / operations_em_unknown (the
    # E&M filter's counts over operations events Reportability evaluated),
    # email_operations_mode, blocklist_removed / blocklist_substituted; empty
    # when no report was assembled. Observation only.
    report_filters: Mapping[str, Any] = field(default_factory=dict)
    # RC-98 (section A.79): events whose text format failed validation; None when
    # Validation did not run. Observation only.
    language_format: tuple[LanguageFormatRecord, ...] | None = None
    # RC-96 (section A.77): local output files that could not be written
    # (OUTPUT:ExceptionType); set by the CLI after the run, never a delivery fact.
    output_failures: tuple[str, ...] = ()
    # RC-31: per-candidate selection audit, an observer-only projection of the
    # owners' results (selection_audit.py); never read back by any decision.
    selection_audit: Mapping[str, Any] | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "status", ProductionRunStatus(self.status))
        object.__setattr__(self, "region_mode", RegionMode(self.region_mode))
        if not isinstance(self.period_start, date) or not isinstance(self.period_end, date):
            raise TypeError("ProductionRunResult requires date period bounds")
        if self.period_end < self.period_start:
            raise ValueError("ProductionRunResult period is reversed")
        counts = dict(self.stage_counts)
        if any(
            not isinstance(key, str)
            or not key.strip()
            or isinstance(value, bool)
            or not isinstance(value, int)
            or value < 0
            for key, value in counts.items()
        ):
            raise ValueError("ProductionRunResult stage_counts must be non-negative integers")
        object.__setattr__(self, "stage_counts", MappingProxyType(counts))
        if self.search_failure_count is not None and (
            isinstance(self.search_failure_count, bool)
            or not isinstance(self.search_failure_count, int)
            or self.search_failure_count < 0
        ):
            raise ValueError("search_failure_count must be a non-negative integer when present")
        for field_name in ("search_rate_limit_retries", "evidence_ready_count", "evidence_rejected_count"):
            value = getattr(self, field_name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise ValueError(f"{field_name} must be a non-negative integer when present")
        for field_name in (
            "search_failure_class_distribution",
            "search_failure_reason_distribution",
            "search_failure_http_status_distribution",
            "search_failure_response_distribution",
            "evidence_reject_reason_distribution",
            "evidence_rejection_gate_distribution",
            "evidence_reason_gate_distribution",
            "evidence_http_status_distribution",
            "evidence_transport_error_distribution",
            "evidence_content_type_distribution",
            "evidence_principal_document_status_distribution",
            "evidence_page_kind_distribution",
            "evidence_source_provenance_distribution",
            "evidence_canonical_related_distribution",
            "evidence_body_available_distribution",
            "evidence_factual_substance_distribution",
            "evidence_semantic_relation_distribution",
            "evidence_semantic_response_validation_distribution",
            "evidence_metadata_extraction_status_distribution",
            "evidence_candidate_hostname_distribution",
            "evidence_resolved_hostname_distribution",
            "evidence_redirect_hop_count_distribution",
            "evidence_host_transition_distribution",
            "evidence_rejection_signature_distribution",
            "evidence_acquisition_latency_bucket_distribution",
            "evidence_acquisition_path_distribution",
            "evidence_acquisition_final_endpoint_distribution",
            "evidence_acquisition_redirect_consistency_distribution",
            "evidence_acquisition_initial_hostname_distribution",
            "evidence_acquisition_failing_endpoint_hostname_distribution",
            "evidence_source_provenance_mismatch_distribution",
            "technical_gap_signature_distribution",
            "event_identity_diagnostic_distribution",
            "event_identity_unconfirmed_distribution",
            "event_identity_confirmed_pairs",
            "event_identity_python_candidates",
        ):
            values = dict(getattr(self, field_name))
            if any(
                not isinstance(key, str)
                or not key.strip()
                or isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
                for key, value in values.items()
            ):
                raise ValueError(f"{field_name} must contain non-negative integer counts")
            object.__setattr__(self, field_name, MappingProxyType(values))
        gate = dict(self.link_resolution_gate)
        if any(
            not isinstance(key, str)
            or not key.strip()
            or isinstance(value, bool)
            or not isinstance(value, (int, str))
            or (isinstance(value, int) and value < 0)
            for key, value in gate.items()
        ):
            raise ValueError("link_resolution_gate must contain non-negative counts and a status")
        object.__setattr__(self, "link_resolution_gate", MappingProxyType(gate))
        safety = dict(self.link_safety)
        if safety and (
            safety.get("status") not in {"CHECKED", "UNCHECKED"}
            or any(
                not isinstance(key, str)
                or isinstance(value, bool)
                or not isinstance(value, (int, str))
                or (isinstance(value, int) and value < 0)
                for key, value in safety.items()
            )
        ):
            raise ValueError("link_safety must contain a status and non-negative counts or a reason")
        object.__setattr__(self, "link_safety", MappingProxyType(safety))
        filters = dict(self.report_filters)
        if filters and (
            set(filters) != set(REPORT_FILTER_KEYS)
            or any(
                isinstance(filters[key], bool) or not isinstance(filters[key], int) or filters[key] < 0
                for key in REPORT_FILTER_KEYS
                if key != "email_operations_mode"
            )
            or filters["email_operations_mode"] not in {mode.value for mode in EmailOperationsMode}
        ):
            raise ValueError("report_filters must contain the RC-94 counts and the email operations mode")
        object.__setattr__(self, "report_filters", MappingProxyType(filters))
        if self.language_format is not None:
            records = tuple(self.language_format)
            if any(not isinstance(item, LanguageFormatRecord) for item in records):
                raise TypeError("language_format must contain LanguageFormatRecord values")
            object.__setattr__(self, "language_format", records)
        output_failures = tuple(self.output_failures)
        if any(not isinstance(item, str) or not item.strip() for item in output_failures):
            raise ValueError("output_failures must contain non-empty strings")
        object.__setattr__(self, "output_failures", output_failures)
        details = tuple(self.search_failure_details)
        if any(not isinstance(detail, SearchFailureDiagnostic) for detail in details):
            raise TypeError("search_failure_details must contain SearchFailureDiagnostic values")
        object.__setattr__(self, "search_failure_details", details)
        for field_name in ("failure_stage", "failure_class", "diagnostic"):
            value = getattr(self, field_name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{field_name} must be non-empty when present")

    @property
    def successful(self) -> bool:
        """A formal artifact was legally produced (complete or with disclosed gaps)."""

        return self.status in {
            ProductionRunStatus.SUCCESS,
            ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS,
        }

    @property
    def complete(self) -> bool:
        """Only an unrestricted success: no technical gap was disclosed."""

        return self.status is ProductionRunStatus.SUCCESS

    @property
    def artifact_id(self) -> str | None:
        return None if self.final_report is None else self.final_report.artifact_id

    def summary(self) -> str:
        counts = ",".join(f"{key}={value}" for key, value in self.stage_counts.items())
        parts = [
            f"status={self.status.value}",
            f"period={self.period_start.isoformat()}..{self.period_end.isoformat()}",
            f"region_mode={self.region_mode.value}",
            f"stages={counts or 'none'}",
        ]
        if self.artifact_id:
            parts.append(f"artifact_id={self.artifact_id}")
        if self.delivery_result is not None:
            parts.append(f"delivery={self.delivery_result.status.value}")
            if self.delivery_result.failure_signature:
                # RC-54: where the failed send stopped (phase, type, code).
                parts.append(f"delivery_failure={self.delivery_result.failure_signature}")
            if self.delivery_result.diagnostic:
                parts.append(f"delivery_diagnostic={self.delivery_result.diagnostic}")
            if self.delivery_result.recipient_counts:
                # RC-55: per-recipient counts and the period's ATTEMPTED claims
                # (entry reference, claim run, age); never an address.
                parts.append("delivery_recipients=" + _format_distribution(self.delivery_result.recipient_counts))
            if self.delivery_result.attempted_claims:
                parts.append("delivery_attempted=" + ";".join(self.delivery_result.attempted_claims))
        if self.failure_stage:
            parts.append(f"failure_stage={self.failure_stage}")
        if self.failure_class:
            parts.append(f"failure_class={self.failure_class}")
        if self.diagnostic:
            parts.append(f"diagnostic={self.diagnostic}")
        if self.output_failures:
            parts.append(f"output_failures={','.join(self.output_failures)}")
        if self.search_rate_limit_retries is not None:
            parts.append(f"search_rate_limit_retries={self.search_rate_limit_retries}")
        if self.search_failure_count is not None:
            parts.append(f"search_failure_count={self.search_failure_count}")
            # RC-76: Google News rate limiting is always shown, zero included, so
            # runs on the larger 27-market plan can be compared.
            rate_limited = dict(self.search_failure_class_distribution or {}).get("RATE_LIMIT", 0)
            parts.append(f"search_rate_limit_failures={rate_limited}")
            if self.search_failure_class_distribution:
                parts.append(
                    "search_failure_classes="
                    + _format_distribution(self.search_failure_class_distribution)
                )
            if self.search_failure_reason_distribution:
                parts.append(
                    "search_failure_reasons="
                    + _format_distribution(self.search_failure_reason_distribution)
                )
            if self.search_failure_http_status_distribution:
                parts.append(
                    "search_failure_http_statuses="
                    + _format_distribution(self.search_failure_http_status_distribution)
                )
            if self.search_failure_response_distribution:
                parts.append(
                    "search_failure_responses="
                    + "|".join(
                        f"{key}#{self.search_failure_response_distribution[key]}"
                        for key in sorted(self.search_failure_response_distribution)
                    )
                )
            for detail in self.search_failure_details:
                parts.append(
                    "search_failure_item="
                    + ",".join(
                        (
                            f"ordinal={detail.ordinal}",
                            f"plan_item_id={detail.plan_item_id}",
                            f"market={detail.market_id}",
                            f"profile={detail.language_profile}",
                            f"intent={detail.intent}",
                            f"query_family={detail.query_family_id}",
                            f"terminal_status={detail.terminal_status}",
                            f"technical_failure_class={detail.technical_failure_class}",
                            f"reason_code={detail.reason_code}",
                            f"http_status={detail.http_status if detail.http_status is not None else 'NONE'}",
                        )
                    )
                )
        if self.link_resolution_gate:
            parts.append(f"link_resolution_gate={_format_distribution(self.link_resolution_gate)}")
        if self.link_safety:
            # RC-93: "link_safety=CHECKED checked=N flagged=M" or
            # "link_safety=UNCHECKED reason=..."; never a URL or the key.
            if self.link_safety["status"] == "CHECKED":
                parts.append(
                    f"link_safety=CHECKED checked={self.link_safety['checked']} flagged={self.link_safety['flagged']}"
                )
            else:
                parts.append(f"link_safety=UNCHECKED reason={self.link_safety['reason']}")
        if self.report_filters:
            # RC-94: "operations_em_kept=N operations_em_dropped=M
            # email_operations_mode=... blocklist_removed=N blocklist_substituted=M".
            parts.extend(f"{key}={self.report_filters[key]}" for key in REPORT_FILTER_KEYS)
        if self.language_format is not None:
            # RC-98: events sent back for their text format; of these, the ones
            # kept after the mechanical repair and the ones still left out.
            outcomes = [item.outcome for item in self.language_format]
            parts.append(f"language_format_rewritten={sum(item.rewrites > 0 for item in self.language_format)}")
            parts.append(f"language_format_kept_at_limit={outcomes.count(LanguageFormatOutcome.KEPT_AT_LIMIT)}")
            parts.append(f"language_format_excluded={outcomes.count(LanguageFormatOutcome.EXCLUDED)}")
        if self.evidence_ready_count is not None:
            parts.append(f"evidence_ready={self.evidence_ready_count}")
            parts.append(f"evidence_rejected={self.evidence_rejected_count or 0}")
            evidence_fields = (
                ("evidence_reject_reasons", self.evidence_reject_reason_distribution),
                ("evidence_rejection_gates", self.evidence_rejection_gate_distribution),
                ("evidence_reason_gates", self.evidence_reason_gate_distribution),
                ("evidence_http_statuses", self.evidence_http_status_distribution),
                ("evidence_transport_errors", self.evidence_transport_error_distribution),
                ("evidence_content_types", self.evidence_content_type_distribution),
                ("evidence_principal_document_statuses", self.evidence_principal_document_status_distribution),
                ("evidence_page_kinds", self.evidence_page_kind_distribution),
                ("evidence_source_provenance", self.evidence_source_provenance_distribution),
                ("evidence_canonical_related", self.evidence_canonical_related_distribution),
                ("evidence_body_available", self.evidence_body_available_distribution),
                ("evidence_factual_substance", self.evidence_factual_substance_distribution),
                ("evidence_semantic_relations", self.evidence_semantic_relation_distribution),
                ("evidence_semantic_validation", self.evidence_semantic_response_validation_distribution),
                ("evidence_metadata_status", self.evidence_metadata_extraction_status_distribution),
                ("evidence_candidate_hosts", self.evidence_candidate_hostname_distribution),
                ("evidence_resolved_hosts", self.evidence_resolved_hostname_distribution),
                ("evidence_redirect_hops", self.evidence_redirect_hop_count_distribution),
                ("evidence_host_transitions", self.evidence_host_transition_distribution),
                ("evidence_rejection_signatures", self.evidence_rejection_signature_distribution),
                ("evidence_acquisition_latency", self.evidence_acquisition_latency_bucket_distribution),
                ("evidence_acquisition_paths", self.evidence_acquisition_path_distribution),
                ("evidence_acquisition_final_endpoints", self.evidence_acquisition_final_endpoint_distribution),
                ("evidence_acquisition_redirect_consistency", self.evidence_acquisition_redirect_consistency_distribution),
                ("evidence_acquisition_initial_hosts", self.evidence_acquisition_initial_hostname_distribution),
                ("evidence_acquisition_failing_hosts", self.evidence_acquisition_failing_endpoint_hostname_distribution),
                ("evidence_source_provenance_mismatches", self.evidence_source_provenance_mismatch_distribution),
            )
            for label, values in evidence_fields:
                parts.append(f"{label}={_format_distribution(values) or 'NONE'}")
        if self.technical_gap_signature_distribution:
            parts.append(f"technical_gap_signatures={_format_distribution(self.technical_gap_signature_distribution)}")
        if self.event_identity_diagnostic_distribution:
            parts.append(f"event_identity_diagnostics={_format_distribution(self.event_identity_diagnostic_distribution)}")
        if self.event_identity_unconfirmed_distribution:
            parts.append(f"event_identity_unconfirmed={_format_distribution(self.event_identity_unconfirmed_distribution)}")
        if self.event_identity_excerpt_limits:
            parts.append(f"event_identity_excerpt_limits={self.event_identity_excerpt_limits}")
        if self.event_identity_confirmed_pairs:
            parts.append(f"event_identity_confirmed_pairs={_format_distribution(self.event_identity_confirmed_pairs)}")
        if self.event_identity_python_candidates:
            parts.append(f"event_identity_python_candidates={_format_distribution(self.event_identity_python_candidates)}")
        return " ".join(parts)

    def language_format_lines(self) -> tuple[str, ...]:
        """RC-98: one job-log line per event whose text format failed validation."""

        return tuple(
            "LANGUAGE_FORMAT " + json.dumps(
                {
                    "outcome": item.outcome.value,
                    "rewrites": item.rewrites,
                    "title": item.source_title,
                    "reasons": item.reasons,
                    "words": item.words,
                    # RC-100: what the mechanical repair changed, for review.
                    "repairs": [
                        {"field": field_name, "before": before, "after": after}
                        for field_name, before, after in item.repairs
                    ],
                },
                ensure_ascii=False,
            )
            for item in self.language_format or ()
        )


REPORT_FILTER_KEYS = (
    "operations_em_kept",
    "operations_em_dropped",
    "operations_em_unknown",
    "email_operations_mode",
    "blocklist_removed",
    "blocklist_substituted",
)


def report_filter_counts(result: Any, options: ReportOptions | None = None) -> dict[str, Any]:
    """RC-94 run-summary counts, read from the owners' results; decides nothing."""

    options = report_options() if options is None else options
    kept = dropped = unknown = 0
    for flow in getattr(result, "downstream_results", None) or ():
        reportability = getattr(flow, "reportability_result", None)
        category = getattr(getattr(flow, "decision", None), "category_result", None)
        if reportability is None or getattr(category, "primary_category_id", None) is not CategoryId.OPERATIONAL_CHANGE:
            continue
        if reportability.reportability_reason is ReportabilityReason.OPERATIONS_NOT_EM:
            dropped += 1
        elif reportability.reportability_reason is ReportabilityReason.OPERATIONS_EM_UNKNOWN:
            unknown += 1
        else:
            kept += 1
    removed = substituted = 0
    final_report = getattr(result, "final_report", None)
    for action in getattr(final_report, "link_safety_actions", ()) or ():
        if SourceExclusionReason.LOCAL_BLOCKLIST not in action.reasons:
            continue
        if action.kind is LinkSafetyActionKind.REMOVED:
            removed += 1
        else:
            substituted += 1
    return {
        "operations_em_kept": kept,
        "operations_em_dropped": dropped,
        "operations_em_unknown": unknown,
        "email_operations_mode": options.email_operations_mode.value,
        "blocklist_removed": removed,
        "blocklist_substituted": substituted,
    }


def _format_distribution(values: Mapping[str, int]) -> str:
    return ",".join(f"{key}={values[key]}" for key in sorted(values))


class RunnerApplication(Protocol):
    def run(
        self,
        mode: RegionMode | str,
        intents: Any = None,
        *,
        period_start: date | str,
        period_end: date | str,
    ) -> ReportApplicationResult:
        ...


# RC-56 (contract section A.40): the reporting week is a Monday-Sunday week
# in the report's own time zone, Asia/Taipei. Taiwan keeps UTC+8 all year (no
# daylight saving), so a fixed offset is exact and needs no tz database.
REPORT_TIMEZONE_NAME = "Asia/Taipei"
REPORT_TIMEZONE = timezone(timedelta(hours=8), REPORT_TIMEZONE_NAME)


def default_period(now: datetime | None = None) -> tuple[date, date]:
    """The most recent complete Monday-Sunday week in Asia/Taipei.

    The week is [Monday 00:00, next Monday 00:00) Taipei time, shown as the
    inclusive dates Monday..Sunday. It follows from the Taipei calendar date of
    ``now`` (the current instant by default), never the machine's local date:
    a GitHub runner's clock is UTC, where Monday 06:30 Taipei is still Sunday.
    Consecutive weeks tile without overlap or gap.
    """

    instant = datetime.now(timezone.utc) if now is None else now
    if instant.tzinfo is None:
        raise ValueError("default_period requires a time-zone-aware instant")
    today = instant.astimezone(REPORT_TIMEZONE).date()
    end = today - timedelta(days=today.weekday() + 1)
    return end - timedelta(days=6), end


def resolve_period(
    period_start: date | str | None = None, period_end: date | str | None = None
) -> tuple[date, date]:
    """The requested period; an empty bound is that of ``default_period``."""

    default_start, default_end = default_period()
    start = date.fromisoformat(str(period_start)) if period_start else default_start
    end = date.fromisoformat(str(period_end)) if period_end else default_end
    if end < start:
        raise ValueError("period_end must not precede period_start")
    return start, end


# Composition reads only configuration (environment values and the governed
# JSON files), so these types mean that a value or a file is missing or invalid.
_COMPOSITION_CONFIGURATION_ERRORS = (ValueError, TypeError, LookupError, OSError)
COMPOSITION_STAGE = "composition"


def failure_result(
    exc: BaseException,
    *,
    stage: str,
    region_mode: RegionMode | str,
    period_start: date | str | None = None,
    period_end: date | str | None = None,
) -> ProductionRunResult:
    """RC-96: the result of a run that ended in an exception outside ``ProductionRunner.run``'s own handling.

    CONFIGURATION_FAILURE only for a configuration problem: the typed
    configuration failures anywhere, and an invalid or missing value while the
    pipeline is composed. Any other exception is an APPLICATION_FAILURE.
    """

    configuration = isinstance(exc, (ProductionConfigurationError, SemanticProviderConfigurationFailure)) or (
        stage == COMPOSITION_STAGE and isinstance(exc, _COMPOSITION_CONFIGURATION_ERRORS)
    )
    try:
        start, end = resolve_period(period_start, period_end)
    except ValueError:
        # The requested period itself is the invalid value.
        start, end = default_period()
    return ProductionRunResult(
        ProductionRunStatus.CONFIGURATION_FAILURE if configuration else ProductionRunStatus.APPLICATION_FAILURE,
        start,
        end,
        RegionMode(region_mode),
        {},
        failure_stage=stage,
        failure_class=type(exc).__name__,
        diagnostic="production configuration unavailable" if configuration else "production execution failed",
    )


def _stage_counts(result: ReportApplicationResult) -> dict[str, int]:
    """Project counts without retaining raw provider/debug data."""

    values: dict[str, int] = {
        "search_plan": len(result.plan.items),
        "search_attempts": len(result.execution.attempt_results),
        "search_unattempted": len(result.execution.unattempted_items),
        "acquisitions": len(result.acquisitions),
    }
    if getattr(result, "normalization_result", None) is not None:
        # RC-90: the Evidence stage's input, the denominator of the digest's
        # per-100-candidate worker check.
        values["normalized_candidates"] = len(result.normalized_candidates)
    for name in (
        "normalized_observations",
        "evidence_results",
        "scope_results",
        "temporal_results",
        "event_identity_records",
        "category_results",
        "downstream_results",
        "ordered_results",
        "formal_metadata",
        "writer_blocks",
    ):
        value = getattr(result, name)
        if value is not None:
            values[name] = len(value)
    if result.validation_result is not None:
        values["validation_passed"] = result.validation_result.pass_count
        values["validation_failed"] = len(result.validation_result.failed)
    if result.final_report is not None:
        values["final_report_events"] = result.final_report.event_count
    gaps = tuple(getattr(result, "technical_gaps", ()) or ())
    values["technical_gaps"] = len(gaps)
    for gap in gaps:
        key = f"technical_gaps_{gap.stage.lower()}"
        values[key] = values.get(key, 0) + 1
    values["metadata_exclusions"] = len(tuple(getattr(result, "metadata_exclusions", ()) or ()))
    # RC-75: Scope correction requests, counted apart from RC-6 transport retries.
    corrections = tuple(getattr(result, "scope_corrections", ()) or ())
    if corrections:
        values["scope_correction_requests"] = len(corrections)
        values["scope_correction_accepted"] = sum(1 for _, record in corrections if record.get("outcome") == "ACCEPTED")
    return values


def _technical_class(result: ReportApplicationResult) -> str:
    for attempt in result.execution.attempt_results:
        if attempt.status is SearchTerminalStatus.TECHNICAL_FAILURE:
            return str(attempt.technical_failure_class or "UNKNOWN")
    if result.execution.infrastructure_failure is not None:
        return str(result.execution.infrastructure_failure.failure_class)
    return "UNKNOWN"


class ProductionRunner:
    """The one production composition and execution owner."""

    def __init__(
        self,
        application: RunnerApplication,
        *,
        delivery_recipient: str | None = None,
        diagnostic_collector: _SearchFailureDiagnosticCollector | None = None,
    ) -> None:
        if not callable(getattr(application, "run", None)):
            raise TypeError("ProductionRunner requires a ReportApplication-compatible application")
        if delivery_recipient is not None and (
            not isinstance(delivery_recipient, str) or not delivery_recipient.strip()
        ):
            raise ValueError("delivery_recipient must be non-empty when present")
        self._application = application
        self._delivery_recipient = delivery_recipient.strip() if delivery_recipient else None
        self._diagnostic_collector = diagnostic_collector

    @classmethod
    def from_environment(
        cls,
        *,
        environ: Mapping[str, str] | None = None,
        transport: MaiAgentJsonHttpTransport | None = None,
        rss_transport: Any | None = None,
    ) -> "ProductionRunner":
        """Compose V2 once from the governed process/.env configuration."""

        values = os.environ if environ is None else environ
        registry = RegionRegistry.from_file()
        diagnostic_collector = _SearchFailureDiagnosticCollector()
        provider = GoogleNewsRssProvider(
            rss_transport,
            diagnostic_sink=diagnostic_collector.record,
        )
        # Search providers are keyed by the canonical enum, not an adapter-owned name.
        # RC-60: official standards catalogue records, a second discovery
        # provider used only by the monthly monitored-standards check.
        from .standards_catalogue_provider import StandardsCatalogueProvider

        # RC-88: 1 s between requests and one retry 60 s after a RATE_LIMIT.
        executor = SearchExecutor(
            {
                SearchProviderId.GOOGLE_NEWS_RSS: provider,
                SearchProviderId.STANDARDS_CATALOGUE: StandardsCatalogueProvider(),
            },
            pacing_seconds=SEARCH_PACING_SECONDS,
            rate_limit_retry_seconds=SEARCH_RATE_LIMIT_RETRY_SECONDS,
        )

        judge = build_maiagent_semantic_judge(
            model_identifier=PRODUCTION_METADATA_MODEL,
            transport=transport,
            environ=values,
        )
        metadata_extractor = build_maiagent_evidence_metadata_extractor(
            transport=transport,
            environ=values,
        )
        evidence_service = EvidenceService(
            semantic_judge=judge,
            judge_metadata=getattr(judge, "metadata", None),
            metadata_extractor=metadata_extractor,
            link_resolver=GoogleNewsLinkResolver(),
        )
        classifier = build_maiagent_category_classifier(transport=transport, environ=values)
        taxonomy_provider = build_maiagent_taxonomy_provider(transport=transport, environ=values)
        reportability_provider = build_maiagent_reportability_provider(
            transport=transport, environ=values
        )
        if reportability_provider is None:
            raise ProductionConfigurationError("Reportability provider configuration is unavailable")
        workflow = build_report_workflow(
            taxonomy_proposal_provider=taxonomy_provider,
            reportability_proposal_provider=reportability_provider,
        )
        scope_provider = build_maiagent_scope_provider(transport=transport, environ=values)
        event_identity_provider = build_maiagent_event_identity_provider(transport=transport, environ=values)
        if event_identity_provider is None:
            raise ProductionConfigurationError("Event Identity grouping provider configuration is unavailable")
        if scope_provider is None:
            raise ProductionConfigurationError("Scope semantic proposal provider configuration is unavailable")
        writer = ReportWriter.from_environment(environ=values, transport=transport)
        validation_provider = build_maiagent_validation_provider(transport=transport, environ=values)
        if writer is None or validation_provider is None:
            raise ProductionConfigurationError("Writer and Validator configuration is unavailable")
        # Validator-directed corrections (contract section Q: one per event,
        # up to three for text format alone, RC-98) use the same Writer with
        # unit-level findings; they are never transport retries.
        validator = Validator(correction_provider=writer.correct, semantic_provider=validation_provider)
        delivery, recipient = _delivery_configuration(values)
        application = build_report_application(
            registry,
            executor,
            evidence_service=evidence_service,
            scope_classifier=ScopeClassifier(scope_provider),
            temporal_rule=TemporalRule(),
            event_identity=EventIdentity(event_identity_provider),
            classifier=classifier,
            report_workflow=workflow,
            ordering=Ordering(),
            # RC-28: one formal region rule for every entry point and mode.
            report_service=ReportService(formal_region_ids=registry.formal_region_ids),
            writer=writer,
            validator=validator,
            delivery=delivery if recipient else None,
            delivery_recipient=recipient,
            # RC-93: the key comes from SAFE_BROWSING_API_KEY; without it the
            # check is UNCHECKED (MISSING_KEY) and the run is not blocked.
            link_safety=LinkSafetyService.from_environment(values),
        )
        return cls(
            application,
            delivery_recipient=recipient,
            diagnostic_collector=diagnostic_collector,
        )

    @property
    def application(self) -> RunnerApplication:
        return self._application

    def run(
        self,
        *,
        region_mode: RegionMode | str = RegionMode.SELECTED,
        period_start: date | str | None = None,
        period_end: date | str | None = None,
        search_intents: tuple[DiscoveryIntent, ...] | None = None,
    ) -> ProductionRunResult:
        """Run one report; ``search_intents`` is only for the recall test mode.

        RC-90 (section A.71): the formal run plans every intent the query
        families plan. Restricting the intents (the technology-only recall test
        mode) is a test, never a formal run; main.py refuses it when live email
        sending is enabled.
        """

        with execution_trace() as trace:
            result = self._run(
                region_mode=region_mode, period_start=period_start, period_end=period_end,
                search_intents=search_intents,
            )
            trace.outcome(
                result.successful,
                None if result.final_report is None else result.final_report.report_id,
                partial=result.status is ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS,
            )
            return result

    def _run(
        self,
        *,
        region_mode: RegionMode | str = RegionMode.SELECTED,
        period_start: date | str | None = None,
        period_end: date | str | None = None,
        search_intents: tuple[DiscoveryIntent, ...] | None = None,
    ) -> ProductionRunResult:
        mode = RegionMode(region_mode)
        start, end = resolve_period(period_start, period_end)
        if self._diagnostic_collector is not None:
            self._diagnostic_collector.clear()
        try:
            if search_intents is None:
                result = self._application.run(mode, period_start=start, period_end=end)
            else:
                result = self._application.run(mode, search_intents, period_start=start, period_end=end)
        except SemanticProviderConfigurationFailure as exc:
            return ProductionRunResult(
                ProductionRunStatus.CONFIGURATION_FAILURE,
                start,
                end,
                mode,
                {},
                failure_stage="application",
                failure_class=exc.failure_class,
                diagnostic="semantic provider configuration or authentication failed",
            )
        except Exception as exc:
            return ProductionRunResult(
                ProductionRunStatus.APPLICATION_FAILURE,
                start,
                end,
                mode,
                {},
                failure_stage="application",
                failure_class=type(exc).__name__,
                diagnostic="production execution failed",
            )
        if not hasattr(result, "execution") or not hasattr(result, "plan"):
            return ProductionRunResult(
                ProductionRunStatus.APPLICATION_FAILURE,
                start,
                end,
                mode,
                {},
                failure_stage="application",
                failure_class="INVALID_RESULT",
                diagnostic="application returned an invalid result",
            )
        try:
            return self._project(result, start, end, mode)
        except Exception as exc:  # noqa: BLE001 - only the projection of a finished run
            if getattr(result, "final_report", None) is None:
                return failure_result(
                    exc, stage="application", region_mode=mode, period_start=start, period_end=end
                )
            # RC-96 (section A.77): the report exists and Delivery has already
            # answered. Projection only observes (section S), so its failure is
            # a disclosed run-level gap and the delivery receipt stands.
            return ProductionRunResult(
                ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS,
                start,
                end,
                mode,
                {},
                final_report=result.final_report,
                delivery_result=result.delivery_result,
                failure_stage="observation",
                failure_class=type(exc).__name__,
                diagnostic="the report was assembled; the run's observations could not be projected",
            )

    def _project(
        self, result: ReportApplicationResult, start: date, end: date, mode: RegionMode
    ) -> ProductionRunResult:
        """The typed, secret-free result of an application run that returned."""

        acceptance = getattr(result, "search_runtime_acceptance", None)
        if not isinstance(acceptance, SearchRuntimeAcceptance):
            return ProductionRunResult(
                ProductionRunStatus.APPLICATION_FAILURE,
                start,
                end,
                mode,
                {},
                failure_stage="application",
                failure_class="INVALID_RESULT",
                diagnostic="application returned no Search runtime acceptance",
            )
        counts = _stage_counts(result)
        # Observation only: safe counts projected from the result already produced.
        execution = getattr(result, "execution", None)
        evidence_fields = {
            "search_rate_limit_retries": len(getattr(execution, "rate_limit_retried_item_ids", ()) or ()),
            "search_failure_response_distribution": _search_failure_response_projection(
                result,
                None
                if self._diagnostic_collector is None
                else self._diagnostic_collector.snapshot_latest(),
            ),
            **_evidence_projection(result),
            **_gap_projection(result),
            "selection_audit": _selection_audit(result, start, end),
        }
        failure_projection = None
        if acceptance is SearchRuntimeAcceptance.BLOCK:
            (
                search_failure_count,
                class_distribution,
                reason_distribution,
                status_distribution,
                failure_details,
            ) = _search_failure_projection(
                result,
                None
                if self._diagnostic_collector is None
                else self._diagnostic_collector.snapshot(),
            )
            return ProductionRunResult(
                ProductionRunStatus.TECHNICAL_FAILURE,
                start,
                end,
                mode,
                counts,
                failure_stage="search",
                failure_class=_technical_class(result),
                diagnostic="Search execution did not reach a successful terminal state",
                search_failure_count=search_failure_count,
                search_failure_class_distribution=class_distribution,
                search_failure_reason_distribution=reason_distribution,
                search_failure_http_status_distribution=status_distribution,
                search_failure_details=failure_details,
                **evidence_fields,
            )
        gate = getattr(result, "link_resolution_gate", None)
        if gate is not None:
            evidence_fields["link_resolution_gate"] = gate.projection()
        if gate is not None and gate.acceptance is LinkResolutionAcceptance.BLOCK:
            # RC-83 (section A.64): link resolution still failed for too many
            # links after the one retry; the run fails, nothing is delivered.
            return ProductionRunResult(
                ProductionRunStatus.TECHNICAL_FAILURE,
                start,
                end,
                mode,
                counts,
                failure_stage="evidence",
                failure_class="LINK_RESOLUTION_GATE",
                diagnostic="Google News link resolution failed for too many links after the one retry",
                **evidence_fields,
            )
        if acceptance is SearchRuntimeAcceptance.PASS_WITH_GAPS:
            failure_projection = _search_failure_projection(
                result,
                None
                if self._diagnostic_collector is None
                else self._diagnostic_collector.snapshot(),
            )
        if result.final_report is None:
            diagnostic_fields = {} if failure_projection is None else {
                "search_failure_count": failure_projection[0],
                "search_failure_class_distribution": failure_projection[1],
                "search_failure_reason_distribution": failure_projection[2],
                "search_failure_http_status_distribution": failure_projection[3],
                "search_failure_details": failure_projection[4],
            }
            diagnostic_fields.update(evidence_fields)
            return ProductionRunResult(
                ProductionRunStatus.APPLICATION_FAILURE,
                start,
                end,
                mode,
                counts,
                failure_stage="final_report",
                failure_class="ARTIFACT_UNAVAILABLE",
                diagnostic="final formal report artifact was not produced",
                **diagnostic_fields,
            )
        diagnostic_fields = {} if failure_projection is None else {
            "search_failure_count": failure_projection[0],
            "search_failure_class_distribution": failure_projection[1],
            "search_failure_reason_distribution": failure_projection[2],
            "search_failure_http_status_distribution": failure_projection[3],
            "search_failure_details": failure_projection[4],
        }
        diagnostic_fields.update(evidence_fields)
        technical_gaps = tuple(getattr(result, "technical_gaps", ()) or ())
        link_safety = getattr(result, "link_safety", None)
        if isinstance(link_safety, LinkSafetyResult):
            diagnostic_fields["link_safety"] = link_safety.projection()
        diagnostic_fields["report_filters"] = report_filter_counts(result)
        diagnostic_fields["language_format"] = getattr(
            getattr(result, "validation_result", None), "language_format", None
        )
        # RC-93: an UNCHECKED link safety result is fail open (the report is
        # delivered unchanged) and a disclosed gap of the run, never a failure.
        link_safety_unchecked = isinstance(link_safety, LinkSafetyResult) and not link_safety.checked
        return ProductionRunResult(
            ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS
            if technical_gaps or link_safety_unchecked
            else ProductionRunStatus.SUCCESS,
            start,
            end,
            mode,
            counts,
            final_report=result.final_report,
            delivery_result=result.delivery_result,
            **diagnostic_fields,
        )


@dataclass(frozen=True, slots=True)
class HealthProbeResult:
    ordinal: int
    plan_item_id: str
    market_id: str
    language_profile: str
    intent: str
    status: str
    technical_failure_class: str | None = None


@dataclass(frozen=True, slots=True)
class GoogleNewsHealthCheckResult:
    plan_item_count: int
    probe_ordinals: tuple[int, ...]
    probes: tuple[HealthProbeResult, ...]
    success_count: int
    failure_count: int
    status: str

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


@dataclass(frozen=True, slots=True)
class GoogleNewsHealthGateResult:
    """RC-72: the one or two full probe sets behind a single health decision."""

    attempts: tuple[GoogleNewsHealthCheckResult, ...]

    @property
    def final(self) -> GoogleNewsHealthCheckResult:
        return self.attempts[-1]

    @property
    def passed(self) -> bool:
        return self.final.passed


_SUCCESS_STATUSES = frozenset({
    SearchTerminalStatus.SUCCESS_WITH_RESULTS.value,
    SearchTerminalStatus.SUCCESS_ZERO_RESULTS.value,
})


def health_probe_ordinals(plan: SearchPlan) -> tuple[int, ...]:
    """Six probes spread over the plan's Google News requests, as plan ordinals.

    RC-96: positions 1, 10, N/2, N/2+5, N-7 and N among the N Google News
    requests of the plan itself, so the first and the last are always probed,
    whatever the plan's size. The monthly plan's official catalogue requests
    go to another provider and are never a Google News probe.
    """

    ordinals = [
        ordinal
        for ordinal, item in enumerate(plan.items, 1)
        if item.provider_target is SearchProviderId.GOOGLE_NEWS_RSS
    ]
    size = len(ordinals)
    positions = sorted({1, 10, size // 2, size // 2 + 5, size - 7, size})
    if len(positions) != HEALTH_PROBE_COUNT or positions[0] != 1 or positions[-1] != size:
        raise ValueError("Search plan is too short for six distinct health probes")
    return tuple(ordinals[position - 1] for position in positions)


class GoogleNewsHealthCheck:
    """Six-probe operational diagnostic over the authoritative Search plan."""

    def __init__(
        self,
        registry: RegionRegistry,
        provider: GoogleNewsRssProvider,
        *,
        region_mode: RegionMode | str = RegionMode.SELECTED,
        period_start: date | str | None = None,
        period_end: date | str | None = None,
    ) -> None:
        self._registry = registry
        self._provider = provider
        self._region_mode = RegionMode(region_mode)
        self._period = resolve_period(period_start, period_end)

    def run(self) -> GoogleNewsHealthCheckResult:
        # RC-96: the plan the run is about to execute, the monthly one included.
        plan = plan_for_period(SearchPlanner(self._registry), self._region_mode, *self._period)
        ordinals = health_probe_ordinals(plan)
        probes: list[HealthProbeResult] = []
        for ordinal in ordinals:
            item = plan.items[ordinal - 1]
            outcome = self._provider.execute(item)
            if not isinstance(outcome, SearchAttemptResult) or outcome.plan_item_id != item.plan_item_id:
                status = SearchTerminalStatus.TECHNICAL_FAILURE.value
                failure = "INVALID_RESPONSE"
            else:
                status = outcome.status.value
                failure = (
                    str(outcome.technical_failure_class)
                    if outcome.status is SearchTerminalStatus.TECHNICAL_FAILURE
                    else None
                )
            probes.append(
                HealthProbeResult(
                    ordinal,
                    item.plan_item_id,
                    item.market_id,
                    item.language_profile,
                    item.intent.value,
                    status,
                    failure,
                )
            )
        success_count = sum(item.status in _SUCCESS_STATUSES for item in probes)
        failure_count = len(probes) - success_count
        # RC-72: tolerate only rate limiting. Any other failure class (network,
        # timeout, unparsable response, non-429 HTTP error) is a FAIL.
        only_rate_limited = all(
            item.status in _SUCCESS_STATUSES
            or (
                item.status == SearchTerminalStatus.TECHNICAL_FAILURE.value
                and item.technical_failure_class == HEALTH_TOLERATED_FAILURE_CLASS
            )
            for item in probes
        )
        return GoogleNewsHealthCheckResult(
            len(plan.items),
            ordinals,
            tuple(probes),
            success_count,
            failure_count,
            "PASS" if success_count >= HEALTH_MIN_SUCCESS_COUNT and only_rate_limited else "FAIL",
        )

    def run_gated(
        self,
        sleep: Callable[[float], None] = time.sleep,
        observe: Callable[[int, GoogleNewsHealthCheckResult], None] | None = None,
    ) -> GoogleNewsHealthGateResult:
        """RC-72: one probe set; if it misses the rule, wait 45 minutes and run all six once more.

        ``observe`` only reports each finished attempt; it takes part in no decision.
        """

        attempts: list[GoogleNewsHealthCheckResult] = []
        for number in (1, 2):
            result = self.run()
            attempts.append(result)
            if observe is not None:
                observe(number, result)
            if result.passed or number == 2:
                break
            sleep(HEALTH_RETRY_WAIT_SECONDS)
        return GoogleNewsHealthGateResult(tuple(attempts))


__all__ = [
    "GoogleNewsHealthCheck",
    "GoogleNewsHealthCheckResult",
    "GoogleNewsHealthGateResult",
    "HEALTH_MIN_SUCCESS_COUNT",
    "HEALTH_RETRY_WAIT_SECONDS",
    "HEALTH_PROBE_COUNT",
    "HealthProbeResult",
    "PRODUCTION_METADATA_MODEL",
    "ProductionConfigurationError",
    "ProductionRunResult",
    "ProductionRunStatus",
    "ProductionRunner",
    "SearchFailureDiagnostic",
    "REPORT_TIMEZONE",
    "REPORT_TIMEZONE_NAME",
    "default_period",
    "failure_result",
    "health_probe_ordinals",
    "resolve_period",
]
