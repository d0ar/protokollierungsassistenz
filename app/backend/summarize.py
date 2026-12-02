"""
Summaries per TOP via the external LLM (llm_client).

The prompt shape: system prompt from the settings, user message with the TOP label
("TOP <number>: <title>") and the transcript as "Name: utterance" lines, consecutive
utterances of one speaker merged.
"""

import time
from dataclasses import dataclass
from typing import Callable, Iterable, Optional

from llm_client import chat_completion, stream_chat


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


def build_messages(system_prompt: str, top_label: str, transcript_text: str) -> list[dict]:
    user_prompt = f"""Erstelle eine Zusammenfassung für folgenden Tagesordnungspunkt:

{top_label}

Transkript:
{transcript_text}

Zusammenfassung:"""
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
) -> SummarizationResult:
    start = time.time()
    text, finish_reason = stream_chat(
        build_messages(system_prompt, label, render_transcript(lines)),
        on_text=on_text,
        on_thinking=on_thinking,
    )
    return SummarizationResult(text, time.time() - start, finish_reason)


def summarize_segment(
    top_title: str,
    transcript_text: str,
    model: Optional[str] = None,
    system_prompt: Optional[str] = None,
    top_index: Optional[int] = None,
) -> SummarizationResult:
    """Blocking variant for the legacy /api/summarize endpoint."""
    from llm_config import load_prompt

    start = time.time()
    label = top_label(str(top_index) if top_index is not None else None, top_title)
    summary = chat_completion(
        build_messages(system_prompt or load_prompt("prompt_llama.txt"), label, transcript_text),
        model=model,
    )
    return SummarizationResult(summary=summary, duration_seconds=time.time() - start)
