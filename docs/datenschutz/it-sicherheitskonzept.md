# IT-Sicherheitskonzept mit technischen und organisatorischen Maßnahmen

Stand: 2026-12-12 · Entwurf auf Grundlage der Anwendung bis Anforderung 34

Das Konzept beschreibt den Aufbau der Protokollierungsassistenz, den Schutzbedarf und die Maßnahmen nach Art. 32
DSGVO. Es ist an die Vorgehensweise des BSI IT-Grundschutzes (Standard 200-2) angelehnt, ersetzt aber keine
vollständige Modellierung im Informationssicherheits-Managementsystem des Betreibers. Felder in `[eckigen Klammern]`
füllt der Betreiber aus.

Zugehörige Unterlagen: [Berechtigungskonzept](berechtigungskonzept.md),
[Datenschutz-Folgenabschätzung](dsfa.md), [Löschkonzept](loeschkonzept.md). Technische Entscheidungen:
[`docs/adr/`](../adr/).

| | |
|---|---|
| Betreiber | `[Behörde]` |
| IT-Sicherheitsbeauftragte(r) | `[Name]` |
| Serverbetrieb | `[Stelle, Ansprechpartner]` |
| Freigabe | `[Datum, Name]` |

## 1. Systemübersicht

### 1.1 Komponenten

| Komponente | Technik | Standort | Aufgabe |
|---|---|---|---|
| Arbeitsplatz | aktueller Chrome oder Edge (Firefox, Safari mit Einschränkungen) | Dienst-PC, ggf. über VPN | Oberfläche, Aufnahme im Browser |
| Reverse-Proxy | `[Produkt]`, von der IT betrieben | `[Server]` | https, Zertifikat, Weiterleitung an Port 3000 |
| Frontend-Container | nginx mit der gebauten Oberfläche | Anwendungsserver | statische Dateien, leitet `/api/` an das Backend weiter; prüft selbst nichts |
| Backend-Container | Python (FastAPI), WhisperX, pyannote | Anwendungsserver mit NVIDIA-GPU | Anmeldung, Rechteprüfung, Speicherung, Transkription, Jobs |
| Datenablage | Dateien unter `./data` (JSON, MP3, PDF) | Anwendungsserver | alle Inhalte, Konten, Änderungsprotokoll |
| LLM-Endpunkt | OpenAI-kompatibler Server (vLLM, Ollama, …) | `[eigener Server / Dienstleister]` | Tagesordnung auslesen, Zuordnung vorschlagen, Zusammenfassen |
| Image-Registry | `[interne Registry]` | `[Server]` | fertige Images für die Installation (README, „Release“) |

### 1.2 Netz und Kommunikationsbeziehungen

```
[Dienst-PC] ──https──► [Reverse-Proxy] ──http──► :3000 [Frontend] ──http (Docker-Netz)──► [Backend :8010]
                                                                                              │
                                                     [LLM-Endpunkt] ◄──http(s), API-Schlüssel─┘
```

| Von | Nach | Protokoll | Inhalt |
|---|---|---|---|
| Browser | Reverse-Proxy | https | alles |
| Reverse-Proxy | Frontend, Port 3000 | http im Servernetz `[oder https]` | alles |
| Frontend | Backend, Port 8010 | http, nur im Docker-Netz, Port nicht veröffentlicht | alles |
| Backend | LLM-Endpunkt | wie in `LLM_BASE_URL` angegeben (http oder https) | Texte, siehe DSFA 2.4 |
| Image-Bau (einmalig, nicht im Betrieb) | Hugging Face | https | Download der Modelle mit `HF_TOKEN` |

Im Betrieb braucht der Anwendungsserver keine Verbindung ins Internet.

## 2. Schutzbedarfsfeststellung

Kategorien nach BSI-Standard 200-2: normal, hoch, sehr hoch. Vorschlag, vom Betreiber zu bestätigen.

| Objekt | Vertraulichkeit | Integrität | Verfügbarkeit | Begründung |
|---|---|---|---|---|
| Ton, Transkript, Entwürfe | hoch | hoch | normal | nichtöffentliche Sitzungsteile; falsche Inhalte im Protokoll mit Außenwirkung; bei Ausfall bleibt die Mitschrift von Hand, die Aufnahme muss aber bis zur fertigen Niederschrift erhalten bleiben |
| Sprecherprofile | sehr hoch | normal | normal | biometrische Daten (Art. 9) |
| Konten, Anmeldungen | hoch | hoch | normal | Zugang zu allen Inhalten |
| Änderungsprotokoll | hoch | hoch | normal | Beschäftigtendaten; Nachweisfunktion |
| Anwendungsserver | hoch | hoch | normal | Maximumprinzip über die gespeicherten Daten |
| LLM-Endpunkt | hoch | normal | normal | erhält Inhalte; Ausfall verhindert nur die Entwürfe |
| Reverse-Proxy | hoch | hoch | normal | Transportverschlüsselung |

**Ergebnis:** Vertraulichkeit **hoch** (Sprecherprofile **sehr hoch**), Integrität **hoch**, Verfügbarkeit
**normal**.

## 3. Bausteine (IT-Grundschutz-Kompendium)

Für die Modellierung beim Betreiber kommen insbesondere in Frage: ISMS.1, ORP.4 (Identitäts- und
Berechtigungsmanagement), CON.1 (Kryptokonzept), CON.2 (Datenschutz), CON.3 (Datensicherung), CON.6 (Löschen und
Vernichten), OPS.1.1.3 (Patch- und Änderungsmanagement), OPS.1.1.5 (Protokollierung), APP.3.1 (Webanwendungen),
APP.3.2 (Webserver), SYS.1.1 und SYS.1.3 (Server unter Linux), SYS.1.6 (Containerisierung), NET.1.1
(Netzarchitektur), DER.2.1 (Behandlung von Sicherheitsvorfällen).

## 4. Technische und organisatorische Maßnahmen (Art. 32 DSGVO)

Stand: **umgesetzt** (in der Anwendung vorhanden), **Betreiber** (vom Betreiber einzurichten oder zu regeln; Stand
eintragen), **offen** (Änderung an der Anwendung empfohlen).

### 4.1 Zugangs- und Zugriffskontrolle (Vertraulichkeit)

| Nr. | Maßnahme | Stand |
|---|---|---|
| Z1 | Persönliche Konten; Passwort mindestens 8 Zeichen mit Groß-, Kleinbuchstaben und Ziffer, Sperrliste häufiger Passwörter (`PASSWORD_EXTRA_WORDS` für Ortsnamen), Wechsel nach 365 Tagen, Speicherung als Argon2id-Hash; Einmalpasswort für Erstanmeldung und Zurücksetzen (7 Tage gültig, sofort zu ersetzen); ab dem 5. Fehlversuch wachsende Wartezeit (bis 15 min), Meldung verrät nicht, ob es den Benutzernamen gibt | umgesetzt |
| Z2 | Anmeldung serverseitig, Cookie zufällig, `HttpOnly`, `Secure`, `SameSite=Strict`; Prüfung des `Origin`-Headers bei ändernden Anfragen; Ablauf nach 12 h ohne Nutzung bzw. höchstens `AUTH_REMEMBER_DAYS`; Anmeldungen einzeln beendbar; Sperren und Passwortwechsel beenden alle Anmeldungen | umgesetzt |
| Z3 | Prüfung jeder Anfrage im Backend (Anmeldung, Passwortwechsel fällig, Administratorrolle, Gruppenzugehörigkeit); offen nur `/health` und die Anmeldung | umgesetzt |
| Z4 | Trennung nach Gruppen: Sitzungen, Einstellungen und Sprecherprofile fremder Gruppen sind nicht sichtbar (Antwort 404); laufende Ereignisströme prüfen alle 5 s, ob der Zugriff noch besteht | umgesetzt |
| Z5 | Sprecherprofile nur auf ausdrückliche Aktion, nur in der Gruppe, nicht übertragbar, löschbar; Anlegen, Zusammenführen und Löschen protokolliert | umgesetzt |
| Z6 | Berechtigungskonzept mit Antrag, Genehmigung, Entzug am Tag des Wechsels bzw. Austritts | Betreiber |
| Z7 | Wenige benannte Administratoren; jeder Zugriff auf fremde Gruppen protokolliert (einmal pro Anmeldung und Sitzung bzw. Gruppe) | umgesetzt / Betreiber |
| Z8 | Zugang zum Server (SSH, Docker) nur für benannte Personen mit persönlichen Konten und Schlüsseln; kein Zugang für Nutzer der Anwendung | Betreiber |
| Z9 | Serverraum mit Zutrittskontrolle | Betreiber |
| Z10 | Bildschirmsperre an Arbeitsplätzen; Kopfhörer bei der Wiedergabe in Mehrpersonenbüros | Betreiber |
| Z11 | Mehr-Faktor-Anmeldung | nicht vorhanden; Ausgleich durch internes Netz, VPN mit eigener Anmeldung. Bei späterem AD-Anschluss erneut prüfen |

### 4.2 Netz und Transport

| Nr. | Maßnahme | Stand |
|---|---|---|
| N1 | https über den Reverse-Proxy; Anmelden ist nur über https möglich, Anmelde-Cookies werden nur über https ausgegeben | umgesetzt (Anwendung) / Betreiber (Proxy, Zertifikat, TLS ≥ 1.2) |
| N2 | Backend-Port nicht veröffentlicht; Port 3000 per Firewall nur für den Proxy erreichbar | umgesetzt / Betreiber (Firewall) |
| N3 | `TRUSTED_PROXY` nur auf die Adresse des Proxys; nur dann gelten `X-Forwarded-For`/`-Proto` | Betreiber |
| N4 | Betrieb nur im internen Netz bzw. über VPN, nie direkt aus dem Internet erreichbar | Betreiber |
| N5 | Verbindung zum LLM-Endpunkt per https oder in einem abgeschotteten Servernetz; API-Schlüssel; der Endpunkt speichert oder protokolliert keine Anfrageinhalte | Betreiber |
| N6 | Ausgehende Verbindungen des Anwendungsservers ins Internet sperren (nur Registry, LLM-Endpunkt und Update-Quellen erlaubt) | Betreiber |
| N7 | Hugging-Face-Bibliotheken im Betrieb fest auf offline stellen (`HF_HUB_OFFLINE=1`), damit keine Anfragen an Hugging Face entstehen, auch wenn N6 fehlt | offen |

### 4.3 Speicherung

| Nr. | Maßnahme | Stand |
|---|---|---|
| S1 | `./data` und alle Backups auf verschlüsselten Datenträgern (LUKS, BitLocker); die Anwendung selbst verschlüsselt nicht (ADR-0010) | Betreiber |
| S2 | API-Antworten mit Inhalten (Ton, Transkript, Exporte) mit `Cache-Control: no-store` ausliefern, damit nichts im Browser-Cache der Arbeitsplätze bleibt. Bisher setzt die Anwendung dafür keinen Header. | offen |
| S3 | Container-Logs begrenzen (z. B. `json-file` mit `max-size`/`max-file` oder zentrales Log-System mit Frist); bisher in `docker-compose.yml` nicht begrenzt | offen / Betreiber |
| S4 | Automatische Löschung nach Frist; Exporte nur temporär auf dem Server (Löschkonzept) | umgesetzt |
| S5 | Geheimnisse (`LLM_API_KEY`, `HF_TOKEN`) nur in der Secrets-Datei des Servers mit Rechten `600`; `HF_TOKEN` nur beim Bau des Images, nie im Image | umgesetzt / Betreiber |

### 4.4 Integrität und Eingabekontrolle

| Nr. | Maßnahme | Stand |
|---|---|---|
| T1 | Änderungsprotokoll der Sicherheitsereignisse mit Person, Zeit und IP; 12 Monate; Einsicht nur Administratoren; keine Funktion zum Ändern oder Löschen von Einträgen; automatische Löschungen mit Akteur „system“ | umgesetzt |
| T2 | Sitzungssperre (eine bearbeitende Instanz) und Revisionszähler gegen stilles Überschreiben (ADR-0006) | umgesetzt |
| T3 | Transkript bleibt Original, Korrekturen als Überlagerung (ADR-0008); automatisch eingetragene Sprechernamen gekennzeichnet; Zusammenfassungen mit Fingerabdruck ihrer Eingabe, veraltete werden angezeigt; Vorversion wiederherstellbar | umgesetzt |
| T4 | Prüfung jedes Entwurfs durch die protokollführende Person vor der Übernahme in die Niederschrift | Betreiber (Dienstanweisung) |
| T5 | Weiterleitung des Änderungsprotokolls an ein zentrales, vom Serverbetrieb unabhängiges Log-System | Betreiber (optional, empfohlen) |

### 4.5 Verfügbarkeit und Belastbarkeit

| Nr. | Maßnahme | Stand |
|---|---|---|
| V1 | Live-Aufnahme in Abschnitten, alle 5 s an den Server; Abbruch kostet höchstens die letzten Sekunden (ADR-0009) | umgesetzt |
| V2 | Tägliches Backup von `./data` (verschlüsselt, S1), Rotation `[7–14 Tage]`, nicht länger als die längste Aufbewahrungsfrist plus Rotation (Löschkonzept) | Betreiber |
| V3 | Wiederherstellung `[halbjährlich]` testen | Betreiber |
| V4 | Jobs überstehen Neustarts und werden fortgesetzt (ADR-0002); Container mit `restart: unless-stopped` und Healthcheck | umgesetzt |
| V5 | Ausfall von GPU oder LLM: Aufnahme und Upload bleiben möglich, Verarbeitung wird nachgeholt; Rückfall auf Mitschrift von Hand | umgesetzt / Betreiber |

### 4.6 Betrieb und Härtung

| Nr. | Maßnahme | Stand |
|---|---|---|
| B1 | Sicherheitsupdates für Betriebssystem, Docker, NVIDIA-Treiber `[monatlich]`; neue Images der Anwendung über das Release-Verfahren (README) | Betreiber |
| B2 | Der Backend-Container (mit allen Daten) läuft als unprivilegierter Nutzer (`PUID`/`PGID`); das Branding ist nur lesend eingebunden. Der Frontend-Container ist das Standard-nginx-Image (Master-Prozess als root, keine Daten). | umgesetzt |
| B3 | Sicherheits-Header im nginx: `Content-Security-Policy` (nur eigene Quellen), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `X-Frame-Options: DENY` bzw. `frame-ancestors 'none'`; `Strict-Transport-Security` am Proxy. Bisher setzt die Anwendung keinen davon. | offen |
| B4 | Weitere Härtung der Container prüfen: `no-new-privileges`, `cap_drop: ALL` für das Frontend, Dateisystem nur lesend, wo möglich | offen (prüfen) |
| B5 | Abhängigkeiten fest versioniert (`uv.lock`, `package-lock.json`, `constraints.txt`); Images vor dem Release auf bekannte Schwachstellen prüfen (z. B. Trivy) | umgesetzt / Betreiber (Prüfung) |
| B6 | Hochgeladene Dateien (Ton, PDF) werden nur im Backend-Container verarbeitet (ffmpeg, PDF-Bibliothek); Größe begrenzt (2 GB) | umgesetzt |

### 4.7 Organisation

| Nr. | Maßnahme | Stand |
|---|---|---|
| O1 | Dienstanweisung: Aufnahme nur mit Befugnis (Geschäftsordnung oder Einverständnis, § 201 StGB), Information der Teilnehmenden, Computer-Ton nur mit Einverständnis aller, Kopfhörer | Betreiber |
| O2 | Dienstvereinbarung mit dem Personalrat zum Änderungsprotokoll (Zweck, Auswertung nur aus Anlass, Frist) | Betreiber |
| O3 | Halbjährliche Überprüfung der Konten, Gruppen und Administratoren (Berechtigungskonzept 6.6) | Betreiber |
| O4 | LLM-Endpunkt im eigenen Haus oder Vertrag nach Art. 28 DSGVO mit Ausschluss von Speicherung und Training; Serverbetrieb durch Dritte ebenso | Betreiber |
| O5 | Einwilligungen für Sprecherprofile einholen und aufbewahren; Widerruf führt zur Löschung | Betreiber |
| O6 | Einweisung aller Nutzer: Entwurfscharakter, Prüfpflicht, Umgang mit Exporten, Kopfhörer, Abmelden an geteilten Rechnern; KI-Kompetenz nach Art. 4 KI-VO | Betreiber |
| O7 | Sicherheitsvorfälle: Meldeweg an `[IT-Sicherheitsbeauftragte(r)]` und `[Datenschutzbeauftragte(r)]`; Prüfung der Meldepflicht an die Aufsichtsbehörde binnen 72 h (Art. 33) | Betreiber |
| O8 | Notfallzugang per Kommandozeile nur bei Bedarf, schriftlich festgehalten (Berechtigungskonzept 7) | Betreiber |
| O9 | Verzeichnis von Verarbeitungstätigkeiten (Art. 30) um das Verfahren ergänzen | Betreiber |

## 5. Offene Maßnahmen in der Anwendung

Diese Punkte lassen sich mit kleinen Änderungen an der Anwendung umsetzen und sollten vor dem produktiven Einsatz
erledigt sein:

| Nr. | Änderung | Aufwand |
|---|---|---|
| S2 | `Cache-Control: no-store` für alle `/api/`-Antworten (außer dem Ereignisstrom, der schon `no-cache` setzt) | klein |
| B3 | Sicherheits-Header in `app/frontend/nginx.conf` | klein; CSP mit der Oberfläche testen |
| S3 | Log-Begrenzung in `docker-compose.yml` und `deploy/docker-compose.yml` | klein |
| N7 | `HF_HUB_OFFLINE=1` im Backend-Container | klein; prüfen, dass alle Modelle im Image liegen |
| B4 | Container-Härtung | mittel; je Option testen |

## 6. Restrisiken

| Risiko | Bewertung |
|---|---|
| Serverbetrieb kann alle Daten lesen (keine Verschlüsselung in der Anwendung) | bewusst getragen (ADR-0010): Schlüssel läge auf demselben Server. Ausgleich durch S1, Z8, O3, T5. |
| Keine Mehr-Faktor-Anmeldung | mittel; nur internes Netz. Mit AD-Anschluss oder vorgeschaltetem Anmeldedienst am Proxy verbesserbar. |
| Fehler in Transkript und Entwürfen | mittel; Prüfpflicht T4, O6 |
| Abhängigkeit von großen ML-Bibliotheken (Angriffsfläche durch Dateiformate) | gering bis mittel; nur angemeldete Nutzer laden hoch, Verarbeitung im Container |

## 7. Überprüfung

Das Konzept wird bei wesentlichen Änderungen (neue Komponenten, anderer LLM-Endpunkt, Anschluss an das AD,
Sicherheitsvorfälle) und sonst `[jährlich]` überprüft. Der Stand der Maßnahmen „Betreiber“ und „offen“ wird dabei
nachgetragen.
