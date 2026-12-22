"""
Numbers, dates and person names in German text, for the evidence check (unsupported
statements) and the required facts.

Everything numeric is reduced to values: "1.500" = "1500" = 1500, "1,5 Mio." = 1500000,
"zwölf" = 12, "30.11.2026" = 30, 11, 2026, "am dritten Dezember" = 3, 12. A statement is
supported if all of its values occur in the source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_UNITS = {
    "null": 0, "eins": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7,
    "acht": 8, "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12, "dreizehn": 13, "vierzehn": 14,
    "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19,
}
_TENS = {
    "zwanzig": 20, "dreißig": 30, "vierzig": 40, "fünfzig": 50, "sechzig": 60, "siebzig": 70,
    "achtzig": 80, "neunzig": 90,
}
# inside compounds "ein" means 1 (einundzwanzig, einhundert); alone it is the article
_COMPOUND_UNITS = {**_UNITS, "ein": 1, "sieb": 7}
_ORDINALS = {"erst": 1, "zweit": 2, "dritt": 3, "viert": 4, "fünft": 5, "sechst": 6, "siebt": 7, "acht": 8}
_MONTHS = {
    "januar": 1, "jänner": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6, "juli": 7,
    "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12,
}
_MULTIPLIERS = {
    "tausend": 1e3, "tsd": 1e3, "mio": 1e6, "million": 1e6, "millionen": 1e6,
    "mrd": 1e9, "milliarde": 1e9, "milliarden": 1e9,
}


def _compound_value(word: str, top: bool = True) -> float | None:
    if not word:
        return None
    for big, factor in (("tausend", 1000), ("hundert", 100)):
        if big in word:
            left, right = word.split(big, 1)
            lv = _compound_value(left, False) if left else 1
            rv = _compound_value(right.removeprefix("und"), False) if right else 0
            return None if lv is None or rv is None else lv * factor + rv
    table = _UNITS if top else _COMPOUND_UNITS
    if word in table:
        return table[word]
    if word in _TENS:
        return _TENS[word]
    if "und" in word:
        left, right = word.split("und", 1)
        if left in _COMPOUND_UNITS and right in _TENS:
            return _COMPOUND_UNITS[left] + _TENS[right]
    return None


def number_word_value(word: str) -> float | None:
    """'zwölf' -> 12, 'dreiundzwanzig' -> 23, 'zweihundert' -> 200; 'ein'/'eine' (article) -> None."""
    return _compound_value(word.lower())


def ordinal_value(word: str) -> float | None:
    """'dritten' -> 3, 'dreißigsten' -> 30, 'zwanzigste' -> 20."""
    w = word.lower()
    for suffix in ("sten", "ster", "stes", "stem", "ste", "ten", "ter", "tes", "tem", "te"):
        if w.endswith(suffix) and len(w) > len(suffix) + 1:
            stem = w[: -len(suffix)]
            if stem in _ORDINALS:
                return _ORDINALS[stem]
            value = _compound_value(stem)
            if value is not None:
                return value
            if stem + "t" in _ORDINALS:
                return _ORDINALS[stem + "t"]
    return None


_DATE = re.compile(r"\b(\d{1,2})\.\s?(\d{1,2})\.(?:\s?(\d{4}|\d{2})\b)?")
_NUMBER = re.compile(r"(?<![\w,.])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(?![\w])")
_WORD = re.compile(r"[A-Za-zÄÖÜäöüß]+\.?")
_NAME = re.compile(
    r"\b(?:Herrn?|Frau|Dr\.|Prof\.)\s+(?:Dr\.\s+)?([A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)?)"
)
# words after a title that are not names ("Frau Vorsitzende", "Herr Landrat")
_NOT_NAMES = {
    "vorsitzende", "vorsitzender", "landrat", "landrätin", "bürgermeister", "bürgermeisterin", "präsident",
    "präsidentin", "kollege", "kollegin", "abgeordnete", "abgeordneter", "dezernent", "dezernentin",
    "amtsleiter", "amtsleiterin", "kreistagsvorsitzende", "kreistagsvorsitzender",
}


@dataclass
class Statement:
    """A checkable statement in a summary: a number, a date or a person name."""

    kind: str  # "zahl" | "datum" | "name"
    text: str
    values: tuple[float, ...] = ()
    name: str = ""
    supported: bool | None = None


@dataclass
class Source:
    values: set[float] = field(default_factory=set)
    words: set[str] = field(default_factory=set)
    text: str = ""

    def has_value(self, value: float) -> bool:
        return any(abs(value - v) < 1e-6 for v in self.values)


def _numeric(integer: str, fraction: str | None) -> float:
    value = float(integer.replace(".", ""))
    if fraction:
        value += float("0." + fraction)
    return value


def statements(text: str) -> list[Statement]:
    """Dates, numbers (digits and number words, with multipliers) and person names of a text."""
    found: list[Statement] = []
    rest = text
    for m in _DATE.finditer(text):
        day, month, year = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= day <= 31 and 1 <= month <= 12:
            values = [float(day), float(month)]
            if year:
                values.append(float(year) if len(year) == 4 else 2000.0 + float(year))
            found.append(Statement("datum", m.group(0).strip(), tuple(values)))
            rest = rest.replace(m.group(0), " " * len(m.group(0)), 1)

    words = list(_WORD.finditer(rest))
    word_after = {}
    for i, w in enumerate(words[:-1]):
        word_after[w.start()] = words[i + 1].group(0).rstrip(".").lower()

    for m in _NUMBER.finditer(rest):
        value = _numeric(m.group(1), m.group(2))
        mult = re.match(r"\.?\s*([A-Za-zÄÖÜäöüß]+)\.?", rest[m.end():])
        text_part = m.group(0)
        with_word = rest[m.start():m.end() + mult.end(1)] if mult else text_part
        if mult and mult.group(1).lower() in _MULTIPLIERS:
            value *= _MULTIPLIERS[mult.group(1).lower()]
            text_part = with_word
        elif mult and mult.group(1).lower() in _MONTHS and m.group(2) is None and 1 <= value <= 31:
            # "15. Januar" / "15 Januar"
            found.append(Statement("datum", with_word, (value, float(_MONTHS[mult.group(1).lower()]))))
            continue
        found.append(Statement("zahl", text_part, (value,)))

    for i, w in enumerate(words):
        token = w.group(0).rstrip(".")
        low = token.lower()
        nxt = words[i + 1].group(0).rstrip(".").lower() if i + 1 < len(words) else ""
        if low in _MONTHS:
            prev = words[i - 1].group(0).rstrip(".") if i else ""
            if ordinal_value(prev) is None and number_word_value(prev) is None:
                # a month on its own ("im Januar") - dates with digits are handled above
                before = rest[max(0, w.start() - 4):w.start()]
                if not re.search(r"\d\.?\s*$", before):
                    found.append(Statement("datum", token, (float(_MONTHS[low]),)))
            continue
        if nxt in _MONTHS:
            ordinal = ordinal_value(token) or number_word_value(token)
            if ordinal is not None and 1 <= ordinal <= 31:
                found.append(Statement("datum", f"{token} {words[i + 1].group(0)}", (ordinal, float(_MONTHS[nxt]))))
                continue
        value = number_word_value(low)
        if value is not None:
            if nxt in _MULTIPLIERS:
                value *= _MULTIPLIERS[nxt]
            found.append(Statement("zahl", token, (float(value),)))

    for m in _NAME.finditer(text):
        name = m.group(1)
        if name.lower() not in _NOT_NAMES:
            found.append(Statement("name", m.group(0), name=name))
    return found


# Years as they are spoken and transcribed: "für 24 und 25", "im Jahr 26", "Haushalt 27/28".
# A two-digit number after one of these words (and a second one joined to it) also counts as 20xx.
# The second number may be followed by ".000": speech recognition turns "25 ... Euro" into "25.000 Euro".
_SHORT_YEAR = re.compile(
    r"\b(?:für|im|jahr|jahre|jahren|jahres|haushaltsjahr|haushalt|doppelhaushalt|seit|ende|anfang|mitte)"
    r"\s+(\d{2})(?![\d,.]\d)(?:\s*(?:und|bis|oder|,|/|-)\s*(\d{2})(?![\d,]\d))?",
    re.IGNORECASE,
)


def source_of(text: str) -> Source:
    src = Source(text=text.lower())
    for s in statements(text):
        src.values.update(s.values)
    for m in _SHORT_YEAR.finditer(text):
        src.values.update(2000.0 + float(g) for g in m.groups() if g)
    # ordinals without month and plain month names still count as numbers in the source
    for w in _WORD.finditer(text):
        token = w.group(0).rstrip(".")
        ordinal = ordinal_value(token)
        if ordinal is not None:
            src.values.add(float(ordinal))
        if token.lower() in _MONTHS:
            src.values.add(float(_MONTHS[token.lower()]))
        src.words.add(token.lower())
    return src


def check(summary: str, source: Source) -> list[Statement]:
    """Statements of the summary, each marked supported or not."""
    result = statements(summary)
    for s in result:
        if s.kind == "name":
            s.supported = s.name.lower() in source.words or s.name.lower() in source.text
        else:
            s.supported = all(source.has_value(v) for v in s.values)
    return result


def alternative_matches(alternative: str, summary: str, summary_values: set[float] | None = None) -> bool:
    """
    One alternative of a required fact: all its values must occur among the summary's
    values, all its other words (3+ letters) somewhere in the summary (case-insensitive,
    substring, so "Hauptsatzung" also matches "Hauptsatzungsänderung").
    """
    values = summary_values if summary_values is not None else source_of(summary).values
    needed = source_of(alternative)
    if not all(any(abs(v - x) < 1e-6 for x in values) for v in needed.values):
        return False
    low = summary.lower()
    numeric_words = {s.text.lower() for s in statements(alternative)}
    for w in _WORD.finditer(alternative):
        token = w.group(0).rstrip(".").lower()
        if (len(token) < 3 or token in numeric_words or token in _MONTHS or token in _MULTIPLIERS
                or number_word_value(token) is not None):
            continue
        if token not in low:
            return False
    return True


def fact_matches(required: list[str], summary: str) -> bool:
    """Every entry must match; an entry may list alternatives separated by '|'."""
    values = source_of(summary).values
    return all(any(alternative_matches(a.strip(), summary, values) for a in entry.split("|") if a.strip())
               for entry in required)


def has_number(required: list[str]) -> bool:
    """Does a required fact contain a number or date (counts for "Genauigkeit von Zahlen")?"""
    return any(s.kind != "name" for entry in required for s in statements(entry))
