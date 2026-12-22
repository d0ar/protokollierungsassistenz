"""
Comparison report from result files: one row per run and variant, one column per key
figure (mean ± spread over the repetitions). Speeds are the median over the repetitions,
leaving out tasks in which the server reports more than half of a prompt as cached; if a
server reports nothing about its cache, speeds come from the first repetition only. Numbers only, no text from
the session, so the report may go into the docs. No overall score.
"""

from __future__ import annotations

import html
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

CACHE_SHARE = 0.5  # more cached prompt tokens than this -> the task's times are left out


@dataclass
class Column:
    key: str
    label: str
    better: str  # "high" | "low" | ""
    unit: str = ""
    speed: bool = False  # median over repetitions without cache hits
    digits: int = 1


GROUPS: list[tuple[str, list[Column]]] = [
    ("Geschwindigkeit (Median)", [
        Column("t_tagesordnung", "Tagesordnung", "low", "s", True),
        Column("t_zuordnung", "Zuordnung", "low", "s", True),
        Column("t_zusammenfassungen", "Zusammenfassungen", "low", "s", True),
        Column("t_erster_text", "Erster Text ∅", "low", "s", True),
        Column("tokens_pro_s", "Token/s ∅", "high", "", True),
        Column("eingabe_tokens_pro_s", "Eingabe-Token/s (Server)", "high", "", True, 0),
        Column("denk_tokens", "Denk-Token", "low", "", digits=0),
        Column("aufrufe_zuordnung", "Aufrufe Zuordnung", "low", "", digits=0),
    ]),
    ("TOP-Erkennung", [
        Column("top_f1", "F1", "high", "%"),
        Column("top_fehlend", "fehlend", "low", "", digits=1),
        Column("top_zu_viel", "zu viel", "low", "", digits=1),
        Column("top_reihenfolge", "Reihenfolge", "high", "%"),
        Column("top_gremium_datum", "Gremium + Datum", "high", "%"),
    ]),
    ("TOP-Zuordnung", [
        Column("z_saetze", "Sätze richtig", "high", "%"),
        Column("z_zeit", "Redezeit richtig", "high", "%"),
        Column("z_grenze_mittel", "Grenze ∅", "low", "Sätze"),
        Column("z_grenze_max", "Grenze max", "low", "Sätze", digits=0),
        Column("z_verpasst", "Wechsel verpasst", "low", "", digits=1),
        Column("z_falsche_wechsel", "falsche Wechsel", "low", "", digits=1),
        Column("z_verfehlt", "TOPs verfehlt", "low", "", digits=1),
        Column("z_unbekannt", "unbekannte TOPs", "low", "", digits=1),
        Column("z_abschnitte", "Abschnitte", "", "", digits=0),
    ]),
    ("Zahlen und Halluzinationen", [
        Column("f_alle", "Pflichtfakten", "high", "%"),
        Column("f_zahlen", "Zahlenfakten", "high", "%"),
        Column("b_unbelegt", "unbelegte Angaben", "low", "", digits=1),
        Column("b_anteil", "Anteil unbelegt", "low", "%"),
    ]),
    ("Umfang", [
        Column("u_woerter", "Wörter gesamt", "", "", digits=0),
        Column("u_verhaeltnis", "Wörter/100 Eingabe", "", ""),
        Column("u_vorgaben", "Vorgaben eingehalten", "high", "%"),
        Column("u_abgeschnitten", "abgeschnitten", "low", "", digits=1),
    ]),
]


def _mean(xs: list[float]) -> Optional[float]:
    return sum(xs) / len(xs) if xs else None


def _calls(task: dict) -> list[dict]:
    return task.get("aufrufe") or [c for t in task.get("tops", []) for c in t["aufrufe"]]


def task_cached(task: dict) -> bool:
    """Did the server answer part of this task from its prompt cache?"""
    return any(c.get("cached_tokens") and c.get("prompt_tokens") and c["cached_tokens"] > CACHE_SHARE * c["prompt_tokens"]
               for c in _calls(task))


def cache_signal(reps: list[dict]) -> bool:
    """Does the server report cached prompt tokens at all?"""
    return any(c.get("cached_tokens") is not None for r in reps for t in r.get("aufgaben", {}).values() for c in _calls(t))


def repetition_figures(rep: dict) -> dict[str, float]:
    """Key figures of one repetition (percentages as 0–100); no times for tasks with cache hits."""
    f: dict[str, float] = {}
    tasks = rep.get("aufgaben", {})
    a = tasks.get("tagesordnung")
    if a:
        if not task_cached(a):
            f["t_tagesordnung"] = a["dauer"]
        b = a.get("bewertung")
        if b:
            f["top_f1"] = 100 * b["f1"]
            f["top_fehlend"] = b["fehlend"]
            f["top_zu_viel"] = b["zu_viel"]
            f["top_reihenfolge"] = 100.0 * b["reihenfolge_richtig"]
            f["top_gremium_datum"] = 50.0 * (b["gremium_richtig"] + b["datum_richtig"])
    z = tasks.get("zuordnung")
    if z:
        if not z.get("fehler"):
            f["aufrufe_zuordnung"] = len(z["aufrufe"])
            if not task_cached(z):
                f["t_zuordnung"] = z["dauer"]
                prompt_speed = [c["server_prompt_per_second"] for c in z["aufrufe"]
                                if c.get("server_prompt_per_second") and (c.get("prompt_tokens") or 0) >= 2000]
                if prompt_speed:
                    f["eingabe_tokens_pro_s"] = _mean(prompt_speed)
        if "abschnitte" in z:
            f["z_abschnitte"] = z["abschnitte"]
        b = z.get("bewertung")
        if b:
            f["z_saetze"] = 100 * b["satz_genauigkeit"]
            f["z_zeit"] = 100 * b["zeit_genauigkeit"]
            if b["grenze_abstand_saetze_mittel"] is not None:
                f["z_grenze_mittel"] = b["grenze_abstand_saetze_mittel"]
                f["z_grenze_max"] = b["grenze_abstand_saetze_max"]
            f["z_verpasst"] = b["wechsel_ohne_gegenstueck"]
            f["z_falsche_wechsel"] = b["falsche_wechsel"]
            f["z_verfehlt"] = b["tops_verfehlt"]
            f["z_unbekannt"] = b.get("unbekannte_tops", 0)
    s = tasks.get("zusammenfassung")
    if s and s["tops"]:
        done = [t for t in s["tops"] if t.get("bewertung")]
        if not task_cached(s):
            f["t_zusammenfassungen"] = s["dauer"]
            calls = [c for t in s["tops"] for c in t["aufrufe"]]
            first = [c["first_text"] for c in calls if c.get("first_text") is not None]
            tps = [c["tokens_pro_s"] for c in calls if c.get("tokens_pro_s")]
            if first:
                f["t_erster_text"] = _mean(first)
            if tps:
                f["tokens_pro_s"] = _mean(tps)
        if done:
            facts = [x for t in done for x in t["bewertung"]["pflichtfakten"]]
            if facts:
                f["f_alle"] = 100 * sum(x["gefunden"] for x in facts) / len(facts)
                num = [x for x in facts if x["zahl"]]
                if num:
                    f["f_zahlen"] = 100 * sum(x["gefunden"] for x in num) / len(num)
            statements = sum(t["bewertung"]["angaben"] for t in done)
            unsupported = sum(t["bewertung"]["angaben_unbelegt"] for t in done)
            f["b_unbelegt"] = unsupported
            f["b_anteil"] = 100 * unsupported / statements if statements else 0.0
            f["u_woerter"] = sum(t["bewertung"]["woerter"] for t in done)
            f["u_verhaeltnis"] = _mean([t["bewertung"]["woerter_pro_100_eingabe"] for t in done])
            f["u_vorgaben"] = 100 * sum(t["bewertung"]["vorgaben_ok"] for t in done) / len(done)
            f["u_abgeschnitten"] = sum(t["bewertung"]["abgeschnitten"] for t in done)
    reasoning = [c.get("reasoning_tokens") for task in tasks.values()
                 for c in (task.get("aufrufe") or [x for t in task.get("tops", []) for x in t["aufrufe"]])]
    if reasoning and all(r is not None for r in reasoning):
        f["denk_tokens"] = sum(reasoning)
    return f


def errors(variant: dict) -> int:
    n = 0
    for rep in variant["wiederholungen"]:
        for task in rep.get("aufgaben", {}).values():
            n += bool(task.get("fehler")) + sum(1 for t in task.get("tops", []) if t.get("fehler"))
        n += "abbruch" in rep
    return n


def rows(files: list[Path]) -> list[dict]:
    out = []
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        meta = data["meta"]
        for v in data["varianten"]:
            reps = v["wiederholungen"]
            if not reps:
                continue
            figures = [repetition_figures(r) for r in reps]
            signal = cache_signal(reps)
            cells: dict[str, tuple[Optional[float], Optional[float]]] = {}
            for _, cols in GROUPS:
                for col in cols:
                    if col.speed:
                        values = [fig[col.key] for fig in (figures if signal else figures[:1]) if col.key in fig]
                        cells[col.key] = (statistics.median(values), None) if values else (None, None)
                        continue
                    values = [fig[col.key] for fig in figures if col.key in fig]
                    if not values:
                        cells[col.key] = (None, None)
                    else:
                        spread = statistics.stdev(values) if len(values) > 1 else None
                        cells[col.key] = (sum(values) / len(values), spread)
            left_out = sum(task_cached(t) for r in reps for t in r.get("aufgaben", {}).values())
            out.append({
                "datei": path.name, "umgebung": meta["umgebung"], "modell": meta["modell"],
                "quantisierung": meta.get("quantisierung", ""), "variante": v["name"],
                "kontext": v["einstellungen"].get("kontext"), "testfall": meta.get("testfall"),
                "wiederholungen": len(reps), "commit": (meta.get("git") or {}).get("commit", "")[:7] if meta.get("git") else "",
                "datum": meta.get("beginn", "")[:10], "ohne_cache_signal": not signal, "cache_ausgelassen": left_out,
                "fehler": errors(v), "aufwaermen_s": meta.get("aufwaermen_s"),
                "zellen": cells,
            })
    return out


def _fmt(cell: tuple[Optional[float], Optional[float]], col: Column) -> str:
    mean, spread = cell
    if mean is None:
        return "–"
    text = f"{mean:.{col.digits}f}"
    if spread is not None and spread > 0:
        text += f" ± {spread:.{col.digits}f}"
    return text


def _best(rs: list[dict], col: Column) -> Optional[float]:
    values = [r["zellen"][col.key][0] for r in rs if r["zellen"][col.key][0] is not None]
    if not values or not col.better or len(values) < 2:
        return None
    return max(values) if col.better == "high" else min(values)


def _ident(r: dict) -> list[str]:
    return [r["umgebung"], r["modell"], r["quantisierung"] or "–", r["variante"], str(r["kontext"] or "–"),
            str(r["wiederholungen"])]


IDENT = ["Umgebung", "Modell", "Quant.", "Variante", "Kontext", "n"]


def markdown(rs: list[dict]) -> str:
    lines = ["# Modellvergleich", ""]
    cases = sorted({r["testfall"] for r in rs if r["testfall"]})
    lines.append(f"Testfall: {', '.join(cases)}. Mittelwert ± Streuung über die Wiederholungen; Geschwindigkeit "
                 "als Median ohne Aufgaben mit Cache-Treffer (nach einer Aufwärm-Anfrage).")
    lines.append("")
    for title, cols in GROUPS:
        lines += [f"## {title}", ""]
        head = IDENT + [f"{c.label} ({c.unit})" if c.unit else c.label for c in cols]
        lines.append("| " + " | ".join(head) + " |")
        lines.append("|" + "|".join(["---"] * len(IDENT) + ["--:"] * len(cols)) + "|")
        for r in rs:
            cells = [_fmt(r["zellen"][c.key], c) for c in cols]
            if title.startswith("Geschwindigkeit") and r["ohne_cache_signal"]:
                cells[0] += " ⚠"
            lines.append("| " + " | ".join(_ident(r) + cells) + " |")
        lines.append("")
    notes = [r for r in rs if r["ohne_cache_signal"] or r["cache_ausgelassen"] or r["fehler"]]
    if notes:
        lines.append("## Hinweise")
        lines.append("")
        for r in notes:
            what = []
            if r["ohne_cache_signal"]:
                what.append("⚠ Server meldet keinen Cache, Zeiten nur aus der 1. Wiederholung")
            if r["cache_ausgelassen"]:
                what.append(f"{r['cache_ausgelassen']} Aufgabe(n) mit Cache-Treffer bei den Zeiten ausgelassen")
            if r["fehler"]:
                what.append(f"{r['fehler']} fehlgeschlagene Aufgabe(n)")
            lines.append(f"- {r['modell']} / {r['variante']}: {'; '.join(what)}")
        lines.append("")
    lines.append("Quellen: " + ", ".join(sorted({f"{r['datei']} ({r['commit'] or 'ohne Commit'})" for r in rs})))
    return "\n".join(lines) + "\n"


_CSS = """
:root { --bg:#ffffff; --fg:#1d1d1f; --muted:#6b6b70; --line:#e3e3e6; --best:#dff3e4; --head:#f5f5f7; }
@media (prefers-color-scheme: dark) { :root { --bg:#161618; --fg:#ececef; --muted:#9a9aa1; --line:#2e2e33;
  --best:#1f3b28; --head:#202024; } }
body { background:var(--bg); color:var(--fg); font:14px/1.45 system-ui, sans-serif; margin:24px 16px; }
h1 { font-size:22px; } h2 { font-size:16px; margin-top:28px; }
p { color:var(--muted); max-width:70ch; }
.wrap { overflow-x:auto; }
table { border-collapse:collapse; font-variant-numeric:tabular-nums; }
th, td { border-bottom:1px solid var(--line); padding:5px 10px; white-space:nowrap; }
th { background:var(--head); text-align:left; font-weight:600; }
td.num { text-align:right; } td.best { background:var(--best); font-weight:600; }
"""


def html_report(rs: list[dict]) -> str:
    out = ["<!DOCTYPE html><html lang='de'><head><meta charset='utf-8'>",
           "<meta name='viewport' content='width=device-width, initial-scale=1'>",
           f"<title>Modellvergleich</title><style>{_CSS}</style></head><body><h1>Modellvergleich</h1>",
           "<p>Mittelwert ± Streuung über die Wiederholungen; Geschwindigkeit als Median ohne Aufgaben mit "
           "Cache-Treffer (nach einer Aufwärm-Anfrage). Hervorgehoben: bester Wert der Spalte. "
           "⚠ = Server meldet keinen Cache, Zeiten nur aus der 1. Wiederholung.</p>"]
    for title, cols in GROUPS:
        out.append(f"<h2>{html.escape(title)}</h2><div class='wrap'><table><tr>")
        out += [f"<th>{html.escape(h)}</th>" for h in IDENT]
        out += [f"<th>{html.escape(c.label)}{(' (' + html.escape(c.unit) + ')') if c.unit else ''}</th>" for c in cols]
        out.append("</tr>")
        best = {c.key: _best(rs, c) for c in cols}
        for r in rs:
            out.append("<tr>" + "".join(f"<td>{html.escape(x)}</td>" for x in _ident(r)))
            for i, c in enumerate(cols):
                mean = r["zellen"][c.key][0]
                cls = "num best" if best[c.key] is not None and mean is not None and abs(mean - best[c.key]) < 1e-9 else "num"
                text = _fmt(r["zellen"][c.key], c)
                if i == 0 and title.startswith("Geschwindigkeit") and r["ohne_cache_signal"]:
                    text += " ⚠"
                out.append(f"<td class='{cls}'>{html.escape(text)}</td>")
            out.append("</tr>")
        out.append("</table></div>")
    out.append("</body></html>")
    return "\n".join(out)


def build(inputs: list[Path], md_path: Optional[Path], html_path: Optional[Path],
          log: Callable[[str], None] = print) -> list[dict]:
    files: list[Path] = []
    for p in inputs:
        files += sorted(p.glob("*.json")) if p.is_dir() else [p]
    rs = rows(files)
    if md_path:
        md_path.write_text(markdown(rs), encoding="utf-8")
        log(f"Bericht: {md_path}")
    if html_path:
        html_path.write_text(html_report(rs), encoding="utf-8")
        log(f"Bericht: {html_path}")
    if not md_path and not html_path:
        log(markdown(rs))
    return rs
