"""Mechanical formal metadata projection and final report assembly.

``ReportService`` consumes already ordered, reportable workflow results and
Validation-PASS prose.  It does not select events, infer metadata, or rewrite
model prose.  The upstream Evidence, Temporal, Category, Taxonomy,
Reportability, and Ordering results remain authoritative; the values below are
immutable downstream projections and assembly records.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
import hashlib
import json
from typing import Any
from urllib.parse import urlparse

from .candidate_normalizer import _valid_exact_http_url
from .contracts import (
    CategoryId,
    CategoryState,
    EMSystemId,
    EventGroup,
    EventIdentityRecord,
    EvidenceState,
    RegionResolutionBasis,
    ReportabilityState,
    ScopeState,
    TaxonomyState,
)
from .google_news_links import same_publisher
from .link_safety import LinkSafetyResult, LinkSafetyStatus
from .source_blocklist import SourceBlocklist, source_blocklist
from .report_workflow import ReportWorkflowResult


class FormalMetadataFailureReason(StrEnum):
    """Finite reasons that abort a formal metadata projection."""

    MISSING_COUNTRY = "MISSING_COUNTRY"
    CONFLICTING_COUNTRY = "CONFLICTING_COUNTRY"
    # RC-28: formal region eligibility. The event's region is established
    # outside the designated regions, or no member establishes a region.
    NON_DESIGNATED_REGION = "NON_DESIGNATED_REGION"
    REGION_NOT_ESTABLISHED = "REGION_NOT_ESTABLISHED"
    MISSING_TRANSIT_SYSTEM_NAME = "MISSING_TRANSIT_SYSTEM_NAME"
    CONFLICTING_TRANSIT_SYSTEM_NAME = "CONFLICTING_TRANSIT_SYSTEM_NAME"
    INVALID_CANONICAL_MEMBER = "INVALID_CANONICAL_MEMBER"
    INVALID_CANONICAL_DATE = "INVALID_CANONICAL_DATE"
    INVALID_CANONICAL_SOURCE = "INVALID_CANONICAL_SOURCE"
    STRUCTURAL_INCONSISTENCY = "STRUCTURAL_INCONSISTENCY"


class FormalMetadataDiagnosticReason(StrEnum):
    """Finite non-failing diagnostics emitted with a projection."""

    CONFLICTING_OPTIONAL_LOCATION = "CONFLICTING_OPTIONAL_LOCATION"
    CONFLICTING_OPTIONAL_TRANSIT_SYSTEM = "CONFLICTING_OPTIONAL_TRANSIT_SYSTEM"


class FormalMetadataBasis(StrEnum):
    """How a displayed country/region or transit-system value was established."""

    SOURCE_STATED = "SOURCE_STATED"
    REFERENCE_MAPPED = "REFERENCE_MAPPED"
    NOT_STATED = "NOT_STATED"
    UNRESOLVED = "UNRESOLVED"


# Event-level exclusions: data insufficiency (RC-5, RC-28) and formal region
# ineligibility (RC-28) exclude only that event.  Every other
# FormalMetadataFailureReason is an invariant breach and still aborts the run.
EVENT_LEVEL_METADATA_REASONS = frozenset(
    {
        FormalMetadataFailureReason.CONFLICTING_COUNTRY,
        FormalMetadataFailureReason.NON_DESIGNATED_REGION,
        FormalMetadataFailureReason.REGION_NOT_ESTABLISHED,
    }
)

_NOT_ESTABLISHED_DISPLAY = {
    FormalMetadataBasis.NOT_STATED: "來源未載明",
    FormalMetadataBasis.UNRESOLVED: "未能確認",
}


@dataclass(frozen=True, slots=True)
class FormalMetadataDiagnostic:
    """Minimal provenance for an optional metadata observation."""

    event_id: str
    field_name: str
    reason: FormalMetadataDiagnosticReason
    candidate_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("FormalMetadataDiagnostic requires event_id")
        if not isinstance(self.field_name, str) or not self.field_name.strip():
            raise ValueError("FormalMetadataDiagnostic requires field_name")
        try:
            reason = FormalMetadataDiagnosticReason(self.reason)
        except (TypeError, ValueError) as exc:
            raise ValueError("FormalMetadataDiagnostic requires a finite reason") from exc
        object.__setattr__(self, "reason", reason)
        candidate_ids = tuple(self.candidate_ids)
        if any(not isinstance(candidate_id, str) or not candidate_id.strip() for candidate_id in candidate_ids):
            raise ValueError("FormalMetadataDiagnostic candidate_ids must be non-empty strings")
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("FormalMetadataDiagnostic candidate_ids must be unique")
        object.__setattr__(self, "candidate_ids", candidate_ids)


@dataclass(frozen=True, slots=True)
class FormalReportMetadata:
    """Immutable mechanical metadata projection consumed by the future Writer."""

    event_id: str
    display_date: str
    country: str | None
    transit_system_name: str | None
    location: str | None
    category: str
    em_system_labels: tuple[str, ...]
    source_display: str
    source_url: str
    diagnostics: tuple[FormalMetadataDiagnostic, ...] = ()
    country_basis: FormalMetadataBasis = FormalMetadataBasis.SOURCE_STATED
    transit_system_basis: FormalMetadataBasis = FormalMetadataBasis.SOURCE_STATED

    def __post_init__(self) -> None:
        for field_name in (
            "event_id",
            "display_date",
            "category",
            "source_display",
            "source_url",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"FormalReportMetadata requires {field_name}")
        for value_name, basis_name in (
            ("country", "country_basis"),
            ("transit_system_name", "transit_system_basis"),
        ):
            basis = FormalMetadataBasis(getattr(self, basis_name))
            object.__setattr__(self, basis_name, basis)
            value = getattr(self, value_name)
            established = basis in {FormalMetadataBasis.SOURCE_STATED, FormalMetadataBasis.REFERENCE_MAPPED}
            if established and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"FormalReportMetadata requires {value_name} when established")
            if not established and value is not None:
                raise ValueError(f"FormalReportMetadata cannot store {value_name} that was not established")
        if self.transit_system_basis is FormalMetadataBasis.REFERENCE_MAPPED:
            raise ValueError("transit_system_name is never reference-mapped")
        if len(self.display_date) != 10 or self.display_date[4] != "-" or self.display_date[7] != "-":
            raise ValueError("FormalReportMetadata display_date must be YYYY-MM-DD")
        try:
            parsed_date = date.fromisoformat(self.display_date)
        except ValueError as exc:
            raise ValueError("FormalReportMetadata display_date must be YYYY-MM-DD") from exc
        if parsed_date.isoformat() != self.display_date:
            raise ValueError("FormalReportMetadata display_date must be YYYY-MM-DD")
        if self.location is not None and not isinstance(self.location, str):
            raise TypeError("FormalReportMetadata location must be a string or None")
        labels = tuple(self.em_system_labels)
        if any(not isinstance(label, str) or not label.strip() for label in labels):
            raise ValueError("FormalReportMetadata em_system_labels must be non-empty strings")
        if len(labels) != len(set(labels)):
            raise ValueError("FormalReportMetadata em_system_labels must be unique")
        object.__setattr__(self, "em_system_labels", labels)
        diagnostics = tuple(self.diagnostics)
        if any(not isinstance(item, FormalMetadataDiagnostic) for item in diagnostics):
            raise TypeError("FormalReportMetadata diagnostics must be typed")
        object.__setattr__(self, "diagnostics", diagnostics)


@dataclass(frozen=True, slots=True)
class FinalReportBlock:
    """One mechanically assembled Validation-PASS event.

    ``metadata`` remains the exact ReportService projection.  The three prose
    fields are the only values supplied by the Writer/Validator boundary.
    """

    metadata: FormalReportMetadata
    headline: str
    factual_summary: str
    taipei_insight: str

    def __post_init__(self) -> None:
        if not isinstance(self.metadata, FormalReportMetadata):
            raise TypeError("FinalReportBlock requires FormalReportMetadata")
        for field_name in ("headline", "factual_summary", "taipei_insight"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"FinalReportBlock requires nonblank {field_name}")

    @property
    def event_id(self) -> str:
        return self.metadata.event_id

    @property
    def display_date(self) -> str:
        return self.metadata.display_date

    @property
    def country(self) -> str | None:
        return self.metadata.country

    @property
    def transit_system_name(self) -> str | None:
        return self.metadata.transit_system_name

    @property
    def country_display(self) -> str:
        return self.metadata.country or _NOT_ESTABLISHED_DISPLAY[self.metadata.country_basis]

    @property
    def transit_system_display(self) -> str:
        return self.metadata.transit_system_name or _NOT_ESTABLISHED_DISPLAY[self.metadata.transit_system_basis]

    @property
    def location(self) -> str | None:
        return self.metadata.location

    @property
    def category(self) -> str:
        return self.metadata.category

    @property
    def em_system_labels(self) -> tuple[str, ...]:
        return self.metadata.em_system_labels

    @property
    def source_display(self) -> str:
        return self.metadata.source_display

    @property
    def source_url(self) -> str:
        return self.metadata.source_url


@dataclass(frozen=True, slots=True)
class FinalReportSection:
    """A stable category section preserving the Ordering subsequence."""

    category: str
    events: tuple[FinalReportBlock, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("FinalReportSection requires category")
        events = tuple(self.events)
        if any(not isinstance(event, FinalReportBlock) for event in events):
            raise TypeError("FinalReportSection events must be FinalReportBlock values")
        object.__setattr__(self, "events", events)


@dataclass(frozen=True, slots=True)
class ReportDisclosure:
    """Counts that let the artifact distinguish why events are absent.

    Zero events with zero counts means no event met the formal conditions.
    Nonzero counts disclose event-level exclusions (RC-5), technical gaps
    (RC-6), and Validation FAILs; they never add or restore an event.
    """

    technical_gap_count: int = 0
    # Events excluded because members state conflicting countries (RC-5).
    metadata_exclusion_count: int = 0
    validation_failed_count: int = 0
    # RC-15: grouping proposals that failed; their events are reported
    # unmerged, so duplicates may remain.
    event_identity_gap_count: int = 0
    # RC-28: events excluded because no member's Evidence establishes the
    # country, so formal eligibility cannot be confirmed. Events established
    # outside the designated regions are out of scope and not disclosed here.
    region_not_established_count: int = 0

    def __post_init__(self) -> None:
        for name in (
            "technical_gap_count",
            "metadata_exclusion_count",
            "validation_failed_count",
            "event_identity_gap_count",
            "region_not_established_count",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"ReportDisclosure {name} must be a non-negative integer")

    @property
    def complete(self) -> bool:
        return self.technical_gap_count == 0 and self.event_identity_gap_count == 0


@dataclass(frozen=True, slots=True)
class FinalReportArtifact:
    """The authoritative assembled artifact handed to DeliveryService."""

    report_id: str
    artifact_id: str
    artifact_version: str
    events: tuple[FinalReportBlock, ...]
    sections: tuple[FinalReportSection, ...]
    content: str
    disclosure: ReportDisclosure = ReportDisclosure()
    # RC-26: the validated reporting period, so readers and Delivery know
    # which week the artifact covers.
    period_start: date | None = None
    period_end: date | None = None
    # RC-93 (section A.74): the run's Safe Browsing status when the check ran
    # (CHECKED or UNCHECKED; None when no check was configured), and what the
    # assembly did with each flagged canonical source. Rendering reads only
    # ``link_safety_checked`` (the footer line); nothing else reads these.
    link_safety_status: LinkSafetyStatus | None = None
    link_safety_actions: tuple["LinkSafetyAction", ...] = ()

    def __post_init__(self) -> None:
        if self.link_safety_status is not None:
            object.__setattr__(self, "link_safety_status", LinkSafetyStatus(self.link_safety_status))
        actions = tuple(self.link_safety_actions)
        if any(not isinstance(action, LinkSafetyAction) for action in actions):
            raise TypeError("FinalReportArtifact link_safety_actions must be LinkSafetyAction values")
        object.__setattr__(self, "link_safety_actions", actions)
        for field_name in ("report_id", "artifact_id", "artifact_version", "content"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"FinalReportArtifact requires {field_name}")
        if (self.period_start is None) != (self.period_end is None):
            raise ValueError("FinalReportArtifact period requires both start and end")
        if self.period_start is not None and (
            not isinstance(self.period_start, date)
            or not isinstance(self.period_end, date)
            or self.period_start > self.period_end
        ):
            raise ValueError("FinalReportArtifact period must be an ordered date range")
        events = tuple(self.events)
        sections = tuple(self.sections)
        if any(not isinstance(event, FinalReportBlock) for event in events):
            raise TypeError("FinalReportArtifact events must be FinalReportBlock values")
        if any(not isinstance(section, FinalReportSection) for section in sections):
            raise TypeError("FinalReportArtifact sections must be FinalReportSection values")
        flattened = tuple(event for section in sections for event in section.events)
        if flattened != events:
            raise ValueError("FinalReportArtifact sections must preserve event order")
        object.__setattr__(self, "events", events)
        object.__setattr__(self, "sections", sections)

    @property
    def event_count(self) -> int:
        return len(self.events)

    @property
    def period_display(self) -> str | None:
        if self.period_start is None or self.period_end is None:
            return None
        return f"{self.period_start.isoformat()}～{self.period_end.isoformat()}"

    @property
    def no_event(self) -> bool:
        return not self.events

    @property
    def link_safety_checked(self) -> bool:
        """RC-93: every displayed source was checked in this run (the footer line)."""

        return self.link_safety_status is LinkSafetyStatus.CHECKED


class LinkSafetyActionKind(StrEnum):
    # Another member of the same Event Group, not excluded, is displayed instead.
    SUBSTITUTED = "SUBSTITUTED"
    # No member of the Event Group has a usable source that is not excluded.
    REMOVED = "REMOVED"


class SourceExclusionReason(StrEnum):
    """Why assembly may not display a source URL."""

    # RC-93 (section A.74): flagged by a CHECKED Google Safe Browsing result.
    SAFE_BROWSING = "SAFE_BROWSING"
    # RC-94 (section A.75): its host is on the local source blocklist.
    LOCAL_BLOCKLIST = "LOCAL_BLOCKLIST"


@dataclass(frozen=True, slots=True)
class LinkSafetyAction:
    """RC-93/RC-94: what assembly did with one event whose canonical source
    may not be displayed (Safe Browsing flag or local blocklist)."""

    event_id: str
    kind: LinkSafetyActionKind
    flagged_url: str
    threat_types: tuple[str, ...]
    replacement_candidate_id: str | None = None
    replacement_url: str | None = None
    reasons: tuple[SourceExclusionReason, ...] = (SourceExclusionReason.SAFE_BROWSING,)

    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", LinkSafetyActionKind(self.kind))
        object.__setattr__(self, "threat_types", tuple(self.threat_types))
        reasons = tuple(SourceExclusionReason(reason) for reason in self.reasons)
        object.__setattr__(self, "reasons", reasons)
        if not self.event_id or not self.flagged_url or not reasons or len(reasons) != len(set(reasons)):
            raise ValueError("LinkSafetyAction requires an event, an excluded URL and its reasons")
        if (SourceExclusionReason.SAFE_BROWSING in reasons) != bool(self.threat_types):
            raise ValueError("threat types are given exactly when Safe Browsing flagged the URL")
        substituted = self.kind is LinkSafetyActionKind.SUBSTITUTED
        if substituted != (self.replacement_url is not None) or substituted != (self.replacement_candidate_id is not None):
            raise ValueError("only a SUBSTITUTED action names its replacement")

    @property
    def blocklist_only(self) -> bool:
        return self.reasons == (SourceExclusionReason.LOCAL_BLOCKLIST,)


class FormalMetadataFailure(RuntimeError):
    """Typed fail-closed error for a formal metadata projection."""

    def __init__(
        self,
        reason: FormalMetadataFailureReason,
        *,
        event_id: str = "",
        candidate_ids: tuple[str, ...] = (),
    ) -> None:
        try:
            reason = FormalMetadataFailureReason(reason)
        except (TypeError, ValueError) as exc:
            raise ValueError("FormalMetadataFailure requires a finite reason") from exc
        if not isinstance(event_id, str):
            raise TypeError("FormalMetadataFailure event_id must be a string")
        candidate_ids = tuple(candidate_ids)
        if any(not isinstance(candidate_id, str) or not candidate_id.strip() for candidate_id in candidate_ids):
            raise ValueError("FormalMetadataFailure candidate_ids must be non-empty strings")
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("FormalMetadataFailure candidate_ids must be unique")
        self.reason = reason
        self.event_id = event_id
        self.candidate_ids = candidate_ids
        super().__init__(f"formal metadata failure: {reason.value}")


@dataclass(frozen=True, slots=True)
class FormalMetadataExclusion:
    """One event excluded for legal event-level data insufficiency (RC-5)."""

    event_id: str
    reason: FormalMetadataFailureReason
    candidate_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        reason = FormalMetadataFailureReason(self.reason)
        if reason not in EVENT_LEVEL_METADATA_REASONS:
            raise ValueError("only event-level data insufficiency can exclude an event")
        object.__setattr__(self, "reason", reason)
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("FormalMetadataExclusion requires event_id")
        object.__setattr__(self, "candidate_ids", tuple(self.candidate_ids))


@dataclass(frozen=True, slots=True)
class FormalMetadataProjection:
    """Ordered projected metadata plus disclosed event-level exclusions."""

    metadata: tuple[FormalReportMetadata, ...]
    exclusions: tuple[FormalMetadataExclusion, ...] = ()


class ReportService:
    """Sole mechanical owner of metadata projection and final assembly."""

    def __init__(
        self,
        *,
        formal_region_ids: frozenset[str] | None = None,
        blocklist: SourceBlocklist | None = None,
    ) -> None:
        # RC-94 (section A.75): the local source blocklist; None reads the one
        # file beside source_blocklist.py.
        if blocklist is not None and not isinstance(blocklist, SourceBlocklist):
            raise TypeError("ReportService blocklist must be a SourceBlocklist")
        self._blocklist = source_blocklist() if blocklist is None else blocklist
        # RC-28: the designated regions (RegionRegistry.formal_region_ids).
        # Production always supplies them; None leaves region eligibility
        # unchecked for isolated projection fixtures only.
        if formal_region_ids is not None:
            regions = frozenset(formal_region_ids)
            if not regions or any(not isinstance(region, str) or not region.strip() for region in regions):
                raise ValueError("formal_region_ids must be non-empty region codes")
            formal_region_ids = regions
        self._formal_region_ids = formal_region_ids

    @property
    def formal_region_ids(self) -> frozenset[str] | None:
        return self._formal_region_ids

    def project_formal_metadata(
        self,
        ordered_results: tuple[ReportWorkflowResult, ...],
    ) -> tuple[FormalReportMetadata, ...]:
        """Project the authoritative Ordering output without changing it.

        Strict seam: any exclusion is raised as ``FormalMetadataFailure``.
        The formal application uses ``project_formal_metadata_population``.
        """

        projection = self.project_formal_metadata_population(ordered_results)
        if projection.exclusions:
            exclusion = projection.exclusions[0]
            raise FormalMetadataFailure(
                exclusion.reason,
                event_id=exclusion.event_id,
                candidate_ids=exclusion.candidate_ids,
            )
        return projection.metadata

    def project_formal_metadata_population(
        self,
        ordered_results: tuple[ReportWorkflowResult, ...],
    ) -> FormalMetadataProjection:
        """Project metadata; isolate event-level data insufficiency (RC-5).

        Invariant breaches (structural inconsistency, invalid canonical member,
        date, or source) still raise and abort the formal run.
        """

        if not isinstance(ordered_results, tuple):
            raise FormalMetadataFailure(FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY)
        if not ordered_results:
            return FormalMetadataProjection(())

        seen_event_ids: set[str] = set()
        projected: list[FormalReportMetadata] = []
        exclusions: list[FormalMetadataExclusion] = []
        for result in ordered_results:
            if not isinstance(result, ReportWorkflowResult):
                raise FormalMetadataFailure(FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY)
            event_id = result.event_group.event_id
            if event_id in seen_event_ids:
                raise FormalMetadataFailure(
                    FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                    event_id=event_id,
                )
            seen_event_ids.add(event_id)
            if not result.downstream_eligible:
                raise FormalMetadataFailure(
                    FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                    event_id=event_id,
                )
            try:
                projected.append(self._project_one(result))
            except FormalMetadataFailure as failure:
                if failure.reason not in EVENT_LEVEL_METADATA_REASONS:
                    raise
                exclusions.append(
                    FormalMetadataExclusion(failure.event_id or event_id, failure.reason, failure.candidate_ids)
                )
        return FormalMetadataProjection(tuple(projected), tuple(exclusions))

    def assemble_final_report(
        self,
        validation_result: Any,
        *,
        disclosure: ReportDisclosure | None = None,
        period: tuple[date, date] | None = None,
        link_safety: LinkSafetyResult | None = None,
    ) -> FinalReportArtifact:
        """Assemble only Validation-PASS prose with exact projected metadata.

        RC-93 (section A.74): with a CHECKED ``link_safety`` result, an event
        whose canonical source was flagged shows the first other member of its
        Event Group (member order) whose own usable source was not flagged; with
        none it is left out of the artifact, without any reader-facing note. An
        UNCHECKED result changes nothing (fail open). RC-94 (section A.75): a
        source whose host is on the local blocklist is treated the same way,
        whatever the Safe Browsing status.

        ``ValidationResult`` is imported lazily by callers to keep this owner
        independent from the Validator module.  The method accepts its typed
        public shape (``passed`` containing ``ValidatedReportEvent`` values)
        and performs no semantic filtering or metadata derivation.
        """

        passed = getattr(validation_result, "passed", None)
        if passed is None or not isinstance(passed, tuple):
            raise TypeError("ReportService assembly requires a ValidationResult")
        if link_safety is not None and not isinstance(link_safety, LinkSafetyResult):
            raise TypeError("ReportService link_safety must be a LinkSafetyResult")
        assembled: list[FinalReportBlock] = []
        link_safety_actions: list[LinkSafetyAction] = []
        for item in passed:
            result = getattr(item, "result", None)
            metadata = getattr(item, "metadata", None)
            block = getattr(item, "block", None)
            if not isinstance(result, ReportWorkflowResult):
                raise TypeError("Validation-PASS item result is invalid")
            if not isinstance(metadata, FormalReportMetadata):
                raise TypeError("Validation-PASS item metadata is invalid")
            event_id = result.event_group.event_id
            if metadata.event_id != event_id:
                raise FormalMetadataFailure(
                    FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                    event_id=event_id,
                )
            if any(not isinstance(getattr(block, name, None), str) or not getattr(block, name).strip() for name in ("headline", "factual_summary", "taipei_insight")):
                raise ValueError("Validation-PASS item prose is incomplete")
            if self._exclusion_reasons(metadata.source_url, link_safety):
                metadata, action = self._apply_source_exclusion(result, metadata, link_safety)
                link_safety_actions.append(action)
                if metadata is None:
                    continue
            assembled.append(
                FinalReportBlock(
                    metadata=metadata,
                    headline=block.headline,
                    factual_summary=block.factual_summary,
                    taipei_insight=block.taipei_insight,
                )
            )

        # RC-41: sections follow the fixed formal-report section contract,
        # keyed by the Classifier's canonical CategoryId; empty sections are
        # omitted. Each section keeps the stable Ordering subsequence
        # (contract section R), so the artifact's event order is the sectioned
        # order, not the raw Ordering order whenever categories interleave.
        events_by_category: dict[CategoryId, list[FinalReportBlock]] = {}
        for event in assembled:
            category_id = _CATEGORY_ID_BY_LABEL.get(event.category)
            if category_id is None:
                self._fail(FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY, event.event_id)
            events_by_category.setdefault(category_id, []).append(event)
        sections = tuple(
            FinalReportSection(title, tuple(events_by_category[category_id]))
            for category_id, title in FORMAL_REPORT_SECTIONS
            if category_id in events_by_category
        )
        events = tuple(event for section in sections for event in section.events)
        disclosure = disclosure if disclosure is not None else ReportDisclosure()
        if not isinstance(disclosure, ReportDisclosure):
            raise TypeError("ReportService disclosure must be a ReportDisclosure")
        if period is not None and (
            len(period) != 2
            or not all(isinstance(value, date) for value in period)
            or period[0] > period[1]
        ):
            raise ValueError("ReportService period must be an ordered (start, end) date pair")
        content = self._render_final_content(events, sections, disclosure, period)
        identity_payload: dict[str, Any] = {
            "period": None if period is None else [period[0].isoformat(), period[1].isoformat()],
            "disclosure": {
                "technical_gap_count": disclosure.technical_gap_count,
                "metadata_exclusion_count": disclosure.metadata_exclusion_count,
                "validation_failed_count": disclosure.validation_failed_count,
                "event_identity_gap_count": disclosure.event_identity_gap_count,
                "region_not_established_count": disclosure.region_not_established_count,
            },
            "events": [
                {
                    "event_id": event.event_id,
                    "metadata": {
                        "display_date": event.display_date,
                        "country": event.country,
                        "country_basis": event.metadata.country_basis.value,
                        "transit_system_name": event.transit_system_name,
                        "transit_system_basis": event.metadata.transit_system_basis.value,
                        "location": event.location,
                        "category": event.category,
                        "em_system_labels": list(event.em_system_labels),
                        "source_display": event.source_display,
                        "source_url": event.source_url,
                    },
                    "headline": event.headline,
                    "factual_summary": event.factual_summary,
                    "taipei_insight": event.taipei_insight,
                }
                for event in events
            ],
        }
        if link_safety is not None:
            # RC-93: the footer depends on the status, so the identity does too.
            identity_payload["link_safety_status"] = link_safety.status.value
        digest = hashlib.sha256(
            json.dumps(identity_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return FinalReportArtifact(
            report_id=f"weekly-report-{digest[:16]}",
            artifact_id=f"formal-report-{digest}",
            artifact_version="v1",
            events=events,
            sections=sections,
            content=content,
            disclosure=disclosure,
            period_start=None if period is None else period[0],
            period_end=None if period is None else period[1],
            link_safety_status=None if link_safety is None else link_safety.status,
            link_safety_actions=tuple(link_safety_actions),
        )

    @staticmethod
    def link_safety_source_urls(validation_result: Any) -> tuple[str, ...]:
        """RC-93: every usable source URL the assembly may display, deduplicated in order.

        For each Validation-PASS event, its projected canonical source first,
        then each other member's own usable source (member order), so a flagged
        canonical source can be replaced only by a URL checked in the same query.
        """

        urls: dict[str, None] = {}
        for item in getattr(validation_result, "passed", None) or ():
            metadata = getattr(item, "metadata", None)
            if isinstance(metadata, FormalReportMetadata):
                urls.setdefault(metadata.source_url)
            result = getattr(item, "result", None)
            for record in getattr(result, "member_records", None) or ():
                if isinstance(record, EventIdentityRecord) and source_display_for(record) is not None:
                    urls.setdefault(record.evidence.canonical_source_url)
        return tuple(urls)

    def _exclusion_reasons(
        self, url: str, link_safety: LinkSafetyResult | None
    ) -> tuple[SourceExclusionReason, ...]:
        reasons = []
        if link_safety is not None and link_safety.is_flagged(url):
            reasons.append(SourceExclusionReason.SAFE_BROWSING)
        if self._blocklist.is_blocked(url):
            reasons.append(SourceExclusionReason.LOCAL_BLOCKLIST)
        return tuple(reasons)

    def _apply_source_exclusion(
        self,
        result: ReportWorkflowResult,
        metadata: FormalReportMetadata,
        link_safety: LinkSafetyResult | None,
    ) -> tuple[FormalReportMetadata | None, LinkSafetyAction]:
        """RC-93/RC-94: show the first other member (member order) whose usable
        source is neither blocklisted nor, under a CHECKED result, unchecked or
        flagged; with none, leave the event out without a reader-facing note."""

        excluded_url = metadata.source_url
        reasons = self._exclusion_reasons(excluded_url, link_safety)
        threat_types = (
            tuple(link_safety.flagged[excluded_url]) if SourceExclusionReason.SAFE_BROWSING in reasons else ()
        )
        canonical_id = result.event_group.canonical_candidate_id
        for record in result.member_records:
            if record.candidate.candidate_id == canonical_id:
                continue
            display = source_display_for(record)
            url = record.evidence.canonical_source_url
            if display is None or self._blocklist.is_blocked(url):
                continue
            # Under a CHECKED result, only a URL checked in this same query and
            # not flagged; an UNCHECKED result is fail open (RC-93).
            if link_safety is not None and link_safety.checked and (
                url not in link_safety.checked_urls or link_safety.is_flagged(url)
            ):
                continue
            return (
                replace(metadata, source_url=url, source_display=display),
                LinkSafetyAction(
                    metadata.event_id,
                    LinkSafetyActionKind.SUBSTITUTED,
                    excluded_url,
                    threat_types,
                    replacement_candidate_id=record.candidate.candidate_id,
                    replacement_url=url,
                    reasons=reasons,
                ),
            )
        return None, LinkSafetyAction(
            metadata.event_id, LinkSafetyActionKind.REMOVED, excluded_url, threat_types, reasons=reasons
        )

    def assemble(self, validation_result: Any) -> FinalReportArtifact:
        """Short alias for the final assembly seam."""

        return self.assemble_final_report(validation_result)

    def assemble_report(self, validation_result: Any) -> FinalReportArtifact:
        """Compatibility name for callers describing the artifact as a report."""

        return self.assemble_final_report(validation_result)

    @staticmethod
    def _render_disclosure(disclosure: ReportDisclosure) -> list[str]:
        notes: list[str] = []
        if disclosure.technical_gap_count:
            notes.append(
                f"本期有 {disclosure.technical_gap_count} 則候選或事件因技術問題未完成處理，未列入本報告。"
            )
        if disclosure.event_identity_gap_count:
            notes.append("本期跨來源同事件合併有部分因技術問題未完成，本報告可能含重複報導的事件。")
        if disclosure.metadata_exclusion_count:
            notes.append(
                f"本期有 {disclosure.metadata_exclusion_count} 則事件因來源記載之國家／地區互相衝突，未列入本報告。"
            )
        if disclosure.region_not_established_count:
            notes.append(
                f"本期有 {disclosure.region_not_established_count} 則事件因來源未能確認所在國家／地區，未列入本報告。"
            )
        if disclosure.validation_failed_count:
            notes.append(
                f"本期有 {disclosure.validation_failed_count} 則事件未通過內容驗證，未列入本報告。"
            )
        return notes

    @staticmethod
    def _render_final_content(
        events: tuple[FinalReportBlock, ...],
        sections: tuple[FinalReportSection, ...],
        disclosure: ReportDisclosure | None = None,
        period: tuple[date, date] | None = None,
    ) -> str:
        notes = ReportService._render_disclosure(disclosure or ReportDisclosure())
        if not events:
            if not notes:
                return "本期無符合正式報導條件之事件。"
            return "\n".join(["本期正式報告無事件。", "", "執行說明：", *notes]) + "\n"
        lines = ["捷運技術週報"]
        if period is not None:
            lines.append(f"報告期間：{period[0].isoformat()}～{period[1].isoformat()}")
        lines.append("")
        for section in sections:
            lines.extend((f"【{section.category}】", ""))
            for event in section.events:
                lines.extend(
                    (
                        f"{event.headline}",
                        f"日期：{event.display_date}",
                        f"國家／地區：{event.country_display}",
                        f"運輸系統：{event.transit_system_display}",
                    )
                )
                if event.location:
                    lines.append(f"地點：{event.location}")
                if event.em_system_labels:
                    lines.append(f"相關系統：{'、'.join(event.em_system_labels)}")
                lines.extend(
                    (
                        f"事件摘要：{event.factual_summary}",
                        f"臺北捷運局啟示：{event.taipei_insight}",
                        f"來源：{source_link(event)}",
                        "",
                    )
                )
        if notes:
            lines.extend(("執行說明：", *notes))
        return "\n".join(lines).rstrip() + "\n"

    def _project_one(self, result: ReportWorkflowResult) -> FormalReportMetadata:
        event_group = result.event_group
        event_id = event_group.event_id
        records = result.member_records
        if not isinstance(event_group, EventGroup) or not isinstance(records, tuple):
            self._fail(FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY, event_id)
        if any(not isinstance(record, EventIdentityRecord) for record in records):
            self._fail(FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY, event_id)

        member_ids = tuple(record.candidate.candidate_id for record in records)
        if member_ids != event_group.member_candidate_ids:
            self._fail(
                FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                event_id,
                member_ids,
            )
        canonical_members = tuple(
            record
            for record in records
            if record.candidate.candidate_id == event_group.canonical_candidate_id
        )
        if len(canonical_members) != 1:
            self._fail(
                FormalMetadataFailureReason.INVALID_CANONICAL_MEMBER,
                event_id,
                member_ids,
            )
        canonical_member = canonical_members[0]

        self._validate_upstream_result(result)
        country, country_basis, region_id = self._resolve_country(event_id, records)
        reportability_result = result.reportability_result
        monitored_update = reportability_result is not None and reportability_result.monitored_standard is not None
        if self._formal_region_ids is not None and not monitored_update:
            # RC-28: a formal event must be established, from its members'
            # Evidence, to lie in a designated region. Search market,
            # publisher, URL and model knowledge are never used.
            # RC-59 (section A.43): the one exception is an event Reportability
            # reported as a monitored-standard update: a standard has no event
            # location, so the region rule does not apply to it.
            if region_id is None:
                self._fail(FormalMetadataFailureReason.REGION_NOT_ESTABLISHED, event_id, member_ids)
            if region_id not in self._formal_region_ids:
                self._fail(FormalMetadataFailureReason.NON_DESIGNATED_REGION, event_id, member_ids)
        transit_system_name, transit_system_basis, system_diagnostics = self._resolve_transit_system(
            event_id, records, canonical_member.candidate.candidate_id)
        location, diagnostics = self._resolve_location(event_id, records)
        diagnostics = diagnostics + system_diagnostics

        controlling_date = canonical_member.temporal.controlling_calendar_date
        if canonical_member.temporal.date_valid is not True or type(controlling_date) is not date:
            self._fail(FormalMetadataFailureReason.INVALID_CANONICAL_DATE, event_id, (canonical_member.candidate.candidate_id,))
        display_date = controlling_date.isoformat()

        source_url = canonical_member.evidence.canonical_source_url
        source_display = self._source_display(event_id, canonical_member)

        category_result = result.category_result
        if (
            category_result.category_state is not CategoryState.CATEGORY_ASSIGNED
            or category_result.event_id != event_id
            or not isinstance(category_result.primary_category, str)
            or not category_result.primary_category.strip()
        ):
            self._fail(FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY, event_id)
        taxonomy_result = result.taxonomy_result
        if (
            taxonomy_result.taxonomy_state is not TaxonomyState.TAXONOMY_EVALUATED
            or taxonomy_result.event_id != event_id
            or any(not isinstance(system, EMSystemId) for system in taxonomy_result.systems)
        ):
            self._fail(FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY, event_id)
        em_system_labels = tuple(system.display_label for system in taxonomy_result.systems)

        return FormalReportMetadata(
            event_id=event_id,
            display_date=display_date,
            country=country,
            transit_system_name=transit_system_name,
            location=location,
            category=category_result.primary_category,
            em_system_labels=em_system_labels,
            source_display=source_display,
            source_url=source_url,
            diagnostics=diagnostics,
            country_basis=country_basis,
            transit_system_basis=transit_system_basis,
        )

    @staticmethod
    def _resolve_country(
        event_id: str,
        records: tuple[EventIdentityRecord, ...],
    ) -> tuple[str | None, FormalMetadataBasis, str | None]:
        """Project EvidenceService's region resolution across event members.

        Agreeing established regions are displayed; disagreement is a recorded
        conflict that excludes the event; nothing is chosen. Returns the
        display name, its basis and the established region code (or None).
        """

        established: list[tuple[str, Any]] = []
        all_not_stated = True
        for record in records:
            facts = record.evidence.identity_facts
            resolution = getattr(facts, "region_resolution", None) if facts is not None else None
            if resolution is None or resolution.basis is not RegionResolutionBasis.NOT_STATED:
                all_not_stated = False
            if resolution is not None and resolution.established:
                established.append((record.candidate.candidate_id, resolution))
        regions = {resolution.region_id for _, resolution in established}
        if len(regions) > 1:
            raise FormalMetadataFailure(
                FormalMetadataFailureReason.CONFLICTING_COUNTRY,
                event_id=event_id,
                candidate_ids=tuple(candidate_id for candidate_id, _ in established),
            )
        if regions:
            resolution = established[0][1]
            basis = (
                FormalMetadataBasis.SOURCE_STATED
                if any(item.basis is RegionResolutionBasis.SOURCE_STATED for _, item in established)
                else FormalMetadataBasis.REFERENCE_MAPPED
            )
            return resolution.display_name, basis, resolution.region_id
        return None, FormalMetadataBasis.NOT_STATED if all_not_stated else FormalMetadataBasis.UNRESOLVED, None

    @staticmethod
    def _resolve_transit_system(
        event_id: str,
        records: tuple[EventIdentityRecord, ...],
        canonical_candidate_id: str,
    ) -> tuple[str | None, FormalMetadataBasis, tuple[FormalMetadataDiagnostic, ...]]:
        populated: list[tuple[str, str]] = []
        all_not_stated = True
        for record in records:
            facts = record.evidence.identity_facts
            if facts is None or "transit_system_name" in facts.unresolved_metadata_fields:
                all_not_stated = False
            value = getattr(facts, "transit_system_name", None) if facts is not None else None
            if isinstance(value, str) and value.strip():
                populated.append((record.candidate.candidate_id, value))
        distinct = list(dict.fromkeys(value for _, value in populated))
        if len(distinct) == 1:
            return distinct[0], FormalMetadataBasis.SOURCE_STATED, ()
        if len(distinct) > 1:
            diagnostic = FormalMetadataDiagnostic(
                event_id=event_id,
                field_name="transit_system_name",
                reason=FormalMetadataDiagnosticReason.CONFLICTING_OPTIONAL_TRANSIT_SYSTEM,
                candidate_ids=tuple(candidate_id for candidate_id, _ in populated),
            )
            # RC-20: members name the system differently (often in different
            # languages); the canonical member's own supported value matches
            # the source the report cites. The disagreement stays diagnosed.
            canonical = dict(populated).get(canonical_candidate_id)
            if canonical is not None:
                return canonical, FormalMetadataBasis.SOURCE_STATED, (diagnostic,)
            return None, FormalMetadataBasis.UNRESOLVED, (diagnostic,)
        return None, (FormalMetadataBasis.NOT_STATED if all_not_stated else FormalMetadataBasis.UNRESOLVED), ()

    @staticmethod
    def _validate_upstream_result(result: ReportWorkflowResult) -> None:
        event_id = result.event_group.event_id
        reportability = result.reportability_result
        if (
            reportability is None
            or reportability.event_id != event_id
            or reportability.reportability_state is not ReportabilityState.REPORTABLE
        ):
            raise FormalMetadataFailure(
                FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                event_id=event_id,
            )
        if result.category_result.event_id != event_id or result.taxonomy_result.event_id != event_id:
            raise FormalMetadataFailure(
                FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                event_id=event_id,
            )
        if (
            result.category_result.category_state is not CategoryState.CATEGORY_ASSIGNED
            or result.taxonomy_result.taxonomy_state is not TaxonomyState.TAXONOMY_EVALUATED
        ):
            raise FormalMetadataFailure(
                FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                event_id=event_id,
            )
        for record in result.member_records:
            if (
                record.evidence.state is not EvidenceState.READY
                or record.scope.state is not ScopeState.IN_SCOPE
                or record.temporal.date_valid is not True
            ):
                raise FormalMetadataFailure(
                    FormalMetadataFailureReason.STRUCTURAL_INCONSISTENCY,
                    event_id=event_id,
                    candidate_ids=(record.candidate.candidate_id,),
                )

    @staticmethod
    def _resolve_location(
        event_id: str,
        records: tuple[EventIdentityRecord, ...],
    ) -> tuple[str | None, tuple[FormalMetadataDiagnostic, ...]]:
        populated: list[tuple[str, str]] = []
        for record in records:
            facts = record.evidence.identity_facts
            value = getattr(facts, "location", None) if facts is not None else None
            if isinstance(value, str) and value.strip():
                populated.append((record.candidate.candidate_id, value))
        distinct: list[str] = []
        for _, value in populated:
            if value not in distinct:
                distinct.append(value)
        if len(distinct) <= 1:
            return (distinct[0] if distinct else None), ()
        return None, (
            FormalMetadataDiagnostic(
                event_id=event_id,
                field_name="location",
                reason=FormalMetadataDiagnosticReason.CONFLICTING_OPTIONAL_LOCATION,
                candidate_ids=tuple(candidate_id for candidate_id, _ in populated),
            ),
        )

    @staticmethod
    def _source_display(event_id: str, canonical_member: EventIdentityRecord) -> str:
        display = source_display_for(canonical_member)
        if display is None:
            raise FormalMetadataFailure(
                FormalMetadataFailureReason.INVALID_CANONICAL_SOURCE,
                event_id=event_id,
                candidate_ids=(canonical_member.candidate.candidate_id,),
            )
        return display

    @staticmethod
    def _fail(
        reason: FormalMetadataFailureReason,
        event_id: str,
        candidate_ids: tuple[str, ...] = (),
    ) -> None:
        raise FormalMetadataFailure(reason, event_id=event_id, candidate_ids=candidate_ids)


_SOURCE_NAME_LIMIT = 80

# RC-41 (contract section R, user-approved): the formal report's sections, in
# this fixed order, with their formal titles. Keyed by the Classifier's
# canonical CategoryId; the Category decision and its own label are unchanged.
# ReportService is the only owner; Markdown, PDF and email render the
# assembled FinalReportSection titles and never map categories themselves.
FORMAL_REPORT_SECTIONS: tuple[tuple[CategoryId, str], ...] = (
    # RC-94 (section A.75, user decision 2026-12-16): technology, procurement,
    # incidents, operations; the monitored-standards section stays last.
    (CategoryId.TECHNICAL_DEVELOPMENT, "技術新知"),
    (CategoryId.PROCUREMENT, "機電標案及採購動態"),
    (CategoryId.INCIDENT, "事故及安全事件"),
    (CategoryId.OPERATIONAL_CHANGE, "營運動態"),
    (CategoryId.NORMATIVE_CHANGE, "規範及標準動態"),
)
_CATEGORY_ID_BY_LABEL = {category_id.display_label: category_id for category_id in CategoryId}
# RC-94 (section A.75): the operations section title, for the email body's
# operations mode; the email renderer never maps categories itself.
OPERATIONS_SECTION_TITLE = dict(FORMAL_REPORT_SECTIONS)[CategoryId.OPERATIONAL_CHANGE]


def source_display_for(record: EventIdentityRecord) -> str | None:
    """The formal source label of a canonical member; None when its canonical URL is unusable.

    RC-31 (section R): the publisher display name declared with the discovery
    result, only when EvidenceService recorded that the resolved article
    belongs to that declared publisher origin (``publisher_origin_check =
    MATCH``) and the declared origin also corresponds to the canonical source
    host; otherwise the canonical hostname. This is the only derivation: the
    Validator calls it and every renderer uses the projected value.
    """

    source_url = record.evidence.canonical_source_url
    if not _valid_exact_http_url(source_url):
        return None
    parsed = None
    try:
        parsed = urlparse(source_url)
        hostname = parsed.hostname
        _ = parsed.port
    except (TypeError, ValueError):
        hostname = None
    if parsed is None or parsed.scheme.lower() not in {"http", "https"} or not hostname:
        return None
    candidate = record.candidate
    name = " ".join(str(candidate.publisher or "").split())
    if (
        name
        and len(name) <= _SOURCE_NAME_LIMIT
        and dict(record.evidence.provenance or {}).get("publisher_origin_check") == "MATCH"
        and same_publisher(candidate.publisher_url, source_url) is True
    ):
        return name
    return hostname.lower()


def source_link(event: FinalReportBlock) -> str:
    """RC-31: the source as one Markdown link, its label linking the canonical URL."""

    label = event.source_display.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
    url = event.source_url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")
    return f"[{label}]({url})"


# Descriptive aliases keep the single ReportService owner discoverable to
# callers that use either "artifact" or "assembly" terminology.
FinalReportEvent = FinalReportBlock
ReportAssembly = FinalReportArtifact
ReportAssemblyResult = FinalReportArtifact


__all__ = [
    "EVENT_LEVEL_METADATA_REASONS",
    "FormalMetadataBasis",
    "FormalMetadataExclusion",
    "FormalMetadataProjection",
    "ReportDisclosure",
    "FormalMetadataDiagnostic",
    "FormalMetadataDiagnosticReason",
    "FormalMetadataFailure",
    "FormalMetadataFailureReason",
    "FormalReportMetadata",
    "FinalReportBlock",
    "LinkSafetyAction",
    "LinkSafetyActionKind",
    "SourceExclusionReason",
    "FinalReportEvent",
    "FinalReportSection",
    "FinalReportArtifact",
    "ReportAssembly",
    "ReportAssemblyResult",
    "ReportService",
    "FORMAL_REPORT_SECTIONS",
    "OPERATIONS_SECTION_TITLE",
    "source_display_for",
    "source_link",
]
