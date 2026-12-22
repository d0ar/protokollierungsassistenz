"""
Run file (TOML): one run = one server; variants are settings that work on that server
without a restart. Defaults are the app's values, so a variant without settings measures
exactly what the app does.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

TASKS = ("tagesordnung", "zuordnung", "zusammenfassung")
# temperatures the app uses (extract_tops.py, main.py, llm_client.stream_chat)
APP_TEMPERATURES = {"tagesordnung": 0.1, "zuordnung": 0.1, "zusammenfassung": 0.3}
APP_MAX_TOKENS = 8192

_RUN_KEYS = {"umgebung", "endpunkt", "modell", "quantisierung", "wiederholungen", "aufgaben", "nvidia_smi",
             "prompt_pro_top", "variante", "beschreibung"}
_VARIANT_KEYS = {"name", "extra_body", "kontext", "max_tokens", "temperatur"}


class RunFileError(ValueError):
    pass


@dataclass
class Variant:
    name: str
    extra_body: Optional[dict] = None
    context: Optional[int] = None  # planning context of the assignment; None = what the server reports
    max_tokens: int = APP_MAX_TOKENS
    temperatures: dict[str, float] = field(default_factory=lambda: dict(APP_TEMPERATURES))


@dataclass
class RunFile:
    path: Path
    environment: str
    endpoint: str
    model: str
    quantization: str = ""
    description: str = ""
    repetitions: int = 3
    tasks: tuple[str, ...] = TASKS
    nvidia_smi: bool = False
    prompt_per_top: Optional[Path] = None  # default: the app's prompt_llama.txt
    variants: list[Variant] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise RunFileError(msg)


def parse(text: str, path: Path = Path("<laufdatei>")) -> RunFile:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise RunFileError(f"{path}: kein gültiges TOML: {e}") from e
    unknown = set(data) - _RUN_KEYS
    _require(not unknown, f"{path}: unbekannte Schlüssel {sorted(unknown)}")
    for key in ("umgebung", "endpunkt", "modell"):
        _require(isinstance(data.get(key), str) and data[key].strip(), f"{path}: '{key}' fehlt")
    reps = data.get("wiederholungen", 3)
    _require(isinstance(reps, int) and 1 <= reps <= 20, f"{path}: 'wiederholungen' muss 1–20 sein")
    tasks = tuple(data.get("aufgaben", TASKS))
    _require(all(t in TASKS for t in tasks) and tasks, f"{path}: 'aufgaben' nur aus {TASKS}")
    prompt = data.get("prompt_pro_top")
    prompt_path = (path.parent / prompt) if prompt else None
    if prompt_path is not None:
        _require(prompt_path.exists(), f"{path}: Prompt-Datei {prompt_path} fehlt")

    variants = []
    for i, v in enumerate(data.get("variante") or [{"name": "standard"}]):
        unknown = set(v) - _VARIANT_KEYS
        _require(not unknown, f"{path}: Variante {i + 1}: unbekannte Schlüssel {sorted(unknown)}")
        name = v.get("name")
        _require(isinstance(name, str) and name.strip(), f"{path}: Variante {i + 1} braucht einen 'name'")
        temps = dict(APP_TEMPERATURES)
        t = v.get("temperatur")
        if isinstance(t, (int, float)):
            temps = {k: float(t) for k in TASKS}
        elif isinstance(t, dict):
            _require(set(t) <= set(TASKS), f"{path}: Variante {name}: 'temperatur' nur für {TASKS}")
            temps.update({k: float(x) for k, x in t.items()})
        elif t is not None:
            raise RunFileError(f"{path}: Variante {name}: 'temperatur' ist eine Zahl oder eine Tabelle je Aufgabe")
        ctx = v.get("kontext")
        _require(ctx is None or (isinstance(ctx, int) and ctx >= 1024), f"{path}: Variante {name}: 'kontext' ≥ 1024")
        extra = v.get("extra_body")
        _require(extra is None or isinstance(extra, dict), f"{path}: Variante {name}: 'extra_body' ist eine Tabelle")
        variants.append(Variant(name=name, extra_body=extra, context=ctx,
                                max_tokens=int(v.get("max_tokens", APP_MAX_TOKENS)), temperatures=temps))
    names = [v.name for v in variants]
    _require(len(names) == len(set(names)), f"{path}: Variantennamen doppelt")
    return RunFile(path=path, environment=data["umgebung"], endpoint=data["endpunkt"].rstrip("/"),
                   model=data["modell"], quantization=data.get("quantisierung", ""),
                   description=data.get("beschreibung", ""), repetitions=reps, tasks=tasks,
                   nvidia_smi=bool(data.get("nvidia_smi", False)), prompt_per_top=prompt_path,
                   variants=variants, raw=data)


def load(path: str | Path) -> RunFile:
    path = Path(path)
    return parse(path.read_text(encoding="utf-8"), path)
