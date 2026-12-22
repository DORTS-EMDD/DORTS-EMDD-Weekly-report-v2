"""RC-73 / RC-96 (sections A.54, A.77): one queueing group on the two jobs that need it."""

from __future__ import annotations

from pathlib import Path
import re

WORKFLOW = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "weekly-report.yml").read_text(
    encoding="utf-8"
)
GROUP = "concurrency:\n      group: weekly-report-google-news\n      cancel-in-progress: false\n      queue: max\n"


def _job(name: str) -> str:
    start = WORKFLOW.index(f"\n  {name}:")
    following = re.search(r"\n  [a-z][a-z-]*:\n", WORKFLOW[start + 1 :])
    return WORKFLOW[start : start + 1 + following.start()] if following else WORKFLOW[start:]


def test_the_workflow_itself_declares_no_concurrency():
    assert not re.search(r"^concurrency:", WORKFLOW, flags=re.M)


def test_production_and_recall_test_share_one_group_without_cancelling():
    assert GROUP in _job("production")
    assert GROUP in _job("recall-test")


def test_no_other_job_queues_behind_them():
    for name in ("offline-regression", "recall-plan", "source-probe", "delivery-check"):
        assert "concurrency" not in _job(name), name


def test_a_waiting_report_is_never_replaced_by_a_later_job():
    # RC-96: by default GitHub keeps one waiting job per group and cancels it
    # when another arrives; "queue: max" on every member keeps them all waiting.
    members = re.findall(r"^    concurrency:\n((?:      .*\n)+)", WORKFLOW, flags=re.M)
    assert len(members) == 2
    assert set(members) == {
        "      group: weekly-report-google-news\n      cancel-in-progress: false\n      queue: max\n"
    }
    assert "group: weekly-report-production" not in WORKFLOW
    assert "cancel-in-progress: true" not in WORKFLOW
