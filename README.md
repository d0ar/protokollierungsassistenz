# Protokollierungsassistenz

Automatische Transkription und Protokollerstellung aus Audioaufnahmen von deutschen Kommunalsitzungen.

**Sitzung anlegen** (Aufnahme oder Live-Aufnahme im Browser, optional Einladung als PDF) → **Transkription** mit
Sprechertrennung auf der GPU → **automatische Zuordnung** der Sätze zu den Tagesordnungspunkten →
**Protokoll** mit KI-Zusammenfassung pro TOP → **Export** als Word, Markdown, Text und Audio pro TOP.
Alles läuft auf dem eigenen Server, mit Anmeldung und Gruppen. Mehr: [Funktionen](docs/funktionen.md).

## Deployment

Die Anwendung besteht aus zwei Docker-Containern (Frontend und Backend). Sie braucht:

- einen **Linux-Server mit NVIDIA-Grafikkarte** (Treiber ≥ 570, NVIDIA Container Toolkit, Docker Compose ≥ 2.24);
  ohne Grafikkarte geht es mit dem CPU-Image, aber deutlich langsamer,
- einen **OpenAI-kompatiblen Endpunkt mit einem Sprachmodell** (siehe [unten](#sprachmodell)),
- einen **Reverse-Proxy mit Zertifikat** davor: Anmeldung und Live-Aufnahme gehen nur über https.

| Weg | Geeignet für | Anleitung |
|---|---|---|
| **A. Fertige Images aus einer eigenen Registry** | Server im Betrieb (empfohlen) | [deploy/ANLEITUNG.md](deploy/ANLEITUNG.md) |
| **B. Docker Compose aus dem Quellcode** | Server, eigene Anpassungen | [Installation → B](docs/installation.md#b-docker-compose-aus-dem-quellcode) |
| **C. Setup-Skript** | einzelner PC mit Docker Desktop, zum Ausprobieren | [Installation → C](docs/installation.md#c-setup-skript-einzelner-pc-mit-docker-desktop) |

Kurzfassung für Weg B auf einem GPU-Server (das Hugging-Face-Konto muss die Bedingungen von
`pyannote/speaker-diarization-3.1` und `pyannote/segmentation-3.0` akzeptiert haben):

```bash
git clone <url-dieses-repositorys> protokollierungsassistenz && cd protokollierungsassistenz
cp .env.example .env    # LLM_BASE_URL, LLM_MODEL, LLM_EXTRA_BODY, PUID/PGID, TRUSTED_PROXY und
                        # COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml eintragen
mkdir -p ~/.config/protokollierungsassistenz
( umask 077; printf 'HF_TOKEN=%s\nLLM_API_KEY=%s\n' 'hf_…' '' > ~/.config/protokollierungsassistenz/secrets.env )
set -a; . ~/.config/protokollierungsassistenz/secrets.env; set +a   # vor jedem "up"
mkdir -p data && docker compose up -d --build                        # beim ersten Mal 15–40 Minuten
docker compose exec backend python -m auth admin <windows-anmeldename> --name "Vorname Nachname"
```

Dann den Reverse-Proxy auf Port 3000 einrichten ([Beispiele für nginx und Caddy](docs/installation.md#https-und-reverse-proxy)),
sich mit dem ausgegebenen Einmalpasswort anmelden und unter „Verwaltung“ Gruppen und Konten anlegen. Neue Version:
`git pull`, Secrets laden, `docker compose up -d --build`; die Daten in `./data` bleiben erhalten.

## Sprachmodell

**Empfehlung: qwen3.8-flash-next** mit abgeschaltetem Denkmodus. Damit läuft der Testrechner (Strata auf einer
RTX 5090, Quantisierung IQ3_S, 128 k Kontext, rund 20 GB Grafikspeicher neben der Transkription); es liefert gute
deutsche Zusammenfassungen, und ohne Denkmodus erscheint der erste Text nach etwa 2 statt 27 Sekunden.

```bash
LLM_BASE_URL=http://<llm-server>:8080/v1
LLM_MODEL=qwen3.8-flash-next-iq3_s       # Name so, wie ihn /v1/models des Servers listet
LLM_EXTRA_BODY='{"chat_template_kwargs": {"enable_thinking": false}}'
```

Andere Modelle gehen auch (jeder OpenAI-kompatible Server: Strata, vLLM, Ollama …); worauf es ankommt und die
Messungen: [Sprachmodell](docs/sprachmodell.md).

## Dokumentation

| Thema | Inhalt |
|---|---|
| [Funktionen](docs/funktionen.md) | Ablauf, Zuordnen, Transkript und Sprecher, Protokoll, Live-Aufnahme, Gruppen und Verwaltung |
| [Installation](docs/installation.md) | Systemanforderungen, die Wege A–C, https und Reverse-Proxy, Release in eine Registry, Fehlerbehebung |
| [Betrieb](docs/betrieb.md) | Daten und Datensicherung, Update, Konten und Notfallzugang, Sicherheit, Corporate Design, Grafikkarte, alle Einstellungen |
| [Sprachmodell](docs/sprachmodell.md) | Empfehlung, Anforderungen an andere Modelle, Denkmodus, LLM-Einstellungen |
| [Modellvergleich](docs/modellvergleich.md) | Testsuite `bench/`: Sprachmodelle gleichartig messen (Geschwindigkeit, TOP-Erkennung, Zuordnung, Zahlen, Umfang, Halluzinationen) |
| [Entwicklung](docs/entwicklung.md) | Projektstruktur, Tests, Entwicklungsumgebung, API-Endpunkte, Technik |
| [deploy/ANLEITUNG.md](deploy/ANLEITUNG.md) | Schritt für Schritt für Weg A (liegt dem Startpaket bei) |
| [Datenschutz](docs/datenschutz/) | Entwürfe: Berechtigungskonzept, DSFA, IT-Sicherheitskonzept, Löschkonzept |
| [Entscheidungen](docs/adr/) · [Fachbegriffe](CONTEXT.md) | Architekturentscheidungen (ADRs) und Glossar |

## Datenschutz

Alle Daten bleiben auf dem eigenen Server (`./data`, Datenbank plus Aufnahmen). An den LLM-Endpunkt geht nur Text
(Einladung, Transkript, Prompts); er gehört deshalb ebenfalls auf einen eigenen Server. Es gibt keine Telemetrie.
`./data` und Backups gehören auf einen **verschlüsselten Datenträger**. **Sprecherprofile** sind biometrische
Daten (Art. 9 DSGVO); sie entstehen nur ausdrücklich, und die rechtliche Grundlage liegt beim Betreiber. Details:
[Betrieb](docs/betrieb.md) und [docs/datenschutz/](docs/datenschutz/).

## Fehler melden und Feedback

Fehler und Funktionswünsche bitte als **Issue** in diesem Repository ([Link](../../issues)): Betriebssystem, was Sie
tun wollten, was passiert ist (Fehlermeldung, wenn möglich ein Screenshot) und wie es sich nachstellen lässt – bzw.
welche Funktion Sie sich wünschen und wobei sie helfen würde.

## Förderung

<a href="http://hpi.de/kisz">
  <img src="app/frontend/public/logos/logo_bmftr_de.png" alt="BMFTR-Logo" width="170">
</a>

Das [KI-Servicezentrum Berlin-Brandenburg](http://hpi.de/kisz) wird vom [Bundesministerium für Forschung, Technologie und Raumfahrt](https://www.bmbf.de/) unter dem Förderkennzeichen 16IS22092 gefördert.
