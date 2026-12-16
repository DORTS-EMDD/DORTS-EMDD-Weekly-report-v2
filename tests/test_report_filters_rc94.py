"""RC-94 (contract section A.75): section order, the operations E&M filter,
the email operations mode and the local source domain blocklist.

The 19 operations items of the 2026-12-07..12-13 report (Run 49221242728)
run through the real Classifier with fixed helper replies and the real
Reportability owner; nothing calls a model or sends mail.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
import json
from pathlib import Path
import re
from types import SimpleNamespace
from unittest import TestCase

from src.weekly_report import classifier as classifier_module
from src.weekly_report.category_semantic_provider import (
    CATEGORY_SEMANTIC_PROMPT_VERSION,
    CATEGORY_SEMANTIC_SCHEMA_VERSION,
    _CATEGORY_RESPONSE_SCHEMA,
)
from src.weekly_report.classifier import Classifier, CategoryProposalViolation
from src.weekly_report.contracts import (
    CategoryId,
    CategoryResult,
    CategoryState,
    EmSystem,
    EventDecisionRecord,
    EvidenceResult,
    EvidenceState,
    ReportabilityOccurrence,
    ReportabilityReason,
    ReportabilitySemanticCitation,
    ReportabilitySemanticProposal,
    ReportabilityState,
    SearchProviderId,
    TaxonomyResult,
    TaxonomyState,
)
from src.weekly_report.gmail_smtp import index_for_artifact
from src.weekly_report.production_runner import (
    REPORT_FILTER_KEYS,
    ProductionRunner,
    ProductionRunStatus,
    report_filter_counts,
)
from src.weekly_report.report_options import (
    REPORT_OPTIONS_PATH,
    EmailOperationsMode,
    OperationsFilter,
    ReportOptions,
    load_report_options,
    parse_report_options,
)
from src.weekly_report.report_service import (
    FORMAL_REPORT_SECTIONS,
    LinkSafetyActionKind,
    ReportService,
    SourceExclusionReason,
)
from src.weekly_report.report_workflow import ReportWorkflowResult
from src.weekly_report.reportability import Reportability
from src.weekly_report.search_executor import SearchExecutor
from src.weekly_report.source_blocklist import (
    SOURCE_BLOCKLIST_PATH,
    BlockedDomain,
    SourceBlocklist,
    load_source_blocklist,
    parse_source_blocklist,
)
from src.weekly_report.validator import ValidatedReportEvent, ValidationResult, Validator
from src.weekly_report.writer import ReportWriter, WriterReportBlock
from tests.test_classifier import _group, _record
from tests.test_link_safety_rc93 import FakeTransport, _service
from tests.test_report_application import (
    FixturePlanner,
    FixtureReportApplication,
    FormalEvidenceService,
    RecordingClassifier,
    RecordingDownstreamWorkflow,
    RecordingEventIdentity,
    RecordingOrdering,
    RecordingScopeClassifier,
    RecordingTemporalRule,
    TwoFormalResultProvider,
    _block,
    _fixture_plan,
    _registry,
    _semantic_provider,
)
from tests.test_report_service import _workflow_result

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "rc94_operations_run49221242728.json").read_text(encoding="utf-8"))
OPERATIONS = "營運動態"
OPERATIONS_HEADER = re.compile(r"^【營運動態】（共 (\d+) 則，原文連結請見附件 PDF）$")
URL = re.compile(r"https?://", re.IGNORECASE)


# ---------------------------------------------------------------------------
# The 19 operations items: Classifier (fixed replies) -> Reportability.


class _FixedCategoryReply:
    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def __call__(self, request):
        self.calls += 1
        return {
            "principal_action": self.reply["principal_action"],
            "unresolved_reason": None,
            "subtype": None,
            "announced_opening_date": None,
            "authorization_terms": None,
            "em_system": self.reply["em_system"],
            "citations": [{"source_ref": "M1", "sentence_ids": ["S1"]}],
        }


class _ValueProvider:
    """The Reportability value-path helper: every reached item has report value."""

    def __init__(self):
        self.calls = []

    def __call__(self, request):
        self.calls.append(request.event_id)
        return ReportabilitySemanticProposal(
            event_id=request.event_id,
            proposed_state=ReportabilityState.REPORTABLE,
            examined_source_refs=tuple(request.source_refs),
            support_citations=(ReportabilitySemanticCitation("M1", ("S1",)),),
            rationale="The supplied evidence reports a change to the running service.",
            principal_occurrence=ReportabilityOccurrence.OPENING_OR_SERVICE_CHANGE,
        )


def _evaluate_fixture(operations_filter):
    provider = _ValueProvider()
    owner = Reportability(provider, operations_filter=operations_filter)
    outcomes = {}
    flows = []
    for case in FIXTURE["cases"]:
        record = _record("C1", case["evidence"])
        group = _group((record,), event_id=case["case_id"])
        category = Classifier(_FixedCategoryReply(case["model_reply"])).classify(group, (record,))
        decision = EventDecisionRecord(
            group, (record,), category, TaxonomyResult(TaxonomyState.TAXONOMY_EVALUATED, event_id=group.event_id)
        )
        result = owner.evaluate(decision)
        flows.append(ReportWorkflowResult(decision, result))
        outcomes[case["case_id"]] = (category, result)
    return outcomes, provider, tuple(flows)


class OperationsFilterFixtureTests(TestCase):
    def test_the_fixture_is_the_19_operations_items_with_8_kept(self):
        cases = FIXTURE["cases"]
        self.assertEqual(len(cases), 19)
        self.assertEqual(sum(case["expected"] == "KEPT" for case in cases), 8)
        self.assertEqual(FIXTURE["run_id"], "49221242728")

    def test_em_only_keeps_the_8_em_items_and_drops_the_11_others(self):
        outcomes, provider, _ = _evaluate_fixture(OperationsFilter.EM_ONLY)
        for case in FIXTURE["cases"]:
            with self.subTest(case=case["case_id"]):
                category, result = outcomes[case["case_id"]]
                self.assertIs(category.primary_category_id, CategoryId.OPERATIONAL_CHANGE)
                self.assertEqual(category.em_system.value, case["model_reply"]["em_system"])
                self.assertEqual(category.provenance["em_system"], case["model_reply"]["em_system"])
                if case["expected"] == "KEPT":
                    self.assertIs(result.reportability_state, ReportabilityState.REPORTABLE)
                else:
                    self.assertIs(result.reportability_state, ReportabilityState.NOT_REPORTABLE)
                    self.assertIs(result.reportability_reason, ReportabilityReason.OPERATIONS_NOT_EM)
        # A dropped item costs no Reportability helper call.
        kept = [case["case_id"] for case in FIXTURE["cases"] if case["expected"] == "KEPT"]
        self.assertEqual(provider.calls, kept)

    def test_all_keeps_every_operations_item(self):
        outcomes, provider, _ = _evaluate_fixture(OperationsFilter.ALL)
        self.assertTrue(all(result.reportability_state is ReportabilityState.REPORTABLE for _, result in outcomes.values()))
        self.assertEqual(len(provider.calls), 19)

    def test_run_summary_counts_follow_the_filter(self):
        options = ReportOptions(OperationsFilter.EM_ONLY, EmailOperationsMode.TITLES_ONLY)
        _, _, flows = _evaluate_fixture(OperationsFilter.EM_ONLY)
        counts = report_filter_counts(SimpleNamespace(downstream_results=flows, final_report=None), options)
        self.assertEqual(
            counts,
            {
                "operations_em_kept": 8,
                "operations_em_dropped": 11,
                "operations_em_unknown": 0,
                "email_operations_mode": "TITLES_ONLY",
                "blocklist_removed": 0,
                "blocklist_substituted": 0,
            },
        )
        _, _, flows = _evaluate_fixture(OperationsFilter.ALL)
        counts = report_filter_counts(
            SimpleNamespace(downstream_results=flows, final_report=None),
            ReportOptions(OperationsFilter.ALL, EmailOperationsMode.LINKS),
        )
        self.assertEqual((counts["operations_em_kept"], counts["operations_em_dropped"]), (19, 0))
        self.assertEqual(counts["email_operations_mode"], "LINKS")

    def test_other_categories_are_never_filtered(self):
        owner = Reportability(_ValueProvider(), operations_filter=OperationsFilter.EM_ONLY)
        for category_id in (CategoryId.TECHNICAL_DEVELOPMENT, CategoryId.PROCUREMENT, CategoryId.INCIDENT):
            with self.subTest(category=category_id):
                record = _record("C1", "The operator did something substantive on the metro line.")
                group = _group((record,))
                category = CategoryResult(
                    CategoryState.CATEGORY_ASSIGNED,
                    event_id=group.event_id,
                    primary_category_id=category_id,
                    primary_category=category_id.display_label,
                    classification_reason=f"PRINCIPAL_ACTION_{category_id.value}",
                    em_system=EmSystem.NONE,
                )
                decision = EventDecisionRecord(
                    group, (record,), category, TaxonomyResult(TaxonomyState.TAXONOMY_EVALUATED, event_id=group.event_id)
                )
                self.assertIs(owner.evaluate(decision).reportability_state, ReportabilityState.REPORTABLE)


class EmSystemContractTests(TestCase):
    def _classify(self, **overrides):
        record = _record("C1", "The operator opened new lifts at the station.")
        reply = {
            "principal_action": "SERVICE_CHANGE",
            "unresolved_reason": None,
            "subtype": None,
            "announced_opening_date": None,
            "authorization_terms": None,
            "em_system": "STATION_EM_EQUIPMENT",
            "citations": [{"source_ref": "M1", "sentence_ids": ["S1"]}],
        }
        reply.update(overrides)
        return Classifier(lambda request: reply).classify(_group((record,)), (record,))

    def test_one_call_carries_the_field_and_the_versions_moved(self):
        self.assertEqual(CATEGORY_SEMANTIC_PROMPT_VERSION, "category-principal-action-v18")
        self.assertEqual(CATEGORY_SEMANTIC_SCHEMA_VERSION, "category-proposal-v11")
        self.assertIn("em_system", _CATEGORY_RESPONSE_SCHEMA["required"])
        enum = _CATEGORY_RESPONSE_SCHEMA["properties"]["em_system"]["anyOf"][0]["enum"]
        self.assertEqual(
            enum,
            [
                "ROLLING_STOCK", "SIGNALLING_TRAIN_CONTROL", "POWER_SUPPLY", "COMMUNICATIONS",
                "STATION_EM_EQUIPMENT", "FARE_TICKETING", "TRACK_SWITCHES", "AUTOMATION_CONTROL_CENTRE",
                "NEW_LINE_OPENING", "NONE",
            ],
        )
        labels = [item.display_label for item in EmSystem]
        self.assertEqual(
            labels,
            ["車輛", "號誌／列車控制", "供電", "通訊", "車站機電設備", "票證／收費系統", "軌道／道岔", "自動化／行控中心", "新線或延伸段通車", "無"],
        )

    def test_a_missing_or_invalid_value_never_fails_the_response(self):
        # RC-94 amendment: em_system only feeds the operations filter, so its
        # absence or invalidity is read as "no valid value" for every Category.
        base = {
            "unresolved_reason": None,
            "subtype": None,
            "announced_opening_date": None,
            "authorization_terms": None,
            "citations": [{"source_ref": "M1", "sentence_ids": ["S1"]}],
        }
        actions = {
            "TECHNOLOGY_TRIAL_OR_DEPLOYMENT": CategoryId.TECHNICAL_DEVELOPMENT,
            "FORMAL_PROCUREMENT_ACTION": CategoryId.PROCUREMENT,
            "INCIDENT_OR_FAILURE": CategoryId.INCIDENT,
            "SERVICE_CHANGE": CategoryId.OPERATIONAL_CHANGE,
            "PROJECT_STEP": None,
        }
        shapes = {
            "key missing": {},
            "null": {"em_system": None},
            "unknown value": {"em_system": "ESCALATOR"},
            "lower case": {"em_system": "none"},
            "number": {"em_system": 3},
            "object": {"em_system": {"code": "NONE"}},
            "list": {"em_system": ["NONE"]},
        }
        for action, category_id in actions.items():
            for label, extra in shapes.items():
                with self.subTest(action=action, shape=label):
                    calls = []

                    def helper(request, reply=dict(base, principal_action=action, **extra)):
                        calls.append(request)
                        return reply

                    record = _record("C1", "The operator did something on the metro line.")
                    result = Classifier(helper).classify(_group((record,)), (record,))
                    self.assertEqual(len(calls), 1)  # no correction request, no retry
                    self.assertIsNone(result.em_system)
                    self.assertEqual(result.primary_category_id, category_id)
                    self.assertEqual(
                        result.category_state,
                        CategoryState.CATEGORY_ASSIGNED if category_id else CategoryState.CATEGORY_UNRESOLVED,
                    )
                    self.assertEqual(result.provenance["em_system"] if category_id else None, None)

    def test_the_read_status_is_recorded_for_observation(self):
        status = lambda **extra: self._classify(**extra).provenance["em_system_status"]  # noqa: E731
        self.assertEqual(status(), "VALID")
        self.assertEqual(status(em_system=None), "MISSING")
        self.assertEqual(status(em_system="ESCALATOR"), "INVALID")
        self.assertEqual(status(em_system=3), "INVALID")

    def test_a_value_given_with_an_unresolved_reason_is_ignored(self):
        result = self._classify(principal_action=None, unresolved_reason="NO_UNIQUE_PRINCIPAL_ACTION", em_system="NONE")
        self.assertIs(result.category_state, CategoryState.CATEGORY_UNRESOLVED)
        self.assertIsNone(result.em_system)

    def test_the_field_never_changes_the_category(self):
        for value in ("NONE", "ROLLING_STOCK"):
            result = self._classify(principal_action="TECHNOLOGY_TRIAL_OR_DEPLOYMENT", em_system=value)
            self.assertIs(result.primary_category_id, CategoryId.TECHNICAL_DEVELOPMENT)
        unresolved = self._classify(principal_action="PROJECT_STEP", em_system="ROLLING_STOCK")
        self.assertIs(unresolved.category_state, CategoryState.CATEGORY_UNRESOLVED)
        self.assertIsNone(unresolved.em_system)

    def test_an_operations_category_result_may_have_no_valid_value(self):
        result = CategoryResult(
            CategoryState.CATEGORY_ASSIGNED,
            event_id="E1",
            primary_category_id=CategoryId.OPERATIONAL_CHANGE,
            primary_category=CategoryId.OPERATIONAL_CHANGE.display_label,
            classification_reason="PRINCIPAL_ACTION_OPERATIONAL_CHANGE",
        )
        self.assertIsNone(result.em_system)

    def test_the_prompt_states_the_rules_without_naming_the_fixture_news(self):
        guidance = "\n".join(classifier_module._CATEGORY_GUIDANCE)
        for code in EmSystem:
            self.assertIn(code.value, guidance)
        for rule in (
            "timetable",
            "resumes service after",
            "staffing, hiring, training",
            "security measures",
            "passenger behaviour",
            "strikes, labour disputes",
            "visits or inspections by officials or executives",
            "has never carried passengers",
        ):
            self.assertIn(rule, guidance)
        for name in (
            "MF19", "7bis", "Vallecas", "Nuremberg", "Stadtpark", "Krak", "Stradomska", "Sydney", "Lausanne", "Renens",
            "RMT", "National Guard", "Z line", "Tokyo", "Busan", "Rome", "Prenestina", "Los Angeles", "Île-de-France",
            "t+", "143", "Hochul", "Puente",
        ):
            self.assertNotIn(name, guidance)


# ---------------------------------------------------------------------------
# RC-94 amendment: a missing or invalid em_system only matters to operations.


def _chain(action, extra, operations_filter):
    """Real Classifier (fixed reply) -> real Reportability for one event."""

    reply = {
        "principal_action": action,
        "unresolved_reason": None,
        "subtype": None,
        "announced_opening_date": None,
        "authorization_terms": None,
        "citations": [{"source_ref": "M1", "sentence_ids": ["S1"]}],
        **extra,
    }
    provider = _ValueProvider()
    record = _record("C1", "The operator did something substantive on the metro line.")
    group = _group((record,), event_id="E1")
    category = Classifier(lambda request: reply).classify(group, (record,))
    decision = EventDecisionRecord(
        group, (record,), category, TaxonomyResult(TaxonomyState.TAXONOMY_EVALUATED, event_id="E1")
    )
    result = Reportability(provider, operations_filter=operations_filter).evaluate(decision)
    return category, result, provider, ReportWorkflowResult(decision, result)


_MISSING_OR_INVALID = (
    {},
    {"em_system": None},
    {"em_system": "ESCALATOR"},
    {"em_system": 3},
)


class MissingEmSystemTests(TestCase):
    def test_other_categories_are_collected_as_usual_whatever_em_system_says(self):
        for action, category_id in (
            ("TECHNOLOGY_TRIAL_OR_DEPLOYMENT", CategoryId.TECHNICAL_DEVELOPMENT),
            ("FORMAL_PROCUREMENT_ACTION", CategoryId.PROCUREMENT),
            ("INCIDENT_OR_FAILURE", CategoryId.INCIDENT),
        ):
            for operations_filter in OperationsFilter:
                for extra in _MISSING_OR_INVALID:
                    with self.subTest(action=action, filter=operations_filter, extra=extra):
                        category, result, provider, _ = _chain(action, extra, operations_filter)
                        self.assertIs(category.primary_category_id, category_id)
                        self.assertIs(result.reportability_state, ReportabilityState.REPORTABLE)
                        self.assertIsNone(result.reportability_reason)
                        self.assertEqual(provider.calls, ["E1"])

    def test_with_the_filter_at_all_an_operations_event_is_kept(self):
        for extra in _MISSING_OR_INVALID:
            with self.subTest(extra=extra):
                category, result, provider, _ = _chain("SERVICE_CHANGE", extra, OperationsFilter.ALL)
                self.assertIs(category.primary_category_id, CategoryId.OPERATIONAL_CHANGE)
                self.assertIs(result.reportability_state, ReportabilityState.REPORTABLE)
                self.assertEqual(provider.calls, ["E1"])

    def test_with_em_only_an_unknown_operations_event_is_left_out_with_its_own_reason(self):
        for extra in _MISSING_OR_INVALID:
            with self.subTest(extra=extra):
                category, result, provider, _ = _chain("SERVICE_CHANGE", extra, OperationsFilter.EM_ONLY)
                self.assertIs(category.primary_category_id, CategoryId.OPERATIONAL_CHANGE)
                self.assertIs(result.reportability_state, ReportabilityState.NOT_REPORTABLE)
                self.assertIs(result.reportability_reason, ReportabilityReason.OPERATIONS_EM_UNKNOWN)
                self.assertNotEqual(result.reportability_reason, ReportabilityReason.OPERATIONS_NOT_EM)
                self.assertEqual(provider.calls, [])
        # A stated NONE keeps its own reason.
        _, result, _, _ = _chain("SERVICE_CHANGE", {"em_system": "NONE"}, OperationsFilter.EM_ONLY)
        self.assertIs(result.reportability_reason, ReportabilityReason.OPERATIONS_NOT_EM)

    def test_it_is_not_a_technical_gap_and_the_summary_counts_it_apart(self):
        # No exception, so the application records no TechnicalGap and the run
        # stays SUCCESS (exit 0); the three outcomes are counted separately.
        flows = [
            _chain("SERVICE_CHANGE", {}, OperationsFilter.EM_ONLY)[3],
            _chain("SERVICE_CHANGE", {"em_system": "ESCALATOR"}, OperationsFilter.EM_ONLY)[3],
            _chain("SERVICE_CHANGE", {"em_system": "NONE"}, OperationsFilter.EM_ONLY)[3],
            _chain("SERVICE_CHANGE", {"em_system": "POWER_SUPPLY"}, OperationsFilter.EM_ONLY)[3],
            _chain("TECHNOLOGY_TRIAL_OR_DEPLOYMENT", {}, OperationsFilter.EM_ONLY)[3],
        ]
        counts = report_filter_counts(SimpleNamespace(downstream_results=tuple(flows), final_report=None))
        self.assertEqual(
            (counts["operations_em_kept"], counts["operations_em_dropped"], counts["operations_em_unknown"]), (1, 1, 2)
        )

    def test_an_unknown_operations_event_leaves_the_run_successful(self):
        outcome = _run("https://one.example/1", OTHER_URL, merge=False)
        self.assertIs(outcome.status, ProductionRunStatus.SUCCESS)
        self.assertEqual(outcome.technical_gaps if hasattr(outcome, "technical_gaps") else (), ())
        self.assertIn("operations_em_unknown=0", outcome.summary())
        flows = (_chain("SERVICE_CHANGE", {}, OperationsFilter.EM_ONLY)[3],)
        counts = report_filter_counts(SimpleNamespace(downstream_results=flows, final_report=None))
        result = replace(outcome, report_filters=counts)
        self.assertIn("operations_em_unknown=1", result.summary())
        self.assertIs(result.status, ProductionRunStatus.SUCCESS)
        self.assertTrue(result.complete)


# ---------------------------------------------------------------------------
# The switch file.


class ReportOptionsTests(TestCase):
    def test_the_one_file_holds_the_defaults(self):
        options = load_report_options()
        self.assertEqual(REPORT_OPTIONS_PATH.name, "report_options.json")
        self.assertIs(options.operations_filter, OperationsFilter.EM_ONLY)
        self.assertIs(options.email_operations_mode, EmailOperationsMode.TITLES_ONLY)
        self.assertIs(Reportability(_ValueProvider()).operations_filter, OperationsFilter.EM_ONLY)

    def test_every_mode_parses_and_anything_else_fails_closed(self):
        for operations in OperationsFilter:
            for email in EmailOperationsMode:
                options = parse_report_options(
                    {"version": "report-options-v1", "operations_filter": operations.value, "email_operations_mode": email.value}
                )
                self.assertEqual((options.operations_filter, options.email_operations_mode), (operations, email))
        for bad in (
            {"version": "report-options-v1", "operations_filter": "SOME", "email_operations_mode": "LINKS"},
            {"version": "report-options-v1", "operations_filter": "ALL", "email_operations_mode": "ALL"},
            {"version": "report-options-v1", "operations_filter": "ALL"},
            {"version": "report-options-v0", "operations_filter": "ALL", "email_operations_mode": "LINKS"},
            {"version": "report-options-v1", "operations_filter": "ALL", "email_operations_mode": "LINKS", "extra": 1},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_report_options(bad)


# ---------------------------------------------------------------------------
# Section order (Markdown, PDF, email) and the email operations mode.


_EVENTS = (
    ("E1", "營運動態", "https://ops.example/1"),
    ("E2", "事故事件", "https://incident.example/2"),
    ("E3", "採購事件", "https://procure.example/3"),
    ("E4", "技術新知", "https://tech.example/4"),
    ("E5", "營運動態", "https://ops.example/5"),
)


def _artifact(events=_EVENTS):
    service = ReportService(blocklist=SourceBlocklist())
    base = service.project_formal_metadata((_workflow_result(),))[0]
    passed = []
    for event_id, category, url in events:
        metadata = replace(base, event_id=event_id, category=category, source_url=url, source_display=url.split("/")[2])
        block = WriterReportBlock(event_id, f"標題{event_id}", "事件摘要 Taiwan Metro", "可供臺北捷運評估規劃方向")
        passed.append(ValidatedReportEvent(_workflow_result(event_id), metadata, block))
    validation = ValidationResult(tuple(i.result for i in passed), tuple(i.metadata for i in passed), tuple(passed))
    return service.assemble_final_report(validation)


def _order(text):
    return [line for line in text.splitlines() if line.startswith("【")]


class SectionOrderTests(TestCase):
    EXPECTED = ["技術新知", "機電標案及採購動態", "事故及安全事件", "營運動態"]

    def test_the_fixed_order_is_technology_procurement_incidents_operations(self):
        self.assertEqual(
            [title for _, title in FORMAL_REPORT_SECTIONS],
            ["技術新知", "機電標案及採購動態", "事故及安全事件", "營運動態", "規範及標準動態"],
        )
        artifact = _artifact()
        self.assertEqual([section.category for section in artifact.sections], self.EXPECTED)
        self.assertEqual([line.strip("【】") for line in _order(artifact.content)], self.EXPECTED)

    def test_pdf_and_email_follow_the_same_order(self):
        from src.weekly_report import pdf_renderer

        artifact = _artifact()
        fonts = {"zh": "f", "ko": "f", "ja": "f"}
        pdf_sections = [text for style, text in pdf_renderer._lines(artifact, fonts) if style == "section"]
        self.assertEqual([re.sub(r"<[^>]+>", "", text).strip("【】") for text in pdf_sections], self.EXPECTED)
        for mode in (EmailOperationsMode.LINKS, EmailOperationsMode.TITLES_ONLY):
            text, html = index_for_artifact(artifact, mode)
            titles = [line.split("】")[0].strip("【") for line in _order(text)]
            self.assertEqual(titles, self.EXPECTED)
            positions = [html.find(f"【{title}】") for title in self.EXPECTED]
            self.assertEqual(positions, sorted(positions))
            self.assertTrue(all(position >= 0 for position in positions))

    def test_an_empty_section_shows_no_title(self):
        artifact = _artifact((("E1", "技術新知", "https://tech.example/1"), ("E2", "營運動態", "https://ops.example/2")))
        self.assertEqual([section.category for section in artifact.sections], ["技術新知", "營運動態"])
        text, _ = index_for_artifact(artifact, EmailOperationsMode.LINKS)
        self.assertNotIn("機電標案及採購動態", text)
        self.assertNotIn("事故及安全事件", text)
        self.assertNotIn("機電標案及採購動態", artifact.content)


def _section_lines(text, title):
    lines = text.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith(f"【{title}】"))
    end = next((index for index in range(start + 1, len(lines)) if lines[index].startswith("【") or not lines[index].strip()), len(lines))
    return lines[start:end]


class EmailOperationsModeTests(TestCase):
    def test_titles_only_is_the_default_and_has_no_url_in_operations(self):
        artifact = _artifact()
        self.assertEqual(index_for_artifact(artifact), index_for_artifact(artifact, EmailOperationsMode.TITLES_ONLY))
        text, html = index_for_artifact(artifact, EmailOperationsMode.TITLES_ONLY)
        operations = _section_lines(text, OPERATIONS)
        self.assertRegex(operations[0], OPERATIONS_HEADER)
        self.assertEqual(OPERATIONS_HEADER.match(operations[0]).group(1), "2")
        self.assertEqual(operations[1:], ["- 標題E1", "- 標題E5"])
        self.assertFalse(any(URL.search(line) for line in operations))
        self.assertNotIn("ops.example", text)
        self.assertNotIn("ops.example", html)
        html_operations = html[html.index("【營運動態】"):]
        html_operations = html_operations[: html_operations.index("</ul>")]
        self.assertNotIn("href", html_operations)
        self.assertNotIn("http", html_operations)
        self.assertIn("<li>標題E1</li>", html_operations)
        # Every other section keeps its links.
        for url in ("https://incident.example/2", "https://procure.example/3", "https://tech.example/4"):
            self.assertIn(url, text)
            self.assertIn(f'href="{url}"', html)

    def test_the_pdf_keeps_the_operations_links(self):
        from src.weekly_report import pdf_renderer

        artifact = _artifact()
        joined = "\n".join(text for _, text in pdf_renderer._lines(artifact, {"zh": "f", "ko": "f", "ja": "f"}))
        for url in ("https://ops.example/1", "https://ops.example/5", "https://tech.example/4"):
            self.assertIn(f'href="{url}"', joined)
        self.assertGreater(len(pdf_renderer.render_report_pdf(artifact)), 1000)

    def test_links_mode_lists_operations_like_the_other_sections(self):
        text, html = index_for_artifact(_artifact(), EmailOperationsMode.LINKS)
        operations = _section_lines(text, OPERATIONS)
        self.assertEqual(operations, ["【營運動態】", "- 標題E1", "  https://ops.example/1", "- 標題E5", "  https://ops.example/5"])
        self.assertIn('href="https://ops.example/1"', html)
        self.assertNotIn("原文連結請見附件 PDF", text)

    def test_omit_mode_leaves_the_section_out(self):
        text, html = index_for_artifact(_artifact(), EmailOperationsMode.OMIT)
        self.assertNotIn(OPERATIONS, text)
        self.assertNotIn(OPERATIONS, html)
        self.assertNotIn("標題E1", text)
        self.assertNotIn("ops.example", text + html)
        self.assertEqual([line.strip("【】") for line in _order(text)], ["技術新知", "機電標案及採購動態", "事故及安全事件"])


# ---------------------------------------------------------------------------
# The local source domain blocklist.


BLOCKED_URL = "https://liberecka.drbna.cz/zpravy/tramvaje-1"
LOOKALIKE_URL = "https://notdrbna.cz/zpravy/1"
OTHER_URL = "https://news-two.example/article/2"


class BlocklistMatcherTests(TestCase):
    def test_the_file_lists_drbna_cz_with_its_note(self):
        blocklist = load_source_blocklist()
        self.assertEqual(SOURCE_BLOCKLIST_PATH.name, "source_blocklist.json")
        (entry,) = blocklist.domains
        self.assertEqual(entry.domain, "drbna.cz")
        self.assertEqual(entry.note, "2026-12-16：含此網址的週報會被市府 Outlook 自動刪除")

    def test_subdomains_are_blocked_and_lookalikes_are_not(self):
        blocklist = load_source_blocklist()
        for url in (BLOCKED_URL, "https://drbna.cz/x", "https://www.drbna.cz/x", "https://DRBNA.CZ./x", "http://a.b.drbna.cz:8080/x"):
            with self.subTest(url=url):
                self.assertEqual(blocklist.blocked_domain(url), "drbna.cz")
        for url in (LOOKALIKE_URL, "https://drbna.cz.example.com/x", "https://drbnacz.example/x", "https://example.com/?u=drbna.cz", "not a url"):
            with self.subTest(url=url):
                self.assertFalse(blocklist.is_blocked(url))

    def test_malformed_entries_fail_closed(self):
        for entries in (
            [{"domain": "https://drbna.cz", "note": "x"}],
            [{"domain": "drbna.cz/path", "note": "x"}],
            [{"domain": "DRBNA.CZ", "note": "x"}],
            [{"domain": "drbna.cz", "note": ""}],
            [{"domain": "drbna.cz"}],
            [{"domain": "drbna.cz", "note": "x"}, {"domain": "drbna.cz", "note": "y"}],
        ):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                parse_source_blocklist({"version": "source-blocklist-v1", "domains": entries})
        with self.assertRaises(ValueError):
            BlockedDomain("cz", "too short")


class UrlEvidence(FormalEvidenceService):
    """Each candidate gets the canonical URL this test assigns to it."""

    def __init__(self, url_one, url_two):
        super().__init__()
        self.urls = (url_one, url_two)

    def evaluate(self, candidate):
        result = super().evaluate(candidate)
        url = self.urls[0] if candidate.url.endswith("formal-one") else self.urls[1]
        return EvidenceResult(
            result.candidate_id,
            EvidenceState.READY,
            canonical_source_url=url,
            substantive_content=result.substantive_content,
            identity_facts=result.identity_facts,
        )


def _run(url_one, url_two, *, merge, flagged=(), key="AIzaFAKE-secret-key-0123456789", blocklist=None):
    registry = _registry()
    app = FixtureReportApplication(
        registry,
        FixturePlanner(registry, _fixture_plan()),
        SearchExecutor({SearchProviderId.GOOGLE_NEWS_RSS: TwoFormalResultProvider()}),
        None,
        UrlEvidence(url_one, url_two),
        scope_classifier=RecordingScopeClassifier(),
        temporal_rule=RecordingTemporalRule(default_date=date(2026, 9, 18)),
        event_identity=RecordingEventIdentity(merge=merge),
        classifier=RecordingClassifier(),
        report_workflow=RecordingDownstreamWorkflow(reportable=True),
        ordering=RecordingOrdering(),
        report_service=ReportService() if blocklist is None else ReportService(blocklist=blocklist),
        writer=ReportWriter(provider=lambda request: _block(request["writer_request"]["event_id"])),
        validator=Validator(semantic_provider=_semantic_provider),
        link_safety=_service(FakeTransport(flagged), key=key),
    )
    return ProductionRunner(app).run(period_start="2026-09-12", period_end="2026-09-18")


def _canonical_is_one():
    probe = _run("https://one.example/1", OTHER_URL, merge=True, blocklist=SourceBlocklist())
    return probe.final_report.events[0].source_url == "https://one.example/1"


def _merged_urls(canonical_url, other_url):
    return (canonical_url, other_url) if _canonical_is_one() else (other_url, canonical_url)


class BlocklistApplicationTests(TestCase):
    def test_a_blocked_source_without_alternative_removes_the_event_silently(self):
        outcome = _run(BLOCKED_URL, OTHER_URL, merge=False)
        self.assertIs(outcome.status, ProductionRunStatus.SUCCESS)
        report = outcome.final_report
        self.assertEqual([event.source_url for event in report.events], [OTHER_URL])
        self.assertNotIn("drbna", report.content)
        self.assertNotIn("drbna", index_for_artifact(report)[0] + index_for_artifact(report)[1])
        (action,) = report.link_safety_actions
        self.assertIs(action.kind, LinkSafetyActionKind.REMOVED)
        self.assertEqual(action.reasons, (SourceExclusionReason.LOCAL_BLOCKLIST,))
        self.assertEqual(action.threat_types, ())
        removed = [event for event in outcome.selection_audit["events"] if event.get("link_safety")]
        self.assertEqual(len(removed), 1)
        self.assertEqual(removed[0]["link_safety"]["flagged_url"], BLOCKED_URL)
        self.assertEqual(removed[0]["link_safety"]["reasons"], ["LOCAL_BLOCKLIST"])
        self.assertEqual(removed[0]["terminal_reason"], "LOCAL_BLOCKLIST")
        summary = outcome.summary()
        self.assertIn("blocklist_removed=1 blocklist_substituted=0", summary)
        self.assertIn("link_safety=CHECKED checked=2 flagged=0", summary)

    def test_a_lookalike_domain_is_not_blocked(self):
        outcome = _run(LOOKALIKE_URL, OTHER_URL, merge=False)
        self.assertEqual(outcome.final_report.event_count, 2)
        self.assertEqual(outcome.final_report.link_safety_actions, ())
        self.assertIn("blocklist_removed=0 blocklist_substituted=0", outcome.summary())

    def test_a_blocked_canonical_source_uses_another_source_of_the_same_event(self):
        url_one, url_two = _merged_urls(BLOCKED_URL, OTHER_URL)
        outcome = _run(url_one, url_two, merge=True)
        report = outcome.final_report
        self.assertEqual(report.event_count, 1)
        self.assertEqual(report.events[0].source_url, OTHER_URL)
        self.assertEqual(report.events[0].source_display, "news-two.example")
        (action,) = report.link_safety_actions
        self.assertIs(action.kind, LinkSafetyActionKind.SUBSTITUTED)
        self.assertEqual(action.replacement_url, OTHER_URL)
        (event,) = outcome.selection_audit["events"]
        self.assertTrue(event["final_report_included"])
        self.assertEqual(event["link_safety"]["reasons"], ["LOCAL_BLOCKLIST"])
        self.assertIn("blocklist_removed=0 blocklist_substituted=1", outcome.summary())

    def test_the_replacement_may_not_be_safe_browsing_flagged(self):
        url_one, url_two = _merged_urls(BLOCKED_URL, OTHER_URL)
        outcome = _run(url_one, url_two, merge=True, flagged={OTHER_URL: ("MALWARE",)})
        self.assertTrue(outcome.final_report.no_event)
        (action,) = outcome.final_report.link_safety_actions
        self.assertIs(action.kind, LinkSafetyActionKind.REMOVED)
        self.assertEqual(outcome.selection_audit["events"][0]["terminal_reason"], "LOCAL_BLOCKLIST")
        self.assertIn("blocklist_removed=1", outcome.summary())

    def test_the_replacement_may_not_be_blocklisted_either(self):
        url_one, url_two = _merged_urls(BLOCKED_URL, "https://www.drbna.cz/other")
        outcome = _run(url_one, url_two, merge=True)
        self.assertTrue(outcome.final_report.no_event)

    def test_the_blocklist_applies_when_safe_browsing_is_unchecked(self):
        outcome = _run(BLOCKED_URL, OTHER_URL, merge=False, key=None)
        self.assertIs(outcome.status, ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS)
        self.assertEqual([event.source_url for event in outcome.final_report.events], [OTHER_URL])
        self.assertIn("link_safety=UNCHECKED reason=MISSING_KEY", outcome.summary())
        self.assertIn("blocklist_removed=1", outcome.summary())
        url_one, url_two = _merged_urls(BLOCKED_URL, OTHER_URL)
        merged = _run(url_one, url_two, merge=True, key=None)
        self.assertEqual(merged.final_report.events[0].source_url, OTHER_URL)

    def test_a_safe_browsing_and_blocklist_hit_records_both_reasons(self):
        outcome = _run(BLOCKED_URL, OTHER_URL, merge=False, flagged={BLOCKED_URL: ("MALWARE",)})
        (action,) = outcome.final_report.link_safety_actions
        self.assertEqual(action.reasons, (SourceExclusionReason.SAFE_BROWSING, SourceExclusionReason.LOCAL_BLOCKLIST))
        self.assertEqual(action.threat_types, ("MALWARE",))
        removed = [event for event in outcome.selection_audit["events"] if event.get("link_safety")]
        self.assertEqual(removed[0]["terminal_reason"], "LINK_SAFETY_FLAGGED")
        self.assertIn("blocklist_removed=1", outcome.summary())

    def test_run_summary_has_every_rc94_field(self):
        summary = _run("https://one.example/1", OTHER_URL, merge=False).summary()
        for key in REPORT_FILTER_KEYS:
            self.assertRegex(summary, rf"\b{key}=")
        self.assertIn(
            "operations_em_kept=0 operations_em_dropped=0 operations_em_unknown=0 email_operations_mode=TITLES_ONLY", summary
        )


# ---------------------------------------------------------------------------
# Documents.


class DocumentTests(TestCase):
    def test_contract_agents_and_handbook_describe_rc94(self):
        contract = (ROOT / "docs" / "ARCHITECTURE_CONTRACT.md").read_text(encoding="utf-8")
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        handbook = (ROOT / "docs" / "維運手冊.md").read_text(encoding="utf-8")
        self.assertIn("### A.75 RC-94", contract)
        self.assertIn("OPERATIONS_NOT_EM", contract)
        self.assertIn("RC-94", agents)
        self.assertIn("OPERATIONS_NOT_EM", agents)
        for text in (contract, agents, handbook):
            self.assertIn("OPERATIONS_EM_UNKNOWN", text)
            self.assertIn("operations_em_unknown", text)
        for text in ("report_options.json", "source_blocklist.json", "operations_filter", "email_operations_mode",
                     "operations_em_kept", "blocklist_removed"):
            self.assertIn(text, handbook)
