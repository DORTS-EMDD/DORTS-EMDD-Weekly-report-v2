"""Per-candidate selection audit: an observer-only projection (RC-31).

``build_selection_audit`` reads the ``ReportApplicationResult`` that the
authoritative owners already produced and lays out, for every normalized
candidate, what each stage decided and where (and why) the candidate stopped.
It re-derives nothing: every state and reason is copied from an owner result,
a TechnicalGap or a metadata exclusion, and the earliest terminal stage is the
first stage, in pipeline order, whose recorded outcome ends the candidate's
path. It makes no call, changes no result and takes part in no decision.

Bounded and secret-free: titles and highlights are truncated, at most two
event-focus sentences per candidate are quoted, and no article body, prompt,
provider response or credential is included.

RC-69 (section A.50): each Event carries ``category_exchange``, copied from the
Classifier's observer record (IDs, hashes, versions, the proposal's enum
values and raw subtype, cited sentence IDs, the validation outcome, and only
the short ``action_facts`` values the exposure policy admits). The audit only
adds the TechnicalGap failure class to a NO_PROPOSAL record; it computes no
Category.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import date
from hashlib import sha256
import json
from typing import Any

from .category_observation import (
    MAX_SERIALIZED_LENGTH,
    OUTCOME_NO_PROPOSAL,
    failure_class_value,
    serialized_length,
    unavailable_category_exchange,
)
from .contracts import EvidenceState, ScopeState
from .evidence_sentences import event_focus_sentences

SELECTION_AUDIT_VERSION = "selection-audit-v7"
STAGES = (
    "EVIDENCE",
    "SCOPE",
    "TEMPORAL",
    "EVENT_IDENTITY",
    "CATEGORY",
    "TAXONOMY",
    "REPORTABILITY",
    "ORDERING",
    "FORMAL_METADATA",
    "WRITER",
    "VALIDATION",
    "FINAL_REPORT",
)
_GAP_STAGE = {
    "Evidence": "EVIDENCE",
    "Scope": "SCOPE",
    "Category": "CATEGORY",
    "Taxonomy": "TAXONOMY",
    "Reportability": "REPORTABILITY",
    "Writer": "WRITER",
    "Validator": "VALIDATION",
}
_TITLE_LIMIT = 200
_HIGHLIGHT_LIMIT = 240
_HIGHLIGHT_SENTENCES = 2


def _value(value: Any) -> Any:
    """Enum members as their value; everything else unchanged."""

    return getattr(value, "value", value)


def _clip(text: Any, limit: int) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _gap(gap: Any) -> dict[str, Any]:
    return {"kind": _value(gap.kind), "failure_class": gap.failure_class}


def _evidence(result: Any) -> dict[str, Any]:
    provenance = dict(result.provenance or {})
    entry = {
        "state": _value(result.state),
        "reject_reason": _value(result.reject_reason),
        "rejection_gate": provenance.get("evidence_rejection_gate"),
        "canonical_source_url": result.canonical_source_url or None,
        # Section A.34: a hash (not text) so a replay reproduces exact-source identity.
        "content_sha256": sha256(result.substantive_content.encode("utf-8")).hexdigest() if result.substantive_content else None,
    }
    if provenance.get("evidence_rejection_gate") == "SOURCE_PROVENANCE":
        # RC-87 (observation only): which provenance check failed,
        # e.g. CANONICAL_OTHER_SITE or CANONICAL_RESOURCE_MISMATCH.
        entry["source_provenance_mismatch_reason"] = provenance.get("source_provenance_mismatch_reason")
    if provenance.get("evidence_rejection_gate") == "LINK_RESOLUTION":
        # RC-81 (observation only): the Google News request that failed and how.
        entry["link_resolution"] = {
            key: provenance.get(f"link_resolution_{key}")
            for key in ("step", "http_status", "transport_error")
        } | {"failure": provenance.get("link_resolution")}
    if provenance.get("evidence_rejection_gate") == "SEMANTIC_MATCH":
        # RC-91 (observation only): what the source-to-candidate match check
        # returned, so a SEMANTIC_MATCH rejection can be explained afterwards:
        # the helper's relation (DIFFERENT_EVENT / UNCERTAIN) or why no valid
        # relation was obtained. Allowlisted values only; no source text.
        entry["semantic_match"] = {
            "relation": _allowlisted(provenance.get("raw_relation"), _SEMANTIC_RELATIONS),
            "response_validation_result": _allowlisted(
                provenance.get("response_validation_result"), _SEMANTIC_VALIDATION_RESULTS
            ),
            "error_type": _identifier(provenance.get("error_type")),
        }
    return entry


_SEMANTIC_RELATIONS = frozenset({"SAME_EVENT", "DIFFERENT_EVENT", "UNCERTAIN"})
_SEMANTIC_VALIDATION_RESULTS = frozenset({"valid", "invalid", "timeout", "transport_error", "not_configured"})


def _allowlisted(value: Any, allowed: frozenset[str]) -> str | None:
    if value is None or value == "":
        return None
    return value if isinstance(value, str) and value in allowed else "OTHER_VALUE"


def _identifier(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return value if len(value) <= 80 and value.isascii() and value.replace("_", "").isalnum() else "OTHER_VALUE"


def _focus(evidence: Any, scope: Any) -> tuple[list[str], list[str]]:
    sentences = event_focus_sentences(
        evidence.substantive_content, dict(scope.provenance or {}).get("candidate_event_focus")
    )
    return (
        [sentence.sentence_id for sentence in sentences],
        [_clip(sentence.text, _HIGHLIGHT_LIMIT) for sentence in sentences[:_HIGHLIGHT_SENTENCES]],
    )


def _region(evidence: Any) -> dict[str, Any] | None:
    resolution = getattr(evidence.identity_facts, "region_resolution", None)
    if resolution is None:
        return None
    entry = {
        "basis": _value(resolution.basis),
        "region_id": resolution.region_id if resolution.established else None,
    }
    if not resolution.established and getattr(resolution, "diagnostic", ""):
        # RC-66, observation only: why EvidenceService could not establish it.
        entry["diagnostic"] = resolution.diagnostic
    unrecognized = tuple(getattr(resolution, "unrecognized_values", ()) or ())
    if unrecognized:
        # RC-88, observation only: metadata place names the geographic
        # reference did not recognise, for extending it later. The audit is
        # public: a value is shown only when it passes the RC-69 exposure
        # policy (at most 80 characters, no sentence, control or format
        # character, URL or token); otherwise only its SHA-256.
        entry["unrecognized_values"] = [
            {"field": field_name, "value": _exposed_place_name(value)} for field_name, value in unrecognized
        ]
    return entry


def _exposed_place_name(value: str) -> Any:
    from .category_observation import _withheld, exposure_violation

    reason = exposure_violation(value)
    return value if reason is None else _withheld(reason, value)


_PAIR_PROPOSALS = frozenset({"PROPOSAL_NOT_CONFIRMED", "PROPOSAL_REGION_CONFLICT"})


def _rejected_members(run: Any) -> list[dict[str, Any]]:
    """RC-40/RC-42: members a proposal group rejected, with the group and failure class."""

    rejected = []
    for diagnostic in getattr(run, "diagnostics", ()) or ():
        if diagnostic.reason != "PROPOSAL_MEMBER_REJECTED":
            continue
        group, _, failure_class = diagnostic.detail.rpartition("|")
        rejected.append({"group": group, "reason": failure_class, "candidate_ids": list(diagnostic.candidate_ids)})
    return sorted(rejected, key=lambda item: (item["group"], item["reason"]))


def _identity_diagnostics(run: Any) -> tuple[dict[str, Counter], dict[str, list[dict[str, str]]]]:
    """Per candidate: diagnostic reason counts, and each proposed pair left apart."""

    counts: dict[str, Counter] = {}
    proposals: dict[str, list[dict[str, str]]] = {}
    for diagnostic in getattr(run, "diagnostics", ()) or ():
        for candidate_id in diagnostic.candidate_ids:
            counts.setdefault(candidate_id, Counter())[diagnostic.reason] += 1
        if diagnostic.reason in _PAIR_PROPOSALS and len(diagnostic.candidate_ids) == 2:
            left, right = diagnostic.candidate_ids
            for candidate_id, other in ((left, right), (right, left)):
                proposals.setdefault(candidate_id, []).append(
                    {"with": other, "reason": diagnostic.reason, "detail": diagnostic.detail}
                )
    return counts, proposals


def _category_exchange(item: Any, gap: Any, gap_exchange: Any) -> dict[str, Any] | None:
    """RC-69: copy the Classifier's observer record; never raises, decides nothing."""

    try:
        record = None
        if item is not None:
            record = dict(getattr(item, "provenance", None) or {}).get("semantic_exchange")
        if record is None:
            record = gap_exchange
        if record is None:
            # A Category TechnicalGap whose failure carried no record (attach
            # failed) is shown explicitly, not as an Event that never reached Category.
            return unavailable_category_exchange("OBSERVATION_NOT_ATTACHED") if gap is not None else None
        copied = json.loads(json.dumps(record, ensure_ascii=False))
        validation = copied.get("validation")
        if gap is not None and isinstance(validation, dict) and validation.get("outcome") == OUTCOME_NO_PROPOSAL:
            validation["technical_failure_class"] = failure_class_value(gap.failure_class)
        if serialized_length(copied) > MAX_SERIALIZED_LENGTH:
            return unavailable_category_exchange("SIZE_BOUND")
        return copied
    except Exception:
        return unavailable_category_exchange()


def _event_outcomes(result: Any) -> dict[str, dict[str, Any]]:
    """Each Event's downstream outcome and its earliest terminal stage."""

    gaps = {(gap.stage, gap.subject_id): gap for gap in result.technical_gaps}
    category = {item.event_id: item for item in result.category_results or ()}
    downstream = {item.event_group.event_id: item for item in result.downstream_results or ()}
    order = {item.event_group.event_id: position for position, item in enumerate(result.ordered_results or (), start=1)}
    metadata = {item.event_id: item for item in result.formal_metadata or ()}
    exclusions = {item.event_id: item for item in result.metadata_exclusions}
    writer = {item.event_id for item in result.writer_blocks or ()}
    validation = result.validation_result
    passed = {item.metadata.event_id for item in (validation.passed if validation else ())}
    failed = {item.event_id: item for item in (validation.failed if validation else ())}
    final = {event.event_id: event for event in (result.final_report.events if result.final_report else ())}
    # RC-93: what assembly did with each event whose canonical source was flagged.
    link_safety_actions = {
        action.event_id: action
        for action in (getattr(result.final_report, "link_safety_actions", ()) if result.final_report else ())
    }
    try:
        category_gap_exchanges = dict(getattr(result, "category_gap_exchanges", ()) or ())
    except Exception:
        category_gap_exchanges = {}

    outcomes: dict[str, dict[str, Any]] = {}
    for group in getattr(result.event_identity_run, "groups", ()) or ():
        event_id = group.event_id
        outcome: dict[str, Any] = {
            "event_id": event_id,
            "member_candidate_ids": list(group.member_candidate_ids),
            "canonical_candidate_id": group.canonical_candidate_id,
        }
        steps: list[tuple[str, str | None]] = []

        def gap_or(stage_key: str, stage: str) -> str | None:
            gap = gaps.get((stage_key, event_id))
            if gap is not None:
                outcome[stage.lower()] = {"technical_gap": _gap(gap)}
                return f"TECHNICAL_GAP:{_value(gap.kind)}:{gap.failure_class}"
            return None

        reason = gap_or("Category", "CATEGORY")
        item = category.get(event_id)
        if reason is None and item is not None:
            outcome["category"] = {
                "state": _value(item.category_state),
                "primary_category": item.primary_category,
                "subtype": item.subtype,
                "resolution_reason": _value(item.category_resolution_reason),
                # RC-94: the E&M system code of the Category result.
                "em_system": _value(getattr(item, "em_system", None)),
            }
            if _value(item.category_state) != "CATEGORY_ASSIGNED":
                reason = _value(item.category_resolution_reason) or _value(item.category_state)
        steps.append(("CATEGORY", reason if reason or item is not None else "NOT_REACHED"))
        outcome["category_exchange"] = _category_exchange(
            item, gaps.get(("Category", event_id)), category_gap_exchanges.get(event_id)
        )

        flow = downstream.get(event_id)
        reason = gap_or("Taxonomy", "TAXONOMY")
        if reason is None and flow is not None:
            taxonomy = flow.taxonomy_result
            outcome["taxonomy"] = {
                "state": _value(taxonomy.taxonomy_state),
                "systems": [system.display_label for system in taxonomy.systems],
                "resolution_reason": _value(taxonomy.taxonomy_resolution_reason),
            }
            if _value(taxonomy.taxonomy_state) != "TAXONOMY_EVALUATED":
                reason = _value(taxonomy.taxonomy_resolution_reason) or _value(taxonomy.taxonomy_state)
        steps.append(("TAXONOMY", reason if reason or flow is not None else "NOT_REACHED"))

        reason = gap_or("Reportability", "REPORTABILITY")
        reportability = getattr(flow, "reportability_result", None)
        if reason is None and reportability is not None:
            outcome["reportability"] = {
                "state": _value(reportability.reportability_state),
                "reason": _value(reportability.reportability_reason),
            }
            if _value(reportability.reportability_state) != "REPORTABLE":
                reason = _value(reportability.reportability_reason) or _value(reportability.reportability_state)
        steps.append(("REPORTABILITY", reason if reason or reportability is not None else "NOT_REACHED"))

        outcome["ordering_position"] = order.get(event_id)
        steps.append(("ORDERING", None if event_id in order else "NOT_REACHED"))

        exclusion = exclusions.get(event_id)
        meta = metadata.get(event_id)
        if meta is not None:
            outcome["formal_metadata"] = {
                "display_date": meta.display_date,
                "country": meta.country,
                "country_basis": _value(meta.country_basis),
                "transit_system_name": meta.transit_system_name,
                "transit_system_basis": _value(meta.transit_system_basis),
                "location": meta.location,
                "source_display": meta.source_display,
                "source_url": meta.source_url,
                "diagnostics": sorted({_value(item.reason) for item in meta.diagnostics}),
            }
        elif exclusion is not None:
            outcome["formal_metadata"] = {"exclusion_reason": _value(exclusion.reason)}
        steps.append(
            ("FORMAL_METADATA", _value(exclusion.reason) if exclusion is not None else (None if meta is not None else "NOT_REACHED"))
        )

        steps.append(("WRITER", gap_or("Writer", "WRITER") or (None if event_id in writer else "NOT_REACHED")))

        reason = gap_or("Validator", "VALIDATION")
        if reason is None and event_id in failed:
            failure = failed[event_id]
            outcome["validation"] = {"outcome": "FAIL", "reasons": list(failure.reasons), "corrected": failure.corrected}
            reason = "FAIL:" + ",".join(failure.reasons)
        elif reason is None and event_id in passed:
            outcome["validation"] = {"outcome": "PASS"}
        steps.append(("VALIDATION", reason if reason or event_id in passed else "NOT_REACHED"))

        included = event_id in final
        outcome["final_report_included"] = included
        if included:
            outcome["headline"] = final[event_id].headline
        action = link_safety_actions.get(event_id)
        if action is not None:
            outcome["link_safety"] = _link_safety_action(action)
        removed = action is not None and _value(action.kind) == "REMOVED"
        removed_reason = None
        if removed:
            # RC-94: LOCAL_BLOCKLIST when only the local blocklist excluded it.
            removed_reason = "LOCAL_BLOCKLIST" if action.blocklist_only else "LINK_SAFETY_FLAGGED"
        steps.append(("FINAL_REPORT", None if included else (removed_reason or "NOT_REACHED")))

        terminal = next(((stage, reason) for stage, reason in steps if reason is not None), ("FINAL_REPORT", "INCLUDED"))
        outcome["terminal_stage"], outcome["terminal_reason"] = terminal
        outcomes[event_id] = outcome
    return outcomes


def _link_safety_action(action: Any) -> dict[str, Any]:
    return {
        "action": _value(action.kind),
        "flagged_url": action.flagged_url,
        "reasons": [_value(reason) for reason in action.reasons],
        "threat_types": list(action.threat_types),
        "replacement_candidate_id": action.replacement_candidate_id,
        "replacement_url": action.replacement_url,
    }


def _link_safety(result: Any) -> dict[str, Any] | None:
    """RC-93 (section A.74): the run's Safe Browsing check; flagged URLs with
    threat types and query time. Never the API key (the result does not hold it)."""

    verdict = getattr(result, "link_safety", None)
    if verdict is None:
        return None
    return {
        **verdict.projection(),
        "queried_at": verdict.queried_at,
        "flagged": [
            {"url": url, "threat_types": list(types), "queried_at": verdict.queried_at}
            for url, types in sorted(verdict.flagged.items())
        ],
    }


def build_selection_audit(
    result: Any,
    *,
    period_start: date | None = None,
    period_end: date | None = None,
) -> dict[str, Any]:
    """Project every normalized candidate's path through the owners' results."""

    normalized = getattr(result.normalization_result, "normalized_candidates", ()) or ()
    gaps = {(gap.stage, gap.subject_id): gap for gap in result.technical_gaps}
    evidence = {item.candidate_id: item for item in result.evidence_results or ()}
    scope = {item.candidate_id: item for item in result.scope_results or ()}
    temporal = {item.candidate_id: item for item in result.temporal_results or ()}
    records = {item.candidate.candidate_id for item in result.event_identity_records or ()}
    run = result.event_identity_run
    event_of = {
        candidate_id: group
        for group in (getattr(run, "groups", ()) or ())
        for candidate_id in group.member_candidate_ids
    }
    identity_diagnostics, identity_proposals = _identity_diagnostics(run)
    rejected_scope = dict(getattr(result, "scope_rejected_proposals", ()) or ())
    scope_corrections = dict(getattr(result, "scope_corrections", ()) or ())
    rejected_members = _rejected_members(run)
    events = _event_outcomes(result)

    candidates: list[dict[str, Any]] = []
    for item in normalized:
        candidate = item.candidate
        candidate_id = candidate.candidate_id
        entry: dict[str, Any] = {
            "candidate_id": candidate_id,
            "discovery_title": _clip(candidate.title, _TITLE_LIMIT),
            "publisher": candidate.publisher or None,
            "published_at": candidate.published_at or None,
            "discovery_intent": candidate.discovery_intent or None,
        }
        terminal: tuple[str, str] | None = None

        def stop(stage: str, reason: str) -> None:
            nonlocal terminal
            if terminal is None:
                terminal = (stage, reason)

        found = evidence.get(candidate_id)
        gap = gaps.get(("Evidence", candidate_id))
        if gap is not None:
            entry["evidence"] = {"technical_gap": _gap(gap)}
            stop("EVIDENCE", f"TECHNICAL_GAP:{_value(gap.kind)}:{gap.failure_class}")
        elif found is None:
            stop("EVIDENCE", "NOT_REACHED")
        else:
            entry["evidence"] = _evidence(found)
            entry["region"] = _region(found)
            if found.state is not EvidenceState.READY:
                gate = entry["evidence"]["rejection_gate"]
                stop("EVIDENCE", f"{_value(found.reject_reason)}" + (f"|{gate}" if gate else ""))

        if terminal is None:
            gap = gaps.get(("Scope", candidate_id))
            judged = scope.get(candidate_id)
            if gap is not None:
                entry["scope"] = {"technical_gap": _gap(gap)}
                if candidate_id in rejected_scope:
                    # RC-66: IDs-only shape of the rejected proposal.
                    entry["scope"]["rejected_proposal"] = dict(rejected_scope[candidate_id])
                if candidate_id in scope_corrections:
                    # RC-75: IDs-only record of the one correction request.
                    entry["scope"]["correction"] = dict(scope_corrections[candidate_id])
                stop("SCOPE", f"TECHNICAL_GAP:{_value(gap.kind)}:{gap.failure_class}")
            elif judged is None:
                stop("SCOPE", "NOT_REACHED")
            else:
                sentence_ids, highlights = _focus(found, judged)
                entry["scope"] = {
                    "state": _value(judged.state),
                    "diagnostic": _value(judged.diagnostic),
                    "event_focus_sentence_ids": sentence_ids,
                }
                if candidate_id in scope_corrections:
                    entry["scope"]["correction"] = dict(scope_corrections[candidate_id])
                entry["evidence_highlights"] = highlights
                if judged.state is not ScopeState.IN_SCOPE:
                    stop("SCOPE", f"{_value(judged.state)}|{_value(judged.diagnostic)}")

        if terminal is None:
            dated = temporal.get(candidate_id)
            if dated is None:
                stop("TEMPORAL", "NOT_REACHED")
            else:
                entry["temporal"] = {
                    "date_valid": dated.date_valid,
                    "diagnostic": _value(dated.diagnostic),
                    "controlling_date": dated.controlling_calendar_date.isoformat()
                    if dated.controlling_calendar_date
                    else None,
                    "controlling_date_kind": _value(dated.controlling_date_kind),
                    # RC-66, observation only: the kinds of the source date
                    # facts EvidenceService supplied (no values). An empty
                    # list under DATE_PROVENANCE_INVALID means a discovery-only
                    # date; a non-empty one means facts without valid provenance.
                    "source_date_fact_kinds": sorted(
                        _value(fact.date_kind) for fact in (getattr(found, "source_date_facts", ()) or ())
                    ),
                }
                if not dated.date_valid:
                    stop("TEMPORAL", str(_value(dated.diagnostic)))

        if terminal is None:
            group = event_of.get(candidate_id)
            if candidate_id not in records or group is None:
                stop("EVENT_IDENTITY", "NOT_REACHED")
            else:
                entry["event_identity"] = {
                    "event_id": group.event_id,
                    "merged_with": [other for other in group.member_candidate_ids if other != candidate_id],
                    "canonical": group.canonical_candidate_id == candidate_id,
                    "diagnostics": dict(sorted(identity_diagnostics.get(candidate_id, Counter()).items())),
                    # Proposed SAME_EVENT pairs that stayed apart, and why (RC-22, RC-31).
                    "proposals_not_merged": sorted(
                        identity_proposals.get(candidate_id, ()), key=lambda item: (item["with"], item["reason"])
                    ),
                    # RC-32: the sentences the grouping request carried for this record.
                    "proposal_excerpt_sentence_ids": list(
                        dict(getattr(run, "proposal_excerpts", {}) or {}).get(candidate_id, ())
                    ),
                    # RC-40/RC-42: proposal groups that rejected this record as a member.
                    "proposal_member_rejected": [
                        {"group": item["group"], "reason": item["reason"]}
                        for item in rejected_members
                        if candidate_id in item["candidate_ids"]
                    ],
                    # Section A.33: proposal groups whose confirmation accepted a pair of this record.
                    "proposal_confirmed_by": sorted(
                        diagnostic.detail.rpartition("|pairs=")[0]
                        for diagnostic in getattr(run, "diagnostics", ()) or ()
                        if diagnostic.reason == "PROPOSAL_CONFIRMED" and candidate_id in diagnostic.candidate_ids
                    ),
                }
                outcome = events[group.event_id]
                entry["event"] = {
                    key: value
                    for key, value in outcome.items()
                    if key not in {"event_id", "member_candidate_ids", "canonical_candidate_id", "category_exchange"}
                }
                stop(outcome["terminal_stage"], outcome["terminal_reason"])

        entry["terminal_stage"], entry["terminal_reason"] = terminal or ("FINAL_REPORT", "INCLUDED")
        entry["final_report_included"] = entry["terminal_stage"] == "FINAL_REPORT" and entry["terminal_reason"] == "INCLUDED"
        candidates.append(entry)

    candidates.sort(key=lambda entry: (STAGES.index(entry["terminal_stage"]), entry["candidate_id"]), reverse=False)
    return {
        "audit_version": SELECTION_AUDIT_VERSION,
        "observer_only": True,
        "period": None if period_start is None or period_end is None else {
            "start": period_start.isoformat(),
            "end": period_end.isoformat(),
        },
        "report_id": result.final_report.report_id if result.final_report is not None else None,
        "candidate_count": len(candidates),
        "event_count": len(events),
        "final_report_event_count": sum(1 for outcome in events.values() if outcome["final_report_included"]),
        "terminal_stage_distribution": dict(
            sorted(Counter(entry["terminal_stage"] for entry in candidates).items(), key=lambda kv: STAGES.index(kv[0]))
        ),
        "terminal_reason_distribution": dict(
            sorted(Counter(f"{entry['terminal_stage']}:{entry['terminal_reason']}" for entry in candidates).items())
        ),
        # RC-83 (section A.64): the run-level link-resolution gate counts.
        "link_resolution_gate": (
            None if getattr(result, "link_resolution_gate", None) is None else result.link_resolution_gate.projection()
        ),
        "link_safety": _link_safety(result),
        "event_identity_excerpt_limits": getattr(run, "proposal_excerpt_limits", "") or None,
        "event_identity_rejected_members": rejected_members,
        # Section A.34 (observation only): every helper exchange, IDs only, for
        # an exact offline replay (scripts/event_identity_replay.py).
        "event_identity_exchanges": [dict(exchange) for exchange in getattr(run, "proposal_exchanges", ()) or ()],
        # RC-79 (section A.60): the Python candidate pairs (IDs only), so a
        # replay nominates exactly the pairs the run nominated.
        "event_identity_python_candidates": sorted(
            list(diagnostic.candidate_ids)
            for diagnostic in getattr(run, "diagnostics", ()) or ()
            if diagnostic.reason == "PYTHON_CANDIDATE"
        ),
        "event_identity_technical_gaps": sorted(
            f"{gap.subject_id}:{_value(gap.kind)}:{gap.failure_class}"
            for gap in result.technical_gaps
            if gap.stage == "EventIdentity"
        ),
        "events": sorted(events.values(), key=lambda outcome: (outcome["ordering_position"] or 10**6, outcome["event_id"])),
        "candidates": candidates,
    }


def selection_audit_mapping_is_bounded(audit: Mapping[str, Any]) -> bool:
    """True when no quoted text exceeds the audit's bounds (for tests and shells)."""

    for entry in audit.get("candidates", ()):
        if len(entry.get("discovery_title", "")) > _TITLE_LIMIT:
            return False
        highlights = entry.get("evidence_highlights", ())
        if len(highlights) > _HIGHLIGHT_SENTENCES or any(len(text) > _HIGHLIGHT_LIMIT for text in highlights):
            return False
        if "category_exchange" in entry.get("event", {}):
            return False
    for outcome in audit.get("events", ()):
        exchange = outcome.get("category_exchange")
        if exchange is not None and serialized_length(exchange) > MAX_SERIALIZED_LENGTH:
            return False
    return True


__all__ = ["SELECTION_AUDIT_VERSION", "STAGES", "build_selection_audit", "selection_audit_mapping_is_bounded"]
