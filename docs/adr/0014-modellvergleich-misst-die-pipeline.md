# ADR-0014: Der Modellvergleich misst die Pipeline der App, Testdaten bleiben außerhalb des Repos

Status: angenommen (2026-12-22)

## Kontext

Die App hängt bei drei Aufgaben an einem externen Sprachmodell: Tagesordnung aus der Einladung lesen, Sätze den
TOPs zuordnen, Zusammenfassungen schreiben (docs/sprachmodell.md). Modelle, Quantisierungen, Parameter, Kontextgrößen
und Server wurden bisher von Hand verglichen: eine Sitzung hochladen, Ergebnisse ansehen. Das ist nicht
wiederholbar, nicht gleichartig und misst nichts. Anforderung 45 verlangt eine kleine Testsuite mit Kennzahlen zu
Geschwindigkeit, TOP-Erkennung, TOP-Zuordnung, Zahlen, Umfang und Halluzinationen.

Zwei Fragen waren zu entscheiden: Was genau gemessen wird (die App oder Modelle allgemein), und wo Suite und
Testdaten liegen (dieses öffentliche Repo, ein eigenes Repo, außerhalb).

## Entscheidung

- **Gemessen wird die Pipeline der App**, nicht ein eigener Satz Prompts: Die Suite (`bench/`) ruft
  `extract_tops.extract_tops_from_text`, `autoassign.auto_assign` und `summarize.stream_summary` mit den Prompts der
  App auf und tauscht nur Endpunkt, Modell und Parameter, über dieselben Umgebungsvariablen wie im Betrieb. Den
  LLM-Client der App umhüllt sie zum Messen (`llm_client._client`); der App-Code bleibt unverändert. Jede Ergebnisdatei
  hält den Git-Commit fest.
- **Jede Aufgabe für sich:** Die Zuordnung bekommt die richtige Tagesordnung, die Zusammenfassungen die richtige
  Zuordnung. Fehler einer Aufgabe setzen sich nicht in die nächste fort.
- **Die Suite liegt in diesem Repo** (`bench/`), mit eigenen, kleinen Abhängigkeiten (`openai`, `pdfplumber`,
  Python ≥ 3.11), ohne den ML-Stack des Backends. Sie spricht nur Endpunkte an und startet oder wechselt keine
  Server.
- **Echte Testfälle und Ergebnisse bleiben außerhalb des Repos**, auf dem Rechner, auf dem sie entstehen (auf dem
  Testrechner unter `~/workspace/pa-bench/`, Dateirechte nur für den Besitzer). Ein Testfall ist eine eingefrorene
  Sitzung (Transkript mit Korrekturen, Einladungstext, richtige Tagesordnung und Zuordnung, Pflichtfakten);
  Ergebnisdateien enthalten die Antworten des Modells. Beides ist so vertraulich wie die Sitzung. Im Repo liegt nur
  ein ausgedachter Testfall mit Musternamen (`bench/testfaelle/beispiel/`), mit dem die Tests ohne Server laufen.
- **Der Vergleichsbericht enthält nur Zahlen** und darf in die Doku. Es gibt keine Gesamtnote; Zielkonflikte
  (schneller gegen genauer) bleiben sichtbar.

## Verworfene Alternativen

- **Eigene, von der App unabhängige Prompts und Aufgaben:** nützlich für andere Projekte, beantwortet aber nicht die
  Frage „Welches Modell stellen wir ein?“. Eine zweite Kopie der Prompts läuft auseinander, und die Fensterplanung
  der Zuordnung (abhängig von der Kontextgröße) ließe sich nicht realistisch messen.
- **Eigenes Repository:** müsste die App als Submodul oder festen Stand einbinden und bei jeder Prompt-Änderung
  nachgezogen werden, also genau das Auseinanderlaufen, das die erste Entscheidung vermeidet. Der Vorteil, ein
  privates Repo dürfte echte Testfälle enthalten, zählt nicht: Transkripte von Gremiensitzungen gehören nach dem
  Löschkonzept ohnehin nicht in Git.
- **Server aus der Suite starten** (`docker compose up` je Modell): viel Aufwand, von Host zu Host verschieden.
  Modelle werden weiter von Hand gestartet; die Suite hält fest, was der Server meldet (`/v1/models`) und auf Wunsch
  `nvidia-smi`.

## Folgen

- Wer einen Prompt, die Fensterplanung oder den Parser ändert, kann im selben Stand nachmessen.
- Die Genauigkeit hängt an der Qualität der richtigen Antworten. Tagesordnung und Zuordnung der ersten echten Testsitzung wurden
  so übernommen, wie sie geprüft vorlagen; sie stammen ursprünglich aus qwen3.8-flash-next. Ein Modell, das an
  einzelnen Stellen besser liegt als diese Vorlage, wird dort als falsch gezählt.
- Testfälle müssen gepflegt werden: Ändert sich das Format des Arbeitsstands, muss `bench einfrieren` folgen.
