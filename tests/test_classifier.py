"""Owner-level contract tests for the V2 Category Classifier."""

from __future__ import annotations

import json
import unittest

from src.weekly_report.classifier import (
    CategoryCitation,
    CategoryProposalViolation,
    CategorySemanticRequest,
    CategorySemanticResponse,
    CategorySourceEvidence,
    Classifier,
)
from src.weekly_report.contracts import (
    CanonicalCandidate,
    CategoryId,
    CategoryResolutionReason,
    CategoryResult,
    CategoryState,
    EvidenceResult,
    EvidenceState,
    EventGroup,
    EventIdentityFacts,
    EventIdentityRecord,
    RejectReason,
    ScopeDiagnostic,
    ScopeResult,
    ScopeState,
    SourceDateKind,
    TemporalDiagnostic,
    TechnicalGap,
    TechnicalGapKind,
    TemporalResult,
    UnresolvedClaim,
)


def _record(
    candidate_id: str,
    body: str,
    *,
    evidence_state: EvidenceState = EvidenceState.READY,
    scope_state: ScopeState = ScopeState.IN_SCOPE,
    date_valid: bool = True,
    identity_facts: EventIdentityFacts | None = None,
) -> EventIdentityRecord:
    candidate = CanonicalCandidate(
        candidate_id=candidate_id,
        title="PRIVATE_TITLE_TOKEN",
        url="https://private.invalid/PRIVATE_URL_TOKEN?category=procurement",
        publisher="PRIVATE_PUBLISHER_TOKEN",
        published_at="PRIVATE_DATE_TOKEN",
        discovery_intent="PRIVATE_QUERY_TOKEN",
        search_snippet="PRIVATE_SNIPPET_TOKEN",
    )
    evidence = EvidenceResult(
        candidate_id=candidate_id,
        state=evidence_state,
        canonical_source_url="https://private.invalid/PRIVATE_CANONICAL_URL_TOKEN",
        source_type="private-source-type",
        substantive_content=body if evidence_state is EvidenceState.READY else "",
        provenance={"domain": "PRIVATE_DOMAIN_TOKEN", "fetch_rank": 91},
        reject_reason=(
            RejectReason.CONTENT_UNAVAILABLE
            if evidence_state is EvidenceState.REJECTED
            else None
        ),
        identity_facts=identity_facts,
    )
    scope = ScopeResult(
        candidate_id=candidate_id,
        state=scope_state,
        diagnostic=(
            ScopeDiagnostic.NON_URBAN_RAIL
            if scope_state is ScopeState.OUT_OF_SCOPE
            else ScopeDiagnostic.NONE
        ),
    )
    temporal = TemporalResult(
        candidate_id=candidate_id,
        date_valid=date_valid,
        diagnostic=(
            TemporalDiagnostic.NONE
            if date_valid
            else TemporalDiagnostic.OUT_OF_RANGE
        ),
    )
    return EventIdentityRecord(candidate, evidence, scope, temporal)


def _group(
    records: tuple[EventIdentityRecord, ...],
    *,
    event_id: str = "event-1",
    unresolved_claims: tuple[UnresolvedClaim, ...] = (),
) -> EventGroup:
    member_ids = tuple(sorted(record.candidate.candidate_id for record in records))
    return EventGroup(
        event_id=event_id,
        member_candidate_ids=member_ids,
        canonical_candidate_id=member_ids[0],
        identity_basis=(),
        unresolved_claims=unresolved_claims,
    )


def _span(request, index: int = 0, sentence_ids: tuple[str, ...] = ("S1",)) -> dict[str, object]:
    """RC-16 citation of the index-th source by its Python-assigned reference."""

    return {"source_ref": f"M{index + 1}", "sentence_ids": list(sentence_ids)}


def _source_for_test(candidate_id: str, body: str) -> CategorySourceEvidence:
    return CategorySourceEvidence(candidate_id, body, {})


# RC-80 (section A.61): the helper proposes a principal action; these are the
# actions that the Classifier's fixed table maps to each Category.
_ACTION_FOR = {
    CategoryId.TECHNICAL_DEVELOPMENT: "TECHNOLOGY_TRIAL_OR_DEPLOYMENT",
    CategoryId.INCIDENT: "INCIDENT_OR_FAILURE",
    CategoryId.OPERATIONAL_CHANGE: "SERVICE_CHANGE",
    CategoryId.PROCUREMENT: "FORMAL_PROCUREMENT_ACTION",
    CategoryId.NORMATIVE_CHANGE: "NORMATIVE_ACTION",
}


def _assigned_response(request: CategorySemanticRequest, category_id, subtype="pilot"):
    return {
        "principal_action": _ACTION_FOR.get(category_id, str(category_id)),
        "unresolved_reason": None,
        "subtype": subtype, "announced_opening_date": None, "authorization_terms": None, "em_system": "NONE",
        "citations": [_span(request)],
    }


def _unresolved_response(request: CategorySemanticRequest, reason, citations=None):
    return {
        "principal_action": None,
        "unresolved_reason": reason.value,
        "subtype": None, "announced_opening_date": None, "authorization_terms": None, "em_system": None,
        "citations": citations or [_span(request)],
    }


class _Helper:
    def __init__(self, response=None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.requests: list[CategorySemanticRequest] = []

    def __call__(self, request: CategorySemanticRequest):
        self.requests.append(request)
        if self.error:
            raise self.error
        return self.response(request) if callable(self.response) else self.response


class ClassifierTests(unittest.TestCase):
    def test_all_five_canonical_categories_are_constructed_by_the_owner(self):
        record = _record("C1", "The operator began a technical pilot on the metro line.")
        group = _group((record,))
        for category_id in CategoryId:
            helper = _Helper(lambda request, cid=category_id: _assigned_response(request, cid))
            result = Classifier(helper).classify(group, (record,))
            self.assertEqual(result.category_state, CategoryState.CATEGORY_ASSIGNED)
            self.assertEqual(result.primary_category_id, category_id)
            self.assertEqual(result.primary_category, category_id.display_label)
            self.assertEqual(result.classification_reason, f"PRINCIPAL_ACTION_{category_id.value}")
            self.assertEqual(result.subtype, "pilot")
            self.assertIsNone(result.category_resolution_reason)

    def test_assigned_subtype_is_optional_and_pattern_applies_when_present(self):
        record = _record("C1", "The operator formally awarded a contract.")
        group = _group((record,))

        for subtype in (None, "award"):
            with self.subTest(subtype=subtype):
                result = Classifier(
                    _Helper(
                        lambda request, subtype=subtype: _assigned_response(
                            request, CategoryId.PROCUREMENT, subtype
                        )
                    )
                ).classify(group, (record,))
                self.assertEqual(result.category_state, CategoryState.CATEGORY_ASSIGNED)
                self.assertEqual(result.primary_category_id, CategoryId.PROCUREMENT)
                self.assertEqual(result.subtype, subtype)

        accepted_without_subtype = CategoryResult(
            category_state=CategoryState.CATEGORY_ASSIGNED,
            event_id="event-1",
            primary_category_id=CategoryId.PROCUREMENT,
            primary_category=CategoryId.PROCUREMENT.display_label,
            subtype=None,
            classification_reason="PRINCIPAL_ACTION_PROCUREMENT",
        )
        self.assertIsNone(accepted_without_subtype.subtype)

        with self.assertRaises(ValueError):
            CategoryResult(
                category_state=CategoryState.CATEGORY_ASSIGNED,
                event_id="event-1",
                primary_category_id=CategoryId.PROCUREMENT,
                primary_category=CategoryId.PROCUREMENT.display_label,
                subtype="Invalid-Subtype",
                classification_reason="PRINCIPAL_ACTION_PROCUREMENT",
            )

    def test_invalid_non_null_assigned_subtype_fails_closed(self):
        record = _record("C1", "The operator formally awarded a contract.")
        classifier = Classifier(
            _Helper(
                lambda request: _assigned_response(
                    request, CategoryId.PROCUREMENT, "Invalid-Subtype"
                )
            )
        )
        with self.assertRaises(CategoryProposalViolation):
            classifier.classify(_group((record,)), (record,))

    def test_an_unresolved_outcome_carries_no_subtype(self):
        # RC-80: subtype describes a Category; an action that maps to no
        # Category has none to describe, so the result keeps no subtype.
        record = _record("C1", "No category-defining action is established.")

        def no_category_with_subtype(request):
            return {"principal_action": "PROJECT_STEP", "unresolved_reason": None, "subtype": "award", "announced_opening_date": None, "authorization_terms": None, "em_system": "NONE", "citations": [_span(request)]}

        result = Classifier(_Helper(no_category_with_subtype)).classify(_group((record,)), (record,))
        self.assertIs(result.category_state, CategoryState.CATEGORY_UNRESOLVED)
        self.assertEqual(result.category_resolution_reason, CategoryResolutionReason.NO_CATEGORY_DEFINING_ACTION)
        self.assertIsNone(result.subtype)
        self.assertEqual(result.provenance["principal_action"], "PROJECT_STEP")

    def test_not_evaluated_is_an_uninvoked_stage_state(self):
        result = CategoryResult.not_evaluated()
        self.assertEqual(result.category_state, CategoryState.NOT_EVALUATED)
        self.assertIsNone(result.primary_category_id)
        self.assertIsNone(result.primary_category)
        self.assertIsNone(result.subtype)
        self.assertIsNone(result.classification_reason)
        self.assertIsNone(result.category_resolution_reason)

    def test_request_contains_only_source_bodies_and_evidenced_action_facts(self):
        facts = EventIdentityFacts(
            event_key="PRIVATE_EVENT_KEY_TOKEN",
            action="award",
            lifecycle_step="supplier selection",
            subject="radio equipment",
            occurrence_date="PRIVATE_OCCURRENCE_DATE_TOKEN",
            non_identity_claims={"contract_amount": "USD 2M"},
            evidence_references=("PRIVATE_EVIDENCE_REFERENCE_TOKEN",),
        )
        record = _record(
            "C1",
            "The operator formally awarded the radio equipment contract.",
            identity_facts=facts,
        )
        helper = _Helper(lambda request: _assigned_response(request, CategoryId.PROCUREMENT, "award"))
        result = Classifier(helper).classify(_group((record,)), (record,))
        payload = json.dumps(helper.requests[0].as_payload(), ensure_ascii=False)
        for forbidden in (
            "PRIVATE_TITLE_TOKEN",
            "PRIVATE_URL_TOKEN",
            "PRIVATE_CANONICAL_URL_TOKEN",
            "PRIVATE_PUBLISHER_TOKEN",
            "PRIVATE_DATE_TOKEN",
            "PRIVATE_QUERY_TOKEN",
            "PRIVATE_SNIPPET_TOKEN",
            "PRIVATE_DOMAIN_TOKEN",
            "PRIVATE_EVENT_KEY_TOKEN",
            "PRIVATE_OCCURRENCE_DATE_TOKEN",
            "PRIVATE_EVIDENCE_REFERENCE_TOKEN",
            "fetch_rank",
        ):
            self.assertNotIn(forbidden, payload)
        self.assertIn("supplier selection", payload)
        self.assertIn("contract_amount", payload)
        self.assertEqual(result.primary_category_id, CategoryId.PROCUREMENT)

    def test_sources_are_preserved_separately_and_input_order_does_not_matter(self):
        first = _record("C1", "English source: a technical pilot began.")
        second = _record("C2", "中文來源：技術試驗已開始。")
        group = _group((first, second))
        seen_payloads = []
        for order in ((first, second), (second, first)):
            helper = _Helper(lambda request: seen_payloads.append(request.as_payload()) or _assigned_response(request, CategoryId.TECHNICAL_DEVELOPMENT))
            Classifier(helper).classify(group, order)
        self.assertEqual(seen_payloads[0], seen_payloads[1])
        sources = seen_payloads[0]["sources"]
        self.assertEqual(len(sources), 2)
        self.assertEqual([source["source_ref"] for source in sources], ["M1", "M2"])
        self.assertNotEqual(sources[0]["sentences"], sources[1]["sentences"])
        self.assertNotIn("C1", json.dumps(seen_payloads[0]))

    def test_irrelevant_event_identity_claim_conflict_does_not_block_category(self):
        first = _record("C1", "An unexpected traction-power failure stopped service.")
        second = _record("C2", "The same traction-power failure stopped service.")
        group = _group(
            (first, second),
            unresolved_claims=(
                UnresolvedClaim("service_duration_minutes", (("C1", "42"), ("C2", "47"))),
            ),
        )
        helper = _Helper(lambda request: _assigned_response(request, CategoryId.INCIDENT, "technical_accident"))
        result = Classifier(helper).classify(group, (first, second))
        self.assertEqual(result.primary_category_id, CategoryId.INCIDENT)
        self.assertIn("service_duration_minutes", helper.requests[0].as_payload()["unresolved_event_claims"][0]["claim_key"])
        guidance = " ".join(helper.requests[0].as_payload()["guidance"])
        self.assertIn("Differences only in duration, count, magnitude", guidance)
        self.assertIn("never name a Category", guidance)

    def test_minor_safety_incident_without_service_impact_can_be_assigned_incident(self):
        record = _record(
            "C1",
            "A passenger fell and received a minor injury in an urban-rail station. "
            "No train, system, evacuation, service, or project impact occurred.",
        )
        helper = _Helper(
            lambda request: _assigned_response(request, CategoryId.INCIDENT, None)
        )

        result = Classifier(helper).classify(_group((record,)), (record,))

        self.assertEqual(result.category_state, CategoryState.CATEGORY_ASSIGNED)
        self.assertEqual(result.primary_category_id, CategoryId.INCIDENT)
        self.assertIsNone(result.category_resolution_reason)
        guidance = " ".join(helper.requests[0].as_payload()["guidance"])
        self.assertIn("An actual passenger, staff or public safety incident", guidance)
        self.assertIn("Severity and report value do not determine the action", guidance)

    def test_category_unresolved_has_no_assigned_fields_or_reportability(self):
        first = _record("C1", "The source reports a technical trial began.")
        second = _record("C2", "The source says a supplier award occurred and no trial began.")

        def response(request):
            return _unresolved_response(
                request, CategoryResolutionReason.CONFLICTING_CATEGORY_DEFINING_CLAIMS, [_span(request), _span(request, 1)]
            )

        result = Classifier(_Helper(response)).classify(
            _group((first, second)), (first, second)
        )
        self.assertEqual(result.category_state, CategoryState.CATEGORY_UNRESOLVED)
        self.assertEqual(
            result.category_resolution_reason,
            CategoryResolutionReason.CONFLICTING_CATEGORY_DEFINING_CLAIMS,
        )
        self.assertIsNone(result.primary_category_id)
        self.assertIsNone(result.primary_category)
        self.assertIsNone(result.subtype)
        self.assertEqual(result.classification_reason, "CATEGORY_UNRESOLVED")
        self.assertFalse(hasattr(result, "reportability"))

    def test_an_action_with_an_unresolved_reason_remains_invalid(self):
        record = _record("C1", "An unexpected urban-rail power failure stopped service.")

        def assigned_with_reason(request):
            proposal = _assigned_response(request, CategoryId.INCIDENT, None)
            proposal["unresolved_reason"] = CategoryResolutionReason.CONFLICTING_CATEGORY_DEFINING_CLAIMS.value
            return proposal

        with self.assertRaises(CategoryProposalViolation):
            Classifier(_Helper(assigned_with_reason)).classify(_group((record,)), (record,))

    def test_no_unique_principal_action_accepts_one_quote_for_whole_proposal(self):
        record = _record("C1", "The release starts a signalling pilot and passenger service.")
        group = _group((record,))

        def response(request):
            return _unresolved_response(request, CategoryResolutionReason.NO_UNIQUE_PRINCIPAL_ACTION)

        result = Classifier(_Helper(response)).classify(group, (record,))
        self.assertEqual(result.category_state, CategoryState.CATEGORY_UNRESOLVED)
        self.assertEqual(
            result.category_resolution_reason,
            CategoryResolutionReason.NO_UNIQUE_PRINCIPAL_ACTION,
        )

    def test_invalid_or_failed_helper_never_forces_a_category(self):
        record = _record("C1", "The operator awarded a contract for a new system.")
        group = _group((record,))
        cases = (
            (None, CategoryResolutionReason.SEMANTIC_HELPER_UNAVAILABLE),
            (_Helper(error=RuntimeError("provider unavailable")), CategoryResolutionReason.SEMANTIC_HELPER_FAILURE),
        )
        for helper, reason in cases:
            with self.subTest(reason=reason):
                result = Classifier(helper).classify(group, (record,))
                self.assertEqual(result.category_state, CategoryState.CATEGORY_UNRESOLVED)
                self.assertEqual(result.category_resolution_reason, reason)
                self.assertIsNone(result.primary_category_id)
        # RC-16: an invalid proposal is a disclosed technical gap.
        for helper in (
            _Helper({"category_state": "CATEGORY_ASSIGNED"}),
            _Helper(lambda request: _assigned_response(request, "UNKNOWN_ACTION")),
        ):
            with self.subTest(helper=helper.response):
                with self.assertRaises(CategoryProposalViolation) as raised:
                    Classifier(helper).classify(group, (record,))
                self.assertEqual(
                    TechnicalGap.from_failure("Category", group.event_id, raised.exception).kind,
                    TechnicalGapKind.PROPOSAL_CONTRACT_VIOLATION,
                )

    def test_invalid_citations_and_contradictory_responses_fail_closed(self):
        record = _record("C1", "A metro pilot began testing signalling equipment.")
        group = _group((record,))

        def legacy_offsets(request):
            response = _assigned_response(request, CategoryId.TECHNICAL_DEVELOPMENT)
            response.pop("citations")
            response["support_spans"] = [{"candidate_id": "C1", "start": 0, "end": 9999}]
            return response

        def extra_legacy_conflict_field(request):
            response = _assigned_response(request, CategoryId.TECHNICAL_DEVELOPMENT)
            response["conflict_spans"] = [_span(request)]
            return response

        def legacy_quote_citation(request):
            response = _assigned_response(request, CategoryId.TECHNICAL_DEVELOPMENT)
            response["citations"] = [{"candidate_id": "C1", "quote": "A metro pilot began"}]
            return response

        for callback in (legacy_offsets, extra_legacy_conflict_field, legacy_quote_citation):
            with self.subTest(callback=callback.__name__):
                with self.assertRaises(CategoryProposalViolation):
                    Classifier(_Helper(callback)).classify(group, (record,))

    def test_assigned_and_unresolved_empty_citations_fail_closed(self):
        record = _record("C1", "A metro pilot began testing signalling equipment.")
        group = _group((record,))

        def response(request, state):
            proposal = _assigned_response(request, CategoryId.TECHNICAL_DEVELOPMENT)
            if state is CategoryState.CATEGORY_UNRESOLVED:
                proposal = _unresolved_response(request, CategoryResolutionReason.INSUFFICIENT_CATEGORY_EVIDENCE)
            proposal["citations"] = []
            return proposal

        for state in (CategoryState.CATEGORY_ASSIGNED, CategoryState.CATEGORY_UNRESOLVED):
            with self.subTest(state=state):
                with self.assertRaises(CategoryProposalViolation):
                    Classifier(
                        _Helper(lambda request, state=state: response(request, state))
                    ).classify(group, (record,))

    def test_sentence_citations_resolve_to_canonical_ascii_and_unicode_spans(self):
        cases = (
            ("Prefix sentence. The pilot began. Suffix.", "S2", "The pilot began."),
            ("前文。🙂營運正式啟用。後文。", "S2", "🙂營運正式啟用。"),
        )
        for body, sentence_id, sentence in cases:
            with self.subTest(sentence=sentence):
                record = _record("C1", body)
                response = {
                    "principal_action": "SERVICE_OPENING",
                    "unresolved_reason": None,
                    "subtype": None, "announced_opening_date": None, "authorization_terms": None, "em_system": "NONE",
                    "citations": [{"source_ref": "M1", "sentence_ids": [sentence_id]}],
                }
                result = Classifier(_Helper(response)).classify(_group((record,)), (record,))
                start = body.index(sentence)
                self.assertEqual(
                    result.provenance["validated_support_spans"],
                    [{"candidate_id": "C1", "start": start, "end": start + len(sentence)}],
                )
                self.assertNotIn("validated_conflict_spans", result.provenance)

    def test_unresolvable_sentence_citations_are_violations(self):
        record = _record("C1", "The pilot began. It ran for a week.")
        other = _record("C2", "Another source.")
        group = _group((record, other))
        cases = (
            ("unknown source", [{"source_ref": "M9", "sentence_ids": ["S1"]}]),
            ("candidate ID instead of reference", [{"source_ref": "C1", "sentence_ids": ["S1"]}]),
            ("unknown sentence", [{"source_ref": "M1", "sentence_ids": ["S7"]}]),
            ("repeated sentence", [{"source_ref": "M1", "sentence_ids": ["S1", "S1"]}]),
            ("empty sentence list", [{"source_ref": "M1", "sentence_ids": []}]),
            ("sentence of another source", [{"source_ref": "M2", "sentence_ids": ["S2"]}]),
            ("one bad citation among good ones", [
                {"source_ref": "M1", "sentence_ids": ["S1"]},
                {"source_ref": "M1", "sentence_ids": ["S3"]},
            ]),
        )
        for label, citations in cases:
            with self.subTest(case=label):
                proposal = {
                    "principal_action": "TECHNOLOGY_TRIAL_OR_DEPLOYMENT",
                    "unresolved_reason": None,
                    "subtype": None, "announced_opening_date": None, "authorization_terms": None, "em_system": "NONE",
                    "citations": citations,
                }
                with self.assertRaises(CategoryProposalViolation) as raised:
                    Classifier(_Helper(proposal)).classify(group, (record, other))
                self.assertEqual(raised.exception.failure_class, "CITATION_INVALID")

    def test_a_proposal_violation_names_its_failed_predicate(self):
        # RC-66 (observation only): the TechnicalGap signature names the
        # contract predicate that failed instead of a generic PROPOSAL_INVALID.
        # The decision is unchanged: every case is a disclosed technical gap.
        record = _record("C1", "A carrier deployed 5G equipment in the subway tunnels.")
        group = _group((record,))

        def assigned(request, **changes):
            response = _assigned_response(request, CategoryId.TECHNICAL_DEVELOPMENT)
            response.update(changes)
            return response

        cases = (
            # RC-92: a leading digit is allowed; capitals, spaces, hyphens and a
            # leading underscore are still violations.
            ("SUBTYPE_FORMAT", lambda request: assigned(request, subtype="5G_network_deployment")),
            ("SUBTYPE_FORMAT", lambda request: assigned(request, subtype="_network_deployment")),
            ("SUBTYPE_FORMAT", lambda request: assigned(request, subtype="5g-network-deployment")),
            ("SUBTYPE_FORMAT", lambda request: assigned(request, subtype="Network Deployment")),
            ("PRINCIPAL_ACTION", lambda request: assigned(request, principal_action="TECHNOLOGY")),
            ("PRINCIPAL_ACTION", lambda request: assigned(request, principal_action="TECHNICAL_DEVELOPMENT")),
            # The helper names no Category and no mapped reason: those are Python's.
            ("RESOLUTION_REASON", lambda request: assigned(request, principal_action=None, unresolved_reason="NO_CATEGORY_DEFINING_ACTION")),
            ("RESPONSE_SHAPE", lambda request: {**assigned(request), "explanation": "extra"}),
            ("RESPONSE_SHAPE", lambda request: {**assigned(request), "primary_category_id": "TECHNICAL_DEVELOPMENT"}),
            ("ACTION_OR_REASON", lambda request: assigned(request, principal_action=None)),
            ("ACTION_OR_REASON", lambda request: assigned(request, unresolved_reason="NO_UNIQUE_PRINCIPAL_ACTION")),
            ("CITATION_INVALID", lambda request: assigned(request, citations=[])),
        )
        for predicate, helper in cases:
            with self.subTest(predicate=predicate):
                with self.assertRaises(CategoryProposalViolation) as raised:
                    Classifier(_Helper(helper)).classify(group, (record,))
                self.assertEqual(raised.exception.failure_class, predicate)
                gap = TechnicalGap.from_failure("Category", group.event_id, raised.exception)
                self.assertEqual(gap.kind, TechnicalGapKind.PROPOSAL_CONTRACT_VIOLATION)
                self.assertEqual(gap.failure_class, predicate)

        for subtype in ("fifth_generation_network_deployment", "5g_network_deployment", "3d_track_scanning"):
            with self.subTest(subtype=subtype):
                valid = Classifier(_Helper(lambda request, subtype=subtype: assigned(request, subtype=subtype))).classify(group, (record,))
                self.assertEqual(valid.subtype, subtype)

    def test_each_cited_sentence_becomes_one_span(self):
        body = "First sentence here. Second sentence here."
        record = _record("C1", body)
        proposal = {
            "principal_action": "FORMAL_PROCUREMENT_ACTION",
            "unresolved_reason": None,
            "subtype": None, "announced_opening_date": None, "authorization_terms": None, "em_system": "NONE",
            "citations": [{"source_ref": "M1", "sentence_ids": ["S2", "S1"]}],
        }
        result = Classifier(_Helper(proposal)).classify(_group((record,)), (record,))
        spans = result.provenance["validated_support_spans"]
        self.assertEqual([(span["start"], span["end"]) for span in spans], [(0, 20), (21, 42)])

    def test_v6_rejects_legacy_shapes_and_reaches_each_unresolved_reason(self):
        record = _record("C1", "The source provides this substantive evidence.")
        group = _group((record,))
        # A v5 proposal (the helper naming the Category) is no longer accepted.
        legacy = {
            "category_state": CategoryState.CATEGORY_ASSIGNED.value,
            "primary_category_id": CategoryId.INCIDENT.value,
            "subtype": None, "announced_opening_date": None, "authorization_terms": None, "em_system": None,
            "category_resolution_reason": None,
            "citations": [{"source_ref": "M1", "sentence_ids": ["S1"]}],
        }
        with self.assertRaises(CategoryProposalViolation) as raised:
            Classifier(_Helper(legacy)).classify(group, (record,))
        self.assertEqual(raised.exception.failure_class, "RESPONSE_SHAPE")

        citation = [{"source_ref": "M1", "sentence_ids": ["S1"]}]
        for proposal, reason in (
            ({"principal_action": "OTHER", "unresolved_reason": None}, CategoryResolutionReason.NO_CATEGORY_DEFINING_ACTION),
            ({"principal_action": "RECOMMENDATION_WITHOUT_ADOPTION", "unresolved_reason": None}, CategoryResolutionReason.RECOMMENDATION_WITHOUT_ADOPTED_ACTION),
            ({"principal_action": None, "unresolved_reason": "CONFLICTING_CATEGORY_DEFINING_CLAIMS"}, CategoryResolutionReason.CONFLICTING_CATEGORY_DEFINING_CLAIMS),
            ({"principal_action": None, "unresolved_reason": "NO_UNIQUE_PRINCIPAL_ACTION"}, CategoryResolutionReason.NO_UNIQUE_PRINCIPAL_ACTION),
            ({"principal_action": None, "unresolved_reason": "INSUFFICIENT_CATEGORY_EVIDENCE"}, CategoryResolutionReason.INSUFFICIENT_CATEGORY_EVIDENCE),
        ):
            with self.subTest(reason=reason):
                result = Classifier(_Helper({**proposal, "subtype": None, "announced_opening_date": None, "authorization_terms": None, "em_system": "NONE" if proposal["principal_action"] else None, "citations": citation})).classify(group, (record,))
                self.assertEqual(result.category_state, CategoryState.CATEGORY_UNRESOLVED)
                self.assertEqual(result.category_resolution_reason, reason)
                self.assertEqual(len(result.provenance["validated_support_spans"]), 1)

    def test_the_fixed_table_alone_turns_an_action_into_a_category(self):
        from src.weekly_report.classifier import PRINCIPAL_ACTION_CATEGORY
        from src.weekly_report.contracts import CategoryPrincipalAction

        record = _record("C1", "The source provides this substantive evidence.")
        group = _group((record,))
        for action in CategoryPrincipalAction:
            with self.subTest(action=action.value):
                result = Classifier(_Helper({"principal_action": action.value, "unresolved_reason": None, "subtype": None, "announced_opening_date": None, "authorization_terms": None, "em_system": "NONE",
                                             "citations": [{"source_ref": "M1", "sentence_ids": ["S1"]}]})).classify(group, (record,))
                target = PRINCIPAL_ACTION_CATEGORY[action]
                if isinstance(target, CategoryId):
                    self.assertEqual(result.primary_category_id, target)
                    self.assertEqual(result.classification_reason, f"PRINCIPAL_ACTION_{target.value}")
                else:
                    self.assertIs(result.category_state, CategoryState.CATEGORY_UNRESOLVED)
                    self.assertEqual(result.category_resolution_reason, target)
                self.assertEqual(result.provenance["principal_action"], action.value)

    def test_typed_v6_response_uses_citation_items(self):
        record = _record("C1", "The operator awarded a contract.")
        typed = CategorySemanticResponse(
            principal_action="FORMAL_PROCUREMENT_ACTION",
            citations=(CategoryCitation("M1", ("S1",)),),
            em_system="NONE",
        )
        result = Classifier(_Helper(typed)).classify(_group((record,)), (record,))
        self.assertEqual(result.category_state, CategoryState.CATEGORY_ASSIGNED)
        self.assertEqual(result.primary_category_id, CategoryId.PROCUREMENT)

    def test_upstream_boundary_is_required_before_helper_invocation(self):
        cases = (
            _record("C1", "", evidence_state=EvidenceState.REJECTED),
            _record("C1", "An urban-rail event.", scope_state=ScopeState.OUT_OF_SCOPE),
            _record("C1", "An urban-rail event.", date_valid=False),
        )
        for record in cases:
            helper = _Helper(lambda request: _assigned_response(request, CategoryId.INCIDENT))
            with self.subTest(candidate=record.candidate.candidate_id, state=record.evidence.state):
                with self.assertRaises(ValueError):
                    Classifier(helper).classify(_group((record,)), (record,))
                self.assertEqual(helper.requests, [])

    def test_record_set_must_match_exactly_the_authoritative_event_group(self):
        first = _record("C1", "A metro pilot began.")
        second = _record("C2", "A metro pilot began.")
        helper = _Helper(lambda request: _assigned_response(request, CategoryId.TECHNICAL_DEVELOPMENT))
        with self.assertRaises(ValueError):
            Classifier(helper).classify(_group((first, second)), (first,))
        with self.assertRaises(ValueError):
            Classifier(helper).classify(_group((first,)), (first, first))
        self.assertEqual(helper.requests, [])


if __name__ == "__main__":
    unittest.main()
