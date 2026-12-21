"""Small immutable contracts for the V2 Evidence boundary."""

from __future__ import annotations

import re
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Literal, Mapping, Protocol, runtime_checkable

from .evidence_sentences import EvidenceSentence


class EvidenceState(StrEnum):
    """The only terminal states owned by EvidenceService."""

    READY = "EVIDENCE_READY"
    REJECTED = "EVIDENCE_REJECTED"


class CategoryState(StrEnum):
    """Classifier output state; NOT_EVALUATED means the owner was not invoked."""

    NOT_EVALUATED = "NOT_EVALUATED"
    CATEGORY_ASSIGNED = "CATEGORY_ASSIGNED"
    CATEGORY_UNRESOLVED = "CATEGORY_UNRESOLVED"


class CategoryId(StrEnum):
    """The canonical primary Category IDs locked by Architecture Contract §L."""

    TECHNICAL_DEVELOPMENT = "TECHNICAL_DEVELOPMENT"
    INCIDENT = "INCIDENT"
    OPERATIONAL_CHANGE = "OPERATIONAL_CHANGE"
    PROCUREMENT = "PROCUREMENT"
    NORMATIVE_CHANGE = "NORMATIVE_CHANGE"

    @property
    def display_label(self) -> str:
        return _CATEGORY_DISPLAY_LABELS[self]


_CATEGORY_DISPLAY_LABELS = MappingProxyType(
    {
        CategoryId.TECHNICAL_DEVELOPMENT: "技術新知",
        CategoryId.INCIDENT: "事故事件",
        CategoryId.OPERATIONAL_CHANGE: "營運動態",
        CategoryId.PROCUREMENT: "採購事件",
        CategoryId.NORMATIVE_CHANGE: "規範變動",
    }
)


class CategoryResolutionReason(StrEnum):
    """Why one Event Group did not receive a unique primary Category."""

    NO_CATEGORY_DEFINING_ACTION = "NO_CATEGORY_DEFINING_ACTION"
    RECOMMENDATION_WITHOUT_ADOPTED_ACTION = "RECOMMENDATION_WITHOUT_ADOPTED_ACTION"
    CONFLICTING_CATEGORY_DEFINING_CLAIMS = "CONFLICTING_CATEGORY_DEFINING_CLAIMS"
    NO_UNIQUE_PRINCIPAL_ACTION = "NO_UNIQUE_PRINCIPAL_ACTION"
    INSUFFICIENT_CATEGORY_EVIDENCE = "INSUFFICIENT_CATEGORY_EVIDENCE"
    SEMANTIC_HELPER_UNAVAILABLE = "SEMANTIC_HELPER_UNAVAILABLE"
    SEMANTIC_HELPER_FAILURE = "SEMANTIC_HELPER_FAILURE"
    SEMANTIC_HELPER_INVALID_RESPONSE = "SEMANTIC_HELPER_INVALID_RESPONSE"


# RC-92 (section A.73, user decision 2026-12-07): the only definition of the
# Category subtype format. Lowercase snake_case that may start with a letter or
# a digit (5g_passenger_coverage, 3d_track_scanning); the subtype is
# descriptive only and never changes the mapping. Classifier, the response
# schema and CategoryResult all use this pattern.
CATEGORY_SUBTYPE_PATTERN = r"[a-z0-9][a-z0-9_]{0,63}"


class EmSystem(StrEnum):
    """RC-94 (section A.75): the E&M system an event is about, named by the
    Category helper in the same call; NONE when it is about none of them.

    It is a fact of the Category result, not a Category and not the E&M
    Taxonomy (section M); only Reportability reads it, for operations events.
    """

    ROLLING_STOCK = "ROLLING_STOCK"
    SIGNALLING_TRAIN_CONTROL = "SIGNALLING_TRAIN_CONTROL"
    POWER_SUPPLY = "POWER_SUPPLY"
    COMMUNICATIONS = "COMMUNICATIONS"
    STATION_EM_EQUIPMENT = "STATION_EM_EQUIPMENT"
    FARE_TICKETING = "FARE_TICKETING"
    TRACK_SWITCHES = "TRACK_SWITCHES"
    AUTOMATION_CONTROL_CENTRE = "AUTOMATION_CONTROL_CENTRE"
    NEW_LINE_OPENING = "NEW_LINE_OPENING"
    NONE = "NONE"

    @property
    def display_label(self) -> str:
        return _EM_SYSTEM_DISPLAY_LABELS[self]


_EM_SYSTEM_DISPLAY_LABELS = MappingProxyType(
    {
        EmSystem.ROLLING_STOCK: "車輛",
        EmSystem.SIGNALLING_TRAIN_CONTROL: "號誌／列車控制",
        EmSystem.POWER_SUPPLY: "供電",
        EmSystem.COMMUNICATIONS: "通訊",
        EmSystem.STATION_EM_EQUIPMENT: "車站機電設備",
        EmSystem.FARE_TICKETING: "票證／收費系統",
        EmSystem.TRACK_SWITCHES: "軌道／道岔",
        EmSystem.AUTOMATION_CONTROL_CENTRE: "自動化／行控中心",
        EmSystem.NEW_LINE_OPENING: "新線或延伸段通車",
        EmSystem.NONE: "無",
    }
)


class CategoryPrincipalAction(StrEnum):
    """RC-80 (section A.61): the closed list the Category helper chooses from.

    The helper names the evidenced principal action; only the Classifier's
    fixed table (``classifier.PRINCIPAL_ACTION_CATEGORY``) turns it into a
    Category or a CATEGORY_UNRESOLVED reason.
    """

    TECHNOLOGY_TRIAL_OR_DEPLOYMENT = "TECHNOLOGY_TRIAL_OR_DEPLOYMENT"
    SERVICE_OPENING = "SERVICE_OPENING"
    # RC-84 (section A.65): an announced opening; its Category depends on the
    # announced date (Classifier.opening_announcement_category).
    SERVICE_OPENING_ANNOUNCEMENT = "SERVICE_OPENING_ANNOUNCEMENT"
    SERVICE_CHANGE = "SERVICE_CHANGE"
    TEMPORARY_EVENT_SERVICE = "TEMPORARY_EVENT_SERVICE"
    OPERATIONAL_DISPUTE = "OPERATIONAL_DISPUTE"
    OPERATIONAL_GOVERNANCE = "OPERATIONAL_GOVERNANCE"
    INCIDENT_OR_FAILURE = "INCIDENT_OR_FAILURE"
    # RC-86 (section A.67): an unplanned suspension or curtailment caused by a
    # failure maps to INCIDENT; SERVICE_CHANGE is planned or announced only.
    FAILURE_SERVICE_DISRUPTION = "FAILURE_SERVICE_DISRUPTION"
    # RC-86: an operator's inspection of all equipment of a whole line or network.
    NETWORK_EQUIPMENT_INSPECTION = "NETWORK_EQUIPMENT_INSPECTION"
    EXTERNAL_HAZARD_PRECAUTION = "EXTERNAL_HAZARD_PRECAUTION"
    FORMAL_PROCUREMENT_ACTION = "FORMAL_PROCUREMENT_ACTION"
    # RC-85 (section A.66): a supplier named as engaged to provide an E&M system.
    SUPPLIER_SYSTEM_ENGAGEMENT = "SUPPLIER_SYSTEM_ENGAGEMENT"
    # RC-86: a formal resolution authorising an E&M equipment procurement; its
    # Category depends on the stated amount and scope (Classifier).
    PROCUREMENT_AUTHORIZATION = "PROCUREMENT_AUTHORIZATION"
    # RC-86: a contract for something that is not urban rail (replacement buses).
    NON_RAIL_CONTRACT = "NON_RAIL_CONTRACT"
    # RC-86: sale, auction or scrapping of assets.
    ASSET_DISPOSAL = "ASSET_DISPOSAL"
    NORMATIVE_ACTION = "NORMATIVE_ACTION"
    # RC-91 (section A.72, user decisions 2026-12-07): passenger payment
    # services, carriers' passenger mobile coverage and technology agreements
    # without a pilot are operations, not technical development.
    PAYMENT_SERVICE = "PAYMENT_SERVICE"
    PASSENGER_MOBILE_COVERAGE = "PASSENGER_MOBILE_COVERAGE"
    TECHNOLOGY_COOPERATION_AGREEMENT = "TECHNOLOGY_COOPERATION_AGREEMENT"
    PRE_SERVICE_OR_ACCEPTANCE_TEST = "PRE_SERVICE_OR_ACCEPTANCE_TEST"
    PROJECT_STEP = "PROJECT_STEP"
    DRILL_OR_TRAINING = "DRILL_OR_TRAINING"
    NON_TRANSPORT_SERVICE = "NON_TRANSPORT_SERVICE"
    STATISTICS_RANKING_OR_AWARD = "STATISTICS_RANKING_OR_AWARD"
    STATEMENT_OR_COMMENTARY = "STATEMENT_OR_COMMENTARY"
    EVENT_OR_EXHIBITION = "EVENT_OR_EXHIBITION"
    RECOMMENDATION_WITHOUT_ADOPTION = "RECOMMENDATION_WITHOUT_ADOPTION"
    OTHER = "OTHER"


@dataclass(frozen=True, slots=True)
class IdentityMetadataSupport:
    """Exact source-content support for one formal identity metadata value."""

    field_name: Literal["country", "transit_system_name", "location"]
    start: int
    end: int

    def __post_init__(self) -> None:
        if not isinstance(self.field_name, str) or self.field_name not in {
            "country",
            "transit_system_name",
            "location",
        }:
            raise ValueError("unsupported metadata support field")
        if (
            isinstance(self.start, bool)
            or not isinstance(self.start, int)
            or isinstance(self.end, bool)
            or not isinstance(self.end, int)
        ):
            raise TypeError("metadata support offsets must be integers")
        if self.start < 0 or self.start >= self.end:
            raise ValueError("metadata support offsets must satisfy 0 <= start < end")


class RegionResolutionBasis(StrEnum):
    """How EvidenceService established, or failed to establish, a country/region.

    ``SOURCE_STATED``: a validated source value is a country/region name in the
    versioned geographic reference.  ``REFERENCE_MAPPED``: a validated source
    place or transit-system name maps to exactly one region in that reference.
    ``NOT_STATED``: the source supplied no geographic metadata.  ``UNRESOLVED``:
    values exist but are invalid, unrecognized, ambiguous, or conflicting.
    """

    SOURCE_STATED = "SOURCE_STATED"
    REFERENCE_MAPPED = "REFERENCE_MAPPED"
    NOT_STATED = "NOT_STATED"
    UNRESOLVED = "UNRESOLVED"


_ESTABLISHED_REGION_BASES = frozenset(
    {RegionResolutionBasis.SOURCE_STATED, RegionResolutionBasis.REFERENCE_MAPPED}
)


@dataclass(frozen=True, slots=True)
class RegionResolution:
    """EvidenceService-owned deterministic country/region resolution.

    An established resolution names the governed source field and its exact
    source value; that value keeps its own ``metadata_support`` spans.  An
    unestablished resolution carries no region, so "not stated" can never be
    stored as a country entity.
    """

    basis: RegionResolutionBasis
    region_id: str | None = None
    display_name: str | None = None
    source_field: Literal["country", "transit_system_name", "location"] | None = None
    source_value: str | None = None
    reference_version: str = ""
    diagnostic: str = ""
    # RC-88 (observation only): (field, value) pairs of metadata values the
    # geographic reference did not recognise, recorded by EvidenceService so
    # the reference can be extended later; never read by any decision.
    unrecognized_values: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        basis = RegionResolutionBasis(self.basis)
        object.__setattr__(self, "basis", basis)
        established = basis in _ESTABLISHED_REGION_BASES
        values = (self.region_id, self.display_name, self.source_field, self.source_value)
        if established:
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError("an established RegionResolution requires region and source provenance")
            if self.source_field not in {"country", "transit_system_name", "location"}:
                raise ValueError("RegionResolution source_field must be a governed metadata field")
            if not isinstance(self.reference_version, str) or not self.reference_version.strip():
                raise ValueError("an established RegionResolution requires a reference version")
        elif any(value is not None for value in values):
            raise ValueError("an unestablished RegionResolution cannot carry a region or source value")
        if not isinstance(self.diagnostic, str):
            raise TypeError("RegionResolution diagnostic must be a string")
        unrecognized = tuple(tuple(pair) for pair in self.unrecognized_values)
        if any(
            len(pair) != 2
            or pair[0] not in {"country", "transit_system_name", "location"}
            or not isinstance(pair[1], str)
            or not pair[1].strip()
            for pair in unrecognized
        ):
            raise ValueError("RegionResolution unrecognized_values must be (governed field, value) pairs")
        object.__setattr__(self, "unrecognized_values", unrecognized)

    @property
    def established(self) -> bool:
        return self.basis in _ESTABLISHED_REGION_BASES


def _coerce_metadata_support(
    value: object,
) -> tuple[IdentityMetadataSupport, ...]:
    if value is None:
        raise TypeError("metadata_support must be a sequence")
    if isinstance(value, (str, bytes, bytearray, Mapping)):
        raise TypeError("metadata_support must be a sequence")
    try:
        entries = tuple(value)  # type: ignore[arg-type]
    except TypeError as exc:
        raise TypeError("metadata_support must be a sequence") from exc
    output: list[IdentityMetadataSupport] = []
    for entry in entries:
        if isinstance(entry, IdentityMetadataSupport):
            output.append(entry)
        elif isinstance(entry, Mapping):
            if set(entry) != {"field_name", "start", "end"}:
                raise ValueError("metadata support mapping fields do not match schema")
            output.append(
                IdentityMetadataSupport(
                    field_name=entry["field_name"],
                    start=entry["start"],
                    end=entry["end"],
                )
            )
        else:
            raise TypeError("metadata_support must contain IdentityMetadataSupport values")
    return tuple(output)


@dataclass(frozen=True, slots=True)
class EventIdentityFacts:
    """Evidence-backed facts that may participate in event identity."""

    # Compatibility/debug corroboration only; Event Identity never treats
    # this field as proof of SAME_EVENT.
    event_key: str = ""
    action: str = ""
    lifecycle_step: str = ""
    subject: str = ""
    asset: str = ""
    project: str = ""
    package: str = ""
    location: str = ""
    occurrence_context: str = ""
    occurrence_date: str = ""
    non_identity_claims: Mapping[str, str] = field(default_factory=dict)
    evidence_references: tuple[str, ...] = ()
    country: str | None = None
    transit_system_name: str | None = None
    metadata_support: tuple[IdentityMetadataSupport, ...] = ()
    region_resolution: RegionResolution | None = None
    # Governed fields whose proposal was invalid, conflicting, or not a
    # specific value; absence of a field here and of its value means "not stated".
    unresolved_metadata_fields: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for field_name in ("country", "transit_system_name"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{field_name} must be a string or None")
        if self.region_resolution is not None and not isinstance(self.region_resolution, RegionResolution):
            raise TypeError("region_resolution must be a RegionResolution or None")
        unresolved = tuple(self.unresolved_metadata_fields)
        if any(item not in {"country", "transit_system_name", "location"} for item in unresolved):
            raise ValueError("unresolved_metadata_fields must name governed metadata fields")
        object.__setattr__(self, "unresolved_metadata_fields", tuple(dict.fromkeys(unresolved)))
        claims = {
            str(key): str(value)
            for key, value in dict(self.non_identity_claims).items()
            if str(value).strip()
        }
        object.__setattr__(self, "non_identity_claims", MappingProxyType(claims))
        object.__setattr__(
            self,
            "evidence_references",
            tuple(str(value) for value in self.evidence_references if str(value)),
        )
        object.__setattr__(self, "metadata_support", _coerce_metadata_support(self.metadata_support))

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "EventIdentityFacts":
        claims = value.get("non_identity_claims", {})
        references = value.get("evidence_references", ())
        support = value.get("metadata_support", ())
        return cls(
            event_key=str(value.get("event_key", "") or ""),
            action=str(value.get("action", "") or ""),
            lifecycle_step=str(value.get("lifecycle_step", "") or ""),
            subject=str(value.get("subject", "") or ""),
            asset=str(value.get("asset", "") or ""),
            project=str(value.get("project", "") or ""),
            package=str(value.get("package", "") or ""),
            location=str(value.get("location", "") or ""),
            occurrence_context=str(value.get("occurrence_context", "") or ""),
            occurrence_date=str(value.get("occurrence_date", "") or ""),
            non_identity_claims=claims if isinstance(claims, Mapping) else {},
            evidence_references=tuple(references or ()),
            country=value.get("country"),
            transit_system_name=value.get("transit_system_name"),
            metadata_support=support,
        )


def _validate_evidence_identity_metadata(
    substantive_content: str,
    facts: EventIdentityFacts | None,
    state: EvidenceState,
) -> None:
    if facts is None:
        return
    values = {
        "country": facts.country,
        "transit_system_name": facts.transit_system_name,
        "location": facts.location,
    }
    if state is EvidenceState.REJECTED:
        if (
            facts.country not in (None, "")
            or facts.transit_system_name not in (None, "")
            or facts.metadata_support
            or facts.region_resolution is not None
            or facts.unresolved_metadata_fields
        ):
            raise ValueError("EVIDENCE_REJECTED cannot expose formal identity metadata")
        return

    supported_fields: set[str] = set()
    content_length = len(substantive_content)
    for support in facts.metadata_support:
        value = values[support.field_name]
        if not isinstance(value, str) or not value:
            raise ValueError("metadata support requires a non-empty governed value")
        if support.end > content_length:
            raise ValueError("metadata support exceeds substantive_content")
        slice_value = substantive_content[support.start : support.end]
        if not slice_value.strip():
            raise ValueError("metadata support must refer to nonblank content")
        if value not in slice_value:
            raise ValueError("metadata support does not contain its governed value")
        supported_fields.add(support.field_name)
    for field_name, value in values.items():
        if value not in (None, "") and field_name not in supported_fields:
            raise ValueError(f"{field_name} requires matching metadata support")
    resolution = facts.region_resolution
    if resolution is not None and resolution.established:
        if values.get(resolution.source_field) != resolution.source_value:
            raise ValueError("RegionResolution must name a supported source metadata value")


class EventIdentityRelation(StrEnum):
    """Advisory pair relation; UNCERTAIN never becomes a group state."""

    SAME_EVENT = "SAME_EVENT"
    DISTINCT_EVENT = "DISTINCT_EVENT"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True, slots=True)
class EventIdentityGroupingRecord:
    """One record as sent to the RC-15 grouping proposal (transport data only).

    ``record_id`` is the short Python-assigned reference the helper uses, so
    it never copies a candidate ID; ``sentences`` are the record's Evidence
    excerpt, the only citable material, numbered S1, S2, … within the request
    (RC-42); ``identity_facts`` is the identity-only projection (section K);
    ``source_sentence_ids`` are the RC-9 IDs of the same sentences, kept for
    observation only and never sent.
    """

    record_id: str
    candidate_id: str
    sentences: tuple["EvidenceSentence", ...]
    identity_facts: Mapping[str, str] = field(default_factory=dict)
    source_sentence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.record_id or not self.candidate_id or not self.sentences:
            raise ValueError("EventIdentityGroupingRecord requires record_id, candidate_id and sentences")
        object.__setattr__(self, "sentences", tuple(self.sentences))
        object.__setattr__(
            self,
            "identity_facts",
            MappingProxyType({str(k): str(v) for k, v in dict(self.identity_facts).items() if str(v).strip()}),
        )

    def as_payload(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "evidence_sentences": [sentence.as_mapping() for sentence in self.sentences],
            "identity_facts": dict(self.identity_facts),
        }


@dataclass(frozen=True, slots=True)
class EventIdentityGroupingRequest:
    batch_id: str
    records: tuple[EventIdentityGroupingRecord, ...]
    # RC-25: a confirmation re-checks one proposed group and must place every
    # supplied record exactly once (a separated record as a one-record group).
    confirmation: bool = False

    def __post_init__(self) -> None:
        records = tuple(self.records)
        if not self.batch_id or len(records) < 2:
            raise ValueError("EventIdentityGroupingRequest requires batch_id and two or more records")
        if len({record.candidate_id for record in records}) != len(records) or len(
            {record.record_id for record in records}
        ) != len(records):
            raise ValueError("EventIdentityGroupingRequest record and candidate IDs must be unique")
        if type(self.confirmation) is not bool:
            raise TypeError("EventIdentityGroupingRequest confirmation must be bool")
        object.__setattr__(self, "records", records)

    def as_payload(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "confirmation": self.confirmation,
            "records": [record.as_payload() for record in self.records],
        }


@dataclass(frozen=True, slots=True)
class EventIdentityRecord:
    """One candidate after Evidence, Scope, and Temporal have run."""

    candidate: "CanonicalCandidate"
    evidence: "EvidenceResult"
    scope: "ScopeResult"
    temporal: "TemporalResult"

    def __post_init__(self) -> None:
        candidate_id = self.candidate.candidate_id
        if not candidate_id:
            raise ValueError("EventIdentityRecord requires candidate_id")
        for value in (self.evidence, self.scope, self.temporal):
            if value.candidate_id != candidate_id:
                raise ValueError("all upstream results must use the candidate_id")

    @property
    def identity_facts(self) -> EventIdentityFacts | None:
        return self.evidence.identity_facts


@dataclass(frozen=True, slots=True)
class EventIdentityBasis:
    candidate_id: str
    supported_fields: tuple[str, ...]
    evidence_references: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class UnresolvedClaim:
    claim_key: str
    candidate_values: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class EventGroup:
    """Immutable post-decision group; source bodies are never merged here."""

    event_id: str
    member_candidate_ids: tuple[str, ...]
    canonical_candidate_id: str
    identity_basis: tuple[EventIdentityBasis, ...]
    unresolved_claims: tuple[UnresolvedClaim, ...] = ()

    def __post_init__(self) -> None:
        if not self.event_id:
            raise ValueError("EventGroup requires event_id")
        if tuple(sorted(set(self.member_candidate_ids))) != self.member_candidate_ids:
            raise ValueError("member_candidate_ids must be unique and sorted")
        if not self.member_candidate_ids:
            raise ValueError("EventGroup requires at least one member")
        if self.canonical_candidate_id not in self.member_candidate_ids:
            raise ValueError("canonical_candidate_id must belong to the group")


@dataclass(frozen=True, slots=True)
class EventIdentityDiagnostic:
    candidate_ids: tuple[str, ...]
    reason: str
    detail: str = ""


@dataclass(frozen=True, slots=True)
class EventIdentityRun:
    groups: tuple[EventGroup, ...]
    diagnostics: tuple[EventIdentityDiagnostic, ...] = ()
    # RC-15: a grouping proposal that failed leaves its records unmerged;
    # these gaps never exclude a record.
    technical_gaps: tuple["TechnicalGap", ...] = ()
    # RC-32 (observation only): the sentence IDs each record was sent with in
    # the grouping request, and the excerpt limits used ("<sentences>x<chars>").
    proposal_excerpts: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    proposal_excerpt_limits: str = ""
    # Section A.34 (observation only): every helper exchange, IDs only, so the
    # run's grouping can be replayed offline (scripts/event_identity_replay.py).
    proposal_exchanges: tuple[Mapping[str, Any], ...] = ()


class RejectReason(StrEnum):
    """Reject vocabulary locked by the Architecture Contract."""

    URL_UNRESOLVED = "URL_UNRESOLVED"
    CONTENT_UNAVAILABLE = "CONTENT_UNAVAILABLE"
    SOURCE_PAGE_MISMATCH = "SOURCE_PAGE_MISMATCH"
    TITLE_ONLY = "TITLE_ONLY"
    INSUFFICIENT_SUBSTANCE = "INSUFFICIENT_SUBSTANCE"
    UNTRUSTWORTHY_SOURCE = "UNTRUSTWORTHY_SOURCE"


class ScopeState(StrEnum):
    """The only authoritative terminal outcomes owned by ScopeClassifier."""

    IN_SCOPE = "IN_SCOPE"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"


class ScopeDiagnostic(StrEnum):
    """Non-authoritative explanations for a Scope decision."""

    NONE = "NONE"
    EXCLUDED_TRANSPORT_MODE = "EXCLUDED_TRANSPORT_MODE"
    NON_URBAN_RAIL = "NON_URBAN_RAIL"
    SCOPE_NOT_ESTABLISHED = "SCOPE_NOT_ESTABLISHED"


class SourceDateKind(StrEnum):
    """Factual date concepts observed on an established source document."""

    ORIGINAL_PUBLICATION = "ORIGINAL_PUBLICATION"
    NOTICE_ISSUED = "NOTICE_ISSUED"
    NOTICE_PUBLISHED = "NOTICE_PUBLISHED"
    MODIFIED = "MODIFIED"
    EVENT_DATE = "EVENT_DATE"
    DEADLINE = "DEADLINE"
    OTHER = "OTHER"


@dataclass(frozen=True, slots=True)
class SourceDateFact:
    """Immutable source-associated date observation.

    This object records facts only. It does not identify the controlling date
    or decide report-period eligibility.
    """

    raw_date_value: str
    date_kind: SourceDateKind | str
    principal_document_association: str
    source_node_or_field_provenance: str
    explicit_timezone_or_offset: str | None = None

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "SourceDateFact":
        """Create a fact from the fixed Golden/source boundary shape."""

        return cls(
            raw_date_value=str(value.get("raw_date_value", "") or ""),
            date_kind=value.get("date_kind", ""),
            principal_document_association=str(
                value.get("principal_document_association", "") or ""
            ),
            source_node_or_field_provenance=str(
                value.get("source_node_or_field_provenance", "") or ""
            ),
            explicit_timezone_or_offset=value.get("explicit_timezone_or_offset"),
        )


class StandardLifecycleAction(StrEnum):
    """RC-58: the formal lifecycle change a monitored standard itself undergoes."""

    NEW_EDITION_OR_REVISION = "NEW_EDITION_OR_REVISION"
    AMENDMENT = "AMENDMENT"
    CORRIGENDUM = "CORRIGENDUM"
    WITHDRAWAL = "WITHDRAWAL"
    SUPERSESSION = "SUPERSESSION"
    DRAFT_OR_CONSULTATION = "DRAFT_OR_CONSULTATION"


@dataclass(frozen=True, slots=True)
class MonitoredCheckMonth:
    """RC-59: the calendar month a monthly monitored-standards check covers."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if type(self.start) is not date or type(self.end) is not date:
            raise TypeError("MonitoredCheckMonth requires calendar dates")
        if self.start.day != 1 or self.end < self.start or (self.end.year, self.end.month) != (self.start.year, self.start.month):
            raise ValueError("MonitoredCheckMonth must start on day 1 and end in the same month")
        following = date(self.end.year + (self.end.month == 12), self.end.month % 12 + 1, 1)
        if (following - self.end).days != 1:
            raise ValueError("MonitoredCheckMonth must end on the last day of its month")

    @property
    def label(self) -> str:
        return f"{self.start.year:04d}-{self.start.month:02d}"


@dataclass(frozen=True, slots=True)
class MonitoredStandardChange:
    """RC-59: a proven formal lifecycle change of a monitored standard (Scope basis)."""

    identifier: str
    lifecycle_action: StandardLifecycleAction
    sentence_ids: tuple[str, ...]
    check_month: MonitoredCheckMonth

    def __post_init__(self) -> None:
        if not isinstance(self.identifier, str) or not self.identifier.strip():
            raise ValueError("MonitoredStandardChange requires an identifier")
        object.__setattr__(self, "lifecycle_action", StandardLifecycleAction(self.lifecycle_action))
        ids = tuple(self.sentence_ids)
        if not ids or any(not isinstance(value, str) or not value for value in ids):
            raise ValueError("MonitoredStandardChange requires cited sentence IDs")
        object.__setattr__(self, "sentence_ids", ids)
        if not isinstance(self.check_month, MonitoredCheckMonth):
            raise TypeError("MonitoredStandardChange requires a MonitoredCheckMonth")


@dataclass(frozen=True, slots=True)
class ScopeResult:
    """Immutable authoritative result returned by ScopeClassifier."""

    candidate_id: str
    state: ScopeState
    diagnostic: ScopeDiagnostic = ScopeDiagnostic.NONE
    provenance: Mapping[str, Any] = field(default_factory=dict)
    # RC-59 (section A.43): set only when the Candidate is IN_SCOPE because it
    # is a proven formal lifecycle change of a monitored standard.
    monitored_standard: MonitoredStandardChange | None = None

    def __post_init__(self) -> None:
        if self.state not in {ScopeState.IN_SCOPE, ScopeState.OUT_OF_SCOPE}:
            raise ValueError("ScopeResult requires an authoritative ScopeState")
        if self.state is ScopeState.IN_SCOPE and self.diagnostic is not ScopeDiagnostic.NONE:
            raise ValueError("IN_SCOPE cannot carry an exclusion diagnostic")
        if self.monitored_standard is not None:
            if not isinstance(self.monitored_standard, MonitoredStandardChange):
                raise TypeError("monitored_standard must be a MonitoredStandardChange")
            if self.state is not ScopeState.IN_SCOPE:
                raise ValueError("only IN_SCOPE can carry a monitored-standard basis")


class TemporalDiagnostic(StrEnum):
    """Non-authoritative explanations for a Temporal decision."""

    NONE = "NONE"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    DATE_MISSING = "DATE_MISSING"
    DATE_UNPARSEABLE = "DATE_UNPARSEABLE"
    DATE_CONFLICT = "DATE_CONFLICT"
    DATE_PROVENANCE_INVALID = "DATE_PROVENANCE_INVALID"


@dataclass(frozen=True, slots=True)
class TemporalResult:
    """Immutable authoritative result returned by TemporalRule."""

    candidate_id: str
    date_valid: bool
    diagnostic: TemporalDiagnostic = TemporalDiagnostic.NONE
    controlling_calendar_date: date | None = None
    controlling_date_kind: SourceDateKind | None = None
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if type(self.date_valid) is not bool:
            raise TypeError("TemporalResult date_valid must be a bool")
        if self.date_valid and self.diagnostic is not TemporalDiagnostic.NONE:
            raise ValueError("DATE_VALID cannot carry a failure diagnostic")
        if not self.date_valid and self.diagnostic is TemporalDiagnostic.NONE:
            raise ValueError("Invalid date requires a Temporal diagnostic")


@dataclass(frozen=True, slots=True)
class CanonicalCandidate:
    """The minimum candidate input required before Evidence acquisition."""

    candidate_id: str
    title: str
    url: str
    publisher: str = ""
    published_at: str = ""
    discovery_intent: str = ""
    search_snippet: str = ""
    source_type: str = "web_source"
    publisher_url: str = ""

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "CanonicalCandidate":
        """Create a candidate without retaining unrelated upstream fields."""

        return cls(
            candidate_id=str(value.get("candidate_id", "")),
            title=str(value.get("title", "")),
            url=str(value.get("url", "")),
            publisher=str(value.get("publisher", "")),
            published_at=str(value.get("published_at", "")),
            discovery_intent=str(value.get("discovery_intent", "")),
            search_snippet=str(value.get("search_snippet", "")),
            source_type=str(value.get("source_type", "web_source")),
            publisher_url=str(value.get("publisher_url", "")),
        )


@dataclass(frozen=True, slots=True)
class FetchedSource:
    """Transport output consumed by EvidenceService.

    Transport reports what it obtained. It does not decide whether the
    content is authoritative evidence.
    """

    url: str
    content: str
    status_code: int = 200
    content_type: str = "text/html"
    redirect_chain: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class EvidenceResult:
    """Authoritative EvidenceService output."""

    candidate_id: str
    state: EvidenceState
    canonical_source_url: str = ""
    source_type: str = ""
    substantive_content: str = ""
    provenance: Mapping[str, Any] = field(default_factory=dict)
    reject_reason: RejectReason | None = None
    source_date_facts: tuple[SourceDateFact, ...] = ()
    identity_facts: EventIdentityFacts | None = None

    def __post_init__(self) -> None:
        facts: list[SourceDateFact] = []
        for fact in self.source_date_facts:
            if isinstance(fact, SourceDateFact):
                facts.append(fact)
            elif isinstance(fact, Mapping):
                facts.append(SourceDateFact.from_mapping(fact))
            else:
                raise TypeError("source_date_facts must contain SourceDateFact values")
        object.__setattr__(self, "source_date_facts", tuple(facts))
        if isinstance(self.identity_facts, Mapping):
            object.__setattr__(
                self,
                "identity_facts",
                EventIdentityFacts.from_mapping(self.identity_facts),
            )
        elif self.identity_facts is not None and not isinstance(
            self.identity_facts, EventIdentityFacts
        ):
            raise TypeError("identity_facts must contain EventIdentityFacts values")
        if self.state is EvidenceState.READY and self.reject_reason is not None:
            raise ValueError("EVIDENCE_READY cannot carry a reject reason")
        if self.state is EvidenceState.REJECTED and self.reject_reason is None:
            raise ValueError("EVIDENCE_REJECTED requires a reject reason")
        if self.state is EvidenceState.READY and not self.substantive_content.strip():
            raise ValueError("EVIDENCE_READY requires substantive_content")
        if self.state is EvidenceState.REJECTED and self.substantive_content:
            raise ValueError("Rejected evidence cannot expose authoritative content")
        _validate_evidence_identity_metadata(
            self.substantive_content,
            self.identity_facts,
            self.state,
        )


@dataclass(frozen=True, slots=True)
class CategoryResult:
    """Immutable authoritative Category outcome for one Event Group.

    Reportability and downstream workflow state intentionally do not belong
    to this result. An unresolved Category is terminal for the Event Group.
    """

    category_state: CategoryState
    event_id: str = ""
    primary_category_id: CategoryId | None = None
    primary_category: str | None = None
    subtype: str | None = None
    classification_reason: str | None = None
    category_resolution_reason: CategoryResolutionReason | None = None
    provenance: Mapping[str, Any] = field(default_factory=dict)
    # RC-94 (section A.75): the validated E&M system code; None when the helper
    # gave none or an invalid one, and when no Category was assigned. Only
    # Reportability reads it, for OPERATIONAL_CHANGE events.
    em_system: EmSystem | None = None

    def __post_init__(self) -> None:
        try:
            state = CategoryState(self.category_state)
        except ValueError as exc:
            raise ValueError("CategoryResult requires a valid CategoryState") from exc
        object.__setattr__(self, "category_state", state)

        if self.em_system is not None:
            try:
                object.__setattr__(self, "em_system", EmSystem(self.em_system))
            except ValueError as exc:
                raise ValueError("em_system is not a valid EmSystem") from exc

        category_id = self.primary_category_id
        if category_id is not None:
            try:
                category_id = CategoryId(category_id)
            except ValueError as exc:
                raise ValueError("primary_category_id is not a canonical CategoryId") from exc
            object.__setattr__(self, "primary_category_id", category_id)

        resolution_reason = self.category_resolution_reason
        if resolution_reason is not None:
            try:
                resolution_reason = CategoryResolutionReason(resolution_reason)
            except ValueError as exc:
                raise ValueError("category_resolution_reason is not a valid reason") from exc
            object.__setattr__(self, "category_resolution_reason", resolution_reason)

        if not isinstance(self.provenance, Mapping):
            raise TypeError("CategoryResult provenance must be a mapping")
        object.__setattr__(self, "provenance", MappingProxyType(dict(self.provenance)))

        if state is CategoryState.CATEGORY_ASSIGNED:
            if not self.event_id.strip():
                raise ValueError("CATEGORY_ASSIGNED requires event_id")
            if category_id is None:
                raise ValueError("CATEGORY_ASSIGNED requires primary_category_id")
            if self.primary_category != category_id.display_label:
                raise ValueError("primary_category must match the canonical display label")
            if self.subtype is not None and (
                not isinstance(self.subtype, str)
                or not re.fullmatch(CATEGORY_SUBTYPE_PATTERN, self.subtype)
            ):
                raise ValueError(
                    "CATEGORY_ASSIGNED subtype must be snake_case when present"
                )
            if self.classification_reason != f"PRINCIPAL_ACTION_{category_id.value}":
                raise ValueError("classification_reason must identify the principal action")
            if resolution_reason is not None:
                raise ValueError("CATEGORY_ASSIGNED cannot carry a resolution reason")
        elif state is CategoryState.CATEGORY_UNRESOLVED:
            if not self.event_id.strip():
                raise ValueError("CATEGORY_UNRESOLVED requires event_id")
            if any(
                value is not None
                for value in (
                    category_id,
                    self.primary_category,
                    self.subtype,
                    self.em_system,
                )
            ):
                raise ValueError("CATEGORY_UNRESOLVED cannot expose an assigned Category")
            if self.classification_reason != CategoryState.CATEGORY_UNRESOLVED.value:
                raise ValueError("CATEGORY_UNRESOLVED requires its terminal classification reason")
            if resolution_reason is None:
                raise ValueError("CATEGORY_UNRESOLVED requires a meaningful reason")
        else:
            if any(
                value is not None
                for value in (
                    category_id,
                    self.primary_category,
                    self.subtype,
                    self.classification_reason,
                    resolution_reason,
                    self.em_system,
                )
            ):
                raise ValueError("NOT_EVALUATED cannot carry a Classifier decision")

    @classmethod
    def not_evaluated(
        cls,
        *,
        event_id: str = "",
        provenance: Mapping[str, Any] | None = None,
    ) -> "CategoryResult":
        """Represent an upstream stop without claiming a Classifier decision."""

        return cls(
            category_state=CategoryState.NOT_EVALUATED,
            event_id=event_id,
            provenance=provenance or {},
        )

    def as_mapping(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "category_state": self.category_state.value,
            "primary_category_id": (
                self.primary_category_id.value if self.primary_category_id else None
            ),
            "primary_category": self.primary_category,
            "subtype": self.subtype,
            "classification_reason": self.classification_reason,
            "category_resolution_reason": (
                self.category_resolution_reason.value
                if self.category_resolution_reason
                else None
            ),
            "provenance": dict(self.provenance),
        }


class EMSystemId(StrEnum):
    """Canonical machine IDs owned by the E&M Taxonomy stage."""

    ROLLING_STOCK = "ROLLING_STOCK"
    SIGNALLING = "SIGNALLING"
    POWER_SUPPLY = "POWER_SUPPLY"
    COMMUNICATIONS = "COMMUNICATIONS"
    AUTOMATIC_FARE_COLLECTION = "AUTOMATIC_FARE_COLLECTION"
    DEPOT_MAINTENANCE_EQUIPMENT = "DEPOT_MAINTENANCE_EQUIPMENT"
    PLATFORM_SCREEN_DOORS = "PLATFORM_SCREEN_DOORS"

    @property
    def display_label(self) -> str:
        return EM_SYSTEM_DISPLAY_LABELS[self]


# Mapping insertion order is the one canonical serialization order.  Consumers
# must derive their ordered IDs from this mapping rather than maintain another
# system registry or label list.
EM_SYSTEM_DISPLAY_LABELS = MappingProxyType(
    {
        EMSystemId.ROLLING_STOCK: "電聯車",
        EMSystemId.SIGNALLING: "號誌",
        EMSystemId.POWER_SUPPLY: "供電",
        EMSystemId.COMMUNICATIONS: "通訊",
        EMSystemId.AUTOMATIC_FARE_COLLECTION: "自動收費",
        EMSystemId.DEPOT_MAINTENANCE_EQUIPMENT: "機廠維修設備",
        EMSystemId.PLATFORM_SCREEN_DOORS: "月臺門",
    }
)


def canonical_em_system_ids() -> tuple[EMSystemId, ...]:
    """Return the canonical machine-ID order from the sole registry."""

    return tuple(EM_SYSTEM_DISPLAY_LABELS)


class TaxonomyState(StrEnum):
    """Terminal state vocabulary owned by the E&M Taxonomy stage."""

    TAXONOMY_EVALUATED = "TAXONOMY_EVALUATED"
    TAXONOMY_UNRESOLVED = "TAXONOMY_UNRESOLVED"
    NOT_EVALUATED = "NOT_EVALUATED"


class TaxonomyResolutionReason(StrEnum):
    """Why an executed taxonomy stage could not reach a reliable result."""

    INSUFFICIENT_SYSTEM_EVIDENCE = "INSUFFICIENT_SYSTEM_EVIDENCE"
    CONFLICTING_SYSTEM_EVIDENCE = "CONFLICTING_SYSTEM_EVIDENCE"


@dataclass(frozen=True, slots=True)
class TaxonomySupportSpan:
    """An exact source-preserving evidence span for one canonical E&M system.

    It may support a finalized assignment or participate in unresolved or
    conflicting provenance; the span itself does not establish assignment.
    Source content is intentionally not copied into this contract object.
    """

    system_id: EMSystemId
    candidate_id: str
    start: int
    end: int

    def __post_init__(self) -> None:
        try:
            system_id = EMSystemId(self.system_id)
        except ValueError as exc:
            raise ValueError("TaxonomySupportSpan requires a canonical EMSystemId") from exc
        object.__setattr__(self, "system_id", system_id)

        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise ValueError("TaxonomySupportSpan requires candidate_id")
        if isinstance(self.start, bool) or not isinstance(self.start, int):
            raise TypeError("TaxonomySupportSpan start must be an integer")
        if isinstance(self.end, bool) or not isinstance(self.end, int):
            raise TypeError("TaxonomySupportSpan end must be an integer")
        if self.start < 0 or self.end <= self.start:
            raise ValueError("TaxonomySupportSpan requires a non-empty [start, end) span")


@dataclass(frozen=True, slots=True)
class TaxonomyInsufficientEvidenceProvenance:
    """Non-authoritative diagnostic provenance for insufficient evidence."""

    member_candidate_ids: tuple[str, ...]
    diagnostic: str

    def __post_init__(self) -> None:
        try:
            member_candidate_ids = tuple(self.member_candidate_ids)
        except TypeError as exc:
            raise TypeError("member_candidate_ids must be iterable") from exc
        if not member_candidate_ids or any(
            not isinstance(candidate_id, str) or not candidate_id.strip()
            for candidate_id in member_candidate_ids
        ):
            raise ValueError("insufficient evidence provenance requires member candidate IDs")
        object.__setattr__(self, "member_candidate_ids", member_candidate_ids)

        if not isinstance(self.diagnostic, str) or not self.diagnostic.strip():
            raise ValueError("insufficient evidence provenance requires a diagnostic")


@dataclass(frozen=True, slots=True)
class TaxonomyConflictEvidenceProvenance:
    """Source-preserving spans identifying conflicting system evidence."""

    conflict_spans: tuple[TaxonomySupportSpan, ...]

    def __post_init__(self) -> None:
        try:
            conflict_spans = tuple(self.conflict_spans)
        except TypeError as exc:
            raise TypeError("conflict_spans must be iterable") from exc
        if not conflict_spans:
            raise ValueError("conflicting evidence provenance requires conflict spans")
        if any(not isinstance(span, TaxonomySupportSpan) for span in conflict_spans):
            raise TypeError("conflict_spans must contain TaxonomySupportSpan values")
        object.__setattr__(self, "conflict_spans", conflict_spans)


TaxonomyProvenance = (
    TaxonomyInsufficientEvidenceProvenance | TaxonomyConflictEvidenceProvenance
)


def _taxonomy_systems_in_canonical_order(value: object) -> tuple[EMSystemId, ...]:
    if value is None:
        raw_values: tuple[object, ...] = ()
    elif isinstance(value, (str, EMSystemId)):
        raw_values = (value,)
    else:
        try:
            raw_values = tuple(value)  # type: ignore[arg-type]
        except TypeError as exc:
            raise TypeError("TaxonomyResult systems must be an iterable") from exc

    systems: list[EMSystemId] = []
    for raw_value in raw_values:
        try:
            system_id = EMSystemId(raw_value)
        except ValueError as exc:
            raise ValueError("TaxonomyResult systems must use canonical EMSystemId values") from exc
        if system_id in systems:
            raise ValueError("TaxonomyResult systems must not contain duplicates")
        systems.append(system_id)

    system_set = set(systems)
    return tuple(system_id for system_id in canonical_em_system_ids() if system_id in system_set)


@dataclass(frozen=True, slots=True)
class TaxonomyResult:
    """Immutable authoritative result returned by the E&M Taxonomy stage."""

    taxonomy_state: TaxonomyState
    event_id: str = ""
    systems: tuple[EMSystemId, ...] = ()
    taxonomy_resolution_reason: TaxonomyResolutionReason | None = None
    support_spans: tuple[TaxonomySupportSpan, ...] = ()
    provenance: TaxonomyProvenance | None = None

    def __post_init__(self) -> None:
        try:
            state = TaxonomyState(self.taxonomy_state)
        except ValueError as exc:
            raise ValueError("TaxonomyResult requires a valid TaxonomyState") from exc
        object.__setattr__(self, "taxonomy_state", state)

        if not isinstance(self.event_id, str):
            raise TypeError("TaxonomyResult event_id must be a string")
        if state is not TaxonomyState.NOT_EVALUATED and not self.event_id.strip():
            raise ValueError("evaluated taxonomy results require event_id")

        systems = _taxonomy_systems_in_canonical_order(self.systems)
        object.__setattr__(self, "systems", systems)

        reason = self.taxonomy_resolution_reason
        if reason is not None:
            try:
                reason = TaxonomyResolutionReason(reason)
            except ValueError as exc:
                raise ValueError("TaxonomyResult has an invalid resolution reason") from exc
        object.__setattr__(self, "taxonomy_resolution_reason", reason)

        if self.support_spans is None:
            support_spans: tuple[TaxonomySupportSpan, ...] = ()
        else:
            try:
                support_spans = tuple(self.support_spans)
            except TypeError as exc:
                raise TypeError("TaxonomyResult support_spans must be iterable") from exc
        if any(not isinstance(span, TaxonomySupportSpan) for span in support_spans):
            raise TypeError("TaxonomyResult support_spans must contain TaxonomySupportSpan values")
        object.__setattr__(self, "support_spans", support_spans)

        if self.provenance is not None and not isinstance(
            self.provenance,
            (TaxonomyInsufficientEvidenceProvenance, TaxonomyConflictEvidenceProvenance),
        ):
            raise TypeError("TaxonomyResult provenance must use a typed provenance value")

        support_systems = {span.system_id for span in support_spans}

        if state is TaxonomyState.TAXONOMY_EVALUATED:
            if reason is not None:
                raise ValueError("TAXONOMY_EVALUATED cannot carry a resolution reason")
            if self.provenance is not None:
                raise ValueError("TAXONOMY_EVALUATED cannot carry unresolved provenance")
            if not support_systems.issubset(set(systems)):
                raise ValueError("support_spans cannot refer to a system absent from systems")
            if systems and support_systems != set(systems):
                raise ValueError("each assigned system requires system-specific support")
            if not systems and support_spans:
                raise ValueError("evaluated empty systems cannot carry support spans")
        elif state is TaxonomyState.TAXONOMY_UNRESOLVED:
            if systems:
                raise ValueError("TAXONOMY_UNRESOLVED requires empty systems")
            if reason is None:
                raise ValueError("TAXONOMY_UNRESOLVED requires a resolution reason")
            if support_spans:
                raise ValueError("TAXONOMY_UNRESOLVED cannot carry assigned-system support")
            if reason is TaxonomyResolutionReason.INSUFFICIENT_SYSTEM_EVIDENCE:
                if not isinstance(self.provenance, TaxonomyInsufficientEvidenceProvenance):
                    raise ValueError(
                        "INSUFFICIENT_SYSTEM_EVIDENCE requires typed insufficiency provenance"
                    )
            elif not isinstance(self.provenance, TaxonomyConflictEvidenceProvenance):
                raise ValueError(
                    "CONFLICTING_SYSTEM_EVIDENCE requires typed conflict provenance"
                )
        else:
            if systems:
                raise ValueError("NOT_EVALUATED requires empty systems")
            if reason is not None:
                raise ValueError("NOT_EVALUATED cannot carry a resolution reason")
            if support_spans:
                raise ValueError("NOT_EVALUATED cannot carry taxonomy support")
            if self.provenance is not None:
                raise ValueError("NOT_EVALUATED cannot carry taxonomy decision provenance")

    @classmethod
    def not_evaluated(cls, *, event_id: str = "") -> "TaxonomyResult":
        """Represent a taxonomy stage that was never reached."""

        return cls(taxonomy_state=TaxonomyState.NOT_EVALUATED, event_id=event_id)

    def as_mapping(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "taxonomy_state": self.taxonomy_state.value,
            "systems": [system_id.value for system_id in self.systems],
            "taxonomy_resolution_reason": (
                self.taxonomy_resolution_reason.value
                if self.taxonomy_resolution_reason
                else None
            ),
            "support_spans": [
                {
                    "system_id": span.system_id.value,
                    "candidate_id": span.candidate_id,
                    "start": span.start,
                    "end": span.end,
                }
                for span in self.support_spans
            ],
            "provenance": (
                {
                    "member_candidate_ids": list(self.provenance.member_candidate_ids),
                    "diagnostic": self.provenance.diagnostic,
                }
                if isinstance(self.provenance, TaxonomyInsufficientEvidenceProvenance)
                else {
                    "conflict_spans": [
                        {
                            "system_id": span.system_id.value,
                            "candidate_id": span.candidate_id,
                            "start": span.start,
                            "end": span.end,
                        }
                        for span in self.provenance.conflict_spans
                    ]
                    if isinstance(self.provenance, TaxonomyConflictEvidenceProvenance)
                    else None
                }
            ),
        }


class ReportabilityState(StrEnum):
    """The only authoritative terminal states owned by Reportability."""

    REPORTABLE = "REPORTABLE"
    NOT_REPORTABLE = "NOT_REPORTABLE"


class ReportabilityReason(StrEnum):
    """The authoritative negative Reportability reasons."""

    LOW_REPORTABILITY_VALUE = "LOW_REPORTABILITY_VALUE"
    # RC-58 (section A.42): a NORMATIVE_CHANGE event that is not a formal
    # lifecycle change of a monitored standard is outside the product scope.
    OUTSIDE_MONITORED_STANDARDS = "OUTSIDE_MONITORED_STANDARDS"
    # RC-94 (section A.75): an OPERATIONAL_CHANGE event whose Category result
    # names no E&M system (em_system NONE) while operations keep only E&M news.
    OPERATIONS_NOT_EM = "OPERATIONS_NOT_EM"
    # RC-94 amendment: an OPERATIONAL_CHANGE event whose Category result has no
    # valid em_system (missing or invalid) while operations keep only E&M news.
    # Not a technical gap.
    OPERATIONS_EM_UNKNOWN = "OPERATIONS_EM_UNKNOWN"


class ReportabilityOccurrence(StrEnum):
    """RC-27: the principal occurrence the Evidence reports, named by the helper.

    The helper classifies; Python Reportability applies the policy. The
    classes in ``LOW_VALUE_OCCURRENCES`` are NOT_REPORTABLE (section N).
    """

    DECISION_OR_APPROVAL = "DECISION_OR_APPROVAL"
    CONTRACT_OR_PROCUREMENT = "CONTRACT_OR_PROCUREMENT"
    DELIVERY_TEST_OR_COMMISSIONING = "DELIVERY_TEST_OR_COMMISSIONING"
    OPENING_OR_SERVICE_CHANGE = "OPENING_OR_SERVICE_CHANGE"
    INCIDENT_OR_FAILURE = "INCIDENT_OR_FAILURE"
    CONSTRUCTION_MILESTONE = "CONSTRUCTION_MILESTONE"
    TECHNOLOGY_DEPLOYMENT_OR_TRIAL = "TECHNOLOGY_DEPLOYMENT_OR_TRIAL"
    SAFETY_MEASURE_OR_INVESTIGATION = "SAFETY_MEASURE_OR_INVESTIGATION"
    LABOUR_ACTION = "LABOUR_ACTION"
    STATISTICS_OR_REPORT_RELEASE = "STATISTICS_OR_REPORT_RELEASE"
    AWARD_OR_RANKING = "AWARD_OR_RANKING"
    VISIT_INSPECTION_OR_STATEMENT = "VISIT_INSPECTION_OR_STATEMENT"
    FEATURE_OR_BACKGROUND = "FEATURE_OR_BACKGROUND"
    # RC-95 (section A.76, user decision 2026-12-21): a crime or attack, a
    # protest or deliberate vandalism, a suspicious or left-behind item.
    SECURITY_OR_PUBLIC_ORDER_INCIDENT = "SECURITY_OR_PUBLIC_ORDER_INCIDENT"
    OTHER = "OTHER"


LOW_VALUE_OCCURRENCES = frozenset(
    {
        ReportabilityOccurrence.AWARD_OR_RANKING,
        ReportabilityOccurrence.VISIT_INSPECTION_OR_STATEMENT,
        ReportabilityOccurrence.FEATURE_OR_BACKGROUND,
        ReportabilityOccurrence.SECURITY_OR_PUBLIC_ORDER_INCIDENT,
    }
)


@dataclass(frozen=True, slots=True)
class ReportabilitySupportSpan:
    """Immutable source span resolved by the future Reportability owner."""

    candidate_id: str
    start: int
    end: int

    def __post_init__(self) -> None:
        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise ValueError("ReportabilitySupportSpan requires candidate_id")
        if isinstance(self.start, bool) or not isinstance(self.start, int):
            raise TypeError("ReportabilitySupportSpan start must be an integer")
        if isinstance(self.end, bool) or not isinstance(self.end, int):
            raise TypeError("ReportabilitySupportSpan end must be an integer")
        if self.start < 0 or self.start >= self.end:
            raise ValueError("ReportabilitySupportSpan requires a non-empty [start, end) span")


@dataclass(frozen=True, slots=True)
class ReportabilityEvidenceProvenance:
    """Immutable evidence provenance for one Reportability result."""

    examined_candidate_ids: tuple[str, ...]
    support_spans: tuple[ReportabilitySupportSpan, ...]
    rationale: str

    def __post_init__(self) -> None:
        if isinstance(self.examined_candidate_ids, (str, bytes, bytearray)):
            raise TypeError("examined_candidate_ids must be an iterable of IDs")
        try:
            candidate_ids = tuple(self.examined_candidate_ids)
        except TypeError as exc:
            raise TypeError("examined_candidate_ids must be an iterable of IDs") from exc
        if not candidate_ids:
            raise ValueError("Reportability provenance requires examined candidate IDs")
        if any(not isinstance(candidate_id, str) or not candidate_id.strip() for candidate_id in candidate_ids):
            raise ValueError("Reportability provenance requires non-empty candidate IDs")
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("Reportability provenance examined candidate IDs must be unique")
        object.__setattr__(self, "examined_candidate_ids", candidate_ids)

        if isinstance(self.support_spans, (str, bytes, bytearray)):
            raise TypeError("support_spans must contain ReportabilitySupportSpan values")
        try:
            support_spans = tuple(self.support_spans)
        except TypeError as exc:
            raise TypeError("support_spans must contain ReportabilitySupportSpan values") from exc
        if any(not isinstance(span, ReportabilitySupportSpan) for span in support_spans):
            raise TypeError("support_spans must contain ReportabilitySupportSpan values")
        if any(span.candidate_id not in candidate_ids for span in support_spans):
            raise ValueError("support span candidate IDs must be examined")
        object.__setattr__(self, "support_spans", support_spans)

        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("Reportability provenance requires rationale")


@dataclass(frozen=True, slots=True)
class ReportabilityResult:
    """Immutable authoritative Reportability result."""

    event_id: str
    reportability_state: ReportabilityState
    reportability_reason: ReportabilityReason | None
    provenance: ReportabilityEvidenceProvenance
    # RC-59: the monitored standard when the event is REPORTABLE as a monitored
    # standard update. ReportService consumes it for the region rule (RC-28).
    monitored_standard: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("ReportabilityResult requires event_id")
        if self.monitored_standard is not None and (
            not isinstance(self.monitored_standard, str) or not self.monitored_standard.strip()
            or ReportabilityState(self.reportability_state) is not ReportabilityState.REPORTABLE
        ):
            raise ValueError("only a REPORTABLE result can name a monitored standard")
        try:
            state = ReportabilityState(self.reportability_state)
        except (TypeError, ValueError) as exc:
            raise ValueError("ReportabilityResult requires a valid ReportabilityState") from exc
        object.__setattr__(self, "reportability_state", state)

        reason = self.reportability_reason
        if reason is not None:
            try:
                reason = ReportabilityReason(reason)
            except (TypeError, ValueError) as exc:
                raise ValueError("ReportabilityResult has an invalid reason") from exc
        object.__setattr__(self, "reportability_reason", reason)

        if not isinstance(self.provenance, ReportabilityEvidenceProvenance):
            raise TypeError("ReportabilityResult requires typed evidence provenance")

        if state is ReportabilityState.REPORTABLE:
            if reason is not None:
                raise ValueError("REPORTABLE cannot carry a Reportability reason")
            if not self.provenance.support_spans:
                raise ValueError("REPORTABLE requires support spans")
        else:
            if reason is None:
                raise ValueError("NOT_REPORTABLE requires a Reportability reason")
            if self.provenance.support_spans:
                raise ValueError("NOT_REPORTABLE cannot carry support spans")


@dataclass(frozen=True, slots=True)
class ReportabilitySemanticMember:
    """One complete EventGroup evidence member exposed to a provider."""

    candidate_id: str
    substantive_content: str

    def __post_init__(self) -> None:
        if not isinstance(self.candidate_id, str) or not self.candidate_id.strip():
            raise ValueError("Reportability provider member requires candidate_id")
        if not isinstance(self.substantive_content, str):
            raise TypeError("Reportability provider member requires substantive_content")

    def as_mapping(self) -> dict[str, str]:
        return {
            "candidate_id": self.candidate_id,
            "substantive_content": self.substantive_content,
        }


@dataclass(frozen=True, slots=True)
class ReportabilitySemanticRequest:
    """Immutable, deterministically ordered proposal-provider input."""

    event_id: str
    members: tuple[ReportabilitySemanticMember, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("Reportability provider request requires event_id")
        if isinstance(self.members, (str, bytes, bytearray)):
            raise TypeError("Reportability provider request members must be typed values")
        try:
            members = tuple(self.members)
        except TypeError as exc:
            raise TypeError("Reportability provider request members must be typed values") from exc
        if not members:
            raise ValueError("Reportability provider request requires members")
        if any(not isinstance(member, ReportabilitySemanticMember) for member in members):
            raise TypeError("Reportability provider request members must be typed values")
        candidate_ids = tuple(member.candidate_id for member in members)
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("Reportability provider request requires unique candidate IDs")
        if candidate_ids != tuple(sorted(candidate_ids)):
            raise ValueError("Reportability provider request members must be lexical candidate order")
        object.__setattr__(self, "members", members)

    @property
    def member_candidate_ids(self) -> tuple[str, ...]:
        return tuple(member.candidate_id for member in self.members)

    @property
    def source_refs(self) -> dict[str, str]:
        """Python-assigned member references ``M1..Mn`` (RC-16)."""

        from .source_refs import source_refs

        return source_refs(self.member_candidate_ids)

    def as_payload(self) -> dict[str, Any]:
        from .source_refs import source_payload

        return {
            "event_id": self.event_id,
            "members": [
                source_payload(ref, member.substantive_content)
                for ref, member in zip(self.source_refs, self.members)
            ],
        }


@dataclass(frozen=True, slots=True)
class ReportabilitySemanticCitation:
    """Untrusted source reference and sentence IDs returned by a provider (RC-16)."""

    source_ref: str
    sentence_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.source_ref, str) or not self.source_ref.strip():
            raise ValueError("Reportability citation requires source_ref")
        if isinstance(self.sentence_ids, (str, bytes, bytearray)):
            raise TypeError("Reportability citation sentence_ids must be an array")
        object.__setattr__(self, "sentence_ids", tuple(self.sentence_ids))


@dataclass(frozen=True, slots=True)
class ReportabilitySemanticProposal:
    """Complete untrusted proposal returned by the semantic provider."""

    event_id: str
    proposed_state: ReportabilityState
    examined_source_refs: tuple[str, ...]
    support_citations: tuple[ReportabilitySemanticCitation, ...]
    rationale: str
    principal_occurrence: ReportabilityOccurrence = ReportabilityOccurrence.OTHER

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("Reportability proposal requires event_id")
        try:
            state = ReportabilityState(self.proposed_state)
        except (TypeError, ValueError) as exc:
            raise ValueError("Reportability proposal requires a valid state") from exc
        object.__setattr__(self, "proposed_state", state)
        try:
            occurrence = ReportabilityOccurrence(self.principal_occurrence)
        except (TypeError, ValueError) as exc:
            raise ValueError("Reportability proposal requires a valid principal_occurrence") from exc
        object.__setattr__(self, "principal_occurrence", occurrence)

        if isinstance(self.examined_source_refs, (str, bytes, bytearray)):
            raise TypeError("Reportability proposal examined references must be an iterable")
        try:
            examined_refs = tuple(self.examined_source_refs)
        except TypeError as exc:
            raise TypeError("Reportability proposal examined references must be an iterable") from exc
        if not examined_refs:
            raise ValueError("Reportability proposal requires examined source references")
        if any(not isinstance(ref, str) or not ref.strip() for ref in examined_refs):
            raise ValueError("Reportability proposal requires non-empty source references")
        if len(examined_refs) != len(set(examined_refs)):
            raise ValueError("Reportability proposal examined source references must be unique")
        object.__setattr__(self, "examined_source_refs", examined_refs)

        if isinstance(self.support_citations, (str, bytes, bytearray)):
            raise TypeError("support_citations must contain ReportabilitySemanticCitation values")
        try:
            citations = tuple(self.support_citations)
        except TypeError as exc:
            raise TypeError("support_citations must contain ReportabilitySemanticCitation values") from exc
        if any(not isinstance(citation, ReportabilitySemanticCitation) for citation in citations):
            raise TypeError("support_citations must contain ReportabilitySemanticCitation values")
        object.__setattr__(self, "support_citations", citations)

        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("Reportability proposal requires rationale")
        if state is ReportabilityState.REPORTABLE and not citations:
            raise ValueError("REPORTABLE proposal requires support citations")
        if state is ReportabilityState.NOT_REPORTABLE and citations:
            raise ValueError("NOT_REPORTABLE proposal cannot carry support citations")


class ReportabilitySemanticProposalProvider(Protocol):
    """Narrow proposal-only semantic provider interface."""

    def __call__(self, request: ReportabilitySemanticRequest) -> ReportabilitySemanticProposal:
        """Return one untrusted semantic proposal for the bounded request."""


class ReportabilityStageFailure(RuntimeError):
    """Typed technical failure; no :class:`ReportabilityResult` exists."""

    def __init__(self, reason: str, *, event_id: str = "") -> None:
        if not isinstance(reason, str) or not reason.strip():
            reason = "reportability stage failed"
        if not isinstance(event_id, str):
            raise TypeError("ReportabilityStageFailure event_id must be a string")
        self.reason = reason
        self.event_id = event_id
        super().__init__(reason)


@dataclass(frozen=True, slots=True)
class EventDecisionRecord:
    """Immutable structural handoff from Category/Taxonomy to downstream stages.

    This carrier references authoritative typed values and deliberately does
    not copy any Category or Taxonomy semantic fields.
    """

    event_group: EventGroup
    member_records: tuple[EventIdentityRecord, ...]
    category_result: CategoryResult
    taxonomy_result: TaxonomyResult

    def __post_init__(self) -> None:
        if not isinstance(self.event_group, EventGroup):
            raise TypeError("EventDecisionRecord requires an EventGroup")
        if not isinstance(self.member_records, tuple):
            raise TypeError("EventDecisionRecord member_records must be an immutable tuple")
        if any(not isinstance(record, EventIdentityRecord) for record in self.member_records):
            raise TypeError("EventDecisionRecord member_records must contain EventIdentityRecord values")
        if not isinstance(self.category_result, CategoryResult):
            raise TypeError("EventDecisionRecord requires a CategoryResult")
        if not isinstance(self.taxonomy_result, TaxonomyResult):
            raise TypeError("EventDecisionRecord requires a TaxonomyResult")

        event_id = self.event_group.event_id
        if self.category_result.event_id != event_id:
            raise ValueError("EventDecisionRecord CategoryResult event_id does not match EventGroup")
        if self.taxonomy_result.event_id != event_id:
            raise ValueError("EventDecisionRecord TaxonomyResult event_id does not match EventGroup")

        by_candidate: dict[str, EventIdentityRecord] = {}
        for record in self.member_records:
            candidate_id = record.candidate.candidate_id
            if candidate_id in by_candidate:
                raise ValueError("EventDecisionRecord member_records contain duplicate candidate IDs")
            by_candidate[candidate_id] = record

        expected_ids = self.event_group.member_candidate_ids
        if set(by_candidate) != set(expected_ids):
            raise ValueError("EventDecisionRecord member_records must match EventGroup membership exactly")

        # EventGroup membership is already canonicalized.  Rebuild only the
        # structural tuple in that order so caller input order cannot become a
        # second semantic truth.
        object.__setattr__(
            self,
            "member_records",
            tuple(by_candidate[candidate_id] for candidate_id in expected_ids),
        )


class DiscoveryIntent(StrEnum):
    """Canonical machine IDs owned by Search discovery."""

    TECHNOLOGY = "technology"
    MAJOR_INCIDENT = "major_incident"
    OPERATIONS = "operations"
    PROCUREMENT = "procurement"
    # RC-58 (section A.42): discovery of the monitored standards by their
    # identifiers. A discovery lane only; it never derives a Category or the
    # monitored-standard decision, which belongs to Reportability.
    MONITORED_STANDARDS = "monitored_standards"

    @property
    def display_label(self) -> str:
        return _DISCOVERY_INTENT_DISPLAY_LABELS[self]


_DISCOVERY_INTENT_DISPLAY_LABELS = MappingProxyType(
    {
        DiscoveryIntent.TECHNOLOGY: "technology",
        DiscoveryIntent.MAJOR_INCIDENT: "major incident",
        DiscoveryIntent.OPERATIONS: "operations",
        DiscoveryIntent.PROCUREMENT: "procurement",
        DiscoveryIntent.MONITORED_STANDARDS: "monitored standards",
    }
)


class RegionMode(StrEnum):
    """The two configured Search target modes."""

    SELECTED = "selected"
    GLOBAL = "global"


class SearchTerminalStatus(StrEnum):
    """Terminal status of one independently attempted discovery request."""

    SUCCESS_WITH_RESULTS = "SUCCESS_WITH_RESULTS"
    SUCCESS_ZERO_RESULTS = "SUCCESS_ZERO_RESULTS"
    TECHNICAL_FAILURE = "TECHNICAL_FAILURE"


class SearchTechnicalFailureClass(StrEnum):
    """Finite safe classes for technical provider failures."""

    NETWORK = "NETWORK"
    TIMEOUT = "TIMEOUT"
    AUTHENTICATION = "AUTHENTICATION"
    RATE_LIMIT = "RATE_LIMIT"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    UNKNOWN = "UNKNOWN"


class SearchProviderId(StrEnum):
    """Canonical executable provider IDs governed by the Search contract."""

    GOOGLE_NEWS_RSS = "google_news_rss"
    # RC-60 (section A.44): official standards catalogue records, read only in
    # the monthly monitored-standards check. A second discovery provider, not
    # a fallback for the first.
    STANDARDS_CATALOGUE = "standards_catalogue"


class ProviderProfileEligibility(StrEnum):
    """Whether one market/profile/provider tuple is executable."""

    SUPPORTED = "SUPPORTED"
    UNSUPPORTED = "UNSUPPORTED"


class SearchCoverageGapReason(StrEnum):
    """Finite reasons for an observable configured-market coverage gap."""

    KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY = "KNOWN_UNSUPPORTED_PROVIDER_CAPABILITY"


@dataclass(frozen=True, slots=True)
class SearchCoverageGap:
    """One configured market with no executable governed provider capability."""

    market_id: str
    reason: SearchCoverageGapReason | str

    def __post_init__(self) -> None:
        if not isinstance(self.market_id, str) or not self.market_id.strip():
            raise ValueError("SearchCoverageGap requires market_id")
        try:
            reason = SearchCoverageGapReason(self.reason)
        except (TypeError, ValueError) as exc:
            raise ValueError("SearchCoverageGap requires a canonical reason") from exc
        object.__setattr__(self, "reason", reason)

    def as_mapping(self) -> dict[str, str]:
        return {"market_id": self.market_id, "reason": self.reason.value}


@dataclass(frozen=True, slots=True)
class SearchCoverageProjection:
    """Immutable configured-market coverage retained by a frozen SearchPlan."""

    version: str
    configured_market_ids: tuple[str, ...]
    gaps: tuple[SearchCoverageGap, ...] = ()

    VERSION = "search-plan-coverage-v1"

    def __post_init__(self) -> None:
        if self.version != self.VERSION:
            raise ValueError(f"SearchCoverageProjection version must be {self.VERSION}")
        market_ids = tuple(self.configured_market_ids)
        if any(not isinstance(value, str) or not value.strip() for value in market_ids):
            raise ValueError("SearchCoverageProjection market IDs must be non-empty strings")
        if len(market_ids) != len(set(market_ids)):
            raise ValueError("SearchCoverageProjection market IDs must be unique")
        gaps = tuple(self.gaps)
        if any(not isinstance(gap, SearchCoverageGap) for gap in gaps):
            raise TypeError("SearchCoverageProjection gaps must be SearchCoverageGap values")
        gap_ids = tuple(gap.market_id for gap in gaps)
        if len(gap_ids) != len(set(gap_ids)):
            raise ValueError("SearchCoverageProjection gaps must be unique")
        if any(market_id not in set(market_ids) for market_id in gap_ids):
            raise ValueError("SearchCoverageProjection gaps must use configured market IDs")
        order = {market_id: index for index, market_id in enumerate(market_ids)}
        if gap_ids != tuple(sorted(gap_ids, key=order.__getitem__)):
            raise ValueError("SearchCoverageProjection gaps must preserve configured order")
        object.__setattr__(self, "configured_market_ids", market_ids)
        object.__setattr__(self, "gaps", gaps)

    def as_mapping(self) -> dict[str, object]:
        return {
            "version": self.version,
            "configured_market_ids": list(self.configured_market_ids),
            "gaps": [gap.as_mapping() for gap in self.gaps],
        }


@dataclass(frozen=True, slots=True)
class GoogleNewsRssEncoding:
    """Exact Google News RSS parameters frozen by provider capability config."""

    hl: str
    gl: str
    ceid: str

    def __post_init__(self) -> None:
        for field_name in ("hl", "gl", "ceid"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Google News RSS encoding requires non-empty {field_name}")


@dataclass(frozen=True, slots=True)
class ProviderProfileBinding:
    """Typed capability decision for one market/profile/provider tuple."""

    market_id: str
    language_profile_id: str
    provider_id: SearchProviderId | str
    eligibility: ProviderProfileEligibility | str
    encoding: GoogleNewsRssEncoding | None = None

    def __post_init__(self) -> None:
        for field_name in ("market_id", "language_profile_id"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"provider profile binding requires {field_name}")
        try:
            provider_id = SearchProviderId(self.provider_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("provider profile binding requires a canonical provider_id") from exc
        object.__setattr__(self, "provider_id", provider_id)
        try:
            eligibility = ProviderProfileEligibility(self.eligibility)
        except (TypeError, ValueError) as exc:
            raise ValueError("provider profile binding requires canonical eligibility") from exc
        object.__setattr__(self, "eligibility", eligibility)
        if eligibility is ProviderProfileEligibility.SUPPORTED:
            if not isinstance(self.encoding, GoogleNewsRssEncoding):
                raise ValueError("supported provider profile binding requires encoding")
        elif self.encoding is not None:
            raise ValueError("unsupported provider profile binding must not carry encoding")

    @property
    def key(self) -> tuple[str, str, SearchProviderId]:
        return (self.market_id, self.language_profile_id, self.provider_id)


class SearchInfrastructureFailureClass(StrEnum):
    """Safe mechanical classes for executor-level failures."""

    EXECUTION_ABORTED = "EXECUTION_ABORTED"
    INFRASTRUCTURE_UNAVAILABLE = "INFRASTRUCTURE_UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


class SearchInfrastructureStage(StrEnum):
    """Finite safe stages for executor-level failures."""

    EXECUTION = "execution"
    DISPATCH = "dispatch"
    OBSERVATION = "observation"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class SearchInfrastructureFailure:
    """Safe executor provenance; it carries no raw exception or domain result."""

    failure_class: SearchInfrastructureFailureClass
    stage: SearchInfrastructureStage | str

    def __post_init__(self) -> None:
        try:
            failure_class = SearchInfrastructureFailureClass(self.failure_class)
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid Search infrastructure failure class") from exc
        object.__setattr__(self, "failure_class", failure_class)
        try:
            stage = SearchInfrastructureStage(self.stage)
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid Search infrastructure failure stage") from exc
        object.__setattr__(self, "stage", stage)


@dataclass(frozen=True, slots=True)
class SearchPlanningLimits:
    """Configured bounded planning limits materialized with the registry."""

    max_concrete_requests_per_family: int
    max_plan_items: int

    def __post_init__(self) -> None:
        for field_name in ("max_concrete_requests_per_family", "max_plan_items"):
            value = getattr(self, field_name)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{field_name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class LanguageProfileConfig:
    """Immutable language/profile configuration consumed by RegionRegistry."""

    profile_id: str
    display_name: str = ""
    locale: str = ""
    intent_vocabulary: Mapping[str, Mapping[str, tuple[str, ...]]] = field(default_factory=dict)
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.profile_id, str) or not self.profile_id.strip():
            raise ValueError("language profile requires profile_id")
        if not isinstance(self.display_name, str) or not isinstance(self.locale, str):
            raise TypeError("language profile labels must be strings")
        if not isinstance(self.enabled, bool):
            raise TypeError("language profile enabled must be bool")
        vocabulary: dict[str, Mapping[str, tuple[str, ...]]] = {}
        for intent, groups in dict(self.intent_vocabulary).items():
            try:
                intent_id = DiscoveryIntent(intent).value
            except (TypeError, ValueError) as exc:
                raise ValueError("language profile contains an invalid discovery intent") from exc
            if not isinstance(groups, Mapping) or not groups:
                raise ValueError("language profile intent vocabulary requires groups")
            normalized_groups: dict[str, tuple[str, ...]] = {}
            for group_name, terms in dict(groups).items():
                if not isinstance(group_name, str) or not group_name.strip():
                    raise ValueError("language profile vocabulary group requires a name")
                terms = tuple(terms)
                if not terms or any(not isinstance(term, str) or not term.strip() for term in terms):
                    raise ValueError("language profile vocabulary terms must be non-empty")
                if len(terms) != len(set(terms)):
                    raise ValueError("language profile vocabulary terms must be unique")
                if any("/" in term for term in terms):
                    # RC-88: Google News reads "號誌/信号" as one term needing both
                    # forms; each written form is its own term in the OR group.
                    raise ValueError("language profile vocabulary terms must not join alternatives with '/'")
                normalized_groups[group_name] = terms
            vocabulary[intent_id] = MappingProxyType(normalized_groups)
        missing_intents = {intent.value for intent in DiscoveryIntent} - set(vocabulary)
        if missing_intents:
            raise ValueError("language profile must expose all discovery intents")
        object.__setattr__(self, "intent_vocabulary", MappingProxyType(vocabulary))


@dataclass(frozen=True, slots=True)
class MarketConfig:
    """Immutable configured discovery target; it is not a factual Scope result."""

    market_id: str
    display_name: str
    primary_profiles: tuple[str, ...] = ()
    secondary_profiles: tuple[str, ...] = ()
    english_supplement_profiles: tuple[str, ...] = ()
    locale_hints: tuple[str, ...] = ()
    terminology_refs: tuple[str, ...] = ()
    enabled: bool = True
    # RC-28: the ISO 3166-1 alpha-2 region of the market (the code the
    # geographic reference uses); it defines formal report eligibility.
    region_id: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.market_id, str) or not self.market_id.strip():
            raise ValueError("market requires market_id")
        if not isinstance(self.region_id, str) or (
            self.region_id and not (len(self.region_id) == 2 and self.region_id.isascii() and self.region_id.isupper())
        ):
            raise ValueError("market region_id must be an ISO 3166-1 alpha-2 code")
        if not isinstance(self.display_name, str) or not self.display_name.strip():
            raise ValueError("market requires display_name")
        if not isinstance(self.enabled, bool):
            raise TypeError("market enabled must be bool")
        for field_name in (
            "primary_profiles",
            "secondary_profiles",
            "english_supplement_profiles",
            "locale_hints",
            "terminology_refs",
        ):
            values = getattr(self, field_name)
            if isinstance(values, (str, bytes, bytearray)):
                raise TypeError(f"{field_name} must be an immutable tuple")
            values = tuple(values)
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError(f"{field_name} must contain non-empty strings")
            if len(values) != len(set(values)):
                raise ValueError(f"{field_name} must not contain duplicates")
            object.__setattr__(self, field_name, values)

        primary = set(self.primary_profiles)
        secondary = set(self.secondary_profiles)
        supplement = set(self.english_supplement_profiles)
        if primary & secondary or primary & supplement or secondary & supplement:
            raise ValueError("market profile mappings must be disjoint")


QUERY_PACKINGS = ("characters", "words")


@dataclass(frozen=True, slots=True)
class QueryFamilyConfig:
    """Bounded deterministic query composition configuration."""

    family_id: str
    templates: tuple[str, ...]
    vocabulary_groups: Mapping[str, tuple[str, ...]]
    provider_target: SearchProviderId | str
    anchor_terms: tuple[str, ...] = ()
    # RC-12: optional restriction of a family to some markets and intents
    # (empty means all), and governed mode terms required in the title.
    market_ids: tuple[str, ...] = ()
    intents: tuple[str, ...] = ()
    mode_terms_in_title: bool = False
    # RC-90 (section A.71): how OR-group terms are packed into requests.
    # "characters" (RC-88): every planned query fits the 155 characters
    # Google News reads after the date operators, so every term is searched.
    # "words": the compact packing of at most 30 planned words (RC-88 option
    # 3); terms past character 200 of a long query are not searched (known).
    query_packing: str = "characters"

    def __post_init__(self) -> None:
        if not isinstance(self.family_id, str) or not self.family_id.strip():
            raise ValueError("query family requires family_id")
        if self.query_packing not in QUERY_PACKINGS:
            raise ValueError("query family query_packing must be characters or words")
        market_ids = tuple(self.market_ids)
        if any(not isinstance(value, str) or not value.strip() for value in market_ids) or len(market_ids) != len(set(market_ids)):
            raise ValueError("query family market_ids must be unique non-empty strings")
        object.__setattr__(self, "market_ids", market_ids)
        try:
            intents = tuple(DiscoveryIntent(value).value for value in self.intents)
        except (TypeError, ValueError) as exc:
            raise ValueError("query family intents must be discovery intents") from exc
        if len(intents) != len(set(intents)):
            raise ValueError("query family intents must be unique")
        object.__setattr__(self, "intents", intents)
        if not isinstance(self.mode_terms_in_title, bool):
            raise TypeError("query family mode_terms_in_title must be a bool")
        templates = tuple(self.templates)
        if not templates or any(not isinstance(value, str) or not value.strip() for value in templates):
            raise ValueError("query family requires non-empty templates")
        if len(templates) != len(set(templates)):
            raise ValueError("query family templates must be unique")
        object.__setattr__(self, "templates", templates)
        groups_by_intent: dict[str, tuple[str, ...]] = {}
        for intent, values in dict(self.vocabulary_groups).items():
            try:
                intent_id = DiscoveryIntent(intent).value
            except (TypeError, ValueError) as exc:
                raise ValueError("query family contains an invalid discovery intent") from exc
            values = tuple(values)
            if not values or any(not isinstance(value, str) or not value.strip() for value in values):
                raise ValueError("query family vocabulary groups must be non-empty")
            if len(values) != len(set(values)):
                raise ValueError("query family vocabulary groups must be unique")
            groups_by_intent[intent_id] = values
        missing = {intent.value for intent in DiscoveryIntent} - set(groups_by_intent)
        if missing:
            raise ValueError("query family must expose all discovery intents")
        object.__setattr__(self, "vocabulary_groups", MappingProxyType(groups_by_intent))
        anchors = tuple(self.anchor_terms)
        if any(not isinstance(value, str) or not value.strip() for value in anchors):
            raise ValueError("query family anchor terms must be non-empty strings")
        if len(anchors) != len(set(anchors)):
            raise ValueError("query family anchor terms must be unique")
        object.__setattr__(self, "anchor_terms", anchors)
        try:
            provider_target = SearchProviderId(self.provider_target)
        except (TypeError, ValueError) as exc:
            raise ValueError("query family requires a canonical provider_target") from exc
        object.__setattr__(self, "provider_target", provider_target)


@dataclass(frozen=True, slots=True)
class SearchWindow:
    """Inclusive report-period window used only to scope discovery requests.

    It never decides date validity: Temporal remains the sole date owner.
    """

    start: date
    end: date

    def __post_init__(self) -> None:
        if not isinstance(self.start, date) or not isinstance(self.end, date):
            raise TypeError("SearchWindow requires calendar dates")
        if self.start > self.end:
            raise ValueError("SearchWindow start must not be after end")

    def as_mapping(self) -> dict[str, str]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat()}


@dataclass(frozen=True, slots=True)
class SearchPlanItem:
    """One frozen, independently-attemptable concrete discovery request."""

    plan_item_id: str
    market_id: str
    region_mode: RegionMode
    intent: DiscoveryIntent
    language_profile: str
    query_family_id: str
    provider_target: SearchProviderId | str
    query: str
    provider_encoding: GoogleNewsRssEncoding | None
    locale: str = ""
    search_window: "SearchWindow | None" = None

    def __post_init__(self) -> None:
        if not isinstance(self.plan_item_id, str) or not self.plan_item_id.strip():
            raise ValueError("SearchPlanItem requires plan_item_id")
        if self.search_window is not None and not isinstance(self.search_window, SearchWindow):
            raise TypeError("SearchPlanItem search_window must be a SearchWindow")
        if not isinstance(self.market_id, str) or not self.market_id.strip():
            raise ValueError("SearchPlanItem requires market_id")
        try:
            mode = RegionMode(self.region_mode)
            intent = DiscoveryIntent(self.intent)
        except (TypeError, ValueError) as exc:
            raise ValueError("SearchPlanItem requires canonical region mode and intent") from exc
        object.__setattr__(self, "region_mode", mode)
        object.__setattr__(self, "intent", intent)
        for field_name in ("language_profile", "query_family_id", "query", "locale"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"SearchPlanItem requires {field_name}")
        try:
            provider_target = SearchProviderId(self.provider_target)
        except (TypeError, ValueError) as exc:
            raise ValueError("SearchPlanItem requires a canonical provider_target") from exc
        object.__setattr__(self, "provider_target", provider_target)
        if provider_target is SearchProviderId.GOOGLE_NEWS_RSS and not isinstance(self.provider_encoding, GoogleNewsRssEncoding):
            raise ValueError("SearchPlanItem requires provider_encoding for google_news_rss")
        if provider_target is not SearchProviderId.GOOGLE_NEWS_RSS and self.provider_encoding is not None:
            raise ValueError("only google_news_rss items carry a Google News encoding")

    @property
    def request(self) -> str:
        """Provider-compatible concrete request represented by this item."""

        return self.query


@dataclass(frozen=True, slots=True)
class SearchPlan:
    """Complete immutable Search plan frozen before any provider execution."""

    configuration_version: str
    region_mode: RegionMode
    items: tuple[SearchPlanItem, ...]
    plan_id: str
    coverage: SearchCoverageProjection | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.configuration_version, str) or not self.configuration_version.strip():
            raise ValueError("SearchPlan requires configuration_version")
        try:
            mode = RegionMode(self.region_mode)
        except (TypeError, ValueError) as exc:
            raise ValueError("SearchPlan requires a canonical region mode") from exc
        object.__setattr__(self, "region_mode", mode)
        items = tuple(self.items)
        if any(not isinstance(item, SearchPlanItem) for item in items):
            raise TypeError("SearchPlan items must be SearchPlanItem values")
        ids = tuple(item.plan_item_id for item in items)
        if len(ids) != len(set(ids)):
            raise ValueError("SearchPlan requires unique plan_item_id values")
        if any(item.region_mode is not mode for item in items):
            raise ValueError("SearchPlan item region mode must match plan")
        object.__setattr__(self, "items", items)
        if not isinstance(self.plan_id, str) or not self.plan_id.strip():
            raise ValueError("SearchPlan requires plan_id")
        coverage = self.coverage
        if coverage is None:
            configured_market_ids: list[str] = []
            for item in items:
                if item.market_id not in configured_market_ids:
                    configured_market_ids.append(item.market_id)
            coverage = SearchCoverageProjection(
                SearchCoverageProjection.VERSION,
                tuple(configured_market_ids),
                (),
            )
        if not isinstance(coverage, SearchCoverageProjection):
            raise TypeError("SearchPlan coverage must be a SearchCoverageProjection")
        # RC-60: catalogue items are not tied to a news market, so only
        # market-bound (Google News) items must lie in the market coverage.
        if any(
            item.provider_target is SearchProviderId.GOOGLE_NEWS_RSS
            and item.market_id not in coverage.configured_market_ids
            for item in items
        ):
            raise ValueError("SearchPlan items must use configured coverage market IDs")
        object.__setattr__(self, "coverage", coverage)

    def as_mapping(self) -> dict[str, Any]:
        return {
            "configuration_version": self.configuration_version,
            "region_mode": self.region_mode.value,
            "plan_id": self.plan_id,
            "coverage": self.coverage.as_mapping(),
            "items": [
                {
                    "plan_item_id": item.plan_item_id,
                    "market_id": item.market_id,
                    "intent": item.intent.value,
                    "language_profile": item.language_profile,
                    "query_family_id": item.query_family_id,
                    "provider_target": item.provider_target,
                    "query": item.query,
                    "locale": item.locale,
                    "provider_encoding": None if item.provider_encoding is None else {
                        "hl": item.provider_encoding.hl,
                        "gl": item.provider_encoding.gl,
                        "ceid": item.provider_encoding.ceid,
                    },
                }
                for item in self.items
            ],
        }


@dataclass(frozen=True, slots=True)
class DiscoveryResult:
    """Mechanical provider result; title/snippet remain discovery metadata only."""

    title: str
    url: str
    publisher: str = ""
    published_at: str = ""
    snippet: str = ""
    # Publisher origin declared by the discovery provider (for example the RSS
    # <source url>). Discovery metadata only; never Evidence.
    publisher_url: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("DiscoveryResult requires title")
        if not isinstance(self.url, str) or not self.url.strip():
            raise ValueError("DiscoveryResult requires url")
        for field_name in ("publisher", "published_at", "snippet", "publisher_url"):
            if not isinstance(getattr(self, field_name), str):
                raise TypeError("DiscoveryResult metadata must be strings")


@dataclass(frozen=True, slots=True)
class SearchAttemptResult:
    """Typed mechanical attempt outcome; it owns no downstream decisions."""

    plan_item_id: str
    status: SearchTerminalStatus
    results: tuple[DiscoveryResult, ...] = ()
    technical_failure_class: SearchTechnicalFailureClass | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.plan_item_id, str) or not self.plan_item_id.strip():
            raise ValueError("SearchAttemptResult requires plan_item_id")
        try:
            status = SearchTerminalStatus(self.status)
        except (TypeError, ValueError) as exc:
            raise ValueError("SearchAttemptResult requires a legal terminal status") from exc
        object.__setattr__(self, "status", status)
        results = tuple(self.results)
        if any(not isinstance(result, DiscoveryResult) for result in results):
            raise TypeError("SearchAttemptResult results must be DiscoveryResult values")
        object.__setattr__(self, "results", results)
        if status is SearchTerminalStatus.SUCCESS_ZERO_RESULTS and results:
            raise ValueError("SUCCESS_ZERO_RESULTS must contain no results")
        if status is SearchTerminalStatus.SUCCESS_WITH_RESULTS and not results:
            raise ValueError("SUCCESS_WITH_RESULTS requires results")
        if status is SearchTerminalStatus.TECHNICAL_FAILURE:
            if results:
                raise ValueError("TECHNICAL_FAILURE must not create synthetic results")
            try:
                failure_class = SearchTechnicalFailureClass(self.technical_failure_class)
            except (TypeError, ValueError) as exc:
                raise ValueError("TECHNICAL_FAILURE requires a safe failure class") from exc
            object.__setattr__(self, "technical_failure_class", failure_class)
        elif self.technical_failure_class is not None:
            raise ValueError("successful result must not carry technical failure class")


@dataclass(frozen=True, slots=True)
class SearchObservation:
    """Immutable observation only; it cannot alter plan or downstream decisions."""

    plan_item_id: str
    market_id: str
    intent: DiscoveryIntent
    language_profile: str
    query_family_id: str
    provider: SearchProviderId | str
    planned: bool
    attempted: bool
    terminal_status: SearchTerminalStatus | None
    raw_result_count: int
    technical_failure_class: SearchTechnicalFailureClass | None = None
    normalized_result_count: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.plan_item_id, str) or not self.plan_item_id.strip():
            raise ValueError("SearchObservation requires plan_item_id")
        if not isinstance(self.market_id, str) or not self.market_id.strip():
            raise ValueError("SearchObservation requires market_id")
        try:
            intent = DiscoveryIntent(self.intent)
        except (TypeError, ValueError) as exc:
            raise ValueError("SearchObservation requires canonical intent") from exc
        object.__setattr__(self, "intent", intent)
        for field_name in ("language_profile", "query_family_id"):
            if not isinstance(getattr(self, field_name), str) or not getattr(self, field_name).strip():
                raise ValueError(f"SearchObservation requires {field_name}")
        try:
            provider = SearchProviderId(self.provider)
        except (TypeError, ValueError) as exc:
            raise ValueError("SearchObservation requires a canonical provider") from exc
        object.__setattr__(self, "provider", provider)
        if not isinstance(self.planned, bool) or not isinstance(self.attempted, bool):
            raise TypeError("SearchObservation planned/attempted must be bool")
        if not self.planned and self.attempted:
            raise ValueError("an unplanned observation cannot be attempted")
        if not self.attempted and self.terminal_status is not None:
            raise ValueError("an unattempted observation cannot carry terminal status")
        if self.attempted and self.terminal_status is None:
            raise ValueError("an attempted observation requires terminal status")
        if self.terminal_status is not None:
            try:
                object.__setattr__(self, "terminal_status", SearchTerminalStatus(self.terminal_status))
            except (TypeError, ValueError) as exc:
                raise ValueError("SearchObservation requires a legal terminal status") from exc
        if (
            not isinstance(self.raw_result_count, int)
            or isinstance(self.raw_result_count, bool)
            or self.raw_result_count < 0
        ):
            raise ValueError("raw_result_count must be non-negative")
        if self.normalized_result_count is not None and (
            not isinstance(self.normalized_result_count, int)
            or isinstance(self.normalized_result_count, bool)
            or self.normalized_result_count < 0
        ):
            raise ValueError("normalized_result_count must be None or a non-negative integer")
        if not self.attempted:
            if self.terminal_status is not None:
                raise ValueError("an unattempted observation cannot carry terminal status")
            if self.technical_failure_class is not None:
                raise ValueError("an unattempted observation cannot carry failure class")
            if self.raw_result_count != 0:
                raise ValueError("an unattempted observation must have zero raw results")
            if self.normalized_result_count is not None:
                raise ValueError("an unattempted observation cannot be normalized")
        elif self.normalized_result_count is not None and self.terminal_status is None:
            raise ValueError("a normalized observation requires a terminal status")
        if self.terminal_status is SearchTerminalStatus.TECHNICAL_FAILURE:
            try:
                failure_class = SearchTechnicalFailureClass(self.technical_failure_class)
            except (TypeError, ValueError) as exc:
                raise ValueError("technical failure observation requires safe failure class") from exc
            object.__setattr__(self, "technical_failure_class", failure_class)
        elif self.technical_failure_class is not None:
            raise ValueError("successful observation must not carry technical failure class")


@dataclass(frozen=True, slots=True)
class SearchExecutionResult:
    """Immutable mechanical result for one complete frozen Search plan."""

    plan: SearchPlan
    attempt_results: tuple[SearchAttemptResult, ...] = ()
    unattempted_items: tuple[SearchPlanItem, ...] = ()
    infrastructure_failure: SearchInfrastructureFailure | None = None
    observations: tuple[SearchObservation, ...] = ()
    # RC-88: plan items whose first attempt was RATE_LIMIT and that were sent
    # once more after the delay (observation only; the attempt result is the
    # retry's).
    rate_limit_retried_item_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.plan, SearchPlan):
            raise TypeError("SearchExecutionResult requires a SearchPlan")
        plan_items = {item.plan_item_id: item for item in self.plan.items}
        plan_order = {item_id: index for index, item_id in enumerate(plan_items)}

        attempts = tuple(self.attempt_results)
        if any(not isinstance(result, SearchAttemptResult) for result in attempts):
            raise TypeError("SearchExecutionResult attempts must be SearchAttemptResult values")
        attempt_ids = tuple(result.plan_item_id for result in attempts)
        if len(attempt_ids) != len(set(attempt_ids)):
            raise ValueError("SearchExecutionResult cannot contain duplicate attempt results")
        if any(item_id not in plan_items for item_id in attempt_ids):
            raise ValueError("SearchExecutionResult contains a foreign plan_item_id")

        unattempted = tuple(self.unattempted_items)
        if any(not isinstance(item, SearchPlanItem) for item in unattempted):
            raise TypeError("SearchExecutionResult unattempted items must be SearchPlanItem values")
        unattempted_ids = tuple(item.plan_item_id for item in unattempted)
        if len(unattempted_ids) != len(set(unattempted_ids)):
            raise ValueError("SearchExecutionResult cannot duplicate unattempted items")
        if any(item_id not in plan_items for item_id in unattempted_ids):
            raise ValueError("SearchExecutionResult contains a foreign unattempted plan_item_id")
        if set(attempt_ids) & set(unattempted_ids):
            raise ValueError("a plan item cannot be both attempted and unattempted")
        if set(attempt_ids) | set(unattempted_ids) != set(plan_items):
            raise ValueError("SearchExecutionResult must account for every frozen plan item")

        object.__setattr__(
            self,
            "attempt_results",
            tuple(sorted(attempts, key=lambda result: plan_order[result.plan_item_id])),
        )
        object.__setattr__(
            self,
            "unattempted_items",
            tuple(sorted(unattempted, key=lambda item: plan_order[item.plan_item_id])),
        )
        if self.infrastructure_failure is not None and not isinstance(
            self.infrastructure_failure, SearchInfrastructureFailure
        ):
            raise TypeError("SearchExecutionResult infrastructure_failure must be typed")

        observations = tuple(self.observations)
        if any(not isinstance(observation, SearchObservation) for observation in observations):
            raise TypeError("SearchExecutionResult observations must be SearchObservation values")
        observation_ids = tuple(observation.plan_item_id for observation in observations)
        if len(observation_ids) != len(set(observation_ids)):
            raise ValueError("SearchExecutionResult cannot duplicate observations")
        if any(item_id not in plan_items for item_id in observation_ids):
            raise ValueError("SearchExecutionResult observations contain a foreign plan_item_id")
        if set(observation_ids) != set(plan_items):
            raise ValueError("SearchExecutionResult requires exactly one observation per plan item")
        retried = tuple(self.rate_limit_retried_item_ids)
        if any(not isinstance(item_id, str) for item_id in retried) or len(retried) != len(set(retried)):
            raise ValueError("SearchExecutionResult rate-limit retries must be distinct plan item ids")
        if not set(retried) <= set(attempt_ids):
            raise ValueError("SearchExecutionResult rate-limit retries must be attempted plan items")
        object.__setattr__(
            self, "rate_limit_retried_item_ids", tuple(sorted(retried, key=lambda item_id: plan_order[item_id]))
        )
        attempt_by_id = {result.plan_item_id: result for result in attempts}
        unattempted_id_set = set(unattempted_ids)
        for observation in observations:
            item = plan_items[observation.plan_item_id]
            if not observation.planned:
                raise ValueError("execution observations must be planned")
            if (
                observation.market_id != item.market_id
                or observation.intent is not item.intent
                or observation.language_profile != item.language_profile
                or observation.query_family_id != item.query_family_id
                or observation.provider is not item.provider_target
            ):
                raise ValueError("SearchExecutionResult observation does not match frozen plan metadata")
            if observation.attempted:
                result = attempt_by_id.get(observation.plan_item_id)
                if result is None or observation.terminal_status is not result.status:
                    raise ValueError("attempt observation must match its terminal result")
                if observation.normalized_result_count is not None:
                    raise ValueError("execution observations must not contain normalization results")
                if result.status is SearchTerminalStatus.SUCCESS_ZERO_RESULTS:
                    if observation.raw_result_count != 0:
                        raise ValueError("zero-result observation must have zero raw results")
                elif result.status is SearchTerminalStatus.SUCCESS_WITH_RESULTS:
                    if observation.raw_result_count != len(result.results):
                        raise ValueError("successful observation raw count must match results")
                elif observation.technical_failure_class is not result.technical_failure_class:
                    raise ValueError("technical failure observation must match its result")
                if result.status is not SearchTerminalStatus.TECHNICAL_FAILURE and observation.technical_failure_class is not None:
                    raise ValueError("successful observation must not carry failure class")
            elif observation.plan_item_id not in unattempted_id_set:
                raise ValueError("unattempted observation must match an unattempted item")
        object.__setattr__(
            self,
            "observations",
            tuple(sorted(observations, key=lambda observation: plan_order[observation.plan_item_id])),
        )

    @property
    def plan_id(self) -> str:
        return self.plan.plan_id

    @property
    def execution_complete(self) -> bool:
        return not self.unattempted_items and self.infrastructure_failure is None

    @property
    def has_technical_failures(self) -> bool:
        return any(result.status is SearchTerminalStatus.TECHNICAL_FAILURE for result in self.attempt_results)


ACQUISITION_ID_VERSION = "acquisition-id-v1"
CANDIDATE_ID_VERSION = "candidate-id-v1"


def _canonical_identity_json(value: Mapping[str, Any]) -> bytes:
    """Serialize a mechanical identity input without text normalization."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class AcquisitionRecord:
    """One immutable raw discovery result and its frozen plan provenance."""

    plan_id: str
    plan_item: SearchPlanItem
    provider_result_ordinal: int
    raw_result: DiscoveryResult

    def __post_init__(self) -> None:
        if not isinstance(self.plan_id, str) or not self.plan_id.strip():
            raise ValueError("AcquisitionRecord requires plan_id")
        if not isinstance(self.plan_item, SearchPlanItem):
            raise TypeError("AcquisitionRecord requires a SearchPlanItem")
        if (
            not isinstance(self.provider_result_ordinal, int)
            or isinstance(self.provider_result_ordinal, bool)
            or self.provider_result_ordinal < 0
        ):
            raise ValueError("provider_result_ordinal must be a non-negative integer")
        if not isinstance(self.raw_result, DiscoveryResult):
            raise TypeError("AcquisitionRecord requires a DiscoveryResult")

    @property
    def acquisition_id(self) -> str:
        """Return the CandidateNormalizer-owned deterministic occurrence ID."""

        return acquisition_id_for(self)


def acquisition_id_for(record: AcquisitionRecord) -> str:
    """Build the versioned ID for one raw discovery occurrence."""

    if not isinstance(record, AcquisitionRecord):
        raise TypeError("acquisition_id_for requires an AcquisitionRecord")
    raw = record.raw_result
    payload = {
        "version": ACQUISITION_ID_VERSION,
        "plan_id": record.plan_id,
        "plan_item_id": record.plan_item.plan_item_id,
        "provider_result_ordinal": record.provider_result_ordinal,
        "raw_result": {
            "title": raw.title,
            "url": raw.url,
            "publisher": raw.publisher,
            "published_at": raw.published_at,
            "snippet": raw.snippet,
        },
    }
    return "acq_" + hashlib.sha256(_canonical_identity_json(payload)).hexdigest()


def candidate_id_for_url(url: str) -> str:
    """Build a candidate ID from a validated URL's exact representation."""

    if not isinstance(url, str) or not url:
        raise ValueError("candidate_id_for_url requires a non-empty URL string")
    payload = {"version": CANDIDATE_ID_VERSION, "url": url}
    return "cand_" + hashlib.sha256(_canonical_identity_json(payload)).hexdigest()


class CandidateNormalizationFailureClass(StrEnum):
    """Finite mechanical failure classes for the future normalizer boundary."""

    INVALID_ACQUISITION = "INVALID_ACQUISITION"
    INVALID_URL = "INVALID_URL"
    INTERNAL_FAILURE = "INTERNAL_FAILURE"


@dataclass(frozen=True, slots=True)
class CandidateNormalizationFailure:
    """Safe typed failure; raw payloads and exception text never belong here."""

    failure_class: CandidateNormalizationFailureClass

    def __post_init__(self) -> None:
        try:
            value = CandidateNormalizationFailureClass(self.failure_class)
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid CandidateNormalizationFailureClass") from exc
        object.__setattr__(self, "failure_class", value)


@dataclass(frozen=True, slots=True)
class AcquisitionOrigin:
    """Immutable association from one acquisition occurrence to one candidate."""

    acquisition_id: str
    record: AcquisitionRecord

    def __post_init__(self) -> None:
        if (
            not isinstance(self.acquisition_id, str)
            or re.fullmatch(r"acq_[0-9a-f]{64}", self.acquisition_id) is None
        ):
            raise ValueError("AcquisitionOrigin requires a canonical acquisition ID")
        if not isinstance(self.record, AcquisitionRecord):
            raise TypeError("AcquisitionOrigin requires an AcquisitionRecord")
        if self.acquisition_id != acquisition_id_for(self.record):
            raise ValueError("AcquisitionOrigin ID does not match its record")


@dataclass(frozen=True, slots=True)
class NormalizedCandidate:
    """One candidate with every immutable acquisition origin preserved."""

    candidate: CanonicalCandidate
    acquisition_origins: tuple[AcquisitionOrigin, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.candidate, CanonicalCandidate):
            raise TypeError("NormalizedCandidate requires a CanonicalCandidate")
        if self.candidate.candidate_id != candidate_id_for_url(self.candidate.url):
            raise ValueError("NormalizedCandidate candidate ID does not match candidate.url")
        origins = tuple(self.acquisition_origins)
        if not origins:
            raise ValueError("NormalizedCandidate requires acquisition origins")
        if any(not isinstance(origin, AcquisitionOrigin) for origin in origins):
            raise TypeError("acquisition_origins must contain AcquisitionOrigin values")
        ids = tuple(origin.acquisition_id for origin in origins)
        if len(ids) != len(set(ids)):
            raise ValueError("NormalizedCandidate acquisition origins must be unique")
        if any(origin.record.raw_result.url != self.candidate.url for origin in origins):
            raise ValueError("all acquisition origins must exactly match candidate.url")
        object.__setattr__(self, "acquisition_origins", tuple(sorted(origins, key=lambda item: item.acquisition_id)))


@dataclass(frozen=True, slots=True)
class CandidateNormalizationResult:
    """Immutable normalization result with no debug counts or domain outcomes."""

    normalized_candidates: tuple[NormalizedCandidate, ...] = ()

    def __post_init__(self) -> None:
        candidates = tuple(self.normalized_candidates)
        if any(not isinstance(candidate, NormalizedCandidate) for candidate in candidates):
            raise TypeError("normalized_candidates must contain NormalizedCandidate values")
        candidate_ids = tuple(item.candidate.candidate_id for item in candidates)
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("normalized candidate IDs must be unique")
        urls = tuple(item.candidate.url for item in candidates)
        if len(urls) != len(set(urls)):
            raise ValueError("normalized candidate URLs must be unique")
        origin_ids = [origin.acquisition_id for item in candidates for origin in item.acquisition_origins]
        if len(origin_ids) != len(set(origin_ids)):
            raise ValueError("acquisition IDs cannot map to multiple candidates")
        occurrence_records: dict[tuple[str, str, int], tuple[str, DiscoveryResult]] = {}
        for item in candidates:
            for origin in item.acquisition_origins:
                record = origin.record
                occurrence_key = (
                    record.plan_id,
                    record.plan_item.plan_item_id,
                    record.provider_result_ordinal,
                )
                prior = occurrence_records.get(occurrence_key)
                if prior is not None and prior != (origin.acquisition_id, record.raw_result):
                    raise ValueError("conflicting acquisition records share one occurrence identity")
                occurrence_records[occurrence_key] = (origin.acquisition_id, record.raw_result)
        object.__setattr__(self, "normalized_candidates", tuple(sorted(candidates, key=lambda item: item.candidate.candidate_id)))


@runtime_checkable
class SearchProvider(Protocol):
    """Phase 2B provider seam; implementations receive frozen plan items only."""

    def execute(self, request: SearchPlanItem) -> SearchAttemptResult:
        """Execute one technical discovery request and return a typed result."""


class SemanticProviderTechnicalFailure(RuntimeError):
    """A semantic provider call could not return a parseable response.

    Raised by provider transport after its single bounded retry for transient
    failures (timeout, connection, HTTP 429/5xx, unparseable outer/inner JSON),
    or immediately for a non-transient non-configuration HTTP status.  It is
    never a content decision: owners must propagate it unchanged.
    """

    def __init__(self, failure_class: str, *, attempts: int, transient: bool, task: str = "") -> None:
        if not isinstance(failure_class, str) or not failure_class.strip():
            failure_class = "UNKNOWN"
        self.failure_class = failure_class
        self.attempts = int(attempts)
        self.transient = bool(transient)
        self.task = task
        super().__init__(f"semantic provider technical failure: {failure_class}")


class EvidenceAcquisitionTechnicalFailure(RuntimeError):
    """RC-82 (section A.63): a source could not be acquired for a transient reason.

    EvidenceService raises it when a Google News discovery link still fails
    transiently (a connection error or timeout, HTTP 429 or 5xx) after its one
    retry. It is not an Evidence decision: the candidate becomes a disclosed
    TechnicalGap, never an Evidence rejection.
    """

    def __init__(self, failure_class: str, *, attempts: int, transient: bool = True) -> None:
        self.failure_class = failure_class if isinstance(failure_class, str) and failure_class.strip() else "UNKNOWN"
        self.attempts = int(attempts)
        self.transient = bool(transient)
        super().__init__(f"evidence acquisition technical failure: {self.failure_class}")


class SemanticProviderConfigurationFailure(RuntimeError):
    """Configuration or authentication failure; the formal run must stop."""

    def __init__(self, failure_class: str, *, task: str = "") -> None:
        self.failure_class = failure_class if isinstance(failure_class, str) and failure_class.strip() else "CONFIGURATION"
        self.task = task
        super().__init__(f"semantic provider configuration failure: {self.failure_class}")


class ProposalContractViolation(RuntimeError):
    """Marker for a parseable helper proposal that violates its contract.

    Owners raise it when a parseable proposal cannot be validated (Scope since
    RC-9, Taxonomy, Reportability, Writer, Validator).  It isolates the one
    subject as a disclosed technical gap, never a content decision, and it is
    never retried.  A subclass may carry a ``failure_class`` predicate.
    """


class TechnicalGapKind(StrEnum):
    TRANSIENT_FAILURE_AFTER_RETRY = "TRANSIENT_FAILURE_AFTER_RETRY"
    NON_TRANSIENT_PROVIDER_FAILURE = "NON_TRANSIENT_PROVIDER_FAILURE"
    PROPOSAL_CONTRACT_VIOLATION = "PROPOSAL_CONTRACT_VIOLATION"


TECHNICAL_GAP_STAGES = (
    "Evidence", "Scope", "EventIdentity", "Category", "Taxonomy", "Reportability", "Writer", "Validator",
)
CANDIDATE_GAP_STAGES = frozenset({"Evidence", "Scope"})


@dataclass(frozen=True, slots=True)
class TechnicalGap:
    """Execution disposition for one subject left unfinished by a technical failure.

    It is not an Evidence, Scope, Category, Taxonomy, Reportability, or
    Validation state.  The subject is excluded from this run and disclosed;
    an EventIdentity gap (RC-15) names a proposal batch or group whose records
    continue unmerged.
    """

    stage: str
    subject_id: str
    kind: TechnicalGapKind
    failure_class: str
    attempts: int = 0

    def __post_init__(self) -> None:
        if self.stage not in TECHNICAL_GAP_STAGES:
            raise ValueError("TechnicalGap stage is not a semantic stage")
        if not isinstance(self.subject_id, str) or not self.subject_id.strip():
            raise ValueError("TechnicalGap requires subject_id")
        object.__setattr__(self, "kind", TechnicalGapKind(self.kind))
        if not isinstance(self.failure_class, str) or not self.failure_class.strip():
            raise ValueError("TechnicalGap requires failure_class")
        if isinstance(self.attempts, bool) or not isinstance(self.attempts, int) or self.attempts < 0:
            raise ValueError("TechnicalGap attempts must be a non-negative integer")

    @classmethod
    def from_failure(cls, stage: str, subject_id: str, failure: BaseException) -> "TechnicalGap":
        if isinstance(failure, (SemanticProviderTechnicalFailure, EvidenceAcquisitionTechnicalFailure)):
            kind = (
                TechnicalGapKind.TRANSIENT_FAILURE_AFTER_RETRY
                if failure.transient
                else TechnicalGapKind.NON_TRANSIENT_PROVIDER_FAILURE
            )
            return cls(stage, subject_id, kind, failure.failure_class, failure.attempts)
        if isinstance(failure, ProposalContractViolation):
            failure_class = getattr(failure, "failure_class", None)
            return cls(
                stage,
                subject_id,
                TechnicalGapKind.PROPOSAL_CONTRACT_VIOLATION,
                failure_class if isinstance(failure_class, str) and failure_class else "PROPOSAL_INVALID",
                1,
            )
        raise TypeError("TechnicalGap requires a technical failure or proposal violation")


EVENT_TECHNICAL_FAILURES = (SemanticProviderTechnicalFailure, ProposalContractViolation)


class ReportabilityProposalViolation(ReportabilityStageFailure, ProposalContractViolation):
    """A parseable helper proposal violated the Reportability contract (RC-6).

    Only this EventGroup becomes a technical gap; it is never NOT_REPORTABLE.
    """
