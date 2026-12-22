# Modellvergleich

Eine kleine Testsuite (`bench/`), die Sprachmodelle gleichartig auf den drei LLM-Aufgaben der App misst:
Tagesordnung lesen, Sätze den TOPs zuordnen, Zusammenfassungen schreiben. Sie ruft dafür den Code und die Prompts
der App auf und tauscht nur Endpunkt, Modell und Parameter (ADR-0014). So lassen sich Modelle, Quantisierungen,
Parameter, Kontextgrößen und Server vergleichen.

## Begriffe

| Begriff | Bedeutung |
|---|---|
| **Testfall** | Eingefrorene Sitzung: Einladungstext, Sätze (mit Korrekturen), Sprechernamen, richtige Tagesordnung, richtige Zuordnung, Pflichtfakten. Ein Ordner. |
| **Laufdatei** | TOML-Datei zu **einem** laufenden Server: Endpunkt, Modell, Beschriftung, Wiederholungen, Varianten. |
| **Variante** | Einstellungen, die auf demselben Server ohne Neustart gehen: `extra_body` (z. B. Denken an/aus), `kontext`, `max_tokens`, `temperatur`. |
| **Lauf** | Alle Varianten einer Laufdatei, jede mehrfach wiederholt, gegen einen Testfall. Ergebnis: eine JSON-Datei. |
| **Pflichtfakt** | Aussage, die in der Zusammenfassung eines TOP stehen muss (z. B. „Wertgrenze 500.000 Euro“). |
| **Unbelegte Angabe** | Zahl, Datum oder Personenname in einer Zusammenfassung, der in den Sätzen des TOP nicht vorkommt. Wahrscheinlich halluziniert. |

## Einrichten

Python ≥ 3.11 und Netzzugang zum Endpunkt; die Suite muss nicht auf dem Rechner mit dem Modell laufen.

```bash
python3 -m venv .venv            # ohne python3-venv: uv venv .venv
.venv/bin/pip install -r bench/requirements.txt
.venv/bin/python -m pytest -q bench/tests      # ohne Server, mit dem ausgedachten Testfall
```

Auf dem Testrechner liegt alles unter `~/workspace/pa-bench/`: `repo/` (Kopie von `bench/` und `app/backend/`),
`.venv/`, `bin/uv`, `testfaelle/`, `laeufe/`, `ergebnisse/`. Testfälle und Ergebnisse sind vertraulich
(`chmod go-rwx`) und gehören nicht ins Repo.

## Testfall einfrieren

Auf dem Rechner mit der Installation, liest die Datenbank nur (`mode=ro`):

```bash
python -m bench einfrieren <sitzungs-id> ~/workspace/pa-bench/testfaelle/<name> \
    --daten ~/workspace/protokollierungsassistenz/data --name <name>
```

Übernommen werden die Sätze mit den Korrekturen des Arbeitsstands (gelöschte fallen weg, wie in der App), die
Sprechernamen, die aktiven TOPs, die Zuordnung, Gremium und Datum. Der Text der Einladung wird einmal mit der
PDF-Extraktion der App gelesen und gespeichert. Danach zeigt der Befehl für jeden TOP, ob sein Titel wörtlich im
Text der Einladung steht, sonst die ähnlichste Stelle. So fällt auf, wenn ein Titel in der App umformuliert wurde,
bevor er zur richtigen Antwort wird.

Die richtigen Antworten sind so gut wie die Sitzung, aus der sie kommen: Tagesordnung und Zuordnung sollten von
Hand geprüft sein.

### Pflichtfakten

`pflichtfakten.toml` im Ordner des Testfalls, von Hand geschrieben:

```toml
[[fakt]]
top = "4"                                        # TOP-Nummer wie in der Tagesordnung
beschreibung = "Wertgrenze für Klagen 500.000 Euro"
muss = ["500.000", "Klage"]                      # jeder Eintrag muss passen
```

- Jeder Eintrag in `muss` muss in der Zusammenfassung vorkommen; Alternativen mit `|` trennen
  (`"einstimmig | 7 | sieben"`).
- Zahlen werden normalisiert: `500.000` = `500000`, `1,2 Millionen` = `1.200.000`, `zwölf` = `12`,
  `27. Januar` = `27.01.` = `am siebenundzwanzigsten Januar`.
- Andere Wörter (ab 3 Buchstaben) werden als Teilwort ohne Groß-/Kleinschreibung gesucht: `Klage` passt auch zu
  `Klageerhebung`. Kurze Wortstämme machen einen Fakt nachsichtiger.
- Ein Fakt mit Zahl oder Datum zählt zusätzlich zu den **Zahlenfakten**.

`python -m bench pruefen <testfall>` zeigt je TOP die Zahl der Sätze und ob jeder Pflichtfakt in den Sätzen des TOP
belegt ist. Ein `?` heißt: so steht es nicht im Transkript; der Fakt ist dann vielleicht zu wörtlich formuliert.

## Laufdatei

Beispiel: `bench/laeufe/beispiel.toml`.

```toml
umgebung       = "5090/strata"                 # frei wählbar
endpunkt       = "http://<host>:8080/v1"
modell         = "qwen3.8-flash-next-iq3_s"    # wie /v1/models ihn listet
quantisierung  = "IQ3_S"                       # nur Beschriftung
wiederholungen = 3
nvidia_smi     = true                          # GPU des Rechners festhalten, auf dem die Suite läuft

[[variante]]
name = "denken-aus"
extra_body = { chat_template_kwargs = { enable_thinking = false } }

[[variante]]
name = "denken-aus-16k"
extra_body = { chat_template_kwargs = { enable_thinking = false } }
kontext = 16384
```

| Schlüssel | Bedeutung | Standard |
|---|---|---|
| `aufgaben` | Teilmenge von `["tagesordnung", "zuordnung", "zusammenfassung"]` | alle |
| `prompt_pro_top` | eigener Prompt pro TOP (Datei, relativ zur Laufdatei) | `prompt_llama.txt` der App („Standard“) |
| Variante `extra_body` | wird in jede Anfrage übernommen, wie `LLM_EXTRA_BODY` | – |
| Variante `kontext` | Kontext, mit dem die Zuordnung ihre Abschnitte plant (höchstens der des Servers) | was der Server meldet |
| Variante `max_tokens` | wie `LLM_MAX_TOKENS` | 8192 |
| Variante `temperatur` | Zahl für alle Aufgaben oder `{ zusammenfassung = 0.7 }` | 0,1 / 0,1 / 0,3 wie in der App |

Der Schlüssel des Endpunkts kommt aus der Umgebungsvariable `LLM_API_KEY`, nie aus der Laufdatei. Der
**Kontext des Servers** wird beim Start des Servers festgelegt; die Suite liest ihn aus `/v1/models` und hält ihn
fest. Mit `kontext` lässt sich auf demselben Server messen, wie gut die Zuordnung in Abschnitten arbeitet, wie auf
einem Rechner mit weniger Kontext.

## Lauf

```bash
set -a; . ~/.config/protokollierungsassistenz/secrets.env; set +a      # LLM_API_KEY
python -m bench lauf ~/workspace/pa-bench/laeufe/strata-qwen.toml \
    --testfall ~/workspace/pa-bench/testfaelle/<name> \
    --ergebnisse ~/workspace/pa-bench/ergebnisse [--variante denken-aus]
```

Vor dem ersten Aufruf schickt die Suite eine kurze, nicht gemessene Aufwärm-Anfrage (die erste Anfrage nach einer
Pause war auf dem Testrechner dreimal so langsam). Pro Variante und Wiederholung laufen die drei Aufgaben nacheinander, die Zusammenfassungen TOP für TOP (nicht
parallel wie in der App mit `LLM_CONCURRENCY`). Die Ergebnisdatei wird nach jeder Wiederholung geschrieben und
enthält Metadaten (Commit, Server, Kontext, GPU), alle Messwerte jedes Aufrufs, alle Antworten und alle Kennzahlen.
Ein Lauf mit qwen3.8-flash-next auf der RTX 5090 dauert ohne Denken rund 1 Minute pro Wiederholung.

Wurden Pflichtfakten oder richtige Antworten nachträglich geändert, berechnet
`python -m bench neu-bewerten <ergebnisdatei> --testfall <ordner>` alle Kennzahlen aus den gespeicherten Antworten
neu, ohne das Modell noch einmal zu fragen.

## Bericht

```bash
python -m bench bericht ~/workspace/pa-bench/ergebnisse --md bericht.md --html bericht.html
```

Eine Zeile pro Lauf und Variante, Mittelwert ± Streuung über die Wiederholungen. Der Bericht enthält nur Zahlen,
keine Texte aus der Sitzung, und darf in die Doku. Es gibt keine Gesamtnote.

## Kennzahlen

**Geschwindigkeit** (Median über die Wiederholungen): Server wie Strata, llama.cpp und Ollama merken sich zuletzt
verarbeitete Eingaben; eine Aufgabe, bei der der Server mehr als die Hälfte einer Eingabe als zwischengespeichert
meldet (`cached_tokens`), zählt bei den Zeiten nicht mit (der Bericht nennt, wie viele ausgelassen wurden). Meldet
ein Server nichts zu seinem Cache, kommen die Zeiten nur aus der 1. Wiederholung (⚠ im Bericht).

- Wartezeit je Aufgabe in Sekunden: Tagesordnung, Zuordnung (alle Aufrufe), Zusammenfassungen (alle TOPs zusammen)
- Zeit bis zum ersten sichtbaren Text der Zusammenfassungen, Token pro Sekunde beim Erzeugen, Verarbeitung der
  Eingabe in Token pro Sekunde laut Server (bei der Zuordnung; Strata und Server auf Basis von llama.cpp melden sie)
- ohne Median, weil keine Zeiten: Denk-Token, Aufrufe der Zuordnung (mehr als einer: Abschnitte oder abgeschnittene
  Antworten)
- Strata ignoriert `cache_prompt = false`; die Zusammenfassungen zwischen zwei Zuordnungen verdrängen das Transkript
  aber ohnehin aus dem Cache.

**TOP-Erkennung:** Erkannte TOPs werden den richtigen über die normalisierte Nummer (`3a` = `TOP 3 a`) zugeordnet,
sonst über den ähnlichsten Titel. Ein TOP ist richtig, wenn Nummer **und** Titel stimmen (Titel ab 90 % Ähnlichkeit,
Groß-/Kleinschreibung, Leerzeichen und Satzzeichen egal). F1 aus Genauigkeit und Vollständigkeit; dazu fehlend, zu
viel, Reihenfolge, Gremium und Datum. Das Gremium ist richtig, wenn der richtige Name als ganze Wörter im erkannten
steht („Präsidium“ in „Präsidium des Landkreises …“, aber nicht „Ausschuss“ in „Bauausschuss“).

**TOP-Zuordnung:** Anteil richtiger Sätze nach Anzahl und nach Redezeit („kein TOP“ ist eine eigene Antwort);
Abstand der erkannten zu den richtigen TOP-Wechseln (Mittel und Maximum, in Sätzen und Sekunden); verpasste Wechsel
(zu einem richtigen Wechsel in einen TOP gibt es keinen erkannten in denselben TOP; Wechsel in „kein TOP“ zählen
hier nicht); falsche Wechsel
(mehr als 5 Sätze von jedem richtigen Wechsel entfernt); TOPs verfehlt (weniger als die Hälfte ihrer Sätze
richtig); unbekannte TOP-Nummern; bei mehreren Abschnitten die Fehler in den ersten 10 Sätzen nach jedem
Abschnittsbeginn.

**Zahlen und Halluzinationen:** Anteil gefundener Pflichtfakten, davon getrennt die Zahlenfakten; unbelegte Angaben
(Zahlen, Daten, Beträge, Personennamen nach „Herr/Frau/Dr.“, die in den Sätzen des TOP, seinem Titel und dem
Sitzungsdatum nicht vorkommen). Jahreszahlen dürfen in der Quelle so stehen, wie sie gesprochen werden: eine
zweistellige Zahl nach „für“, „im“, „Jahr“, „Haushalt“, „seit“ usw. belegt 20xx, ebenso eine zweite, die mit „und“,
„bis“, „/“ angehängt ist („für 24 und 25“ belegt 2024 und 2025). Inhaltliche Halluzinationen ohne Zahl oder Namen erkennt die Suite nicht; ein
LLM als Gutachter (lokal, wegen der Vertraulichkeit) wäre der nächste Schritt, falls das nötig wird.

**Umfang:** Zeichen, Wörter und Wörter pro 100 Wörter Eingabe (ohne Wertung); Vorgaben des Prompts eingehalten
(Zahl der Absätze nach Zahl der Äußerungen, kein Markdown, keine Einleitung wie „Zusammenfassung:“); abgeschnittene
Antworten (`finish_reason = length`).
