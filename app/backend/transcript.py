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
