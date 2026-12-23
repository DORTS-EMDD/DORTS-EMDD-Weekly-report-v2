"""Text-format checks on Writer prose and their mechanical repair (RC-98).

Pure functions used only by :mod:`validator`, the owner of post-Writer
validation.  They compare characters and copy names verbatim from the Evidence;
they never judge meaning, and a repaired text always goes back through the
Validator's full check.
"""

from __future__ import annotations

from collections import Counter
import re


_HANGUL = "\uAC00-\uD7A3\u1100-\u11FF\u3130-\u318F"
_HAN = "\u3400-\u9FFF\uF900-\uFAFF"
_MIXED_WORD = re.compile(rf"[{_HAN}]{{0,4}}[{_HANGUL}]+[{_HAN}]{{1,4}}|[{_HAN}]{{1,4}}[{_HANGUL}]+")

# One Korean word as the Evidence writes it (digits and Latin letters inside a
# name belong to it: 3호선, SK텔레콤), and a kept name of one or more words.
_WORD = rf"[0-9A-Za-z{_HANGUL}]*[{_HANGUL}][0-9A-Za-z{_HANGUL}]*"
_EVIDENCE_WORD = re.compile(_WORD)
_KEPT_NAME = re.compile(rf"{_WORD}(?: {_WORD})*")

# Generic nouns that end Korean organization and line names, with the Chinese
# the Writer uses for them (first value: the one Python writes). They are not
# proper names. Used to see that Chinese text after a Korean stem is the
# translated rest of one name (부산김해輕電鐵 = 부산김해경전철), and to translate
# such a noun standing alone after a Chinese stem (蔚山시議會, 釜山교통공사).
_GENERIC_NOUNS = {
    "교통공사": ("交通公社",),
    "도시철도": ("都市鐵道", "都市鐵路", "城市鐵道", "城市軌道"),
    "경전철": ("輕電鐵", "輕軌捷運", "輕軌", "輕鐵"),
    "지하철": ("地下鐵", "地鐵", "捷運"),
    "시의회": ("市議會",),
    "도의회": ("道議會",),
    "도지사": ("道知事", "道長", "知事"),
    "공사": ("公社",),
    "호선": ("號線",),
    "역": ("站", "車站"),
    "시": ("市",),
    "도": ("道",),
    "군": ("郡",),
    "구": ("區",),
    "선": ("線",),
}
# Units after a number, exact in both languages (2027년年中 = 2027年年中).
_NUMBER_UNITS = {"년": "年", "월": "月", "일": "日", "만": "萬", "억": "億", "조": "兆"}
# 부산市區 is not 부산시 followed by 區, and 양산線路 is not 양산선 followed by 路.
_AMBIGUOUS_SYLLABLES = frozenset({"시", "도", "군", "구"})
_OTHER_WORDS = ("線路", "站體", "站點", "站務", "站長")

# Korean particles by the sound they follow: (after a final consonant, after a
# vowel). They are grammar, not part of a name.
_PARTICLES = (("으로", "로"), ("은", "는"), ("을", "를"), ("이", "가"), ("과", "와"), ("에서", "에서"), ("의", "의"), ("에", "에"))
# These also end ordinary names, so they are dropped only when the Evidence
# writes the shorter form elsewhere.
_AMBIGUOUS_PARTICLES = frozenset({"로", "이", "가", "과", "와", "의", "에"})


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


def _without_particle(word: str, known: set[str]) -> str:
    for after_consonant, after_vowel in _PARTICLES:
        for particle in {after_consonant, after_vowel}:
            stem = word[: -len(particle)]
            if not word.endswith(particle) or len(stem) < 2 or not "가" <= stem[-1] <= "힣":
                continue
            final = (ord(stem[-1]) - 0xAC00) % 28
            # 로 also follows ㄹ (final 8).
            expected = after_vowel if final == 0 or (particle == "로" and final == 8) else after_consonant
            if particle == expected and (particle not in _AMBIGUOUS_PARTICLES or stem in known):
                return stem
    return word


def _source_name(kept: str, following: str, evidence: str) -> tuple[str, int]:
    """The complete name the Evidence writes for ``kept``.

    Also returns how many of the Chinese characters that follow it are the
    translated rest of that name.
    """

    words = Counter(_EVIDENCE_WORD.findall(evidence))
    known = {*words, kept}
    stems: Counter[str] = Counter()
    for word, count in words.items():
        stems[_without_particle(word, known)] += count
    for noun, translations in _GENERIC_NOUNS.items():
        translated = next((item for item in translations if following.startswith(item)), None)
        if translated is None or following.startswith(_OTHER_WORDS) or noun in _AMBIGUOUS_SYLLABLES:
            continue
        for name in (kept + noun, f"{kept} {noun}"):
            if re.search(rf"(?<![0-9A-Za-z{_HANGUL}]){re.escape(name)}", evidence):
                return name, len(translated)
    if " " in kept and kept.replace(" ", "") in stems:
        return kept.replace(" ", ""), 0
    if " " in kept:
        return kept if kept in evidence else " ".join(_source_name(part, "", evidence)[0] for part in kept.split(" ")), 0
    if kept in stems or len(kept) < 2:
        return kept, 0
    longer = [stem for stem in stems if stem.startswith(kept)] or [stem for stem in stems if kept in stem]
    if not longer:
        return kept, 0
    return min(longer, key=lambda stem: (-stems[stem], len(stem), stem)), 0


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
        if match.group().lstrip("0123456789") in _GENERIC_NOUNS:
            continue
        name = _source_name(match.group(), text[match.end():], evidence)[0]
        if name in evidence:
            names[match.group()] = _latin_name(name, evidence) or name
    return names


def repair_mixed_script(text: str, evidence: str) -> str:
    """Rewrite every fused word so that no name is half translated.

    A Korean name becomes the Latin name the Evidence gives for it, else the
    complete original name set off with 「」. A generic noun left in Korean after
    a Chinese stem is translated; any other single Korean syllable there cannot
    be a name and is removed.
    """

    for match in reversed(_touching_names(text)):
        kept, before, after = match.group(), text[: match.start()], text[match.end():]
        after_han = bool(before) and _is_han(before[-1])
        noun = re.fullmatch(rf"([0-9]*)([{_HANGUL}]+)", kept)
        if noun and noun.group(1) and noun.group(2) in _NUMBER_UNITS:
            text = before + noun.group(1) + _NUMBER_UNITS[noun.group(2)] + after
            continue
        if noun and noun.group(2) in _GENERIC_NOUNS and (after_han or noun.group(1)):
            text = before + noun.group(1) + _GENERIC_NOUNS[noun.group(2)][0] + after
            continue
        if len(kept) == 1:
            text = before + after
            continue
        name, translated = _source_name(kept, after, evidence)
        after = after[translated:]
        latin = _latin_name(name, evidence)
        if latin is not None:
            left = " " if after_han else ""
            right = " " if after and _is_han(after[0]) else ""
            text = f"{before}{left}{latin}{right}{after}"
        else:
            opening, closing = ("『", "』") if before.count("「") > before.count("」") else ("「", "」")
            text = f"{before}{opening}{name}{closing}{after}"
    return text


def repair_headline_decorations(headline: str) -> str:
    """Remove pictographs and label prefixes; a headline is never emptied."""

    text = _PICTOGRAPH.sub("", headline).strip()
    while label := _HEADLINE_LABEL.match(text):
        rest = text[label.end():].strip()
        # A headline that is only a label keeps the label's own words.
        text = rest or re.sub(r"[【】\[\]［］〔〕｜|]", "", text).strip()
    return text or headline
