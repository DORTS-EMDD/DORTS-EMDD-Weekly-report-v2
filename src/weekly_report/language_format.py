"""Text-format checks on Writer prose and their mechanical repair (RC-98, RC-100).

Pure functions used only by :mod:`validator`, the owner of post-Writer
validation.  A repair only copies a name verbatim from the Evidence: Chinese
characters beside a Korean word are used to find that name, never to produce
one.  What the Evidence does not settle is left as it is, so the Validator's
check rejects it again.  A repaired text always takes the full check.
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re


_HANGUL = "\uAC00-\uD7A3\u1100-\u11FF\u3130-\u318F"
_HAN = "\u3400-\u9FFF\uF900-\uFAFF"
_MIXED_WORD = re.compile(rf"[{_HAN}]{{0,4}}[{_HANGUL}]+[{_HAN}]{{1,4}}|[{_HAN}]{{1,4}}[{_HANGUL}]+")

# One Korean word (digits and Latin letters inside a name belong to it: 3호선,
# SK텔레콤), and a kept name of one or more words.
_WORD_CHARACTER = f"0-9A-Za-z{_HANGUL}"
_WORD = rf"[{_WORD_CHARACTER}]*[{_HANGUL}][{_WORD_CHARACTER}]*"
_KEPT_NAME = re.compile(rf"{_WORD}(?: {_WORD})*")

# The only Korean text Python translates: a unit written directly after a
# number, as the whole word. After a number each has one meaning. Left out for
# having two: 조 (兆, or 條 and 組), 만 (萬, or "only").
_NUMBER_UNITS = {"년": "年", "월": "月", "일": "日", "억": "億", "호선": "號線"}
_NUMBERS_WITH_UNITS = re.compile(rf"(?:[0-9]+(?:{'|'.join(_NUMBER_UNITS)}))+")

# Chinese terms that translate a Korean one without sharing its reading. They
# only help to find a name in the Evidence; none is ever written.
_TRANSLATIONS = {
    "首爾": ("서울",),
    "站": ("역",),
    "車站": ("역",),
    "地鐵": ("지하철", "도시철도"),
    "捷運": ("지하철", "도시철도"),
    "都市鐵路": ("도시철도",),
    "城市鐵道": ("도시철도",),
    "城市軌道": ("도시철도",),
    "輕軌捷運": ("경전철",),
    "輕軌": ("경전철",),
    "輕鐵": ("경전철",),
    "道長": ("도지사",),
    "知事": ("지사",),
}
# Chinese words whose first character would otherwise be read as the end of the
# Korean name before it: 양산線路 is not 양산선 followed by 路.
_OTHER_WORDS = frozenset(
    "線路 線上 線網 站體 站點 站務 站長 站內 站區 站外 市區 市內 市民 市中 市場 市府 市政 市長 道路 區域 區間 區段 區內".split()
)
# Particles that may follow a name in the Evidence. 도 ("also") and 로 are left
# out because they also end names (여의도, 을지로).
_PARTICLE = "(?:은|는|을|를|이|가|과|와|의|에|에는|에서|에서는|으로|까지|부터)?"
# A place name is complete without the 역 (station) or 시 (city) written after it.
_PLACE_SUFFIX = "(?:역|시)?"
_LONGEST_TRANSLATED_PART = 8


@lru_cache(maxsize=1)
def _korean_readings() -> dict[str, str]:
    """Chinese character to its Korean readings (Unicode kHangul)."""

    path = Path(__file__).with_name("korean_character_readings.json")
    readings: dict[str, str] = {}
    for reading, characters in json.loads(path.read_text(encoding="utf-8"))["characters_by_reading"].items():
        for character in characters:
            readings[character] = readings.get(character, "") + reading
    return readings


# RC-24: a headline is plain text naming the event. Sections are assembled by
# Python, so a bracketed or bar-separated label prefix (【營運政策】, [營運政策],
# 重大事故｜) or an emoji/pictograph is never part of a valid headline.
_HEADLINE_LABEL = re.compile(r"^\s*(?:[【\[［〔][^】\]］〕]{1,12}[】\]］〕]|[^｜|]{1,12}[｜|])")
_PICTOGRAPH = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")


def mixed_script_words(text: str) -> list[str]:
    """Words in which Korean letters and Chinese characters are fused."""

    return _MIXED_WORD.findall(text)


def headline_decorations(headline: str) -> list[str]:
    """Label prefixes and pictographs a headline must not contain."""

    found = _PICTOGRAPH.findall(headline)
    label = _HEADLINE_LABEL.match(_PICTOGRAPH.sub("", headline))
    if label:
        found.append(label.group().strip())
    return found


def _is_han(character: str) -> bool:
    return re.fullmatch(f"[{_HAN}]", character) is not None


def _korean_pattern(chinese: str) -> str | None:
    """A pattern for the ways Korean writes ``chinese``; None when unknown."""

    if not chinese:
        return ""
    options = []
    for term, korean in _TRANSLATIONS.items():
        if chinese.startswith(term) and (rest := _korean_pattern(chinese[len(term):])) is not None:
            options += [_spaced(word) + rest for word in korean]
    reading = _korean_readings().get(chinese[0])
    if reading and (rest := _korean_pattern(chinese[1:])) is not None:
        options.append(f"[{reading}] ?{rest}")
    return f"(?:{'|'.join(options)})" if options else None


def _spaced(korean: str) -> str:
    """Korean may write the parts of one name with or without spaces."""

    return "".join(f"{re.escape(character)} ?" for character in korean if character != " ")


def _source_name(before: str, kept: str, after: str, evidence: str) -> tuple[int, str, int] | None:
    """The complete name the Evidence writes for ``kept``, or None if unsettled.

    The numbers are how many Chinese characters directly before and after
    ``kept`` are the translated rest of that name: 汝矣도 is 여의도 because the
    Evidence has that word and 汝矣 reads 여의.
    """

    left = re.search(rf"[{_HAN}]{{0,{_LONGEST_TRANSLATED_PART}}}$", before).group()
    right = re.match(rf"[{_HAN}]{{0,{_LONGEST_TRANSLATED_PART}}}", after).group()
    lengths = sorted(
        ((a, b) for a in range(len(left) + 1) for b in range(len(right) + 1)), key=lambda pair: (-sum(pair), pair)
    )
    for a, b in lengths:
        if b and after[b - 1:b + 1] in _OTHER_WORDS:
            continue
        if not a and not b and len(re.findall(f"[{_HANGUL}]", kept)) < 2:
            continue
        prefix, suffix = _korean_pattern(left[len(left) - a:]), _korean_pattern(right[:b])
        if prefix is None or suffix is None:
            continue
        names = re.findall(
            rf"(?<![{_WORD_CHARACTER}])({prefix}{_spaced(kept)}{suffix}(?<! )){_PLACE_SUFFIX}{_PARTICLE}(?![{_WORD_CHARACTER}])",
            evidence,
        )
        if len({name.replace(" ", "") for name in names}) == 1:
            return a, names[0], b
    return None


def _latin_name(name: str, evidence: str) -> str | None:
    """The Latin-letter name the Evidence gives in parentheses after ``name``."""

    match = re.search(rf"{re.escape(name)}\s*[(（]\s*([A-Z][A-Za-z0-9&.,'\- ]{{1,60}}?)\s*[)）]", evidence)
    return match.group(1) if match else None


def _touching_names(text: str) -> list[re.Match[str]]:
    """Kept Korean names written directly against a Chinese character."""

    return [
        match for match in _KEPT_NAME.finditer(text)
        if (match.start() and _is_han(text[match.start() - 1]))
        or (match.end() < len(text) and _is_han(text[match.end()]))
    ]


def source_names(text: str, evidence: str) -> dict[str, str]:
    """Each fused Korean name in ``text`` with the Evidence's complete name."""

    names: dict[str, str] = {}
    for match in _touching_names(text):
        found = _source_name(text[: match.start()], match.group(), text[match.end():], evidence)
        if found is not None:
            names[match.group()] = _latin_name(found[1], evidence) or found[1]
    return names


def repair_mixed_script(text: str, evidence: str) -> str:
    """Replace every fused word by the complete name the Evidence writes.

    The name is set off with 「」. A unit after a number is translated. Anything
    the Evidence does not settle stays exactly as it was.
    """

    for match in reversed(_touching_names(text)):
        kept, before, after = match.group(), text[: match.start()], text[match.end():]
        if _NUMBERS_WITH_UNITS.fullmatch(kept):
            translated = re.sub(r"[^0-9]+", lambda unit: _NUMBER_UNITS[unit.group()], kept)
            text = f"{before}{translated}{after}"
            continue
        found = _source_name(before, kept, after, evidence)
        if found is None:
            continue
        a, name, b = found
        before, after = before[: len(before) - a], after[b:]
        if before.endswith(("「", "『")) and after.startswith(("」", "』")):
            opening = closing = ""
        elif before.count("「") > before.count("」"):
            opening, closing = "『", "』"
        else:
            opening, closing = "「", "」"
        text = f"{before}{opening}{name}{closing}{after}"
    return text


def without_original_names(text: str) -> str:
    """``text`` with each Korean name set off with 「」 replaced by a Chinese one."""

    return re.sub(rf"([「『])[^「」『』]*[{_HANGUL}][^「」『』]*([」』])", r"\1該名稱\2", text)


def repair_headline_decorations(headline: str) -> str:
    """Remove pictographs and the marks of a label prefix, never its words."""

    text, labels = _PICTOGRAPH.sub("", headline).strip(), []
    while label := _HEADLINE_LABEL.match(text):
        labels.append(re.sub(r"[【】\[\]［］〔〕｜|]", "", label.group()).strip())
        text = text[label.end():].strip()
    text = "：".join(filter(None, [*labels, text]))
    return text or headline
