"""
Scoring of the three LLM tasks against a test case's correct answers. Pure functions,
no LLM, no I/O.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Optional

from bench import numbers

TITLE_THRESHOLD = 0.90
WRONG_CHANGE_DISTANCE = 5  # sentences: a change farther than this from every real change is wrong
TOP_MISSED_SHARE = 0.5  # a TOP with less than half of its sentences right counts as missed
WINDOW_EDGE = 10  # sentences after a window start that count as "at the window edge"


# ----- agenda (TOP recognition) -----


def number_key(number: str) -> str:
    n = re.sub(r"^\s*TOP\s*", "", number or "", flags=re.IGNORECASE)
    return re.sub(r"\s+", "", n).rstrip(".").lower()


def title_key(title: str) -> str:
    t = re.sub(r"[^\wäöüß]+", " ", (title or "").lower())
    return re.sub(r"\s+", " ", t).strip()


def committee_matches(predicted: Optional[str], correct: Optional[str]) -> bool:
    """The correct committee name appears as whole words in the recognised one
    ("Präsidium" in "Präsidium des Landkreises …")."""
    want, got = title_key(correct or ""), title_key(predicted or "")
    if not want:
        return not got
    return f" {want} " in f" {got} "


def title_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, title_key(a), title_key(b)).ratio()


def date_key(value: Optional[str]) -> str:
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", value or "")
    if not m:
        return (value or "").strip().lower()
    year = m.group(3) if len(m.group(3)) == 4 else "20" + m.group(3)
    return f"{int(m.group(1)):02d}.{int(m.group(2)):02d}.{year}"


def score_agenda(predicted: dict, correct: dict) -> dict:
    """
    predicted/correct: {"tops": [{"number", "title"}], "committee", "date"}.
    Each recognised TOP is matched to a correct one by number (title similarity breaks
    ties), else by the most similar title above the threshold.
    """
    gold = correct["tops"]
    pred = predicted.get("tops") or []
    match: dict[int, int] = {}  # pred index -> gold index
    free = set(range(len(gold)))
    for i, p in enumerate(pred):
        same = [g for g in free if number_key(gold[g]["number"]) == number_key(p.get("number", ""))]
        if same:
            g = max(same, key=lambda g: title_similarity(gold[g]["title"], p.get("title", "")))
            match[i] = g
            free.discard(g)
    for i, p in enumerate(pred):
        if i in match or not free:
            continue
        g = max(free, key=lambda g: title_similarity(gold[g]["title"], p.get("title", "")))
        if title_similarity(gold[g]["title"], p.get("title", "")) >= TITLE_THRESHOLD:
            match[i] = g
            free.discard(g)

    per_top = []
    by_gold = {g: i for i, g in match.items()}
    correct_count = 0
    for g, top in enumerate(gold):
        i = by_gold.get(g)
        entry = {"nummer": top["number"], "titel": top["title"], "gefunden": i is not None}
        if i is not None:
            p = pred[i]
            sim = title_similarity(top["title"], p.get("title", ""))
            entry.update({
                "erkannt_nummer": p.get("number", ""), "erkannt_titel": p.get("title", ""),
                "nummer_richtig": number_key(top["number"]) == number_key(p.get("number", "")),
                "titel_aehnlichkeit": round(sim, 3), "titel_richtig": sim >= TITLE_THRESHOLD,
            })
            if entry["nummer_richtig"] and entry["titel_richtig"]:
                correct_count += 1
        per_top.append(entry)

    order = [match[i] for i in sorted(match)]
    extra = [pred[i] for i in range(len(pred)) if i not in match]
    precision = correct_count / len(pred) if pred else 0.0
    recall = correct_count / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    found = [e for e in per_top if e["gefunden"]]
    return {
        "f1": round(f1, 4),
        "gefunden": len(found),
        "fehlend": len(gold) - len(found),
        "zu_viel": len(extra),
        "nummer_richtig": sum(1 for e in found if e["nummer_richtig"]),
        "titel_richtig": sum(1 for e in found if e["titel_richtig"]),
        "richtig": correct_count,
        "anzahl_richtig": len(gold),
        "reihenfolge_richtig": len(found) == len(gold) and order == sorted(order),
        "gremium_richtig": committee_matches(predicted.get("committee"), correct.get("committee")),
        "datum_richtig": date_key(predicted.get("date")) == date_key(correct.get("date")),
        "tops": per_top,
        "zu_viel_tops": extra,
    }


# ----- assignment -----


def _changes(labels: list[Optional[str]]) -> list[tuple[int, Optional[str]]]:
    return [(i, labels[i]) for i in range(1, len(labels)) if labels[i] != labels[i - 1]]


def score_assignment(sentences: list[dict], correct: dict[str, str], predicted: dict[str, str],
                     window_starts: Optional[list[int]] = None) -> dict:
    """
    sentences: the test case's sentences in order (with start/end); correct/predicted:
    sentence id -> TOP id, sentences without TOP missing. "No TOP" is an answer of its own.
    """
    ids = [s["id"] for s in sentences]
    gold = [correct.get(i) for i in ids]
    pred = [predicted.get(i) for i in ids]
    durations = [max(0.0, float(s["end"]) - float(s["start"])) for s in sentences]
    right = [g == p for g, p in zip(gold, pred)]
    total_time = sum(durations) or 1.0

    gold_changes = _changes(gold)
    pred_changes = _changes(pred)
    # the model's first label counts as a change at sentence 0 (it may start a TOP one sentence early)
    pred_starts = ([(0, pred[0])] if pred else []) + pred_changes
    distances_s, distances_t, unmatched_gold = [], [], 0
    for i, label in gold_changes:
        if label is None:
            continue  # changes into "no TOP" (pause, end) are not measured as boundaries
        candidates = [j for j, lab in pred_starts if lab == label]
        if not candidates:
            unmatched_gold += 1
            continue
        j = min(candidates, key=lambda j: abs(j - i))
        distances_s.append(abs(j - i))
        distances_t.append(abs(float(sentences[j]["start"]) - float(sentences[i]["start"])))
    wrong_changes = [j for j, _ in pred_changes
                     if all(abs(j - i) > WRONG_CHANGE_DISTANCE for i, _ in gold_changes)]

    missed = []
    for top_id in sorted({g for g in gold if g}):
        idx = [k for k, g in enumerate(gold) if g == top_id]
        share = sum(1 for k in idx if pred[k] == top_id) / len(idx)
        if share < TOP_MISSED_SHARE:
            missed.append(top_id)

    edge_errors = None
    if window_starts and len(window_starts) > 1:
        edge = {k for w in window_starts[1:] for k in range(w, min(len(ids), w + WINDOW_EDGE))}
        edge_errors = sum(1 for k in edge if not right[k])

    def mean(xs):
        return round(sum(xs) / len(xs), 2) if xs else None

    return {
        "satz_genauigkeit": round(sum(right) / len(ids), 4) if ids else 0.0,
        "zeit_genauigkeit": round(sum(d for d, r in zip(durations, right) if r) / total_time, 4),
        "saetze": len(ids),
        "saetze_falsch": len(ids) - sum(right),
        "wechsel_richtig": len(gold_changes),
        "wechsel_erkannt": len(pred_changes),
        "grenze_abstand_saetze_mittel": mean(distances_s),
        "grenze_abstand_saetze_max": max(distances_s) if distances_s else None,
        "grenze_abstand_sekunden_mittel": mean(distances_t),
        "grenze_abstand_sekunden_max": round(max(distances_t), 1) if distances_t else None,
        "wechsel_ohne_gegenstueck": unmatched_gold,
        "falsche_wechsel": len(wrong_changes),
        "tops_verfehlt": len(missed),
        "tops_verfehlt_ids": missed,
        "fehler_an_abschnittsgrenzen": edge_errors,
    }


# ----- summaries -----

_MARKDOWN = re.compile(r"\*\*|__|^\s{0,3}#{1,6}\s|^\s*[-*•]\s+\S|^\s*\d+\.\s+\*\*", re.MULTILINE)
_INTRO = re.compile(
    r"^\s*(zusammenfassung|protokoll(entwurf)?\s*:|hier\s+(ist|folgt)|im\s+folgenden|nachfolgend|gerne|"
    r"in\s+diesem\s+(top|tagesordnungspunkt)|der\s+folgende|top\s*[\w.]+\s*[:\-–])",
    re.IGNORECASE,
)


def paragraphs(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    parts = re.split(r"\n\s*\n", text)
    if len(parts) == 1:
        parts = text.split("\n")
    return [p for p in (p.strip() for p in parts) if p]


def expected_paragraphs(utterances: int) -> tuple[int, int]:
    """FORMAT rules of the per-TOP prompt (prompt_llama.txt)."""
    if utterances < 10:
        return 1, 2
    if utterances <= 50:
        return 2, 3
    return 3, 5


def score_summary(text: str, finish_reason: Optional[str], transcript_text: str, utterances: int,
                  source: numbers.Source, required_facts: list[dict]) -> dict:
    words = len(re.findall(r"\w+", text))
    source_words = len(re.findall(r"\w+", transcript_text)) or 1
    paras = len(paragraphs(text))
    lo, hi = expected_paragraphs(utterances)
    has_markdown = bool(_MARKDOWN.search(text))
    has_intro = bool(_INTRO.search(text.lstrip("*#_ \n")))
    checked = numbers.check(text, source)
    facts = [{"beschreibung": f.get("beschreibung", ""), "zahl": numbers.has_number(f["muss"]),
              "gefunden": numbers.fact_matches(f["muss"], text)} for f in required_facts]
    return {
        "zeichen": len(text),
        "woerter": words,
        "woerter_pro_100_eingabe": round(100 * words / source_words, 1),
        "aeusserungen": utterances,
        "absaetze": paras,
        "absaetze_erwartet": [lo, hi],
        "absaetze_ok": lo <= paras <= hi,
        "markdown": has_markdown,
        "einleitung": has_intro,
        "vorgaben_ok": lo <= paras <= hi and not has_markdown and not has_intro,
        "abgeschnitten": finish_reason == "length",
        "angaben": len(checked),
        "angaben_unbelegt": sum(1 for s in checked if not s.supported),
        "unbelegt": [{"art": s.kind, "text": s.text} for s in checked if not s.supported],
        "pflichtfakten": facts,
    }
