"""RC-96 (section A.77): health probes from the real plan, one PDF, honest exit codes, main-only email."""

from __future__ import annotations

from collections import Counter
from datetime import date
from email import policy
from email.parser import Parser
from pathlib import Path
import re

import pytest

import main  # puts src on sys.path, as the CLI does
from weekly_report import gmail_smtp, pdf_renderer, production_runner
from weekly_report.contracts import DiscoveryIntent, RegionMode, SearchProviderId, SemanticProviderConfigurationFailure
from weekly_report.delivery import DeliveryIdentity, DeliveryReceipt, DeliveryStatus
from weekly_report.google_news_rss_provider import GoogleNewsRssProvider, RssTransportResponse
from weekly_report.link_safety import LINK_SAFETY_FOOTER
from weekly_report.production_runner import (
    GoogleNewsHealthCheck,
    ProductionConfigurationError,
    ProductionRunner,
    ProductionRunResult,
    ProductionRunStatus,
    health_probe_ordinals,
)
from weekly_report.region_registry import RegionRegistry
from weekly_report.report_service import FinalReportArtifact
from weekly_report.search_planner import SearchPlanner, plan_for_period

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "weekly-report.yml").read_text(encoding="utf-8")
WEEK = (date(2026, 12, 14), date(2026, 12, 20))
MONTHLY = (date(2026, 12, 28), date(2027, 1, 3))
RECIPIENT = "reader@example.test"


def test_the_footer_is_the_users_wording():
    assert LINK_SAFETY_FOOTER == "本期連結已經 Google Safe Browsing 檢查；檢查並非萬無一失，可能有誤判或漏判。"


# --- Health probes ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "period, size, ordinals",
    [(WEEK, 599, (1, 10, 299, 304, 592, 599)), (MONTHLY, 699, None)],
)
def test_probes_follow_the_plan_of_the_period(period, size, ordinals):
    requests = []

    def transport(url, timeout):
        requests.append(url)
        return RssTransportResponse(b"<rss><channel></channel></rss>")

    registry = RegionRegistry.from_file()
    plan = plan_for_period(SearchPlanner(registry), RegionMode.SELECTED, *period)
    result = GoogleNewsHealthCheck(
        registry, GoogleNewsRssProvider(transport), period_start=period[0], period_end=period[1]
    ).run()
    assert (result.plan_item_count, len(plan.items)) == (size, size)
    assert ordinals is None or result.probe_ordinals == ordinals
    assert result.probe_ordinals == health_probe_ordinals(plan)
    assert len(set(result.probe_ordinals)) == 6 and len(requests) == 6 and result.passed
    google = [n for n, item in enumerate(plan.items, 1) if item.provider_target is SearchProviderId.GOOGLE_NEWS_RSS]
    # The first and the last Google News request of the plan are probed, and
    # the probes are requests the run will really send (same plan item IDs).
    assert (result.probe_ordinals[0], result.probe_ordinals[-1]) == (google[0], google[-1])
    assert set(result.probe_ordinals) <= set(google)
    assert [probe.plan_item_id for probe in result.probes] == [
        plan.items[ordinal - 1].plan_item_id for ordinal in result.probe_ordinals
    ]


def test_the_monthly_plan_is_the_weekly_plan_plus_the_standards_lane():
    planner = SearchPlanner(RegionRegistry.from_file())
    monthly = plan_for_period(planner, RegionMode.SELECTED, *MONTHLY)
    counts = Counter(item.provider_target for item in monthly.items if item.intent is DiscoveryIntent.MONITORED_STANDARDS)
    assert counts == {SearchProviderId.GOOGLE_NEWS_RSS: 90, SearchProviderId.STANDARDS_CATALOGUE: 10}


def test_a_plan_too_short_for_six_distinct_probes_is_refused():
    plan = SearchPlanner(RegionRegistry.from_file()).plan("selected")

    class Short:
        items = plan.items[:9]

    with pytest.raises(ValueError):
        health_probe_ordinals(Short())


# --- main.py: one PDF, exit codes, run summary ----------------------------------------------------


def _artifact() -> FinalReportArtifact:
    return FinalReportArtifact("weekly-report-a1b2c3d4e5f60718", "artifact-001", "v1", (), (), "標題\n內容\n")


def _result(status=DeliveryStatus.SENT, artifact=None) -> ProductionRunResult:
    artifact = artifact or _artifact()
    receipt = None
    if status is not None:
        receipt = DeliveryReceipt(
            DeliveryIdentity(artifact.report_id, artifact.artifact_id, artifact.artifact_version, RECIPIENT), status, ()
        )
    return ProductionRunResult(
        ProductionRunStatus.SUCCESS, *WEEK, RegionMode.SELECTED, {}, final_report=artifact, delivery_result=receipt
    )


def _cli(monkeypatch, directory, run, compose=None):
    class Runner:
        @classmethod
        def from_environment(cls):
            if compose is not None:
                raise compose
            return cls()

        def run(self, **_):
            if isinstance(run, BaseException):
                raise run
            return run() if callable(run) else run

    monkeypatch.setattr(main, "ProductionRunner", Runner)
    code = main.main(["--period-start", str(WEEK[0]), "--period-end", str(WEEK[1]), "--output-dir", str(directory)])
    path = Path(directory) / "run_summary.txt"
    return code, path.read_text(encoding="utf-8") if path.is_file() else None


def test_the_saved_pdf_is_the_sent_pdf_and_is_rendered_once(monkeypatch, tmp_path):
    sent, renders = [], []

    class Smtp:
        def __init__(self, *_, **__):
            pass

        def login(self, *_):
            pass

        def sendmail(self, _sender, _to, message):
            sent.append(message)
            return {}

        def quit(self):
            pass

        close = quit

    render = pdf_renderer.render_report_pdf
    monkeypatch.setattr(pdf_renderer, "render_report_pdf", lambda artifact: renders.append(1) or render(artifact))
    monkeypatch.setattr(gmail_smtp.smtplib, "SMTP_SSL", Smtp)
    artifact = _artifact()

    def run():
        sender = gmail_smtp.GmailSmtpSender(gmail_smtp.GmailSmtpConfig("sender@example.test", "secret"))
        session = sender.open(artifact, (RECIPIENT, "second@example.test"))
        assert all(session.send(address).accepted for address in (RECIPIENT, "second@example.test"))
        session.close()
        return _result(artifact=artifact)

    code, _ = _cli(monkeypatch, tmp_path, run)
    assert (code, len(renders), len(sent)) == (0, 1, 2)
    saved = (tmp_path / f"{artifact.report_id}.pdf").read_bytes()
    for raw in sent:
        (attachment,) = Parser(policy=policy.default).parsestr(raw).iter_attachments()
        assert attachment.get_content() == saved


def test_another_artifact_is_never_given_the_held_pdf():
    first, second = _artifact(), _artifact()
    data = pdf_renderer.report_pdf(first)
    assert pdf_renderer.report_pdf(first) is data
    assert pdf_renderer.report_pdf(second) is not data


@pytest.mark.parametrize(
    "status, code, run_status",
    [
        (DeliveryStatus.SENT, 2, "SUCCESS_WITH_TECHNICAL_GAPS"),
        (DeliveryStatus.DUPLICATE, 2, "SUCCESS_WITH_TECHNICAL_GAPS"),
        (DeliveryStatus.STAGED, 1, "SUCCESS"),
        (DeliveryStatus.FAILED, 1, "SUCCESS"),
        (None, 1, "SUCCESS"),
    ],
)
def test_a_file_that_cannot_be_written_never_looks_like_a_failed_delivery(monkeypatch, tmp_path, status, code, run_status):
    # A directory in the place of the Markdown file makes only that write fail.
    result = _result(status)
    (tmp_path / f"{result.final_report.report_id}.md").mkdir(parents=True)
    actual, summary = _cli(monkeypatch, tmp_path, result)
    assert actual == code
    assert summary.startswith(f"status={run_status} ")
    assert "output_failures=report_markdown:" in summary
    if status is not None:
        assert f"delivery={status.value}" in summary
    assert (tmp_path / f"{result.final_report.report_id}.pdf").is_file()


def test_an_unusable_output_directory_after_the_handoff_is_exit_2(monkeypatch, tmp_path, capsys):
    blocked = tmp_path / "file"
    blocked.write_text("", encoding="utf-8")
    code, _ = _cli(monkeypatch, blocked, _result())
    assert code == 2
    assert "status=SUCCESS_WITH_TECHNICAL_GAPS" in capsys.readouterr().out


def test_a_projection_error_after_delivery_keeps_the_receipt(monkeypatch):
    finished = _result()

    class Application:
        def run(self, *_, **__):
            class Finished:
                execution = plan = search_runtime_acceptance = object()
                final_report = finished.final_report
                delivery_result = finished.delivery_result

            return Finished()

    monkeypatch.setattr(
        ProductionRunner, "_project", lambda *_: (_ for _ in ()).throw(RuntimeError("secret text"))
    )
    result = ProductionRunner(Application()).run(period_start=WEEK[0], period_end=WEEK[1])
    assert result.status is ProductionRunStatus.SUCCESS_WITH_TECHNICAL_GAPS
    assert result.delivery_result.status is DeliveryStatus.SENT
    assert "delivery=SENT" in result.summary() and "failure_stage=observation" in result.summary()
    assert "secret text" not in result.summary()


@pytest.mark.parametrize(
    "compose, run, status, stage",
    [
        (ProductionConfigurationError("x"), None, "CONFIGURATION_FAILURE", "composition"),
        (ValueError("bad setting"), None, "CONFIGURATION_FAILURE", "composition"),
        (ImportError("secret text"), None, "APPLICATION_FAILURE", "composition"),
        (None, SemanticProviderConfigurationFailure("HTTP_401"), "CONFIGURATION_FAILURE", "application"),
        (None, ValueError("secret text"), "APPLICATION_FAILURE", "application"),
        (None, RuntimeError("secret text"), "APPLICATION_FAILURE", "application"),
    ],
)
def test_only_a_configuration_problem_is_a_configuration_failure(monkeypatch, tmp_path, compose, run, status, stage):
    code, summary = _cli(monkeypatch, tmp_path, run, compose)
    assert code == 1
    assert summary.startswith(f"status={status} period=2026-12-14..2026-12-20 ")
    assert f"failure_stage={stage}" in summary
    assert f"failure_class={type(compose or run).__name__}" in summary
    assert "secret text" not in summary


def test_a_reversed_period_is_a_configuration_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(production_runner.ProductionRunner, "from_environment", None)
    assert main.main(["--period-start", "2026-12-20", "--period-end", "2026-12-14", "--output-dir", str(tmp_path)]) == 1
    assert (tmp_path / "run_summary.txt").read_text(encoding="utf-8").startswith("status=CONFIGURATION_FAILURE ")


# --- Workflow -------------------------------------------------------------------------------------


def _job(name: str) -> str:
    start = WORKFLOW.index(f"\n  {name}:")
    following = re.search(r"\n  [a-z][a-z-]*:\n", WORKFLOW[start + 1 :])
    return WORKFLOW[start : start + 1 + following.start()] if following else WORKFLOW[start:]


def test_only_main_can_enable_live_email():
    lines = [line.strip() for line in WORKFLOW.splitlines() if line.strip().startswith("LIVE_EMAIL_SEND:")]
    assert lines == [
        "LIVE_EMAIL_SEND: ${{ github.ref == 'refs/heads/main' && ((github.event_name == 'workflow_dispatch' && "
        "inputs.send_email == true) || (github.event_name == 'schedule' && vars.LIVE_EMAIL_SEND == '1')) && '1' || '0' }}",
        'LIVE_EMAIL_SEND: "0"',
    ]


def test_send_email_outside_main_fails_in_the_first_step_with_the_reason():
    first = _job("production").split("    steps:\n", 1)[1].split("\n      - uses:", 1)[0]
    assert (
        "if: ${{ github.event_name == 'workflow_dispatch' && inputs.send_email == true && "
        "github.ref != 'refs/heads/main' }}" in first
    )
    assert "::error" in first and "only on the main branch" in first
    assert first.rstrip().endswith("exit 1")
    assert "continue-on-error" not in first
    # Without send_email the job itself has no branch condition.
    condition = next(line for line in _job("production").splitlines() if line.startswith("    if:"))
    assert "github.ref" not in condition


def test_the_health_check_gets_the_period_the_cli_reports():
    arguments = '--region-mode "$REGION_MODE" --period-start "$PERIOD_START" --period-end "$PERIOD_END"'
    for name, start in (("production", "${{ inputs.period_start }}"), ("recall-test", "${{ matrix.start }}")):
        step = _job(name).split("run: python -m scripts.google_news_health_check ", 1)[1].split("      - name:", 1)[0]
        assert step.startswith(arguments), name
        assert f"PERIOD_START: {start}" in step, name


def test_deployment_guidance_has_one_source():
    text = (ROOT / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "維運手冊.md" in text and len(text) < 400
