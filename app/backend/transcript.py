"""
Pure helpers for the sentence-level transcript (ADR-0003).

A *Satz* (sentence) is one WhisperX segment after alignment. Paragraphs (consecutive
sentences of one speaker) are only ever derived, never stored.
"""

from collections import Counter
from typing import Any, Iterable, Optional

UNKNOWN_SPEAKER = "UNKNOWN"


def _word_speaker(segment: dict) -> Optional[str]:
    """Majority speaker of a segment's words (assign_word_speakers sets it per word)."""
    speakers = [w.get("speaker") for w in segment.get("words") or [] if w.get("speaker")]
    if not speakers:
        return None
    return Counter(speakers).most_common(1)[0][0]


def _word_bound(segment: dict, key: str) -> Optional[float]:
    values = [w[key] for w in segment.get("words") or [] if isinstance(w.get(key), (int, float))]
    if not values:
        return None
    return min(values) if key == "start" else max(values)


def sentences_from_segments(segments: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Convert aligned + speaker-assigned WhisperX segments into stored sentences.

    Missing timestamps fall back to the words' timestamps, then to the previous
    sentence's end; a missing speaker falls back to the words' majority speaker, then to
    the previous sentence's speaker.
    """
    sentences: list[dict[str, Any]] = []
    prev_end = 0.0
    prev_speaker = UNKNOWN_SPEAKER
    for segment in segments:
        text = (segment.get("text") or "").strip()
        if not text:
            continue
        start = segment.get("start")
        if not isinstance(start, (int, float)):
            start = _word_bound(segment, "start")
        if start is None:
            start = prev_end
        end = segment.get("end")
        if not isinstance(end, (int, float)):
            end = _word_bound(segment, "end")
        if end is None or end < start:
            end = start
        speaker = segment.get("speaker") or _word_speaker(segment) or prev_speaker

        sentences.append(
            {
                "id": f"s{len(sentences):05d}",
                "speaker": speaker,
                "text": text,
                "start": round(float(start), 3),
                "end": round(float(end), 3),
            }
        )
        prev_end = float(end)
        prev_speaker = speaker
    return sentences


def merge_paragraphs(sentences: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Derive paragraphs: consecutive sentences of the same speaker, space-joined."""
    paragraphs: list[dict[str, Any]] = []
    for s in sentences:
        if paragraphs and paragraphs[-1]["speaker"] == s["speaker"]:
            paragraphs[-1]["text"] += " " + s["text"]
            paragraphs[-1]["end"] = s["end"]
            paragraphs[-1]["sentence_ids"].append(s["id"])
        else:
            paragraphs.append(
                {
                    "speaker": s["speaker"],
                    "text": s["text"],
                    "start": s["start"],
                    "end": s["end"],
                    "sentence_ids": [s["id"]],
                }
            )
    return paragraphs


# ----- Corrections by hand (requirements 25/29, ADR-0008) -----


def apply_edits(
    sentences: Iterable[dict[str, Any]], edits: Optional[dict[str, list[dict[str, Any]]]], keep_deleted: bool = False
) -> list[dict[str, Any]]:
    """
    The sentences after the corrections stored in the working state (state.transcriptEdits:
    original sentence id -> its parts). Same rules as the frontend (lib/edits.ts): parts
    without speaker/times take them from the original sentence; deleted parts are dropped.
    """
    out: list[dict[str, Any]] = []
    edits = edits if isinstance(edits, dict) else {}
    for s in sentences:
        parts = edits.get(s["id"])
        if not isinstance(parts, list) or not parts:
            out.append(s)
            continue
        for p in parts:
            if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not isinstance(p.get("text"), str):
                continue
            if p.get("deleted") and not keep_deleted:
                continue
            start = p.get("start") if isinstance(p.get("start"), (int, float)) else s["start"]
            end = p.get("end") if isinstance(p.get("end"), (int, float)) else s["end"]
            item = {
                "id": p["id"],
                "speaker": p.get("speaker") if isinstance(p.get("speaker"), str) and p.get("speaker") else s["speaker"],
                "text": p["text"],
                "start": start,
                "end": end,
            }
            if p.get("deleted"):
                item["deleted"] = True
            out.append(item)
    return out


def speaker_segments(sentences: Iterable[dict[str, Any]]) -> dict[str, list[tuple[float, float]]]:
    """Per speaker the time ranges of their sentences; touching ranges (split parts) are joined."""
    by_speaker: dict[str, list[tuple[float, float]]] = {}
    for s in sentences:
        by_speaker.setdefault(s["speaker"], []).append((float(s["start"]), float(s["end"])))
    merged: dict[str, list[tuple[float, float]]] = {}
    for speaker, ranges in by_speaker.items():
        joined: list[tuple[float, float]] = []
        for start, end in sorted(ranges):
            if joined and start <= joined[-1][1] + 0.01:
                joined[-1] = (joined[-1][0], max(joined[-1][1], end))
            else:
                joined.append((start, end))
        merged[speaker] = [(round(a, 2), round(b, 2)) for a, b in joined]
    return merged


def segments_signature(segments: list[tuple[float, float]]) -> str:
    import hashlib

    return hashlib.sha1(repr(segments).encode()).hexdigest()[:16]
