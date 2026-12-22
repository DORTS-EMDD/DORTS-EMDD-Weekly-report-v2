"""RC-93 (contract section A.74): the pre-delivery link safety check.

Google Safe Browsing Lookup API v4 through a fake transport only: a flagged
canonical source is replaced by another unflagged member of the same Event
Group or the event is left out; every lookup failure is fail open (UNCHECKED,
nothing removed, SUCCESS_WITH_TECHNICAL_GAPS); the key never leaves the header.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
from unittest import TestCase

from src.weekly_report.contracts import EvidenceResult, EvidenceState, SearchProviderId
from src.weekly_report.gmail_smtp import index_for_artifact
from src.weekly_report.link_safety import (
    MAX_RESULT_AGE_SECONDS,
    SAFE_BROWSING_ENDPOINT,
    THREAT_TYPES,
    LinkSafetyResult,
    LinkSafetyService,
    LinkSafetyStatus,
    LinkSafetyTransportError,
    LinkSafetyTransportTimeout,
    LinkSafetyUncheckedReason,
)
from src.weekly_report.production_runner import ProductionRunner, ProductionRunStatus
from src.weekly_report.report_service import LinkSafetyActionKind, ReportService
from src.weekly_report.search_executor import SearchExecutor
from src.weekly_report.validator import Validator
from src.weekly_report.writer import ReportWriter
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

KEY = "AIzaFAKE-secret-key-0123456789"
ROOT = Path(__file__).resolve().parents[1]
URL_ONE = "https://news-one.example/article/1"
URL_TWO = "https://news-two.example/article/2"


class FakeTransport:
    """Records each request; answers with a fixed status and the flagged URLs."""

    def __init__(self, flagged=(), *, status=200, payload=None, error=None):
        self.flagged = dict(flagged)
        self.status = status
        self.payload = payload
        self.error = error
        self.requests: list[tuple[str, dict, dict, float]] = []

    def __call__(self, url, body, headers, timeout):
        request = json.loads(body.decode("utf-8"))
        self.requests.append((url, request, dict(headers), timeout))
        if self.error is not None:
            raise self.error
        if self.payload is not None:
            return self.status, self.payload
        entries = [entry["url"] for entry in request["threatInfo"]["threatEntries"]]
        matches = [
            {
                "threatType": threat_type,
                "platformType": "ANY_PLATFORM",
                "threatEntryType": "URL",
                "threat": {"url": url},
                "cacheDuration": "300s",
            }
            for url in entries
            for threat_type in self.flagged.get(url, ())
        ]
        return self.status, json.dumps({"matches": matches} if matches else {}).encode("utf-8")


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _service(transport, *, key=KEY, monotonic=None):
    return LinkSafetyService(
        key,
        transport=transport,
        clock=lambda: datetime(2026, 12, 15, 1, 30, 0, 123, tzinfo=timezone.utc),
        monotonic=monotonic or Clock(),
    )


class LinkSafetyServiceTests(TestCase):
    def test_hit_and_no_hit(self):
        transport = FakeTransport({URL_ONE: ("MALWARE", "SOCIAL_ENGINEERING")})
        result = _service(transport).check((URL_ONE, URL_TWO, URL_ONE))
        self.assertIs(result.status, LinkSafetyStatus.CHECKED)
        self.assertEqual(result.checked_urls, (URL_ONE, URL_TWO))
        self.assertTrue(result.is_flagged(URL_ONE))
        self.assertFalse(result.is_flagged(URL_TWO))
        self.assertEqual(result.flagged[URL_ONE], ("MALWARE", "SOCIAL_ENGINEERING"))
        self.assertEqual(result.queried_at, "2026-12-15T01:30:00+00:00")
        self.assertEqual(result.summary(), "link_safety=CHECKED checked=2 flagged=1")

    def test_request_shape_follows_the_user_decision(self):
        transport = FakeTransport()
        _service(transport).check((URL_ONE,))
        url, request, headers, _timeout = transport.requests[0]
        self.assertEqual(url, SAFE_BROWSING_ENDPOINT)
        self.assertTrue(url.endswith("/v4/threatMatches:find"))
        info = request["threatInfo"]
        self.assertEqual(
            info["threatTypes"],
            ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"],
        )
        self.assertEqual(info["platformTypes"], ["ANY_PLATFORM"])
        self.assertEqual(info["threatEntryTypes"], ["URL"])
        self.assertEqual(info["threatEntries"], [{"url": URL_ONE}])
        self.assertEqual(headers["X-Goog-Api-Key"], KEY)

    def test_batches_have_at_most_500_urls(self):
        transport = FakeTransport({"https://x.example/1000": ("MALWARE",)})
        urls = tuple(f"https://x.example/{index}" for index in range(1001))
        result = _service(transport).check(urls)
        self.assertEqual([len(request[1]["threatInfo"]["threatEntries"]) for request in transport.requests], [500, 500, 1])
        self.assertEqual(result.summary(), "link_safety=CHECKED checked=1001 flagged=1")

    def test_zero_urls_sends_no_request(self):
        transport = FakeTransport()
        result = _service(transport).check(())
        self.assertEqual(transport.requests, [])
        self.assertEqual(result.summary(), "link_safety=CHECKED checked=0 flagged=0")

    def test_every_failure_is_fail_open(self):
        cases = {
            "MISSING_KEY": (dict(key=None), FakeTransport()),
            "MISSING_KEY ": (dict(key="   "), FakeTransport()),
            "HTTP_403": ({}, FakeTransport(status=403, payload=b"")),
            "HTTP_500": ({}, FakeTransport(status=500, payload=b"")),
            "TIMEOUT": ({}, FakeTransport(error=LinkSafetyTransportTimeout())),
            "CONNECTION_ERROR": ({}, FakeTransport(error=LinkSafetyTransportError())),
            "CONNECTION_ERROR  ": ({}, FakeTransport(error=RuntimeError(f"boom {KEY}"))),
            "INVALID_RESPONSE": ({}, FakeTransport(payload=b"<html>not json</html>")),
            "INVALID_RESPONSE ": ({}, FakeTransport(payload=b"[]")),
            "INVALID_RESPONSE  ": ({}, FakeTransport(payload=b'{"matches": {}}')),
            "INVALID_RESPONSE   ": (
                {},
                FakeTransport(payload=json.dumps({"matches": [{"threatType": "MALWARE", "threat": {"url": "https://other.example/"}}]}).encode()),
            ),
            "INVALID_RESPONSE    ": (
                {},
                FakeTransport(payload=json.dumps({"matches": [{"threatType": "UNKNOWN", "threat": {"url": URL_ONE}}]}).encode()),
            ),
        }
        for label, (kwargs, transport) in cases.items():
            with self.subTest(label):
                result = _service(transport, **kwargs).check((URL_ONE, URL_TWO))
                self.assertIs(result.status, LinkSafetyStatus.UNCHECKED)
                self.assertFalse(result.is_flagged(URL_ONE))
                self.assertEqual(dict(result.flagged), {})
                self.assertEqual(result.summary(), f"link_safety=UNCHECKED reason={label.strip()}")
                self.assertNotIn(KEY, repr(result) + result.summary() + json.dumps(result.projection()))

    def test_one_failed_batch_makes_the_whole_check_unchecked(self):
        class SecondBatchFails(FakeTransport):
            def __call__(self, url, body, headers, timeout):
                if self.requests:
                    self.requests.append(None)
                    return 503, b""
                return super().__call__(url, body, headers, timeout)

        urls = tuple(f"https://x.example/{index}" for index in range(600))
        result = _service(SecondBatchFails({"https://x.example/0": ("MALWARE",)})).check(urls)
        self.assertEqual(result.summary(), "link_safety=UNCHECKED reason=HTTP_503")
        self.assertEqual(dict(result.flagged), {})

    def test_result_is_used_only_within_30_minutes(self):
        clock = Clock()
        service = _service(FakeTransport({URL_ONE: ("MALWARE",)}), monotonic=clock)
        result = service.check((URL_ONE,))
        clock.now += MAX_RESULT_AGE_SECONDS
        self.assertIs(service.fresh(result), result)
        clock.now += 1
        stale = service.fresh(result)
        self.assertEqual(stale.summary(), "link_safety=UNCHECKED reason=STALE")
        self.assertFalse(stale.is_flagged(URL_ONE))

    def test_no_cache_between_checks(self):
        transport = FakeTransport()
        service = _service(transport)
        service.check((URL_ONE,))
        service.check((URL_ONE,))
        self.assertEqual(len(transport.requests), 2)

    def test_key_is_never_in_url_repr_or_result(self):
        transport = FakeTransport({URL_ONE: ("MALWARE",)})
        service = _service(transport)
        result = service.check((URL_ONE,))
        self.assertNotIn(KEY, transport.requests[0][0])
        self.assertNotIn(KEY, json.dumps(transport.requests[0][1]))
        self.assertNotIn(KEY, repr(service))
        self.assertNotIn(KEY, repr(result))

    def test_from_environment_reads_the_variable(self):
        self.assertTrue(LinkSafetyService.from_environment({"SAFE_BROWSING_API_KEY": KEY}).configured)
        self.assertFalse(LinkSafetyService.from_environment({}).configured)


# ---------------------------------------------------------------------------
# Whole application: Validator -> LinkSafety -> Assembly -> runner/audit.


class TwoSourceEvidence(FormalEvidenceService):
    """Each candidate has its own canonical source URL."""

    def evaluate(self, candidate):
        result = super().evaluate(candidate)
        url = URL_ONE if candidate.url.endswith("formal-one") else URL_TWO
        return EvidenceResult(
            result.candidate_id,
            EvidenceState.READY,
            canonical_source_url=url,
            substantive_content=result.substantive_content,
            identity_facts=result.identity_facts,
        )


def _application(link_safety, *, merge):
    registry = _registry()
    return FixtureReportApplication(
        registry,
        FixturePlanner(registry, _fixture_plan()),
        SearchExecutor({SearchProviderId.GOOGLE_NEWS_RSS: TwoFormalResultProvider()}),
        None,
        TwoSourceEvidence(),
        scope_classifier=RecordingScopeClassifier(),
        temporal_rule=RecordingTemporalRule(default_date=date(2026, 9, 18)),
        event_identity=RecordingEventIdentity(merge=merge),
        classifier=RecordingClassifier(),
        report_workflow=RecordingDownstreamWorkflow(reportable=True),
        ordering=RecordingOrdering(),
        report_service=ReportService(),
        writer=ReportWriter(provider=lambda request: _block(request["writer_request"]["event_id"])),
        validator=Validator(semantic_provider=_semantic_provider),
        link_safety=link_safety,
    )


def _run(flagged=(), *, merge, transport=None, key=KEY):
    transport = transport or FakeTransport(flagged)
    app = _application(_service(transport, key=key), merge=merge)
    return ProductionRunner(app).run(period_start="2026-09-12", period_end="2026-09-18"), transport


def _canonical_url(outcome):
    (event,) = outcome.selection_audit["events"]
    candidates = {item["candidate_id"]: item for item in outcome.selection_audit["candidates"]}
    return URL_ONE if candidates[event["canonical_candidate_id"]]["discovery_title"] == "formal event one" else URL_TWO


class LinkSafetyApplicationTests(TestCase):
    def test_no_hit_keeps_every_event(self):
        outcome, transport = _run(merge=False)
        self.assertIs(outcome.status, ProductionRunStatus.SUCCESS)
        self.assertEqual(outcome.final_report.event_count, 2)
        self.assertIn("link_safety=CHECKED checked=2 flagged=0", outcome.summary())
        self.assertEqual(len(transport.requests), 1)
        self.assertIs(outcome.final_report.link_safety_status, LinkSafetyStatus.CHECKED)

    def test_hit_without_another_source_removes_the_event_silently(self):
        outcome, _ = _run({URL_ONE: ("MALWARE",)}, merge=False)
        self.assertIs(outcome.status, ProductionRunStatus.SUCCESS)
        report = outcome.final_report
        self.assertEqual([event.source_url for event in report.events], [URL_TWO])
        self.assertNotIn(URL_ONE, report.content)
        # No reader-facing warning: the content has no execution note for it.
        self.assertNotIn("Safe Browsing", report.content)
        self.assertNotIn("執行說明", report.content)
        self.assertIn("link_safety=CHECKED checked=2 flagged=1", outcome.summary())
        audit = outcome.selection_audit
        self.assertEqual(audit["link_safety"]["flagged"], [
            {"url": URL_ONE, "threat_types": ["MALWARE"], "queried_at": "2026-12-15T01:30:00+00:00"}
        ])
        removed = [event for event in audit["events"] if event.get("link_safety")]
        self.assertEqual(len(removed), 1)
        self.assertEqual(removed[0]["link_safety"]["action"], "REMOVED")
        self.assertEqual(removed[0]["terminal_stage"], "FINAL_REPORT")
        self.assertEqual(removed[0]["terminal_reason"], "LINK_SAFETY_FLAGGED")
        self.assertFalse(removed[0]["final_report_included"])

    def test_same_event_uses_its_other_unflagged_source(self):
        probe, _ = _run(merge=True)
        canonical = _canonical_url(probe)
        other = URL_TWO if canonical == URL_ONE else URL_ONE
        outcome, _ = _run({canonical: ("SOCIAL_ENGINEERING",)}, merge=True)
        report = outcome.final_report
        self.assertEqual(report.event_count, 1)
        self.assertEqual(report.events[0].source_url, other)
        self.assertEqual(report.events[0].source_display, other.split("/")[2])
        self.assertEqual(report.events[0].headline, probe.final_report.events[0].headline)
        (action,) = report.link_safety_actions
        self.assertIs(action.kind, LinkSafetyActionKind.SUBSTITUTED)
        self.assertEqual(action.replacement_url, other)
        (event,) = outcome.selection_audit["events"]
        self.assertTrue(event["final_report_included"])
        self.assertEqual(event["link_safety"]["action"], "SUBSTITUTED")
        self.assertEqual(event["link_safety"]["flagged_url"], canonical)

    def test_same_event_with_every_source_flagged_is_removed(self):
        outcome, _ = _run({URL_ONE: ("MALWARE",), URL_TWO: ("UNWANTED_SOFTWARE",)}, merge=True)
        self.assertTrue(outcome.final_report.no_event)
        self.assertEqual(outcome.final_report.content, "本期無符合正式報導條件之事件。")
        self.assertIs(outcome.final_report.link_safety_actions[0].kind, LinkSafetyActionKind.REMOVED)

    def test_every_failure_is_fail_open_with_exit_status_gaps(self):
        failures = {
            "MISSING_KEY": dict(key=None),
            "HTTP_403": dict(transport=FakeTransport({URL_ONE: ("MALWARE",)}, status=403, payload=b"")),
            "HTTP_500": dict(transport=FakeTransport({URL_ONE: ("MALWARE",)}, status=500, payload=b"")),
            "TIMEOUT": dict(transport=FakeTransport(error=LinkSafetyTransportTimeout())),
            "CONNECTION_ERROR": dict(transport=FakeTransport(error=OSError(KEY))),
            "INVALID_RESPONSE": dict(transport=FakeTransport(payload=b"{not json")),
        }
        for reason, kwargs in failures.items():
            with self.subTest(reason):
                outcome, _ = _run(merge=False, **kwargs)
                self.assertIs(outcome.status, ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS)
                self.assertTrue(outcome.successful)
                self.assertFalse(outcome.complete)
                self.assertEqual(outcome.final_report.event_count, 2)
                self.assertEqual(outcome.final_report.link_safety_actions, ())
                self.assertIn(f"link_safety=UNCHECKED reason={reason}", outcome.summary())
                self.assertIs(outcome.final_report.link_safety_status, LinkSafetyStatus.UNCHECKED)
                self.assertEqual(outcome.selection_audit["link_safety"]["status"], "UNCHECKED")

    def test_key_never_appears_in_summary_audit_or_trace(self):
        from src.weekly_report.debug_service import ExecutionTrace, execution_trace

        lines: list[str] = []
        with execution_trace(ExecutionTrace(sink=lines.append)):
            outcome, _ = _run({URL_ONE: ("MALWARE",)}, merge=False)
        failed, _ = _run(merge=False, transport=FakeTransport(error=RuntimeError(KEY)))
        blob = "\n".join(
            [outcome.summary(), failed.summary(), *lines,
             json.dumps(outcome.selection_audit, ensure_ascii=False),
             json.dumps(failed.selection_audit, ensure_ascii=False)]
        )
        self.assertNotIn(KEY, blob)
        self.assertTrue(any('"stage":"LinkSafety"' in line.replace(" ", "") for line in lines))

    def test_main_exits_2_for_success_with_technical_gaps(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("return 2 if result.successful else 1", source)


class LinkSafetyFooterTests(TestCase):
    """RC-97: the report never mentions the check, whether it was done or not."""

    def test_neither_pdf_nor_email_has_a_footer_and_the_summary_keeps_link_safety(self):
        from src.weekly_report import pdf_renderer

        cases = {
            "link_safety=CHECKED checked=2 flagged=0": {},
            "link_safety=UNCHECKED reason=MISSING_KEY": dict(key=None),
        }
        fonts = {"zh": "f", "ko": "f", "ja": "f"}
        for summary_line, kwargs in cases.items():
            with self.subTest(summary_line):
                outcome, _ = _run(merge=False, **kwargs)
                text, html = index_for_artifact(outcome.final_report)
                pdf = "\n".join(line for _style, line in pdf_renderer._lines(outcome.final_report, fonts))
                for surface in (text, html, pdf):
                    # Each surface did render the two events.
                    for event in outcome.final_report.events:
                        self.assertIn(event.headline, surface)
                    for wording in ("Safe Browsing", "本期連結", "Google"):
                        self.assertNotIn(wording, surface)
                self.assertIn(summary_line, outcome.summary())


class LinkSafetyContractTests(TestCase):
    def test_result_invariants(self):
        with self.assertRaises(ValueError):
            LinkSafetyResult(LinkSafetyStatus.UNCHECKED)
        with self.assertRaises(ValueError):
            LinkSafetyResult(LinkSafetyStatus.CHECKED, (URL_ONE,), {URL_TWO: ("MALWARE",)})
        with self.assertRaises(ValueError):
            LinkSafetyResult(
                LinkSafetyStatus.UNCHECKED, (URL_ONE,), {URL_ONE: ("MALWARE",)},
                reason=LinkSafetyUncheckedReason.TIMEOUT,
            )
        self.assertEqual(THREAT_TYPES, ("MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"))

    def test_workflow_passes_the_key_and_has_a_probe_only_job(self):
        workflow = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
        production = workflow[workflow.index("\n  production:"):workflow.index("\n  recall-plan:")]
        self.assertIn("SAFE_BROWSING_API_KEY: ${{ secrets.SAFE_BROWSING_API_KEY }}", production)
        self.assertIn("link_safety_probe:", workflow)
        probe = workflow[workflow.index("\n  link-safety-probe:"):workflow.index("\n  delivery-check:")]
        self.assertIn("inputs.link_safety_probe == true", probe)
        self.assertIn("python -m scripts.link_safety_probe", probe)
        self.assertNotIn("main.py", probe)
        self.assertNotIn("GMAIL", probe)
        self.assertNotIn("needs:", probe)
        offline = workflow[workflow.index("\n  offline-regression:"):workflow.index("\n  production:")]
        self.assertIn("inputs.link_safety_probe == true", offline)
        # The recall test never gets the key: it has nothing to deliver.
        recall = workflow[workflow.index("\n  recall-test:"):workflow.index("\n  source-probe:")]
        self.assertNotIn("SAFE_BROWSING_API_KEY", recall)

    def test_probe_script_reports_each_url(self):
        from scripts import link_safety_probe

        transport = FakeTransport({link_safety_probe.MALWARE_TEST_URL: ("MALWARE",)})
        self.assertEqual(link_safety_probe.run(_service(transport)), 0)
        self.assertEqual(link_safety_probe.run(_service(FakeTransport())), 1)
        self.assertEqual(link_safety_probe.run(_service(FakeTransport(), key=None)), 1)

    def test_documents_name_the_variable(self):
        manual = (ROOT / "docs" / "維運手冊.md").read_text(encoding="utf-8")
        self.assertIn("SAFE_BROWSING_API_KEY", manual)
        self.assertIn("link_safety", manual)
        contract = (ROOT / "docs" / "ARCHITECTURE_CONTRACT.md").read_text(encoding="utf-8")
        self.assertTrue(re.search(r"### A\.74 RC-93", contract))
        self.assertIn("RC-93", (ROOT / "AGENTS.md").read_text(encoding="utf-8"))
