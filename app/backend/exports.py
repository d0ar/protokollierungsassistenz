"""
Exports: audio per TOP (MP3) and the protocol (Markdown, Word, text).

Reads the frontend working state (state.json). The fields used here form a contract
with the frontend (see docs/state-schema.md):
    tops:        [{"id", "number", "title"}]   active agenda, in protocol order
    assignments: {sentence_id: top_id}
    meta:        {"committee", "date", "location"}  optional protocol header
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from pathlib import Path
from typing import Any, Iterable

AUDIO_PAD_SECONDS = 1.0
AUDIO_GAP_SECONDS = 0.5
AUDIO_BITRATE = "64k"
AUDIO_SAMPLE_RATE = 44100

_TRANSLIT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def safe_filename(text: str, max_length: int = 60) -> str:
    """ASCII file name part: umlauts transliterated, everything else non-alphanumeric -> _."""
    text = text.translate(_TRANSLIT)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")
    return text[:max_length].rstrip("_") or "TOP"


def top_audio_filename(top: dict[str, Any]) -> str:
    number = safe_filename(str(top.get("number") or ""), 12)
    return f"TOP_{number}_{safe_filename(top.get('title') or '')}.mp3"


def blocks_for_top(sentences: list[dict], assignments: dict[str, str], top_id: str) -> list[tuple[float, float]]:
    """Contiguous runs (in transcript order) of sentences assigned to top_id."""
    blocks: list[tuple[float, float]] = []
    in_block = False
    for s in sentences:
        if assignments.get(s["id"]) == top_id:
            if in_block:
                blocks[-1] = (blocks[-1][0], max(blocks[-1][1], s["end"]))
            else:
                blocks.append((s["start"], s["end"]))
                in_block = True
        else:
            in_block = False
    return blocks


def pad_and_merge(blocks: Iterable[tuple[float, float]], duration: float | None,
                  pad: float = AUDIO_PAD_SECONDS) -> list[tuple[float, float]]:
    """Add pad seconds on both sides, clamp to the recording, merge overlaps."""
    merged: list[tuple[float, float]] = []
    for start, end in sorted(blocks):
        start = max(0.0, start - pad)
        end = end + pad if duration is None else min(duration, end + pad)
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def cut_audio(source: Path, blocks: list[tuple[float, float]], target: Path,
              gap: float = AUDIO_GAP_SECONDS) -> None:
    """Concatenate the blocks of source into an MP3 (64 kbit/s mono), gap seconds of silence between."""
    if not blocks:
        raise ValueError("no blocks")
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for start, end in blocks:
        # input seeking per block: fast even for hours-long recordings
        cmd += ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(source)]
    fmt = f"aformat=sample_rates={AUDIO_SAMPLE_RATE}:channel_layouts=mono"
    parts, labels = [], []
    for i in range(len(blocks)):
        parts.append(f"[{i}:a]{fmt}[a{i}]")
        labels.append(f"[a{i}]")
        if i < len(blocks) - 1:
            parts.append(f"aevalsrc=0:d={gap}:s={AUDIO_SAMPLE_RATE}:c=mono,{fmt}[g{i}]")
            labels.append(f"[g{i}]")
    parts.append(f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1[out]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[out]",
            "-ac", "1", "-b:a", AUDIO_BITRATE, "-codec:a", "libmp3lame", str(target)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg fehlgeschlagen: {result.stderr.strip()[-500:]}")


# ----- Protocol -----


def _header_lines(title: str, meta: dict[str, Any]) -> list[tuple[str, str]]:
    """Header rows below the heading; the committee is already in the heading."""
    rows = []
    for key, label in (("date", "Datum"), ("location", "Ort")):
        value = (meta.get(key) or "").strip()
        if value:
            rows.append((label, value))
    return rows


def _summary_text(summaries: dict[str, Any], top_id: str) -> str:
    entry = summaries.get(top_id) or {}
    return (entry.get("text") or "").strip() if entry.get("status") == "done" else ""


def _top_heading(top: dict[str, Any]) -> str:
    number = (top.get("number") or "").strip()
    return f"TOP {number}: {top.get('title', '')}" if number else str(top.get("title", ""))


EMPTY_SUMMARY = "Keine Zusammenfassung vorhanden."


def protocol_markdown(title: str, state: dict[str, Any], summaries: dict[str, Any]) -> str:
    meta = state.get("meta") or {}
    out = [f"# Niederschrift: {meta.get('committee') or title}", ""]
    for label, value in _header_lines(title, meta):
        out.append(f"**{label}:** {value}  ")
    out.append("")
    for top in state.get("tops") or []:
        out += [f"## {_top_heading(top)}", "", _summary_text(summaries, top["id"]) or f"_{EMPTY_SUMMARY}_", ""]
    return "\n".join(out).rstrip() + "\n"


def protocol_text(title: str, state: dict[str, Any], summaries: dict[str, Any]) -> str:
    meta = state.get("meta") or {}
    out = ["SITZUNGSPROTOKOLL" + (f": {meta['committee']}" if meta.get("committee") else ""), "=" * 50]
    for label, value in _header_lines(title, meta):
        out.append(f"{label}: {value}")
    out.append("")
    for top in state.get("tops") or []:
        out += [_top_heading(top), "-" * 40, _summary_text(summaries, top["id"]) or EMPTY_SUMMARY, ""]
    return "\n".join(out).rstrip() + "\n"


def protocol_docx(title: str, state: dict[str, Any], summaries: dict[str, Any], target: Path) -> None:
    from docx import Document
    from docx.shared import Pt

    meta = state.get("meta") or {}
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)
    doc.add_heading(f"Niederschrift: {meta.get('committee') or title}", level=0)
    for label, value in _header_lines(title, meta):
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(value)
    for top in state.get("tops") or []:
        doc.add_heading(_top_heading(top), level=1)
        text = _summary_text(summaries, top["id"])
        if not text:
            doc.add_paragraph().add_run(EMPTY_SUMMARY).italic = True
            continue
        for block in re.split(r"\n\s*\n", text):
            block = block.strip()
            if not block:
                continue
            lines = block.splitlines()
            if all(re.match(r"^\s*[-*•]\s+", l) for l in lines):
                for l in lines:
                    doc.add_paragraph(re.sub(r"^\s*[-*•]\s+", "", l), style="List Bullet")
            else:
                doc.add_paragraph(" ".join(l.strip() for l in lines))
    doc.save(str(target))
