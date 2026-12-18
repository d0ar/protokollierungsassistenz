"""
Exports: audio per TOP (MP3) and the protocol (Markdown, Word, text).

Reads the frontend working state (session_states, formerly state.json). The fields used here form a contract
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
from typing import Any, Iterable, Optional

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


def protocol_heading(title: str, state: dict[str, Any], doc_title: str = "Niederschrift") -> str:
    """"Niederschrift: <Gremium>" or, for another protocol type, "<Typname>: <Gremium>"."""
    return f"{doc_title}: {(state.get('meta') or {}).get('committee') or title}"


def protocol_markdown(title: str, state: dict[str, Any], summaries: dict[str, Any], doc_title: str = "Niederschrift") -> str:
    meta = state.get("meta") or {}
    out = [f"# {protocol_heading(title, state, doc_title)}", ""]
    for label, value in _header_lines(title, meta):
        out.append(f"**{label}:** {value}  ")
    out.append("")
    for top in state.get("tops") or []:
        out += [f"## {_top_heading(top)}", "", _summary_text(summaries, top["id"]) or f"_{EMPTY_SUMMARY}_", ""]
    return "\n".join(out).rstrip() + "\n"


def protocol_text(title: str, state: dict[str, Any], summaries: dict[str, Any], doc_title: str = "Niederschrift") -> str:
    meta = state.get("meta") or {}
    out = [protocol_heading(title, state, doc_title).upper(), "=" * 50]
    for label, value in _header_lines(title, meta):
        out.append(f"{label}: {value}")
    out.append("")
    for top in state.get("tops") or []:
        out += [_top_heading(top), "-" * 40, _summary_text(summaries, top["id"]) or EMPTY_SUMMARY, ""]
    return "\n".join(out).rstrip() + "\n"


# ----- Word -----


def _summary_blocks(text: str) -> list[tuple[str, list[str]]]:
    """("bullets", lines) or ("text", [paragraph]) blocks of a summary."""
    blocks = []
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        lines = block.splitlines()
        if all(re.match(r"^\s*[-*•]\s+", l) for l in lines):
            blocks.append(("bullets", [re.sub(r"^\s*[-*•]\s+", "", l) for l in lines]))
        else:
            blocks.append(("text", [" ".join(l.strip() for l in lines)]))
    return blocks


def _paragraph_factory(doc, anchor=None):
    """add(text, style) appending to the document or inserting before the anchor paragraph."""

    def add(text: str = "", style: Optional[str] = None):
        try:
            if anchor is not None:
                return anchor.insert_paragraph_before(text, style=style)
            return doc.add_paragraph(text, style=style)
        except KeyError:
            # the template lacks this style: plain paragraph instead
            return anchor.insert_paragraph_before(text) if anchor is not None else doc.add_paragraph(text)

    return add


def _write_tops(add, state: dict[str, Any], summaries: dict[str, Any], heading_style: str = "Heading 1") -> None:
    for top in state.get("tops") or []:
        heading = add(_top_heading(top), heading_style)
        if heading.style is None or heading.style.name not in (heading_style, "Überschrift 1"):
            for run in heading.runs:
                run.bold = True
        text = _summary_text(summaries, top["id"])
        if not text:
            add().add_run(EMPTY_SUMMARY).italic = True
            continue
        for kind, lines in _summary_blocks(text):
            if kind == "bullets":
                for line in lines:
                    add(line, "List Bullet")
            else:
                add(lines[0])


def _replace_in_paragraph(paragraph, values: dict[str, str]) -> None:
    text = paragraph.text
    if "{{" not in text:
        return
    new = text
    for key, value in values.items():
        new = new.replace("{{" + key + "}}", value)
    if new == text:
        return
    # placeholders may be split over several runs: keep the first run's formatting
    runs = paragraph.runs
    if runs:
        runs[0].text = new
        for run in runs[1:]:
            run.text = ""


def _all_paragraphs(doc):
    def walk(container):
        yield from container.paragraphs
        for table in getattr(container, "tables", []):
            for row in table.rows:
                for cell in row.cells:
                    yield from walk(cell)

    yield from walk(doc)
    for section in doc.sections:
        for part in (section.header, section.footer, section.first_page_header, section.first_page_footer):
            yield from walk(part)


def _fill_template(template: Path, title: str, state: dict[str, Any], summaries: dict[str, Any],
                   doc_title: str, protocol_type: str, target: Path) -> None:
    from docx import Document

    doc = Document(str(template))
    meta = state.get("meta") or {}
    values = {
        "titel": doc_title,
        "gremium": meta.get("committee") or title,
        "datum": meta.get("date") or "",
        "ort": meta.get("location") or "",
        "protokolltyp": protocol_type,
    }
    anchor = next((p for p in doc.paragraphs if p.text.strip() == "{{inhalt}}"), None)
    for paragraph in list(_all_paragraphs(doc)):
        if paragraph is not anchor:
            _replace_in_paragraph(paragraph, values)
    _write_tops(_paragraph_factory(doc, anchor), state, summaries)
    if anchor is not None:
        anchor._element.getparent().remove(anchor._element)
    doc.save(str(target))


def _page_number_footer(section) -> None:
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    paragraph = section.footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def field(code: str) -> None:
        run = paragraph.add_run()
        for kind, text in (("begin", None), (None, code), ("separate", None), (None, "1"), ("end", None)):
            if kind:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), kind)
            elif text == code:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = f" {code} "
            else:
                el = OxmlElement("w:t")
                el.text = text
            run._r.append(el)

    paragraph.add_run("Seite ")
    field("PAGE")
    paragraph.add_run(" von ")
    field("NUMPAGES")


def _styled_document(style: dict[str, Any]):
    """Empty Word document in the theme's export style: fonts, heading color, logo, page numbers."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    body_font = style.get("body_font") or "Arial"
    heading_font = style.get("heading_font") or body_font
    color = None
    if isinstance(style.get("heading_color"), str) and re.fullmatch(r"#?[0-9A-Fa-f]{6}", style["heading_color"]):
        color = RGBColor.from_string(style["heading_color"].lstrip("#").upper())
    normal = doc.styles["Normal"]
    normal.font.name = body_font
    normal.font.size = Pt(11)
    for name in ("Title", "Heading 1"):
        st = doc.styles[name]
        st.font.name = heading_font
        if color is not None:
            st.font.color.rgb = color
    section = doc.sections[0]
    if style.get("logo_path"):
        header = section.header.paragraphs[0]
        header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        header.add_run().add_picture(str(style["logo_path"]), width=Cm(float(style.get("logo_width_cm") or 4.5)))
    _page_number_footer(section)
    return doc


def protocol_docx(title: str, state: dict[str, Any], summaries: dict[str, Any], target: Path,
                  doc_title: str = "Niederschrift", protocol_type: str = "Standard",
                  style: Optional[dict[str, Any]] = None) -> None:
    """
    Word protocol (requirement 23). With style["template_path"] the template is filled
    (placeholders, {{inhalt}}); otherwise a document in the theme's export style: logo top
    right, heading font/color, body font, page numbers.
    """
    style = style or {}
    template = style.get("template_path")
    if template:
        _fill_template(Path(template), title, state, summaries, doc_title, protocol_type, target)
        return

    doc = _styled_document(style)
    meta = state.get("meta") or {}
    doc.add_heading(protocol_heading(title, state, doc_title), level=0)
    for label, value in _header_lines(title, meta):
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(value)
    _write_tops(_paragraph_factory(doc), state, summaries)
    doc.save(str(target))


# ----- Transcript (requirement 37) -----


def format_time(seconds: float) -> str:
    """1:23:45 or 3:07, as in the app."""
    total = max(0, int(seconds))
    h, m, sec = total // 3600, total % 3600 // 60, total % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def transcript_sections(state: dict[str, Any], sentences: list[dict]) -> list[tuple[Optional[str], list[dict]]]:
    """
    Transcript in recording order with a heading at every change of TOP, like "Kopieren →
    Gesamtes Transkript": [(heading, paragraphs)], a paragraph being consecutive sentences
    of one speaker {speaker, start, text}. Unassigned parts are "(ohne TOP)". A transcript
    that is one section under a TOP without number (dictation: "Gesamtes Gespräch") or
    without any TOP gets no heading.
    """
    names = state.get("speakerNames") or {}
    tops = {t["id"]: t for t in state.get("tops") or []}
    assignments = state.get("assignments") or {}
    sections: list[tuple[Optional[dict], list[dict]]] = []
    for s in sentences:
        top = tops.get(assignments.get(s["id"], ""))
        if not sections or sections[-1][0] is not top:
            sections.append((top, []))
        paragraphs = sections[-1][1]
        if paragraphs and paragraphs[-1]["speaker_id"] == s.get("speaker"):
            paragraphs[-1]["text"] += " " + s["text"].strip()
        else:
            speaker = s.get("speaker") or ""
            paragraphs.append({"speaker_id": speaker, "speaker": (names.get(speaker) or "").strip() or speaker,
                               "start": float(s.get("start") or 0), "text": s["text"].strip()})
    bare = len(sections) <= 1 and (not sections or sections[0][0] is None or not (sections[0][0].get("number") or "").strip())
    return [(None if bare else (_top_heading(top) if top else "(ohne TOP)"), paragraphs) for top, paragraphs in sections]


def transcript_heading(title: str, state: dict[str, Any]) -> str:
    return f"Transkript: {(state.get('meta') or {}).get('committee') or title}"


def transcript_docx(title: str, state: dict[str, Any], sentences: list[dict], target: Path,
                    timestamps: bool = True, style: Optional[dict[str, Any]] = None) -> None:
    """Word transcript (requirement 37) in the theme's export style, never in the protocol template."""
    from docx.shared import RGBColor

    doc = _styled_document(style or {})
    doc.add_heading(transcript_heading(title, state), level=0)
    for label, value in _header_lines(title, state.get("meta") or {}):
        p = doc.add_paragraph()
        p.add_run(f"{label}: ").bold = True
        p.add_run(value)
    for heading, paragraphs in transcript_sections(state, sentences):
        if heading:
            doc.add_heading(heading, level=1)
        for para in paragraphs:
            p = doc.add_paragraph()
            if timestamps:
                stamp = p.add_run(f"[{format_time(para['start'])}] ")
                stamp.font.color.rgb = RGBColor(0x80, 0x80, 0x80)
            p.add_run(f"{para['speaker']}: ").bold = True
            p.add_run(para["text"])
    doc.save(str(target))
