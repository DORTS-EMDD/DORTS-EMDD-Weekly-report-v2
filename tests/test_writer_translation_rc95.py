"""RC-95 (section A.76, user decisions 2026-12-21): Writer translation rules.

Korean station names, foreign-currency amounts in Chinese units and the
spacing between Chinese and Latin text are Writer instructions (prompt
``formal-report-writer-v13``). The Validator's deterministic checks are
unchanged: the Korean station form must pass the fused-script check, and an
amount in Chinese units must still be grounded by the evidence (RC-29: a bare
``$`` is never written as 美元).
"""

from __future__ import annotations

import pytest

from src.weekly_report import writer
from src.weekly_report.validator import _mixed_script_words
from tests.test_numeric_grounding import _grounded

TEXT = "\n".join(writer.WRITER_INSTRUCTIONS)


def test_the_writer_prompt_is_v13_and_carries_the_three_translation_rules():
    for phrase in (
        # Korean station names: official Chinese name, else Korean + Revised Romanization, never a self-made transliteration.
        "write a Korean station with its official Traditional Chinese station name when you know that name with certainty",
        "write the Korean name immediately followed by its Revised Romanization in full-width parentheses and then 站",
        "굽은다리（Gubeundari）站",
        "never invent a Chinese transliteration of the name yourself",
        # Foreign-currency amounts in Chinese units.
        "write every amount in Chinese units, not English magnitude words",
        "US$1.75 billion = 17.5億美元",
        "$1.75 billion = $17.5億",
        # Spacing.
        "put one half-width space between Chinese text and a word, name, acronym or code written with Latin letters",
        "write a plain number directly against its Chinese unit without a space",
    ):
        assert phrase in TEXT, phrase


def test_the_rc29_currency_rule_is_unchanged():
    # User decision 2026-12-21: RC-29 stays. A bare "$" is not written as 美元.
    assert "never becomes a currency the evidence does not name (美元, 日圓, 新臺幣 ...)" in TEXT
    assert "write 美元 only when the evidence itself says US dollars" in TEXT
    assert "19억 달러 or 19億ドル = $19億" in TEXT


@pytest.mark.parametrize(
    "prose",
    [
        "굽은다리（Gubeundari）站新設出入口",
        "位於「굽은다리」（Gubeundari）站",
        "「명덕역」新設出入口",
    ],
)
def test_the_korean_station_forms_do_not_fuse_scripts(prose):
    assert _mixed_script_words(prose) == []


def test_a_korean_name_directly_after_chinese_characters_stays_a_fused_word():
    # The reason the instruction sets such a name off with 「」.
    assert _mixed_script_words("位於굽은다리（Gubeundari）站") != []


@pytest.mark.parametrize(
    ("evidence", "prose"),
    [
        ("The agency awarded a US$1.75 billion contract.", "合約金額17.5億美元"),
        ("The agency awarded a $1.75 billion contract.", "合約金額$17.5億"),
        ("The agency awarded a €1.75 billion contract.", "合約金額17.5億歐元"),
        ("A €16.4 million contract", "合約1,640萬歐元"),
    ],
)
def test_chinese_unit_amounts_are_grounded_when_the_evidence_names_the_currency(evidence, prose):
    assert _grounded(evidence, prose) == [True]


def test_a_bare_dollar_sign_is_still_not_us_dollars():
    assert _grounded("The agency awarded a $1.75 billion contract.", "合約金額17.5億美元") == [False]
