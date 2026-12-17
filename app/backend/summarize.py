"""
Summaries per TOP via the external LLM (llm_client).

The prompt shape: system prompt from the settings, user message with the TOP label
("TOP <number>: <title>") and the transcript as "Name: utterance" lines, consecutive
utterances of one speaker merged. A prompt addition of the TOP (requirement 41) goes
at the end of the user message, right before "Zusammenfassung:", where local models
follow it most reliably; the system prompt stays the protocol type's.
"""

import time
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

from llm_client import stream_chat


@dataclass
class SummarizationResult:
    summary: str
    duration_seconds: float
    finish_reason: Optional[str] = None


def render_transcript(lines: Iterable[dict]) -> str:
    """'Name: text' per speaker turn; consecutive lines of one speaker are merged."""
    merged: list[list[str]] = []
    for line in lines:
        speaker = (line.get("speaker") or "").strip()
        text = (line.get("text") or "").strip()
        if not text:
            continue
        if merged and merged[-1][0] == speaker:
            merged[-1][1] += " " + text
        else:
            merged.append([speaker, text])
    return "\n".join(f"{spk}: {txt}" if spk else txt for spk, txt in merged)


ADDITION_HEADING = "Zusätzliche Hinweise für diesen TOP (haben Vorrang vor den allgemeinen Vorgaben):"


def build_messages(system_prompt: str, top_label: str, transcript_text: str,
                   addition: Optional[str] = None) -> list[dict]:
    addition = (addition or "").strip()
    hints = f"{ADDITION_HEADING}\n{addition}\n\n" if addition else ""
    user_prompt = f"""Erstelle eine Zusammenfassung für folgenden Tagesordnungspunkt:

{top_label}

Transkript:
{transcript_text}

{hints}Zusammenfassung:"""
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def top_label(number: Optional[str], title: str) -> str:
    return f"TOP {number}: {title}" if number else f"TOP: {title}"


def stream_summary(
    system_prompt: str,
    label: str,
    lines: Iterable[dict],
    on_text: Callable[[str], None],
    on_thinking: Optional[Callable[[int], None]] = None,
    addition: Optional[str] = None,
) -> SummarizationResult:
    start = time.time()
    text, finish_reason = stream_chat(
        build_messages(system_prompt, label, render_transcript(lines), addition),
        on_text=on_text,
        on_thinking=on_thinking,
    )
    return SummarizationResult(text, time.time() - start, finish_reason)
