"""
Connects the app's LLM client (app/backend/llm_client.py) to a run variant and measures
every call: duration, time to the first token / first visible text, token counts and,
where the server reports them, cached prompt tokens.

The app code is not changed. Its client is configured through the same environment
variables as in production (LLM_BASE_URL, LLM_MODEL, LLM_EXTRA_BODY, LLM_MAX_TOKENS;
LLM_API_KEY stays whatever the environment holds), and `llm_client._client` is wrapped
so the measurements see the real requests.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterator, Optional

BACKEND = Path(__file__).resolve().parents[1] / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import llm_client  # noqa: E402  (app module)

from bench.runfile import RunFile, Variant  # noqa: E402


@dataclass
class Call:
    task: str
    streamed: bool
    duration: float = 0.0
    first_token: Optional[float] = None  # seconds until anything came back (also thinking)
    first_text: Optional[float] = None  # seconds until the first visible text
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    cached_tokens: Optional[int] = None
    # as measured by the server itself, where it reports them (llama.cpp "timings")
    server_prompt_ms: Optional[float] = None
    server_prompt_per_second: Optional[float] = None
    server_tokens_per_second: Optional[float] = None
    reasoning_chars: int = 0
    finish_reason: Optional[str] = None
    error: Optional[str] = None

    @property
    def tokens_per_second(self) -> Optional[float]:
        if not self.completion_tokens:
            return None
        span = self.duration - (self.first_token or 0.0) if self.streamed else self.duration
        return round(self.completion_tokens / span, 1) if span > 0 else None

    def as_dict(self) -> dict:
        d = asdict(self)
        d["tokens_pro_s"] = self.tokens_per_second
        return d


@dataclass
class Recorder:
    task: str = ""
    temperatures: dict[str, float] = field(default_factory=dict)
    calls: list[Call] = field(default_factory=list)

    @contextmanager
    def measuring(self, task: str) -> Iterator[list[Call]]:
        self.task = task
        start = len(self.calls)
        collected: list[Call] = []
        try:
            yield collected
        finally:
            collected.extend(self.calls[start:])
            self.task = ""


RECORDER = Recorder()


def _usage_into(call: Call, usage: Any, extra: Optional[dict]) -> None:
    if usage is not None:
        call.prompt_tokens = getattr(usage, "prompt_tokens", None)
        call.completion_tokens = getattr(usage, "completion_tokens", None)
        details = getattr(usage, "completion_tokens_details", None)
        if details is not None and getattr(details, "reasoning_tokens", None) is not None:
            call.reasoning_tokens = details.reasoning_tokens
        prompt_details = getattr(usage, "prompt_tokens_details", None)
        if prompt_details is not None and getattr(prompt_details, "cached_tokens", None) is not None:
            call.cached_tokens = prompt_details.cached_tokens
    timings = (extra or {}).get("timings")  # llama.cpp based servers (Strata too)
    if isinstance(timings, dict):
        if call.cached_tokens is None and isinstance(timings.get("cache_n"), int):
            call.cached_tokens = timings["cache_n"]
        if isinstance(timings.get("prompt_ms"), (int, float)):
            call.server_prompt_ms = round(float(timings["prompt_ms"]), 1)
        if isinstance(timings.get("prompt_per_second"), (int, float)):
            call.server_prompt_per_second = round(float(timings["prompt_per_second"]), 1)
        if isinstance(timings.get("predicted_per_second"), (int, float)):
            call.server_tokens_per_second = round(float(timings["predicted_per_second"]), 1)


class _Completions:
    def __init__(self, real: Any, recorder: Recorder):
        self._real = real
        self._recorder = recorder

    def create(self, **kwargs: Any) -> Any:
        task = self._recorder.task or "?"
        if task in self._recorder.temperatures:
            kwargs["temperature"] = self._recorder.temperatures[task]
        call = Call(task=task, streamed=bool(kwargs.get("stream")))
        self._recorder.calls.append(call)
        start = time.perf_counter()
        if call.streamed:
            kwargs.setdefault("stream_options", {"include_usage": True})
            try:
                stream = self._real.create(**kwargs)
            except Exception as e:  # noqa: BLE001 - servers without stream_options
                if "stream_options" not in str(e):
                    call.error, call.duration = str(e), time.perf_counter() - start
                    raise
                kwargs.pop("stream_options")
                stream = self._real.create(**kwargs)
            return self._measure_stream(stream, call, start)
        try:
            response = self._real.create(**kwargs)
        except Exception as e:
            call.error, call.duration = str(e), time.perf_counter() - start
            raise
        call.duration = time.perf_counter() - start
        choice = response.choices[0] if response.choices else None
        if choice is not None:
            call.finish_reason = choice.finish_reason
            reasoning = getattr(choice.message, "reasoning_content", None) or getattr(choice.message, "reasoning", None)
            call.reasoning_chars = len(reasoning or "")
        _usage_into(call, response.usage, getattr(response, "model_extra", None))
        return response

    @staticmethod
    def _measure_stream(stream: Any, call: Call, start: float) -> Iterator[Any]:
        try:
            for chunk in stream:
                now = time.perf_counter() - start
                if chunk.choices:
                    delta = chunk.choices[0].delta
                    reasoning = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
                    if reasoning or delta.content:
                        if call.first_token is None:
                            call.first_token = now
                    if reasoning:
                        call.reasoning_chars += len(reasoning)
                    if delta.content and call.first_text is None and "<think>" not in delta.content \
                            and delta.content.strip():
                        call.first_text = now
                    call.finish_reason = chunk.choices[0].finish_reason or call.finish_reason
                if getattr(chunk, "usage", None) is not None:
                    _usage_into(call, chunk.usage, getattr(chunk, "model_extra", None))
                elif isinstance(getattr(chunk, "model_extra", None), dict) and "timings" in chunk.model_extra:
                    _usage_into(call, None, chunk.model_extra)
                yield chunk
        except Exception as e:
            call.error = str(e)
            raise
        finally:
            call.duration = time.perf_counter() - start


class _Chat:
    def __init__(self, real: Any, recorder: Recorder):
        self.completions = _Completions(real.completions, recorder)


class _InstrumentedClient:
    def __init__(self, real: Any, recorder: Recorder):
        self._real = real
        self.chat = _Chat(real.chat, recorder)
        self.models = real.models


_original_client = llm_client._client


def install(recorder: Recorder = RECORDER) -> None:
    llm_client._client = lambda cfg: _InstrumentedClient(_original_client(cfg), recorder)


def configure(run: RunFile, variant: Variant, recorder: Recorder = RECORDER) -> None:
    """Point the app's LLM client at the run's server with the variant's settings."""
    os.environ["LLM_BASE_URL"] = run.endpoint
    os.environ["LLM_MODEL"] = run.model
    os.environ["LLM_MAX_TOKENS"] = str(variant.max_tokens)
    os.environ["LLM_EXTRA_BODY"] = json.dumps(variant.extra_body) if variant.extra_body else ""
    os.environ.pop("LLM_CONTEXT_TOKENS", None)
    recorder.temperatures = dict(variant.temperatures)
    install(recorder)


def server_info(run: RunFile) -> dict:
    """The model entry of /v1/models and the context window the app would use."""
    configure(run, Variant(name="_info"))
    info: dict[str, Any] = {"kontext": None, "modelle": [], "eintrag": None, "fehler": None}
    try:
        cfg = llm_client._config()
        models = _original_client(cfg).models.list()
        entries = [m.model_dump() if hasattr(m, "model_dump") else dict(m) for m in models.data]
        info["modelle"] = [e.get("id") for e in entries]
        info["eintrag"] = next((e for e in entries if e.get("id") == run.model), entries[0] if entries else None)
    except Exception as e:  # noqa: BLE001
        info["fehler"] = str(e)
    llm_client._context_cache.clear()
    info["kontext"] = llm_client.context_tokens()
    return info


def nvidia_smi() -> Optional[list[dict]]:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    gpus = []
    for line in out.strip().splitlines():
        name, total, used, driver = [p.strip() for p in line.split(",")]
        gpus.append({"name": name, "speicher_gesamt": total, "speicher_belegt": used, "treiber": driver})
    return gpus
