"""
Automatic assignment of transcript sentences to agenda items (requirement 17).

The LLM sees the agenda and the transcript as "<sentence id> <speaker>: <text>" lines
and answers with the sentence ids FROM WHICH a TOP applies ("change map"). The
application turns these changes into one TOP per sentence. Measured on a real 3:56 h
session against a manual assignment: 99.5 % agreement with one call.

If the transcript does not fit into the model's context, it is processed in windows
(carrying the last TOP forward). Small windows lose the thread (150 sentences: 77 %),
so windows below MIN_WINDOW_SENTENCES are refused.

A plausibility check without another LLM call marks boundaries whose surrounding
sentences contain neither the TOP number nor a word of its title ("ohne Beleg").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

MIN_WINDOW_SENTENCES = 250
WINDOW_OVERLAP = 5
CHARS_PER_TOKEN = 3.2  # conservative for German text
PROMPT_RESERVE_TOKENS = 3000  # system prompt, agenda, answer
EVIDENCE_BEFORE = 2
EVIDENCE_AFTER = 4
NO_TOP = "-"

SYSTEM_PROMPT = """Du ordnest das Transkript einer kommunalen Gremiensitzung den Tagesordnungspunkten (TOPs) zu.
Jede Zeile beginnt mit einer Satz-ID (z. B. s00042), dann Sprecher und Text.

Die Tagesordnung ist mit Referenzen in eckigen Klammern versehen, z. B. "[7] TOP 7: Haushalt". Die Referenz ist
eindeutig, auch wenn TOP-Nummern doppelt vorkommen (z. B. ein nichtöffentlicher Teil, der wieder bei 1 beginnt).
Antworte immer mit der REFERENZ in eckigen Klammern, nicht mit der TOP-Nummer.

Gib chronologisch jede Satz-ID an, AB der ein TOP behandelt wird.
- Ein Wechsel liegt vor, wenn die Sitzungsleitung einen TOP aufruft oder das Thema erkennbar zu einem anderen TOP wechselt.
- Der zuletzt behandelte TOP läuft weiter, bis ein anderer TOP aufgerufen wird oder eine Pause bzw. das Sitzungsende angesagt wird.
  Ein Abschnitt ohne solchen Aufruf gehört zum zuletzt behandelten TOP, auch wenn dort über andere Themen gesprochen wird.
- Teile ohne TOP (vor Sitzungsbeginn, Pausen, nach Sitzungsende) markierst du mit "-".
- TOPs werden nicht immer in der Reihenfolge der Tagesordnung behandelt. Ein TOP kann mehrfach vorkommen,
  wenn er unterbrochen und fortgesetzt wird.
- Vorschauen ("unter TOP 5 werden wir ...") und bloße Erwähnungen sind KEIN Wechsel.

Antwortformat: NUR die Wechsel, nicht jede Zeile. Eine Zeile pro Wechsel in der Form
<Satz-ID> | [<Referenz>]   bzw.   <Satz-ID> | -
Beispiel einer vollständigen Antwort für eine ganze Sitzung:
s00000 | -
s00014 | [1]
s00031 | [2]
s00160 | [4]
s00420 | [3]
s00811 | -
Keine weiteren Erklärungen."""

WINDOW_NOTE = """Du siehst nur einen Ausschnitt des Transkripts. Die erste Zeile deiner Antwort nennt den TOP, der in der
ERSTEN Zeile des Ausschnitts gilt (meist der zuletzt behandelte TOP), danach folgen die Wechsel."""


class ContextTooSmall(Exception):
    pass


@dataclass
class Boundary:
    sentence_id: str
    top_id: Optional[str]  # None = no TOP ("-")
    evidenced: bool = True


@dataclass
class AutoAssignResult:
    assignments: dict[str, str]  # sentence id -> top id (sentences without TOP omitted)
    boundaries: list[Boundary]
    calls: int
    windows: int
    unknown_tops: list[str] = field(default_factory=list)


def _number_key(number: str) -> str:
    return re.sub(r"\s+", "", number or "").rstrip(".").lower()


def transcript_lines(sentences: list[dict], speaker_names: dict[str, str]) -> list[str]:
    return [f"{s['id']} {speaker_names.get(s['speaker'], '').strip() or s['speaker']}: {s['text']}" for s in sentences]


def agenda_text(tops: list[dict]) -> str:
    """One line per TOP with its unique reference: "[3] TOP 2.1: Title"."""
    return "\n".join(f"[{i + 1}] TOP {t['number'] or '?'}: {t['title']}" for i, t in enumerate(tops))


def resolve_reference(value: str, tops: list[dict]) -> Optional[dict]:
    """
    "[7]" -> 7th TOP. Without brackets, a TOP number is accepted only if it is unique
    (models occasionally drop the brackets); otherwise it is treated as a reference.
    """
    value = value.strip()
    m = re.fullmatch(r"\[\s*(\d+)\s*\]", value)
    if m:
        index = int(m.group(1)) - 1
        return tops[index] if 0 <= index < len(tops) else None
    value = re.sub(r"^TOP\s*", "", value, flags=re.IGNORECASE)
    matches = [t for t in tops if _number_key(t.get("number", "")) == _number_key(value)]
    if len(matches) == 1:
        return matches[0]
    if value.isdigit() and 0 < int(value) <= len(tops):
        return tops[int(value) - 1]
    return None


def estimate_tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


def plan_windows(lines: list[str], context: int, agenda: str) -> list[tuple[int, int]]:
    """[start, end) sentence ranges; a single window if everything fits."""
    budget = context - PROMPT_RESERVE_TOKENS - estimate_tokens(SYSTEM_PROMPT + agenda)
    # answer: ~8 tokens per change line, generously one change per 40 sentences
    budget -= len(lines) // 40 * 8
    total = sum(estimate_tokens(l) + 1 for l in lines)
    if total <= budget:
        return [(0, len(lines))]
    avg = total / max(1, len(lines))
    per_window = int(budget / avg) - WINDOW_OVERLAP
    if per_window < MIN_WINDOW_SENTENCES:
        needed = int((MIN_WINDOW_SENTENCES + WINDOW_OVERLAP) * avg) + PROMPT_RESERVE_TOKENS + estimate_tokens(
            SYSTEM_PROMPT + agenda
        )
        raise ContextTooSmall(
            f"Das Sprachmodell hat zu wenig Kontext für die automatische Zuordnung "
            f"(etwa {needed} Token nötig, {context} verfügbar). Bitte manuell zuordnen oder "
            f"LLM_CONTEXT_TOKENS bzw. den Kontext des Modells erhöhen."
        )
    return [(start, min(len(lines), start + per_window)) for start in range(0, len(lines), per_window)]


_LINE = re.compile(r"^\s*(s\d{5})\s*[|:\-–]\s*(.+?)\s*$", re.IGNORECASE)


def parse_changes(answer: str, valid_ids: set[str]) -> list[tuple[str, str]]:
    """(sentence id, reference / TOP number / '-') pairs; unknown ids and garbage are dropped."""
    out = []
    for line in answer.splitlines():
        m = _LINE.match(line.strip().strip("*`"))
        if m and m.group(1) in valid_ids:
            out.append((m.group(1), m.group(2).strip().rstrip(".")))
    return out


_STOPWORDS = {
    "und", "oder", "der", "die", "das", "des", "dem", "den", "ein", "eine", "einer", "eines", "für", "von", "vom",
    "zur", "zum", "mit", "aus", "bei", "über", "nach", "auf", "ihren", "ihrer", "seiner", "sowie", "durch",
    "beschluss", "beschlussvorlage", "antrag", "vorlage", "sitzung", "bericht", "informationen",
}
_NUMBER_WORDS = {
    1: "eins", 2: "zwei", 3: "drei", 4: "vier", 5: "fünf", 6: "sechs", 7: "sieben", 8: "acht", 9: "neun",
    10: "zehn", 11: "elf", 12: "zwölf", 13: "dreizehn", 14: "vierzehn", 15: "fünfzehn", 16: "sechzehn",
    17: "siebzehn", 18: "achtzehn", 19: "neunzehn", 20: "zwanzig",
}


def _title_words(title: str) -> set[str]:
    words = re.findall(r"[\wäöüß]+", title.lower())
    return {w for w in words if len(w) >= 5 and w not in _STOPWORDS}


def boundary_evidenced(sentences: list[dict], index: int, top: dict) -> bool:
    """Does the neighbourhood of a boundary mention the TOP (number or a title word)?"""
    lo = max(0, index - EVIDENCE_BEFORE)
    hi = min(len(sentences), index + EVIDENCE_AFTER + 1)
    text = " ".join(s["text"] for s in sentences[lo:hi]).lower()
    number = (top.get("number") or "").strip().rstrip(".").lower()
    if number:
        n = re.escape(number)
        if re.search(rf"(top|tagesordnungspunkt|punkt|ziffer)\s*(nummer\s*)?{n}\b", text):
            return True
        if number.isdigit() and int(number) in _NUMBER_WORDS:
            word = _NUMBER_WORDS[int(number)]
            if re.search(rf"(top|tagesordnungspunkt|punkt)\s*(nummer\s*)?{word}\b", text):
                return True
    # word stems (first 6 letters) also catch parts of compounds: "Haushalt" for "Haushaltssatzung"
    stems = {w[:6] for w in _title_words(top.get("title") or "")}
    return any(re.search(rf"\b{re.escape(stem)}", text) for stem in stems)


MAX_CALLS_FACTOR = 3  # continuation calls after cut-off answers are bounded


def auto_assign(
    sentences: list[dict],
    tops: list[dict],
    speaker_names: dict[str, str],
    complete: Callable[[list[dict]], tuple[str, Optional[str]]],
    context: int,
    progress: Optional[Callable[[int, str], None]] = None,
) -> AutoAssignResult:
    """
    complete(messages) -> (answer text, finish_reason); injected for tests.

    An answer cut off by the token budget (finish_reason "length", e.g. because the
    model listed every sentence instead of the changes) is continued with a new call
    from the last sentence it reached instead of letting its last TOP run to the end.
    """
    if not sentences or not tops:
        return AutoAssignResult({}, [], 0, 0)
    lines = transcript_lines(sentences, speaker_names)
    agenda = agenda_text(tops)
    windows = plan_windows(lines, context, agenda)
    ids = [s["id"] for s in sentences]
    position = {sid: i for i, sid in enumerate(ids)}

    changes: list[tuple[int, str]] = []
    last = "- (die Sitzung hat noch nicht begonnen)"
    unknown: set[str] = set()
    queue = list(windows)
    calls = 0
    max_calls = MAX_CALLS_FACTOR * len(windows) + 2
    while queue:
        start, end = queue.pop(0)
        calls += 1
        if calls > max_calls:
            raise RuntimeError("Das Sprachmodell liefert keine verwertbare Antwort (zu viele abgebrochene Antworten)")
        if progress:
            progress(10 + int(80 * start / len(ids)), f"Sprachmodell ordnet zu (ab Satz {start + 1} von {len(ids)}) …")
        lo = max(0, start - (WINDOW_OVERLAP if start else 0))
        chunk = "\n".join(lines[lo:end])
        if start == 0 and end == len(ids):
            user = f"Tagesordnung:\n{agenda}\n\nTranskript:\n{chunk}"
            system = SYSTEM_PROMPT
        else:
            user = f"Tagesordnung:\n{agenda}\n\nZuletzt behandelt vor diesem Ausschnitt: {last}\n\nAusschnitt:\n{chunk}"
            system = SYSTEM_PROMPT + "\n\n" + WINDOW_NOTE
        answer, finish = complete([{"role": "system", "content": system}, {"role": "user", "content": user}])
        got = [(position[sid], value) for sid, value in parse_changes(answer, set(ids[lo:end]))]
        # overlap lines belong to the previous window, except as the window's first state
        got = [g for g in got if g[0] >= start] or ([(start, got[0][1])] if got else [])
        changes.extend(got)
        if got:
            last_top = resolve_reference(got[-1][1], tops) if got[-1][1] != NO_TOP else None
            last = f"[{tops.index(last_top) + 1}] TOP {last_top['number']}: {last_top['title']}" if last_top else NO_TOP
        if finish == "length":
            reached = max((g[0] for g in got), default=start)
            if reached + 1 < end:
                # continue right after the last sentence the cut-off answer reached
                queue.insert(0, (reached + 1, end))

    changes.sort(key=lambda c: c[0])
    # collapse repeated states, map numbers to TOP ids
    resolved: list[tuple[int, Optional[str]]] = []
    for index, value in changes:
        if value == NO_TOP or value.startswith("-"):
            top_id = None
        else:
            top = resolve_reference(value, tops)
            if top is None:
                unknown.add(value)
                continue
            top_id = top["id"]
        if resolved and resolved[-1][1] == top_id:
            continue
        if resolved and resolved[-1][0] == index:
            resolved[-1] = (index, top_id)
            continue
        resolved.append((index, top_id))

    assignments: dict[str, str] = {}
    boundaries: list[Boundary] = []
    tops_by_id = {t["id"]: t for t in tops}
    for k, (index, top_id) in enumerate(resolved):
        end = resolved[k + 1][0] if k + 1 < len(resolved) else len(ids)
        if top_id is not None:
            for sid in ids[index:end]:
                assignments[sid] = top_id
        evidenced = True if top_id is None else boundary_evidenced(sentences, index, tops_by_id[top_id])
        boundaries.append(Boundary(ids[index], top_id, evidenced))
    return AutoAssignResult(assignments, boundaries, calls=calls, windows=len(windows), unknown_tops=sorted(unknown))
