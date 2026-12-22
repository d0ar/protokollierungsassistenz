"""
A run: every variant of a run file, each repeated, against one test case. Each task
calls the app's own pipeline code; inputs are the test case's correct data, so an error
in one task does not carry over into the next.

Results are written after every repetition to one JSON file (raw answers included, so
they are as confidential as the test case).
"""

from __future__ import annotations

import json
import re
import socket
import subprocess
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from bench import llm, numbers, scoring
from bench.runfile import RunFile
from bench.testcase import TestCase

import autoassign  # noqa: E402  (app modules, importable after bench.llm)
import extract_tops
import llm_client
import summarize
from llm_config import load_prompt

REPO = Path(__file__).resolve().parents[1]
PROMPT_PER_TOP_FILE = "prompt_llama.txt"  # default per-TOP prompt of "Standard" (settings_store.py)


def git_commit() -> dict:
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True,
                                check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True,
                                    check=True).stdout.strip())
        return {"commit": commit, "geaendert": dirty}
    except (OSError, subprocess.SubprocessError):
        stamp = REPO / ".bench-commit"
        return {"commit": stamp.read_text().strip() if stamp.exists() else None, "geaendert": None}


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")[:60]


def _summary_lines(tc: TestCase, top: dict) -> list[dict]:
    # like the frontend (lib/fingerprint.ts summaryInput): display name, text
    return [{"speaker": (tc.speaker_names.get(s["speaker"]) or "").strip() or s["speaker"], "text": s["text"]}
            for s in tc.sentences_of(top["id"])]


def run_agenda(tc: TestCase) -> dict:
    with llm.RECORDER.measuring("tagesordnung") as calls:
        start = time.perf_counter()
        result, error = None, None
        try:
            result = extract_tops.extract_tops_from_text(tc.invitation_text)
        except Exception as e:  # noqa: BLE001
            error = str(e)
        duration = time.perf_counter() - start
    out = {"dauer": round(duration, 2), "aufrufe": [c.as_dict() for c in calls], "fehler": error}
    if result is not None:
        out["antwort"] = result
        out["bewertung"] = scoring.score_agenda(result, tc.correct_agenda())
    return out


def run_assignment(tc: TestCase, context: int) -> dict:
    lines = autoassign.transcript_lines(tc.sentences, {})
    out: dict = {"kontext": context}
    try:
        windows = autoassign.plan_windows(lines, context, autoassign.agenda_text(tc.tops))
    except autoassign.ContextTooSmall as e:
        return {**out, "dauer": 0.0, "aufrufe": [], "fehler": str(e)}
    out["abschnitte"] = len(windows)
    with llm.RECORDER.measuring("zuordnung") as calls:
        start = time.perf_counter()
        result, error = None, None
        try:
            # as main.py: no speaker names, temperature 0.1 (a variant may override it)
            result = autoassign.auto_assign(
                tc.sentences, tc.tops, {},
                complete=lambda messages: llm_client.chat_completion_full(messages, temperature=0.1),
                context=context,
            )
        except Exception as e:  # noqa: BLE001
            error = str(e)
        duration = time.perf_counter() - start
    out.update({"dauer": round(duration, 2), "aufrufe": [c.as_dict() for c in calls], "fehler": error})
    if result is not None:
        out["antwort"] = {"zuordnung": result.assignments, "unbekannte_tops": result.unknown_tops,
                          "wechsel": [[b.sentence_id, b.top_id] for b in result.boundaries]}
        score = scoring.score_assignment(tc.sentences, tc.assignment, result.assignments, [w[0] for w in windows])
        score["unbekannte_tops"] = len(result.unknown_tops)
        out["bewertung"] = score
    return out


def run_summaries(tc: TestCase, prompt: str) -> dict:
    tops_out = []
    total = 0.0
    for top in tc.tops:
        lines = _summary_lines(tc, top)
        if not lines:
            continue  # the app refuses TOPs without sentences
        label = summarize.top_label(top["number"].strip() or None, top["title"])
        transcript_text = summarize.render_transcript(lines)
        utterances = len(transcript_text.splitlines())
        source = numbers.source_of(f"{label}\n{transcript_text}\n{tc.date or ''}")
        with llm.RECORDER.measuring("zusammenfassung") as calls:
            start = time.perf_counter()
            result, error = None, None
            try:
                result = summarize.stream_summary(prompt, label, lines, on_text=lambda _d: None)
            except Exception as e:  # noqa: BLE001
                error = str(e)
            duration = time.perf_counter() - start
        total += duration
        entry = {"top_id": top["id"], "nummer": top["number"], "dauer": round(duration, 2),
                 "aufrufe": [c.as_dict() for c in calls], "fehler": error}
        if result is not None:
            entry["antwort"] = result.summary
            entry["bewertung"] = scoring.score_summary(result.summary, result.finish_reason, transcript_text,
                                                       utterances, source, tc.facts_of(top))
        tops_out.append(entry)
    return {"dauer": round(total, 2), "tops": tops_out}


WARM_UP_SENTENCE = "Dies ist ein Satz, mit dem der Server vor der Messung aufgewärmt wird."


def warm_up() -> Optional[float]:
    """One unmeasured request of a few thousand tokens: the first request after idle is much slower."""
    cfg = llm_client._config()
    start = time.perf_counter()
    try:
        llm._original_client(cfg).chat.completions.create(
            model=cfg["model"], max_tokens=8, temperature=0.1, extra_body=cfg["extra_body"],
            messages=[{"role": "user", "content": " ".join([WARM_UP_SENTENCE] * 300) + "\nAntworte nur mit OK."}],
        )
    except Exception:  # noqa: BLE001 - the measured run reports real errors
        return None
    return round(time.perf_counter() - start, 2)


def run(runfile: RunFile, tc: TestCase, results_dir: Path,
        log: Callable[[str], None] = print, only_variants: Optional[list[str]] = None) -> Path:
    info = llm.server_info(runfile)
    if info["fehler"]:
        raise RuntimeError(f"Server nicht erreichbar oder Modell unbekannt: {info['fehler']}")
    if info["modelle"] and runfile.model not in info["modelle"]:
        raise RuntimeError(f"Modell {runfile.model!r} nicht auf dem Server, dort: {info['modelle']}")
    server_context = info["kontext"]
    variants = [v for v in runfile.variants if not only_variants or v.name in only_variants]
    for v in variants:
        if v.context and v.context > server_context:
            raise RuntimeError(f"Variante {v.name}: kontext {v.context} ist größer als der des Servers ({server_context})")
    prompt = (runfile.prompt_per_top.read_text(encoding="utf-8").strip() if runfile.prompt_per_top
              else load_prompt(PROMPT_PER_TOP_FILE))

    started = datetime.now()
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"{started:%Y-%m-%d_%H%M}_{_slug(runfile.environment)}_{_slug(runfile.model)}.json"
    data = {
        "meta": {
            "beginn": started.isoformat(timespec="seconds"),
            "rechner": socket.gethostname(),
            "git": git_commit(),
            "umgebung": runfile.environment,
            "endpunkt": runfile.endpoint,
            "modell": runfile.model,
            "quantisierung": runfile.quantization,
            "beschreibung": runfile.description,
            "server_kontext": server_context,
            "server_eintrag": info["eintrag"],
            "gpu": llm.nvidia_smi() if runfile.nvidia_smi else None,
            "testfall": tc.name,
            "laufdatei": runfile.raw,
            "prompt_pro_top": str(runfile.prompt_per_top) if runfile.prompt_per_top else PROMPT_PER_TOP_FILE,
        },
        "varianten": [],
    }

    def save() -> None:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    if variants:
        llm.configure(runfile, variants[0])
        data["meta"]["aufwaermen_s"] = warm_up()
        log(f"Aufwärmen: {data['meta']['aufwaermen_s']} s")

    for variant in variants:
        llm.configure(runfile, variant)
        v_out = {"name": variant.name, "einstellungen": {
            "extra_body": variant.extra_body, "kontext": variant.context or server_context,
            "max_tokens": variant.max_tokens, "temperatur": variant.temperatures}, "wiederholungen": []}
        data["varianten"].append(v_out)
        for rep in range(1, runfile.repetitions + 1):
            log(f"{variant.name}: Wiederholung {rep}/{runfile.repetitions}")
            r_out: dict = {"nr": rep, "aufgaben": {}}
            v_out["wiederholungen"].append(r_out)
            try:
                if "tagesordnung" in runfile.tasks:
                    r_out["aufgaben"]["tagesordnung"] = a = run_agenda(tc)
                    log(f"  Tagesordnung: {a['dauer']:.1f} s, F1 {a.get('bewertung', {}).get('f1', '–')}"
                        + (f", Fehler: {a['fehler']}" if a["fehler"] else ""))
                if "zuordnung" in runfile.tasks:
                    r_out["aufgaben"]["zuordnung"] = z = run_assignment(tc, variant.context or server_context)
                    log(f"  Zuordnung: {z['dauer']:.1f} s, {z.get('abschnitte', '–')} Abschnitt(e), "
                        f"Sätze richtig {z.get('bewertung', {}).get('satz_genauigkeit', '–')}"
                        + (f", Fehler: {z['fehler']}" if z["fehler"] else ""))
                if "zusammenfassung" in runfile.tasks:
                    r_out["aufgaben"]["zusammenfassung"] = s = run_summaries(tc, prompt)
                    failed = sum(1 for t in s["tops"] if t["fehler"])
                    log(f"  Zusammenfassungen: {s['dauer']:.1f} s für {len(s['tops'])} TOPs"
                        + (f", {failed} fehlgeschlagen" if failed else ""))
            except Exception:  # noqa: BLE001 - keep what was measured
                r_out["abbruch"] = traceback.format_exc()
                save()
                raise
            save()
    data["meta"]["ende"] = datetime.now().isoformat(timespec="seconds")
    save()
    return path


def rescore(result_path: Path, tc: TestCase) -> None:
    """Recompute all scores of a result file from its stored answers (e.g. after editing the required facts)."""
    data = json.loads(result_path.read_text(encoding="utf-8"))
    tops = {t["id"]: t for t in tc.tops}
    windows_cache: dict[int, list[int]] = {}
    for variant in data["varianten"]:
        for rep in variant["wiederholungen"]:
            tasks = rep.get("aufgaben", {})
            a = tasks.get("tagesordnung")
            if a and a.get("antwort"):
                a["bewertung"] = scoring.score_agenda(a["antwort"], tc.correct_agenda())
            z = tasks.get("zuordnung")
            if z and z.get("antwort"):
                ctx = z["kontext"]
                if ctx not in windows_cache:
                    lines = autoassign.transcript_lines(tc.sentences, {})
                    windows_cache[ctx] = [w[0] for w in autoassign.plan_windows(lines, ctx, autoassign.agenda_text(tc.tops))]
                score = scoring.score_assignment(tc.sentences, tc.assignment, z["antwort"]["zuordnung"], windows_cache[ctx])
                score["unbekannte_tops"] = len(z["antwort"]["unbekannte_tops"])
                z["bewertung"] = score
            s = tasks.get("zusammenfassung")
            for entry in (s or {}).get("tops", []):
                top = tops.get(entry["top_id"])
                if top is None or entry.get("antwort") is None:
                    continue
                lines = _summary_lines(tc, top)
                label = summarize.top_label(top["number"].strip() or None, top["title"])
                transcript_text = summarize.render_transcript(lines)
                source = numbers.source_of(f"{label}\n{transcript_text}\n{tc.date or ''}")
                finish = entry["aufrufe"][-1].get("finish_reason") if entry["aufrufe"] else None
                entry["bewertung"] = scoring.score_summary(entry["antwort"], finish, transcript_text,
                                                           len(transcript_text.splitlines()), source, tc.facts_of(top))
    data["meta"]["neu_bewertet"] = datetime.now().isoformat(timespec="seconds")
    result_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
