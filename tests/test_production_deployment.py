from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.weekly_report.contracts import (  # noqa: E402
    DiscoveryIntent,
    EvidenceResult,
    EvidenceState,
    GoogleNewsRssEncoding,
    RejectReason,
    RegionMode,
    SearchAttemptResult,
    SearchExecutionResult,
    SearchObservation,
    SearchPlan,
    SearchPlanItem,
    SearchProviderId,
    SearchTerminalStatus,
    SearchTechnicalFailureClass,
)
from src.weekly_report.google_news_rss_provider import (  # noqa: E402
    GoogleNewsRssDiagnostic,
    GoogleNewsRssDiagnosticReason,
    GoogleNewsRssProvider,
    RssTransportResponse,
)
from src.weekly_report.production_runner import (  # noqa: E402
    GoogleNewsHealthCheck,
    health_probe_ordinals,
    ProductionRunStatus,
    ProductionRunner,
    _SearchFailureDiagnosticCollector,
)
from src.weekly_report.report_application import SearchRuntimeAcceptance  # noqa: E402
from src.weekly_report.region_registry import RegionRegistry  # noqa: E402
from src.weekly_report.report_service import FinalReportArtifact  # noqa: E402
from src.weekly_report.search_planner import SearchPlanner, plan_for_period  # noqa: E402


def _application_result(*, technical: bool = False, artifact=None, acceptance=None):
    plan = SimpleNamespace(items=())
    attempt = (
        SearchAttemptResult(
            "fixture",
            SearchTerminalStatus.TECHNICAL_FAILURE,
            technical_failure_class=SearchTechnicalFailureClass.TIMEOUT,
        )
        if technical
        else None
    )
    execution = SimpleNamespace(
        execution_complete=True,
        has_technical_failures=technical,
        attempt_results=tuple(item for item in (attempt,) if item is not None),
        unattempted_items=(),
        infrastructure_failure=None,
    )
    return SimpleNamespace(
        plan=plan,
        execution=execution,
        acquisitions=(),
        normalized_observations=(),
        evidence_results=(),
        scope_results=(),
        temporal_results=(),
        event_identity_records=(),
        category_results=(),
        downstream_results=(),
        ordered_results=(),
        formal_metadata=(),
        writer_blocks=(),
        validation_result=None,
        final_report=artifact,
        delivery_result=None,
        search_runtime_acceptance=(
            SearchRuntimeAcceptance.BLOCK
            if technical
            else SearchRuntimeAcceptance.LEGAL_COMPLETED_SEARCH
        ) if acceptance is None else acceptance,
    )


def _complete_failure_application_result():
    encoding = GoogleNewsRssEncoding("en-US", "US", "US:en")
    items = (
        SearchPlanItem(
            "item-1", "market-a", RegionMode.SELECTED, DiscoveryIntent.TECHNOLOGY,
            "profile-a", "family-a", SearchProviderId.GOOGLE_NEWS_RSS,
            "secret query one", encoding, "en-US",
        ),
        SearchPlanItem(
            "item-2", "market-b", RegionMode.SELECTED, DiscoveryIntent.PROCUREMENT,
            "profile-b", "family-b", SearchProviderId.GOOGLE_NEWS_RSS,
            "secret query two", encoding, "en-US",
        ),
    )
    plan = SearchPlan("test-config", RegionMode.SELECTED, items, "test-plan")
    attempts = (
        SearchAttemptResult(
            "item-1", SearchTerminalStatus.TECHNICAL_FAILURE,
            technical_failure_class=SearchTechnicalFailureClass.TIMEOUT,
        ),
        SearchAttemptResult(
            "item-2", SearchTerminalStatus.TECHNICAL_FAILURE,
            technical_failure_class=SearchTechnicalFailureClass.INVALID_RESPONSE,
        ),
    )
    observations = tuple(
        SearchObservation(
            item.plan_item_id,
            item.market_id,
            item.intent,
            item.language_profile,
            item.query_family_id,
            item.provider_target,
            True,
            True,
            attempt.status,
            0,
            attempt.technical_failure_class,
            None,
        )
        for item, attempt in zip(items, attempts)
    )
    execution = SearchExecutionResult(plan, attempts, observations=observations)
    result = _application_result(technical=False)
    result.plan = plan
    result.execution = execution
    result.search_runtime_acceptance = SearchRuntimeAcceptance.BLOCK
    return result


def _mixed_application_result(*, artifact):
    encoding = GoogleNewsRssEncoding("en-US", "US", "US:en")
    items = (
        SearchPlanItem(
            "item-1", "market-a", RegionMode.SELECTED, DiscoveryIntent.TECHNOLOGY,
            "profile-a", "family-a", SearchProviderId.GOOGLE_NEWS_RSS,
            "secret query one", encoding, "en-US",
        ),
        SearchPlanItem(
            "item-2", "market-b", RegionMode.SELECTED, DiscoveryIntent.PROCUREMENT,
            "profile-b", "family-b", SearchProviderId.GOOGLE_NEWS_RSS,
            "secret query two", encoding, "en-US",
        ),
    )
    plan = SearchPlan("test-config", RegionMode.SELECTED, items, "test-plan")
    attempts = (
        SearchAttemptResult("item-1", SearchTerminalStatus.SUCCESS_ZERO_RESULTS),
        SearchAttemptResult(
            "item-2", SearchTerminalStatus.TECHNICAL_FAILURE,
            technical_failure_class=SearchTechnicalFailureClass.INVALID_RESPONSE,
        ),
    )
    observations = (
        SearchObservation(
            "item-1", "market-a", DiscoveryIntent.TECHNOLOGY, "profile-a", "family-a",
            SearchProviderId.GOOGLE_NEWS_RSS, True, True,
            SearchTerminalStatus.SUCCESS_ZERO_RESULTS, 0, None, None,
        ),
        SearchObservation(
            "item-2", "market-b", DiscoveryIntent.PROCUREMENT, "profile-b", "family-b",
            SearchProviderId.GOOGLE_NEWS_RSS, True, True,
            SearchTerminalStatus.TECHNICAL_FAILURE, 0,
            SearchTechnicalFailureClass.INVALID_RESPONSE, None,
        ),
    )
    execution = SearchExecutionResult(plan, attempts, observations=observations)
    return SimpleNamespace(
        plan=plan,
        execution=execution,
        acquisitions=(),
        normalized_observations=observations,
        evidence_results=(),
        scope_results=(),
        temporal_results=(),
        event_identity_records=(),
        category_results=(),
        downstream_results=(),
        ordered_results=(),
        formal_metadata=(),
        writer_blocks=(),
        validation_result=None,
        final_report=artifact,
        delivery_result=None,
        search_runtime_acceptance=SearchRuntimeAcceptance.PASS_WITH_GAPS,
    )


class _FakeApplication:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    def run(self, mode, *, period_start, period_end):
        self.calls += 1
        self.last_call = (mode, period_start, period_end)
        return self.result


class ProductionRunnerTests(unittest.TestCase):
    def test_evidence_projection_aggregates_authoritative_results_without_raw_content(self):
        artifact = FinalReportArtifact("report-evidence", "artifact-evidence", "v1", (), (), "No events")
        app_result = _application_result(artifact=artifact)
        app_result.evidence_results = (
            EvidenceResult(
                "ready",
                EvidenceState.READY,
                substantive_content="private article body",
                provenance={
                    "candidate_url": "https://news.example/article/private-query?token=secret",
                    "resolved_url": "https://news.example/article/private-query?token=secret",
                    "content_type": "text/html; charset=utf-8",
                    "principal_document_status": "PRINCIPAL_DOCUMENT_ESTABLISHED",
                    "source_provenance": True,
                    "canonical_related": True,
                    "body_text_available": True,
                    "factual_substance": True,
                    "raw_relation": "SAME_EVENT",
                    "response_validation_result": "valid",
                    "metadata_extraction_status": "valid_metadata",
                    "provenance_path": (
                        "https://news.example/article/private-query?token=secret",
                    ),
                },
            ),
            EvidenceResult(
                "http",
                EvidenceState.REJECTED,
                reject_reason=RejectReason.CONTENT_UNAVAILABLE,
                provenance={
                    "evidence_rejection_gate": "HTTP_STATUS",
                    "status_code": 503,
                    "content_type": "text/html",
                    "candidate_hostname": "news.example",
                    "resolved_hostname": "news.example",
                },
            ),
            EvidenceResult(
                "semantic",
                EvidenceState.REJECTED,
                reject_reason=RejectReason.SOURCE_PAGE_MISMATCH,
                provenance={
                    "evidence_rejection_gate": "SEMANTIC_MATCH",
                    "source_provenance": True,
                    "canonical_related": True,
                    "body_text_available": True,
                    "factual_substance": True,
                    "raw_relation": "DIFFERENT_EVENT",
                    "response_validation_result": "valid",
                },
            ),
        )
        result = ProductionRunner(_FakeApplication(app_result)).run(
            period_start="2026-10-01", period_end="2026-10-07"
        )

        self.assertEqual(result.evidence_ready_count, 1)
        self.assertEqual(result.evidence_rejected_count, 2)
        self.assertEqual(dict(result.evidence_reject_reason_distribution), {
            "CONTENT_UNAVAILABLE": 1,
            "SOURCE_PAGE_MISMATCH": 1,
        })
        self.assertEqual(dict(result.evidence_rejection_gate_distribution), {
            "HTTP_STATUS": 1,
            "SEMANTIC_MATCH": 1,
        })
        self.assertEqual(dict(result.evidence_reason_gate_distribution), {
            "CONTENT_UNAVAILABLE|HTTP_STATUS": 1,
            "SOURCE_PAGE_MISMATCH|SEMANTIC_MATCH": 1,
        })
        self.assertEqual(dict(result.evidence_http_status_distribution), {"503": 1})
        self.assertEqual(dict(result.evidence_semantic_relation_distribution), {
            "DIFFERENT_EVENT": 1,
            "NOT_REACHED": 1,
            "SAME_EVENT": 1,
        })
        self.assertEqual(dict(result.evidence_host_transition_distribution), {
            "RESOLVED_HOST_MISSING": 1,
            "SAME_HOST": 2,
        })
        summary = result.summary()
        self.assertIn("evidence_ready=1", summary)
        self.assertIn("evidence_rejected=2", summary)
        self.assertIn("evidence_reason_gates=CONTENT_UNAVAILABLE|HTTP_STATUS=1,SOURCE_PAGE_MISMATCH|SEMANTIC_MATCH=1", summary)
        for secret in (
            "https://news.example/article/private-query?token=secret",
            "private article body",
            "secret",
            "MAIAGENT_API_KEY",
        ):
            self.assertNotIn(secret, summary)

    def test_successful_zero_event_shape_exposes_4794_rejections(self):
        artifact = FinalReportArtifact("report-zero", "artifact-zero", "v1", (), (), "No events")
        app_result = _application_result(artifact=artifact)
        app_result.evidence_results = tuple(
            EvidenceResult(
                f"candidate-{index}",
                EvidenceState.REJECTED,
                reject_reason=RejectReason.CONTENT_UNAVAILABLE,
                provenance={
                    "evidence_rejection_gate": "FETCH_TRANSPORT",
                    "transport_error": "TimeoutError",
                },
            )
            for index in range(4794)
        )
        result = ProductionRunner(_FakeApplication(app_result)).run(
            period_start="2026-10-01", period_end="2026-10-07"
        )

        self.assertTrue(result.successful)
        self.assertEqual(result.final_report.event_count, 0)
        self.assertEqual(result.evidence_ready_count, 0)
        self.assertEqual(result.evidence_rejected_count, 4794)
        self.assertEqual(dict(result.evidence_reject_reason_distribution), {"CONTENT_UNAVAILABLE": 4794})
        self.assertEqual(dict(result.evidence_rejection_gate_distribution), {"FETCH_TRANSPORT": 4794})
        self.assertEqual(dict(result.evidence_transport_error_distribution), {"TimeoutError": 4794})
        self.assertIn("evidence_rejected=4794", result.summary())

    def test_runner_invokes_one_shared_application_and_propagates_artifact(self):
        artifact = FinalReportArtifact("report-1", "artifact-1", "v1", (), (), "# empty")
        app = _FakeApplication(_application_result(artifact=artifact))
        runner = ProductionRunner(app)
        result = runner.run(
            region_mode=RegionMode.SELECTED,
            period_start=date(2026, 10, 1),
            period_end=date(2026, 10, 7),
        )
        self.assertEqual(app.calls, 1)
        self.assertIs(result.final_report, artifact)
        self.assertEqual(result.status, ProductionRunStatus.SUCCESS)
        self.assertEqual(result.artifact_id, "artifact-1")
        self.assertNotIn("MAIAGENT_API_KEY", result.summary())

    def test_search_technical_failure_is_a_runner_failure_without_retry(self):
        app = _FakeApplication(_application_result(technical=True))
        result = ProductionRunner(app).run(
            period_start="2026-10-01", period_end="2026-10-07"
        )
        self.assertEqual(app.calls, 1)
        self.assertEqual(result.status, ProductionRunStatus.TECHNICAL_FAILURE)
        self.assertEqual(result.failure_stage, "search")
        self.assertEqual(result.failure_class, "TIMEOUT")

    def test_search_failure_projection_uses_authoritative_attempts_and_safe_plan_metadata(self):
        collector = _SearchFailureDiagnosticCollector()

        class _RecordingApplication(_FakeApplication):
            def run(self, mode, *, period_start, period_end):
                collector.record(
                    GoogleNewsRssDiagnostic(
                        "item-2", GoogleNewsRssDiagnosticReason.HTTP_OTHER_NON_200, 503,
                        response_host="news.google.com", response_path="/rss/search",
                        content_type="text/html",
                    )
                )
                return super().run(mode, period_start=period_start, period_end=period_end)

        app = _RecordingApplication(_complete_failure_application_result())
        result = ProductionRunner(app, diagnostic_collector=collector).run(
            period_start="2026-10-01", period_end="2026-10-07"
        )
        self.assertEqual(app.calls, 1)
        self.assertEqual(result.status, ProductionRunStatus.TECHNICAL_FAILURE)
        self.assertEqual(result.search_failure_count, 2)
        self.assertEqual(dict(result.search_failure_class_distribution), {
            "TIMEOUT": 1,
            "INVALID_RESPONSE": 1,
        })
        self.assertEqual(dict(result.search_failure_reason_distribution), {
            "UNKNOWN": 1,
            "HTTP_OTHER_NON_200": 1,
        })
        self.assertEqual(dict(result.search_failure_http_status_distribution), {"503": 1})
        self.assertEqual([item.ordinal for item in result.search_failure_details], [1, 2])
        self.assertEqual(result.search_failure_details[0].reason_code, "UNKNOWN")
        self.assertEqual(result.search_failure_details[1].http_status, 503)
        summary = result.summary()
        self.assertIn("search_failure_count=2", summary)
        self.assertIn("search_rate_limit_failures=0", summary)  # RC-76: shown even when zero
        self.assertIn("search_failure_classes=INVALID_RESPONSE=1,TIMEOUT=1", summary)
        self.assertIn("search_failure_reasons=HTTP_OTHER_NON_200=1,UNKNOWN=1", summary)
        self.assertIn("search_failure_http_statuses=503=1", summary)
        # Observation only: the safe response shape of the failed request, no query or body.
        self.assertEqual(
            dict(result.search_failure_response_distribution),
            {"status=503;host=news.google.com;path=/rss/search;location_host=-;location_path=-;sorry=NO;"
             "content_type=text/html": 1},
        )
        self.assertIn(
            "search_failure_responses=status=503;host=news.google.com;path=/rss/search;"
            "location_host=-;location_path=-;sorry=NO;content_type=text/html#1",
            summary,
        )
        self.assertIn("ordinal=1,plan_item_id=item-1,market=market-a", summary)
        self.assertIn("ordinal=2,plan_item_id=item-2,market=market-b", summary)
        self.assertNotIn("secret query", summary)
        self.assertNotIn("https://", summary)
        self.assertNotIn("MAIAGENT_API_KEY", summary)

    def test_legal_zero_event_artifact_is_success(self):
        artifact = FinalReportArtifact("report-0", "artifact-0", "v1", (), (), "No events")
        result = ProductionRunner(_FakeApplication(_application_result(artifact=artifact))).run(
            period_start="2026-10-01", period_end="2026-10-07"
        )
        self.assertTrue(result.successful)
        self.assertEqual(result.final_report.event_count, 0)

    def test_pass_with_gaps_can_finish_successfully_with_safe_diagnostics(self):
        artifact = FinalReportArtifact("report-gap", "artifact-gap", "v1", (), (), "No events")
        collector = _SearchFailureDiagnosticCollector()
        class _RecordingApplication(_FakeApplication):
            def run(self, mode, *, period_start, period_end):
                collector.record(
                    GoogleNewsRssDiagnostic(
                        "item-2", GoogleNewsRssDiagnosticReason.HTTP_OTHER_NON_200, 503
                    )
                )
                return super().run(mode, period_start=period_start, period_end=period_end)

        result = ProductionRunner(
            _RecordingApplication(_mixed_application_result(artifact=artifact)),
            diagnostic_collector=collector,
        ).run(period_start="2026-10-01", period_end="2026-10-07")
        self.assertEqual(result.status, ProductionRunStatus.SUCCESS)
        self.assertEqual(result.search_failure_count, 1)
        self.assertEqual(dict(result.search_failure_class_distribution), {"INVALID_RESPONSE": 1})
        self.assertEqual(dict(result.search_failure_reason_distribution), {"HTTP_OTHER_NON_200": 1})
        self.assertEqual(dict(result.search_failure_http_status_distribution), {"503": 1})
        summary = result.summary()
        self.assertIn("search_failure_count=1", summary)
        self.assertIn("search_failure_item=", summary)


class GoogleNewsHealthCheckTests(unittest.TestCase):
    def test_six_authoritative_probes_pass_without_extra_requests(self):
        calls = []

        def transport(url, timeout):
            calls.append(url)
            return RssTransportResponse(
                b"<rss><channel><item><title>t</title><link>https://example.test/a</link></item></channel></rss>"
            )

        registry = RegionRegistry.from_file()
        # RC-96: the plan of the period being reported (an ordinary, non-monthly week).
        week = (date(2026, 12, 14), date(2026, 12, 20))
        expected = plan_for_period(SearchPlanner(registry), RegionMode.SELECTED, *week)
        result = GoogleNewsHealthCheck(
            registry, GoogleNewsRssProvider(transport), period_start=week[0], period_end=week[1]
        ).run()
        self.assertEqual(result.plan_item_count, len(expected.items))
        self.assertEqual(result.probe_ordinals, health_probe_ordinals(expected))
        self.assertEqual(result.probe_ordinals, (1, 10, 299, 304, 592, 599))
        self.assertEqual(result.success_count, 6)
        self.assertEqual(result.status, "PASS")
        self.assertEqual(len(calls), 6)

    def test_one_probe_failure_fails_without_retry(self):
        calls = []

        def transport(url, timeout):
            calls.append(url)
            status = 503 if len(calls) == 3 else 200
            body = b"" if status != 200 else b"<rss><channel></channel></rss>"
            return RssTransportResponse(body, status_code=status)

        result = GoogleNewsHealthCheck(
            RegionRegistry.from_file(), GoogleNewsRssProvider(transport)
        ).run()
        self.assertEqual(result.status, "FAIL")
        self.assertEqual(result.failure_count, 1)
        self.assertEqual(len(calls), 6)


class ShellIntegrationTests(unittest.TestCase):
    def test_cli_uses_runner_and_returns_success_code(self):
        import main

        artifact = FinalReportArtifact("report", "artifact", "v1", (), (), "ok")
        fake_result = SimpleNamespace(
            successful=True,
            complete=True,
            summary=lambda: "status=SUCCESS",
        )

        class FakeRunner:
            @classmethod
            def from_environment(cls):
                return cls()

            def run(self, **kwargs):
                self.kwargs = kwargs
                return fake_result

        with patch.object(main, "ProductionRunner", FakeRunner):
            self.assertEqual(main.main(["--period-start", "2026-10-01", "--period-end", "2026-10-07"]), 0)

    def test_cli_writes_markdown_pdf_and_summary_to_the_output_dir(self):
        import tempfile

        import main

        from weekly_report.report_service import FinalReportArtifact as CliArtifact  # main.py import path

        artifact = CliArtifact("weekly-report-0123", "artifact", "v1", (), (), "捷運技術週報" + chr(10) + "本期正式報告。" + chr(10))
        fake_result = SimpleNamespace(successful=True, complete=True, final_report=artifact, summary=lambda: "status=SUCCESS")

        class FakeRunner:
            @classmethod
            def from_environment(cls):
                return cls()

            def run(self, **kwargs):
                return fake_result

        with tempfile.TemporaryDirectory() as directory, patch.object(main, "ProductionRunner", FakeRunner):
            self.assertEqual(main.main(["--output-dir", directory]), 0)
            written = sorted(path.name for path in Path(directory).iterdir())
            # RC-90: the concise run digest is written beside the run summary.
            self.assertEqual(
                written, ["run_digest.txt", "run_summary.txt", "weekly-report-0123.md", "weekly-report-0123.pdf"]
            )
            self.assertTrue((Path(directory) / "weekly-report-0123.pdf").read_bytes().startswith(b"%PDF"))

    def test_streamlit_and_workflow_are_thin_shared_shells(self):
        source = (ROOT / "streamlit_app.py").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
        self.assertIn("ProductionRunner", source)
        self.assertNotIn("ReportApplication(", source)
        self.assertIn("python main.py", workflow)
        self.assertNotIn("ReportApplication", workflow)
        self.assertIn("workflow_dispatch:", workflow)

    def test_production_health_gate_is_on_same_runner_before_cli(self):
        workflow = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
        offline, production = workflow.split("\n  production:\n", 1)
        # The recall-test jobs follow; this test covers the production job only.
        production = production.split("\n  recall-plan:\n", 1)[0]

        self.assertIn("offline-regression:", offline)
        self.assertNotIn("google_news_health_check", offline)
        self.assertIn("needs: offline-regression", production)
        # RC-26: a dispatch opt-in, or the weekly schedule once enabled by a repository variable.
        self.assertIn(
            "if: ${{ (github.event_name == 'workflow_dispatch' && inputs.run_production == true) || "
            "(github.event_name == 'schedule' && vars.WEEKLY_REPORT_SCHEDULE == 'enabled') }}",
            production,
        )
        self.assertEqual(production.count("python -m scripts.google_news_health_check"), 1)
        self.assertEqual(production.count("python main.py"), 1)
        self.assertLess(
            production.index("python -m scripts.google_news_health_check"),
            production.index("python main.py"),
        )
        self.assertNotIn("continue-on-error", production)
        self.assertNotIn("if: always()", production)
        self.assertNotIn("rerun", workflow.lower())
        self.assertNotIn("pacing", workflow.lower())
        self.assertNotIn("fallback", workflow.lower())

    def test_email_is_opt_in_and_delivery_uses_the_rc55_ledger(self):
        workflow = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
        production = workflow.split("\n  production:\n", 1)[1].split("\n  recall-plan:\n", 1)[0]
        self.assertIn('cron: "17 1 * * 1"\n      timezone: "Asia/Taipei"', workflow)
        self.assertIn("vars.WEEKLY_REPORT_SCHEDULE == 'enabled'", production)
        self.assertIn(
            "LIVE_EMAIL_SEND: ${{ github.ref == 'refs/heads/main' && ((github.event_name == 'workflow_dispatch' && inputs.send_email == true) || "
            "(github.event_name == 'schedule' && vars.LIVE_EMAIL_SEND == '1')) && '1' || '0' }}",
            production,
        )
        # RC-55 (section A.39): the private-repository ledger replaces the
        # Actions-cache record of RC-26.
        for name in ("DELIVERY_LEDGER_REPOSITORY", "DELIVERY_LEDGER_TOKEN", "DELIVERY_LEDGER_KEY"):
            self.assertIn(f"{name}: ${{{{ secrets.{name} }}}}", production)
        self.assertIn("DELIVERY_RELEASE_PERIOD: ${{ inputs.release_attempted_period }}", production)
        self.assertIn("DELIVERY_RELEASE_CLAIMS: ${{ inputs.release_claims }}", production)
        self.assertNotIn("actions/cache", workflow)
        self.assertNotIn("DELIVERY_LEDGER_PATH", workflow)
        self.assertNotIn("path: .delivery", workflow)
        self.assertNotIn(".delivery/ledger.json", workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("cancel-in-progress: false", workflow)
        # Workflow inputs reach the shell only through environment variables.
        self.assertNotIn("${{ inputs.period_start }}\"", production)

    def test_the_rc55_live_checks_are_manual_only(self):
        workflow = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
        check = workflow.split("\n  delivery-check:\n", 1)[1]
        self.assertIn("needs: offline-regression", check)
        self.assertIn("if: ${{ github.event_name == 'workflow_dispatch' && inputs.delivery_check != 'none' }}", check)
        self.assertIn('python -m scripts.delivery_ledger_checks "$DELIVERY_CHECK"', check)
        self.assertNotIn("DEFAULT_RECIPIENTS", check)
        self.assertNotIn("MAIAGENT", check)
        self.assertNotIn("main.py", check)
        inputs = workflow.split("delivery_check:", 1)[1].split("\npermissions:", 1)[0]
        self.assertIn("default: none", inputs)

    def test_gapped_success_is_a_warning_and_failures_still_fail(self):
        # Every real week has disclosed gaps (exit 2); the job must not look
        # failed then, while exit 1 still fails it.
        workflow = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
        cli = workflow.split("      - name: Run shared production CLI", 1)[1].split("      - name: ", 1)[0]
        self.assertIn('python main.py "${args[@]}" || code=$?', cli)
        self.assertIn('if [ "$code" -eq 2 ]; then', cli)
        self.assertIn("::warning title=Weekly report::", cli)
        self.assertIn('exit "$code"', cli)
        self.assertIn("GITHUB_STEP_SUMMARY", cli)

    def test_production_secrets_are_scoped_to_cli_step(self):
        workflow = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
        production = workflow.split("\n  production:\n", 1)[1]
        production_steps = production.split("\n      - name: ")
        health_step = next(step for step in production_steps if step.startswith("Google News RSS six-probe health check"))
        cli_step = next(step for step in production_steps if step.startswith("Run shared production CLI"))

        self.assertNotIn("MAIAGENT_", health_step)
        self.assertNotIn("GMAIL_", health_step)
        self.assertNotIn("DEFAULT_RECIPIENTS", health_step)
        self.assertIn("MAIAGENT_API_BASE", cli_step)
        self.assertIn("MAIAGENT_API_KEY", cli_step)
        self.assertIn("MAIAGENT_CHATBOT_ID", cli_step)
        self.assertIn("MAIAGENT_STRUCTURED_HELPER_CHATBOT_ID", cli_step)
        self.assertIn("GMAIL_USER: ${{ secrets.GMAIL_USER }}", cli_step)
        self.assertIn("GMAIL_APP_PASS: ${{ secrets.GMAIL_APP_PASS }}", cli_step)
        self.assertIn("DEFAULT_RECIPIENTS: ${{ secrets.DEFAULT_RECIPIENTS }}", cli_step)
        # RC-26: email stays off unless explicitly opted in (dispatch input or
        # repository variable); every other case resolves to '0'.
        self.assertIn("&& '1' || '0' }}", cli_step.split("LIVE_EMAIL_SEND:", 1)[1].split(chr(10), 1)[0])


if __name__ == "__main__":
    unittest.main()
