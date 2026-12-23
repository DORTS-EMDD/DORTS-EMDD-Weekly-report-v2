"""RC-98, RC-99 (sections A.79, A.80): what happens to a text-format failure at the rewrite limit."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
import hashlib
import json
import random

import pytest

import main  # puts src on sys.path, as the CLI does
from src.weekly_report.contracts import CanonicalCandidate, SemanticProviderTechnicalFailure
from src.weekly_report.gmail_smtp import index_for_artifact
from src.weekly_report.language_format import mixed_script_words, repair_headline_decorations, repair_mixed_script
from src.weekly_report.report_service import ReportService
from src.weekly_report.validator import LanguageFormatOutcome, Validator
from src.weekly_report.writer import WriterReportBlock
from tests.test_report_service import _semantic_provider, _workflow_result
from tests.test_validator import _proposal

# The two events run 50676612548 (2026-12-14..20) lost. The log keeps their
# source titles and reason codes only; the rejected words here are examples.
PUREUN = "푸른로보틱스, 부산김해경전철 역무자동화 설비 공급 계약 체결 - 톱스타뉴스"
YANGSAN = "국내 첫 단선 경전철 양산선…'AI 철도 운영 시스템' 새 이정표 [르포] - 철도경제신문"
PUREUN_EVIDENCE = "푸른로보틱스는 부산김해경전철과 역무자동화 설비 공급 계약을 체결했다고 밝혔다."
YANGSAN_EVIDENCE = "국내 첫 단선 경전철인 양산선이 AI 철도 운영 시스템을 도입했다. 양산선은 부산 노포와 양산 북정을 잇는다."
PUREUN_BAD = "푸른로보틱스與부산김해輕電鐵簽訂車站自動化設備供應契約"
PUREUN_KEPT = "「푸른로보틱스」與「부산김해경전철」簽訂車站自動化設備供應契約"
YANGSAN_BAD = "韓國首條單線輕電鐵양산線導入 AI 鐵道營運系統"
YANGSAN_KEPT = "韓國首條單線輕電鐵「양산선」導入 AI 鐵道營運系統"
SUMMARY = "Taiwan Metro 完成簽約。"
INSIGHT = "可供臺北捷運評估車站設備"


def _event(event_id: str, title: str, evidence_text: str):
    result = _workflow_result(event_id)
    record = result.member_records[0]
    evidence = replace(record.evidence, substantive_content=f"{record.evidence.substantive_content} {evidence_text}")
    candidate = CanonicalCandidate(record.candidate.candidate_id, title, record.candidate.url)
    return replace(result, decision=replace(
        result.decision, member_records=(replace(record, candidate=candidate, evidence=evidence),)
    ))


def _validate(result, block, correct, provider=_semantic_provider, **kwargs):
    metadata = ReportService().project_formal_metadata((result,))
    return Validator(correction_provider=correct, semantic_provider=provider).validate(
        (result,), metadata, (block,), **kwargs
    )


CASES = [
    (PUREUN, PUREUN_EVIDENCE, PUREUN_BAD, "부산김해경전철", PUREUN_KEPT),
    (YANGSAN, YANGSAN_EVIDENCE, YANGSAN_BAD, "양산선", YANGSAN_KEPT),
]


@pytest.mark.parametrize("title, evidence, bad, source_name, kept", CASES)
@pytest.mark.parametrize("passes_on", [1, 2, 3])
def test_a_rewrite_that_passes_is_used(title, evidence, bad, source_name, kept, passes_on):
    seen, helper = [], []

    def correct(_result, block, feedback):
        seen.append(feedback)
        return replace(block, headline="釜山金海輕電鐵簽訂車站設備契約" if len(seen) == passes_on else bad)

    def provider(request):
        helper.append(request)
        return _semantic_provider(request)

    outcome = _validate(_event("E1", title, evidence), WriterReportBlock("E1", bad, SUMMARY, INSIGHT), correct, provider)
    assert outcome.passed[0].block.headline == "釜山金海輕電鐵簽訂車站設備契約"
    assert (len(seen), outcome.correction_calls, len(helper), outcome.failed) == (passes_on, passes_on, 1, ())
    # The Writer is told the rejected word and how the source writes the name.
    assert any(f"the evidence writes:" in item and source_name in item for item in seen[0])
    record, = outcome.language_format
    assert (record.outcome, record.rewrites, record.source_title) == (LanguageFormatOutcome.REWRITTEN, passes_on, title)
    assert record.reasons == ("language_headline_mixed_script",)
    assert record.words == tuple(mixed_script_words(bad))


@pytest.mark.parametrize("title, evidence, bad, source_name, kept", CASES)
def test_at_the_limit_the_event_is_kept_with_complete_original_names(title, evidence, bad, source_name, kept):
    calls, helper = [], []

    def correct(_result, block, _feedback):
        calls.append(1)
        return replace(block, headline=bad, factual_summary=bad + "。")

    def provider(request):
        helper.append(request.writer_prose)
        return _semantic_provider(request)

    outcome = _validate(_event("E1", title, evidence), WriterReportBlock("E1", bad, bad + "。", INSIGHT), correct, provider)
    block = outcome.passed[0].block
    assert (block.headline, block.factual_summary, block.taipei_insight) == (kept, kept + "。", INSIGHT)
    assert mixed_script_words(block.headline + block.factual_summary) == []
    assert (len(calls), len(helper), outcome.failed) == (3, 1, ())  # the kept text took the full check once
    assert helper[0].headline == kept
    record, = outcome.language_format
    assert (record.outcome, record.rewrites) == (LanguageFormatOutcome.KEPT_AT_LIMIT, 3)
    assert record.reasons == ("language_headline_mixed_script", "language_factual_summary_mixed_script")


def test_a_failed_rewrite_call_also_keeps_the_event():
    def correct(*_args):
        raise SemanticProviderTechnicalFailure("TIMEOUT", attempts=2, transient=True)

    gaps = []
    outcome = _validate(
        _event("E1", PUREUN, PUREUN_EVIDENCE), WriterReportBlock("E1", PUREUN_BAD, SUMMARY, INSIGHT), correct,
        on_event_technical_gap=gaps.append,
    )
    assert (outcome.passed[0].block.headline, gaps) == (PUREUN_KEPT, [])


def test_kept_text_with_an_unsupported_claim_is_still_excluded():
    provider = lambda request: _proposal(request, assessment_overrides={"factual_summary": "UNSUPPORTED"})
    outcome = _validate(
        _event("E1", PUREUN, PUREUN_EVIDENCE), WriterReportBlock("E1", PUREUN_BAD, SUMMARY, INSIGHT),
        lambda _r, block, _f: block, provider,
    )
    assert outcome.passed == ()
    assert outcome.failed[0].reasons == ("semantic_factual_summary_unsupported",)
    assert outcome.language_format[0].outcome is LanguageFormatOutcome.EXCLUDED


def test_a_content_failure_still_gets_one_rewrite_and_no_repair():
    calls = []

    def correct(_result, block, _feedback):
        calls.append(1)
        return block

    provider = lambda request: _proposal(request, assessment_overrides={"factual_summary": "UNSUPPORTED"})
    outcome = _validate(
        _event("E1", PUREUN, PUREUN_EVIDENCE), WriterReportBlock("E1", "乾淨的標題", SUMMARY, INSIGHT), correct, provider
    )
    assert (len(calls), outcome.passed, len(outcome.failed), outcome.language_format) == (1, (), 1, ())


def test_an_amount_the_source_does_not_state_is_still_excluded():
    block = WriterReportBlock("E1", PUREUN_BAD, "契約金額為500億韓元。", INSIGHT)
    outcome = _validate(_event("E1", PUREUN, PUREUN_EVIDENCE), block, lambda _r, b, _f: b)
    assert outcome.passed == ()
    assert "factual_factual_summary_quantity_ungrounded" in outcome.failed[0].reasons
    assert outcome.correction_calls == 1


@pytest.mark.parametrize("field", ["headline", "factual_summary", "taipei_insight"])
@pytest.mark.parametrize("assessment", ["NOT_TRADITIONAL_CHINESE", "UNCERTAIN"])
def test_a_whole_field_not_in_traditional_chinese_is_excluded_after_the_rewrites(field, assessment):
    provider = lambda request: _proposal(request, language_overrides={field: assessment})
    block = WriterReportBlock("E1", "「푸른로보틱스」簽約", SUMMARY, INSIGHT)
    outcome = _validate(_event("E1", PUREUN, PUREUN_EVIDENCE), block, lambda _r, b, _f: b, provider)
    assert (outcome.passed, outcome.correction_calls) == ((), 3)
    assert outcome.failed[0].reasons == (f"language_{field}",)
    record, = outcome.language_format
    assert (record.outcome, record.source_title, record.reasons) == (
        LanguageFormatOutcome.EXCLUDED, PUREUN, (f"language_{field}",),
    )


def _verdict(request):
    return _proposal(request, language_overrides={"factual_summary": "NOT_TRADITIONAL_CHINESE"})


@pytest.mark.parametrize("repaired_text_is_first_judged_at_the_limit", [True, False])
def test_a_verdict_is_never_repaired_away(repaired_text_is_first_judged_at_the_limit):
    # Either every draft is fused (the helper first sees the repaired text) or a
    # later rewrite is clean Korean-free text the helper rejects as a whole.
    drafts = []

    def correct(_result, block, _feedback):
        drafts.append(1)
        if repaired_text_is_first_judged_at_the_limit or len(drafts) < 3:
            return replace(block, headline=PUREUN_BAD)
        return replace(block, headline="車站設備契約")

    outcome = _validate(
        _event("E1", PUREUN, PUREUN_EVIDENCE), WriterReportBlock("E1", PUREUN_BAD, SUMMARY, INSIGHT), correct, _verdict
    )
    assert (outcome.passed, len(drafts)) == ((), 3)
    assert "language_factual_summary" in outcome.failed[0].reasons
    record, = outcome.language_format
    assert record.outcome is LanguageFormatOutcome.EXCLUDED
    assert "language_headline_mixed_script" in record.reasons


def test_a_headline_label_is_removed_at_the_limit():
    block = WriterReportBlock("E1", "🔹 重大事故｜臺北捷運號誌測試完成", SUMMARY, INSIGHT)
    outcome = _validate(_event("E1", "x", ""), block, lambda _r, b, _f: b)
    assert outcome.passed[0].block.headline == "臺北捷運號誌測試完成"


@pytest.mark.parametrize("text, expected", [
    ("경남道長搭乘", "「경남도지사」搭乘"),
    ("부산交通公社宣布", "「부산교통공사」宣布"),
    ("釜山교통공사宣布", "釜山交通公社宣布"),
    ("蔚山시議會", "蔚山市議會"),
    ("부산與大邱", "「부산」與大邱"),
    ("與현대로템簽約", "與 Hyundai Rotem 簽約"),
    ("3호선新設車站", "3號線新設車站"),
    ("하늘마을社區", "「하늘마을」社區"),
    ("已完整保留「부산교통공사」的名稱", "已完整保留「부산교통공사」的名稱"),
])
def test_repair_copies_the_whole_name_from_the_source(text, expected):
    evidence = "경남도지사는 부산교통공사와 현대로템(Hyundai Rotem)을 방문했다. 부산과 하늘마을 3호선 구간이다."
    assert repair_mixed_script(text, evidence) == expected


def test_no_text_keeps_a_fused_word_after_the_repair():
    pick = random.Random(98)
    alphabet = "부산시역경전철는을 釜山市站輕電鐵與的「」（）A3 。"
    evidence = "부산시는 부산역 경전철을 산역(San Station) 운영한다."
    for _ in range(5000):
        text = "".join(pick.choice(alphabet) for _ in range(pick.randint(1, 14)))
        assert mixed_script_words(repair_mixed_script(text, evidence)) == [], text
    assert repair_headline_decorations("🔹 [營運] 【政策】通車") == "通車"


def test_a_run_without_validation_failures_is_unchanged():
    # Digests of the report and email text the code before RC-98 (404e3b2)
    # produces for the same three events.
    results = tuple(_workflow_result(f"E{n}") for n in (1, 2, 3))
    metadata = ReportService().project_formal_metadata(results)
    blocks = tuple(
        WriterReportBlock(f"E{n}", f"臺北捷運第{n}號測試與「명덕역」說明", SUMMARY, INSIGHT) for n in (1, 2, 3)
    )

    def correct(*_args):
        raise AssertionError("no rewrite may be requested")

    validator = Validator(correction_provider=correct, semantic_provider=_semantic_provider)
    outcome = validator.validate(results, metadata, blocks)
    assert all(event.block is block for event, block in zip(outcome.passed, blocks, strict=True))
    assert (validator.semantic_call_count, outcome.correction_calls, outcome.language_format) == (3, 0, ())
    report = ReportService().assemble_final_report(outcome, period=(date(2026, 12, 14), date(2026, 12, 20)))
    texts = (report.content, *index_for_artifact(report))
    assert (report.artifact_id, *(hashlib.sha256(text.encode("utf-8")).hexdigest() for text in texts)) == UNCHANGED


UNCHANGED = (
    "formal-report-59e0ca60b66df3e1a01814f713026e4407a6d82ac277d4ae5a1c088a30d26a84",
    "28913652e8e61accb84d8b1c4f77f115b5b649538818e8ba9121fe318c076a8a",
    "e37aeb41320f9edd04af44b9d9385d73c742e6435eec9cd58d2e1288c4568323",
    "f11647c3170fd5f6cdc2a6fce649c2ec014e530b6f0a62466cc1c2d0ceb7ba7e",
)


def test_the_summary_counts_and_the_job_log_names_each_event(monkeypatch, tmp_path, capsys):
    from tests import test_external_review_rc96 as cli
    from weekly_report.validator import LanguageFormatOutcome as Outcome, LanguageFormatRecord

    def record(title, outcome):
        return LanguageFormatRecord("E1", title, ("language_headline_mixed_script",), ("부산김해輕電鐵",), 3, outcome)

    records = (record(PUREUN, Outcome.KEPT_AT_LIMIT), record(YANGSAN, Outcome.REWRITTEN), record("t", Outcome.EXCLUDED))
    code, summary = cli._cli(monkeypatch, tmp_path, replace(cli._result(), language_format=records))
    assert code == 0
    assert "language_format_rewritten=3 language_format_kept_at_limit=1 language_format_excluded=1" in summary
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("LANGUAGE_FORMAT ")]
    first = json.loads(lines[0].removeprefix("LANGUAGE_FORMAT "))
    assert len(lines) == 3 and "LANGUAGE_FORMAT " not in summary
    assert (first["title"], first["reasons"], first["words"], first["outcome"]) == (
        PUREUN, ["language_headline_mixed_script"], ["부산김해輕電鐵"], "KEPT_AT_LIMIT",
    )
    _, clean = cli._cli(monkeypatch, tmp_path / "clean", replace(cli._result(), language_format=()))
    assert "language_format_rewritten=0 language_format_kept_at_limit=0 language_format_excluded=0" in clean
