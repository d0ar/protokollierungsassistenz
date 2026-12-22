"""
Modellvergleich (requirement 45): compares LLMs on the app's own pipeline.

    python -m bench einfrieren <sitzungs-id> <testfall-ordner> [--daten DATA]
    python -m bench pruefen <testfall-ordner>
    python -m bench lauf <laufdatei> --testfall <ordner> --ergebnisse <ordner> [--variante NAME ...]
    python -m bench neu-bewerten <ergebnisdatei ...> --testfall <ordner>
    python -m bench bericht <ergebnis-ordner-oder-dateien ...> [--md DATEI] [--html DATEI]

See docs/modellvergleich.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _einfrieren(args) -> int:
    from bench import freeze

    check = freeze.freeze(Path(args.daten).expanduser(), args.sitzung, Path(args.ziel).expanduser(), args.name)
    print(f"Testfall geschrieben: {args.ziel}")
    print("Abgleich der TOP-Titel mit dem Text der Einladung:")
    for c in check:
        if c["im_pdf"]:
            print(f"  ✓ TOP {c['nummer']}: {c['titel']}")
        else:
            print(f"  ✗ TOP {c['nummer']}: {c['titel']}\n      ähnlichste Stelle ({c['aehnlichkeit']:.0%}): {c['aehnlichste_stelle']}")
    return 0


def _pruefen(args) -> int:
    from bench import numbers, testcase

    tc = testcase.load(Path(args.testfall).expanduser())
    assigned = sum(1 for s in tc.sentences if s["id"] in tc.assignment)
    print(f"Testfall {tc.name}: {len(tc.sentences)} Sätze, {assigned} zugeordnet, {len(tc.tops)} TOPs, "
          f"{len(tc.required_facts)} Pflichtfakten; Gremium {tc.committee!r}, Datum {tc.date!r}")
    for top in tc.tops:
        facts = tc.facts_of(top)
        print(f"  TOP {top['number']}: {top['title']} – {len(tc.sentences_of(top['id']))} Sätze, {len(facts)} Pflichtfakten")
        source_text = " ".join(s["text"] for s in tc.sentences_of(top["id"]))
        for f in facts:
            # a required fact should be supported by the TOP's own sentences
            ok = numbers.fact_matches(f["muss"], source_text)
            print(f"    {'✓' if ok else '?'} {f.get('beschreibung', '')}  {f['muss']}")
    return 0


def _lauf(args) -> int:
    from bench import run, runfile, testcase

    rf = runfile.load(Path(args.laufdatei).expanduser())
    tc = testcase.load(Path(args.testfall).expanduser())
    # flush: with nohup the output goes to a file and would otherwise only appear at the end
    path = run.run(rf, tc, Path(args.ergebnisse).expanduser(), only_variants=args.variante or None,
                   log=lambda m: print(m, flush=True))
    print(f"Ergebnis: {path}")
    return 0


def _neu_bewerten(args) -> int:
    from bench import run, testcase

    tc = testcase.load(Path(args.testfall).expanduser())
    for p in args.ergebnisse:
        run.rescore(Path(p).expanduser(), tc)
        print(f"neu bewertet: {p}")
    return 0


def _bericht(args) -> int:
    from bench import report

    report.build([Path(p).expanduser() for p in args.eingaben],
                 Path(args.md).expanduser() if args.md else None,
                 Path(args.html).expanduser() if args.html else None)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench", description="Modellvergleich der Protokollierungsassistenz")
    sub = parser.add_subparsers(dest="befehl", required=True)

    p = sub.add_parser("einfrieren", help="Sitzung einer Installation als Testfall einfrieren (liest nur)")
    p.add_argument("sitzung", help="Sitzungs-ID")
    p.add_argument("ziel", help="Ordner des Testfalls")
    p.add_argument("--daten", default="data", help="data-Ordner der Installation (mit protokoll.db)")
    p.add_argument("--name", help="Name des Testfalls (Standard: aus dem Sitzungstitel)")
    p.set_defaults(func=_einfrieren)

    p = sub.add_parser("pruefen", help="Testfall laden und Pflichtfakten gegen das Transkript prüfen")
    p.add_argument("testfall")
    p.set_defaults(func=_pruefen)

    p = sub.add_parser("lauf", help="Alle Varianten einer Laufdatei gegen einen Testfall messen")
    p.add_argument("laufdatei")
    p.add_argument("--testfall", required=True)
    p.add_argument("--ergebnisse", required=True, help="Ordner für die Ergebnisdatei (vertraulich)")
    p.add_argument("--variante", action="append", help="nur diese Variante(n)")
    p.set_defaults(func=_lauf)

    p = sub.add_parser("neu-bewerten", help="Kennzahlen aus den gespeicherten Antworten neu berechnen")
    p.add_argument("ergebnisse", nargs="+")
    p.add_argument("--testfall", required=True)
    p.set_defaults(func=_neu_bewerten)

    p = sub.add_parser("bericht", help="Vergleichstabelle aus Ergebnisdateien")
    p.add_argument("eingaben", nargs="+")
    p.add_argument("--md")
    p.add_argument("--html")
    p.set_defaults(func=_bericht)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, KeyError, ValueError, RuntimeError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
