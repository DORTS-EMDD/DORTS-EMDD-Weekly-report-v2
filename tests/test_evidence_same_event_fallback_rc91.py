"""RC-91 (section A.72): an unreadable candidate never drops its event when
another candidate of the same event is readable.

Evidence is decided per candidate (section 6); Event Identity groups only the
EVIDENCE_READY records (section 7), so the event is carried by any readable
member and no second, Evidence-side same-event decision is needed. These
offline tests lock that behaviour and the observer-only projection of a
SEMANTIC_MATCH rejection (the "source match" failure of recall item #42).
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest import TestCase

from src.weekly_report.contracts import EvidenceResult, EvidenceState, RejectReason
from src.weekly_report.selection_audit import _evidence
from tests.test_report_application import (
    MultiResultProvider,
    RecordingClassifier,
    RecordingEventIdentity,
    RecordingEvidenceService,
    RecordingScopeClassifier,
    RecordingTemporalRule,
    candidate_id_for_url,
)
from tests import test_report_application as _application_tests


class _TransportFailureEvidenceService(RecordingEvidenceService):
    """The second source fails as FETCH_TRANSPORT / HTTP 403 would."""

    def evaluate(self, candidate):
        self.calls.append(candidate)
        if candidate.candidate_id in self.rejected_ids:
            return EvidenceResult(
                candidate.candidate_id,
                EvidenceState.REJECTED,
                reject_reason=RejectReason.CONTENT_UNAVAILABLE,
                provenance={"evidence_rejection_gate": "FETCH_TRANSPORT"},
            )
        return EvidenceResult(candidate.candidate_id, EvidenceState.READY, substantive_content="authoritative fixture body")


class SameEventReadableCandidateTests(TestCase):
    _app = _application_tests.ReportApplicationTests._app

    def test_event_is_carried_by_the_readable_candidate_when_another_is_unreadable(self):
        unreadable = candidate_id_for_url("https://example.test/second")
        identity = RecordingEventIdentity(merge=True)
        classifier = RecordingClassifier()
        result = self._app(
            MultiResultProvider(),
            evidence_service=_TransportFailureEvidenceService(rejected_ids={unreadable}),
            scope_classifier=RecordingScopeClassifier(),
            temporal_rule=RecordingTemporalRule(),
            event_identity=identity,
            classifier=classifier,
        ).run("selected")

        readable = result.normalized_candidates[0].candidate.candidate_id
        self.assertNotEqual(readable, unreadable)
        # Event Identity sees only the readable record; the event exists once,
        # built from it, and the unreadable candidate stays a disclosed rejection.
        self.assertEqual([record.candidate.candidate_id for record in identity.calls[0]], [readable])
        self.assertEqual(len(result.event_identity_run.groups), 1)
        self.assertEqual(result.event_identity_run.groups[0].member_candidate_ids, (readable,))
        self.assertEqual(len(classifier.calls), 1)
        states = {item.candidate_id: item.state for item in result.evidence_results}
        self.assertEqual(states, {readable: EvidenceState.READY, unreadable: EvidenceState.REJECTED})

    def test_an_event_whose_every_candidate_is_unreadable_has_no_event(self):
        # Recall #42 in Run 46897932194: both candidates failed Evidence, so no
        # source could carry the event; nothing is rescued from a rejected page.
        identity = RecordingEventIdentity(merge=True)
        result = self._app(
            MultiResultProvider(),
            evidence_service=_TransportFailureEvidenceService(
                rejected_ids={candidate_id_for_url("https://example.test/first"), candidate_id_for_url("https://example.test/second")}
            ),
            scope_classifier=RecordingScopeClassifier(),
            temporal_rule=RecordingTemporalRule(),
            event_identity=identity,
        ).run("selected")

        self.assertEqual(identity.calls, [()])
        self.assertEqual(result.event_identity_run.groups, ())


class SemanticMatchObservationTests(TestCase):
    def _rejected(self, **provenance):
        return SimpleNamespace(
            state=EvidenceState.REJECTED,
            reject_reason=RejectReason.SOURCE_PAGE_MISMATCH,
            canonical_source_url="https://news.test/article",
            substantive_content="",
            provenance={"evidence_rejection_gate": "SEMANTIC_MATCH", **provenance},
        )

    def test_the_relation_returned_by_the_match_check_is_projected(self):
        entry = _evidence(self._rejected(raw_relation="UNCERTAIN", response_validation_result="valid"))
        self.assertEqual(entry["semantic_match"], {"relation": "UNCERTAIN", "response_validation_result": "valid", "error_type": None})

    def test_a_missing_relation_shows_why(self):
        entry = _evidence(self._rejected(raw_relation="", response_validation_result="invalid", error_type="InvalidSemanticJudgeResponse"))
        self.assertEqual(
            entry["semantic_match"],
            {"relation": None, "response_validation_result": "invalid", "error_type": "InvalidSemanticJudgeResponse"},
        )

    def test_values_outside_the_allowlist_are_withheld(self):
        entry = _evidence(self._rejected(raw_relation="the page says something else", response_validation_result="weird", error_type="a b"))
        self.assertEqual(
            entry["semantic_match"],
            {"relation": "OTHER_VALUE", "response_validation_result": "OTHER_VALUE", "error_type": "OTHER_VALUE"},
        )

    def test_other_gates_carry_no_semantic_match_entry(self):
        other = self._rejected(raw_relation="UNCERTAIN")
        other.provenance["evidence_rejection_gate"] = "FETCH_TRANSPORT"
        self.assertNotIn("semantic_match", _evidence(other))
