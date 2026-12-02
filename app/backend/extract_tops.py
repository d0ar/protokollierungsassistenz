"""
PDF TOP extraction for German municipal meeting invitations.

pdfplumber extracts the text, the external LLM (llm_client) finds the agenda items
with their original numbering plus committee and meeting date.
"""

import logging
import re
from typing import Optional

from llm_config import load_prompt

logger = logging.getLogger(__name__)



def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extract text content from a PDF file.

    Args:
        pdf_path: Path to the PDF file

    Returns:
        Extracted text as a single string

    Raises:
        RuntimeError: If pdfplumber is not installed or extraction fails
    """
    try:
        import pdfplumber
    except ImportError:
        raise RuntimeError(
            "pdfplumber nicht installiert. Installieren Sie mit: uv add pdfplumber"
        )

    logger.info(f"Extracting text from PDF: {pdf_path}")

    try:
        text_parts = []
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages):
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
                    logger.debug(f"Page {i + 1}: extracted {len(page_text)} characters")

        full_text = "\n\n".join(text_parts)
        logger.info(
            f"Total extracted text: {len(full_text)} characters from {len(text_parts)} pages"
        )
        return full_text

    except Exception as e:
        logger.error(f"Failed to extract text from PDF: {e}")
        raise RuntimeError(f"PDF-Text konnte nicht extrahiert werden: {str(e)}")


def extract_tops_from_text(
    pdf_text: str,
    model: Optional[str] = None,
    system_prompt: Optional[str] = None,
) -> dict:
    """
    Extract TOPs (number + title), committee and meeting date from invitation text.

    Returns {"tops": [{"number": "1", "title": "..."}], "committee": str|None, "date": str|None}.
    """
    from llm_client import chat_completion

    actual_system_prompt = system_prompt or load_prompt("prompt_extraction.txt")
    user_prompt = f"""Extrahiere alle Tagesordnungspunkte aus diesem Einladungsdokument:

{pdf_text}"""
    try:
        raw_response = chat_completion(
            [
                {"role": "system", "content": actual_system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            model=model,
            temperature=0.1,
        )
    except Exception as e:
        logger.error(f"LLM extraction failed: {e}")
        raise RuntimeError(f"TOP-Extraktion fehlgeschlagen: {e}")

    logger.debug(f"LLM response:\n{raw_response}")
    result = parse_tops_response(raw_response)
    logger.info(f"Extracted {len(result['tops'])} TOPs")
    return result


_TOP_LINE = re.compile(r"^\s*TOP\s+(?P<number>[^|]+?)\s*\|\s*(?P<title>.+?)\s*$", re.IGNORECASE)
_META_LINE = re.compile(r"^\s*(?P<key>GREMIUM|DATUM)\s*:\s*(?P<value>.*?)\s*$", re.IGNORECASE)
# Fallback for models that ignore the format: "1. Title", "2.1. Title", "IV. Title", "3a) Title"
_NUMBERED_LINE = re.compile(
    r"^\s*(?:TOP\s*)?(?P<number>(?:\d+\.)*\d+[a-z]?|[IVX]+|[ÖN]\s*\d+[a-z]?)[.)]?\s+(?P<title>.+?)\s*$"
)
_SKIP_WORDS = ("beschlussvorlage", "antrag:", "drucksache", "seite")


def parse_tops_response(response_text: str) -> dict:
    """
    Parse the LLM answer. Preferred format is "TOP <number> | <title>" plus
    "GREMIUM:"/"DATUM:" lines; numbered lists ("1. Title") are accepted as fallback.
    """
    tops: list[dict] = []
    meta = {"committee": None, "date": None}
    for line in response_text.strip().splitlines():
        line = line.strip().strip("*").strip()
        if not line:
            continue
        m = _META_LINE.match(line)
        if m:
            value = m.group("value").strip().strip("<>").strip() or None
            meta["committee" if m.group("key").upper() == "GREMIUM" else "date"] = value
            continue
        m = _TOP_LINE.match(line) or _NUMBERED_LINE.match(line)
        if m:
            number = m.group("number").strip().rstrip(".)")
            title = m.group("title").strip()
            if title and not title.lower().startswith(_SKIP_WORDS[:3]):
                tops.append({"number": number, "title": title})
            continue
        if len(line) > 5 and not line.startswith(("●", "•", "-", "–")) and not any(
            w in line.lower() for w in _SKIP_WORDS
        ):
            tops.append({"number": str(len(tops) + 1), "title": line})
    return {"tops": tops, **meta}


def extract_tops_from_pdf(
    pdf_path: str,
    model: Optional[str] = None,
    system_prompt: Optional[str] = None,
) -> dict:
    """Text extraction + LLM parsing; see extract_tops_from_text for the result."""
    pdf_text = extract_text_from_pdf(pdf_path)
    if not pdf_text.strip():
        raise RuntimeError("Die PDF enthält keinen auslesbaren Text (gescanntes Dokument?)")
    return extract_tops_from_text(pdf_text, model, system_prompt)
