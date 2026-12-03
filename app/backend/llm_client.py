"""
Access to the external OpenAI-compatible LLM endpoint (Ollama, vLLM, Strata, ...).

Configuration:
- LLM_BASE_URL, LLM_MODEL, LLM_API_KEY
- LLM_MAX_TOKENS     completion budget; reasoning models spend part of it on thinking
- LLM_TIMEOUT_SECONDS
- LLM_EXTRA_BODY     JSON merged into every request, e.g.
                     {"chat_template_kwargs": {"enable_thinking": false}}
- LLM_CONTEXT_TOKENS context window of the model; if unset it is read from /v1/models
                     (Strata: meta.n_ctx, vLLM: max_model_len), else assumed 32768

Reasoning output (`reasoning_content`, or inline <think>…</think>) never ends up in
the returned text.
"""

import json
import os
import re
from typing import Callable, Iterator, Optional

_THINK_BLOCK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def _config() -> dict:
    extra = os.environ.get("LLM_EXTRA_BODY", "").strip()
    return {
        "base_url": os.environ.get("LLM_BASE_URL") or "http://localhost:11434/v1",
        "model": os.environ.get("LLM_MODEL") or "qwen3:8b",
        "api_key": os.environ.get("LLM_API_KEY") or "none",
        "max_tokens": int(os.environ.get("LLM_MAX_TOKENS", "8192")),
        "timeout": float(os.environ.get("LLM_TIMEOUT_SECONDS", "900")),
        "extra_body": json.loads(extra) if extra else None,
    }


def default_model() -> str:
    return _config()["model"]


DEFAULT_CONTEXT_TOKENS = 32768
_context_cache: dict[str, int] = {}


def context_tokens() -> int:
    """Context window of the configured model (env, then /v1/models, then a default)."""
    env = os.environ.get("LLM_CONTEXT_TOKENS", "").strip()
    if env:
        return int(env)
    cfg = _config()
    key = f"{cfg['base_url']}|{cfg['model']}"
    if key in _context_cache:
        return _context_cache[key]
    value = DEFAULT_CONTEXT_TOKENS
    try:
        models = _client(cfg).models.list()
        for m in models.data:
            data = m.model_dump() if hasattr(m, "model_dump") else dict(m)
            if data.get("id") != cfg["model"] and len(models.data) > 1:
                continue
            meta = data.get("meta") or {}
            for candidate in (meta.get("n_ctx"), data.get("max_model_len"), meta.get("max_model_len")):
                if isinstance(candidate, int) and candidate > 0:
                    value = candidate
                    break
            break
    except Exception:  # noqa: BLE001 - unknown server: keep the default
        pass
    _context_cache[key] = value
    return value


def _client(cfg: dict):
    from openai import OpenAI

    return OpenAI(base_url=cfg["base_url"], api_key=cfg["api_key"], timeout=cfg["timeout"], max_retries=1)


def strip_thinking(text: str) -> str:
    text = _THINK_BLOCK.sub("", text)
    # an unterminated block (budget ran out while thinking) contains no answer
    if "<think>" in text:
        text = text.split("<think>", 1)[0]
    return text.strip()


def chat_completion(messages: list[dict], model: Optional[str] = None, temperature: float = 0.3) -> str:
    return chat_completion_full(messages, model, temperature)[0]


def chat_completion_full(
    messages: list[dict], model: Optional[str] = None, temperature: float = 0.3
) -> tuple[str, Optional[str]]:
    """(answer text, finish_reason) - "length" means the answer was cut off."""
    cfg = _config()
    response = _client(cfg).chat.completions.create(
        model=model or cfg["model"],
        messages=messages,
        max_tokens=cfg["max_tokens"],
        temperature=temperature,
        extra_body=cfg["extra_body"],
    )
    choice = response.choices[0]
    return strip_thinking(choice.message.content or ""), choice.finish_reason


class _ThinkFilter:
    """Drops inline <think>…</think> spans from a token stream."""

    def __init__(self) -> None:
        self.buffer = ""
        self.inside = False

    def feed(self, chunk: str) -> tuple[str, bool]:
        """Returns (visible text, currently thinking)."""
        self.buffer += chunk
        out = []
        while self.buffer:
            if self.inside:
                end = self.buffer.find("</think>")
                if end < 0:
                    self.buffer = self.buffer[-len("</think>"):]
                    break
                self.buffer = self.buffer[end + len("</think>"):].lstrip()
                self.inside = False
            else:
                start = self.buffer.find("<think>")
                if start < 0:
                    # keep a possible partial "<think" at the end
                    keep = next((i for i in range(1, len("<think>")) if self.buffer.endswith("<think>"[:i])), 0)
                    out.append(self.buffer[: len(self.buffer) - keep])
                    self.buffer = self.buffer[len(self.buffer) - keep:]
                    break
                out.append(self.buffer[:start])
                self.buffer = self.buffer[start + len("<think>"):]
                self.inside = True
        return "".join(out), self.inside

    def flush(self) -> str:
        rest = "" if self.inside else self.buffer
        self.buffer = ""
        return rest


def stream_chat(
    messages: list[dict],
    on_text: Callable[[str], None],
    on_thinking: Optional[Callable[[int], None]] = None,
    model: Optional[str] = None,
    temperature: float = 0.3,
) -> tuple[str, Optional[str]]:
    """
    Stream a chat completion. on_text receives visible text deltas, on_thinking the
    number of reasoning characters so far. Returns (full text, finish_reason).
    """
    cfg = _config()
    stream: Iterator = _client(cfg).chat.completions.create(
        model=model or cfg["model"],
        messages=messages,
        max_tokens=cfg["max_tokens"],
        temperature=temperature,
        extra_body=cfg["extra_body"],
        stream=True,
    )
    think = _ThinkFilter()
    reasoning_chars = 0
    parts: list[str] = []
    finish_reason = None
    for chunk in stream:
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        finish_reason = choice.finish_reason or finish_reason
        delta = choice.delta
        reasoning = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
        if reasoning:
            reasoning_chars += len(reasoning)
            if on_thinking:
                on_thinking(reasoning_chars)
        if delta.content:
            visible, inside = think.feed(delta.content)
            if inside and on_thinking:
                reasoning_chars += len(delta.content)
                on_thinking(reasoning_chars)
            if visible:
                if not parts:
                    visible = visible.lstrip()
                if visible:
                    parts.append(visible)
                    on_text(visible)
    tail = think.flush()
    if tail:
        parts.append(tail)
        on_text(tail)
    return "".join(parts).strip(), finish_reason
