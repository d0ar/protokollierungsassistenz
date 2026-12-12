# ADR-0010: Anmeldung mit Gruppen als Arbeitsbereiche

Status: angenommen (2026-12-08)

## Kontext

Die Anwendung speichert nichtöffentliche Sitzungsteile (Ton, Transkript, Protokoll) und Stimm-Fingerabdrücke
(Art. 9 DSGVO). Bisher gibt es keine Anmeldung: Wer die Instanz erreicht, sieht alle Sitzungen und ändert
Einstellungen und Sprecherprofile (ADR-0002, 0004, 0005, 0006). Das Backend ist zudem direkt auf Port `8010`
erreichbar.

Einsatz: etwa 20 Personen, nur im internen Netz der Verwaltung (auch über VPN), nie direkt aus dem Internet.
Einen zentralen Anmeldedienst (OIDC) gibt es nicht; ein Active Directory ist vorhanden.

## Entscheidung

### Zugriffsmodell

- Jede Sitzung gehört genau einer **Gruppe** (z. B. „Gremienbüro Kreistag“). Alle Mitglieder einer Gruppe sehen
  und bearbeiten deren Sitzungen; anderen ist sie unsichtbar. Wer in mehreren Gruppen ist, wählt die Gruppe beim
  Anlegen.
- Zwei Rollen: **Administrator** (Konten, Gruppen, Mitgliedschaften, Aufbewahrungsfrist je Gruppe, Sitzungen
  zwischen Gruppen verschieben) und **Nutzer**.
- Administratoren sehen alle Sitzungen. Öffnet ein Administrator eine Sitzung einer Gruppe, in der er nicht
  Mitglied ist, wird das im Änderungsprotokoll festgehalten.
- **Gruppeneinstellungen:** Protokolltypen und Hervorhebungsbegriffe gibt es pro Gruppe; jedes Mitglied darf sie
  ändern. Eine neue Gruppe bekommt Kopien der mitgelieferten Protokolltypen und eine leere Begriffsliste.
- **Sprecherprofile** gehören einer Gruppe und sind nicht zwischen Gruppen verschiebbar (Zweckbindung der
  Einwilligung). Wird eine Sitzung verschoben, bleiben ihre Proben in den Profilen der alten Gruppe; erkannt wird
  danach mit den Profilen der neuen Gruppe.
- Einstellungen und Sprecherprofile einer Gruppe liegen unter `./data/groups/<id>/` und werden über
  `/api/groups/<id>/…` angesprochen. Die einmalige Übernahme alter Browser-Prompts aus ADR-0005 entfällt.
- **Aufbewahrung** pro Gruppe, vom Administrator festgelegt, höchstens `SESSION_RETENTION_DAYS_MAX` (ohne Angabe
  gleich dem Standard, Gruppen können dann nur verkürzen); Standard für neue Gruppen ist `SESSION_RETENTION_DAYS`.
  Verschieben und Datenumzug lassen „zuletzt geändert“ unverändert, damit die Frist nicht neu beginnt. Vor einer Verkürzung warnt die Oberfläche mit der Zahl der Sitzungen,
  die dadurch gelöscht werden.
- **Gruppe auflösen** löscht Gruppe, Sitzungen, Sprecherprofile und Einstellungen; Bestätigung durch Eintippen des
  Gruppennamens.
- **Umstieg:** Beim ersten Start legt die Anwendung die Gruppe „Allgemein“ an und ordnet ihr alle bestehenden
  Sitzungen, Sprecherprofile und die bisherige `settings.json` zu.

### Konten und Passwörter

- Konten werden vorerst in der Anwendung verwaltet. Benutzername = Windows-Anmeldename, damit ein späterer Wechsel
  der Passwortprüfung auf das Active Directory (LDAP) Konten, Mitgliedschaften und Protokoll unverändert lässt. Die
  Passwortprüfung ist dafür ein austauschbarer Baustein; Konten und Gruppen bleiben in der Anwendung.
- Passwortregel nach Vorgabe der IT: mindestens 8 Zeichen, Groß- und Kleinbuchstaben, Ziffer; Ablauf nach
  365 Tagen (danach Anmeldung mit altem Passwort und sofortiger Wechsel, keine Sperre). Zusätzlich: Sperrliste
  häufiger Passwörter (um Ortsnamen ergänzbar über `PASSWORD_EXTRA_WORDS`), neues Passwort ≠ bisheriges. Speicherung als Argon2id-Hash.
- Erst- und Ersatzpasswort: Der Administrator lässt ein zufälliges **Einmalpasswort** erzeugen (einmal angezeigt,
  7 Tage gültig, muss bei der ersten Anmeldung ersetzt werden). Kein Zurücksetzen per E-Mail.
- Fehlversuche: ab dem 5. Fehlversuch pro Konto wachsende Wartezeit (1 min, verdoppelnd, höchstens 15 min), keine
  Sperre. Die Meldung verrät nicht, ob der Benutzername existiert.
- Konten werden **gesperrt**, nicht gelöscht; endgültig löschen erst, wenn keine Protokolleinträge mehr darauf
  verweisen.
- Erster Administrator und Notfallzugang: Befehl im Container
  (`docker compose exec backend python -m auth admin <name>`), der ein Einmalpasswort ausgibt. Ohne
  Administratorkonto zeigt die Anwendung nur einen Hinweis darauf; `setup.sh` bietet den Schritt an.

### Anmeldung

- Die **Anmeldung** (technische Login-Session) liegt auf dem Server; der Browser hält nur ein zufälliges Cookie
  (`HttpOnly`, `Secure`, `SameSite=Strict`), zusätzlich wird der `Origin`-Header geprüft. Ein Cookie statt eines
  Tokens, weil SSE (`EventSource`), `<audio src>` und Download-Links keinen `Authorization`-Header senden können.
- Ohne „Angemeldet bleiben“: Sitzungscookie, gültig bis zum Schließen des Browsers; serverseitig erlischt die
  Anmeldung nach 12 h ohne jede Anfrage.
- „Angemeldet bleiben“ (standardmäßig aus): höchstens 30 Tage, vom Administrator verkürzbar.
- „Meine Anmeldungen“ zeigt Gerät und letzte Nutzung; jede Anmeldung lässt sich beenden, von Administratoren für
  alle Konten. Sperren des Kontos oder Passwortwechsel beendet alle Anmeldungen der Person.
- Läuft die Anmeldung ab, erscheint ein Anmeldefenster über der aktuellen Seite; ungespeicherte Arbeit und eine
  laufende Live-Aufnahme (gepufferte Abschnitte, ADR-0009) bleiben erhalten. Backend-Jobs laufen unabhängig weiter.
- Die Sitzungssperre (ADR-0006) zeigt den Namen der Person statt nur des Geräts; pro Tab bleibt es bei einer
  bearbeitenden Instanz.

### Durchsetzung und Netz

- Geprüft wird im Backend an jedem Endpunkt (Anmeldung und Gruppenzugehörigkeit); offen sind nur `/health` und die
  Anmeldung selbst. Der nginx im Frontend-Container prüft nichts.
- Port `8010` wird nicht mehr veröffentlicht; zur Fehlersuche über `docker-compose.debug.yml` nur auf `127.0.0.1`.
- Anfragen vom Server selbst direkt ans Backend (Loopback, z. B. `curl` im Container) gelten wie `localhost` im
  Browser als sicher; so laufen Smoke-Test und Entwicklungsserver ohne Proxy.
- Ein offener Ereignisstrom (SSE) prüft die Anmeldung alle 5 s und endet, wenn sie beendet oder das Konto gesperrt
  wurde oder die Person keinen Zugriff mehr auf die Sitzung hat.
- Sitzungen fremder Gruppen (und ihre Jobs) beantwortet das Backend mit 404, als gäbe es sie nicht.
- https stellt der Reverse-Proxy der IT bereit. Die Anwendung vertraut `X-Forwarded-For`/`X-Forwarded-Proto` nur
  vom `TRUSTED_PROXY` und gibt Anmelde-Cookies nur über https aus (Ausnahme: ausdrücklicher Entwicklungsmodus für
  `localhost`). Port 3000 soll per Firewall nur für den Proxy erreichbar sein (README).
- Gespeicherte Daten verschlüsselt die Anwendung nicht; `./data` und Backups müssen auf verschlüsselten
  Datenträgern liegen (README).

### Änderungsprotokoll

- Festgehalten werden Sicherheitsereignisse: Anmeldung, Fehlversuch, Wartezeit, Abmeldung, beendete Anmeldung;
  Konto anlegen, sperren, zurücksetzen; Gruppen und Mitgliedschaften; Sitzung anlegen, löschen, verschieben;
  Sprecherprofil anlegen, löschen; Protokolltypen ändern; Aufbewahrungsfrist ändern; Gruppe auflösen; Zugriff
  eines Administrators auf eine Sitzung einer fremden Gruppe.
- *Ergänzt durch Anforderung 34:* Jeder Zugriff eines Administrators auf eine fremde Gruppe (Sitzung samt Ton,
  Transkript, Export und Jobs; Einstellungen; Sprecherprofile; Sitzungsliste), einmal pro Anmeldung und Sitzung
  bzw. Gruppe; endgültiges Löschen eines Kontos; mit dem Akteur „system“ Löschungen nach Ablauf der Frist und das
  Löschen alter Monate des Änderungsprotokolls.
- Keine Lesezugriffe von Gruppenmitgliedern (kein Arbeitsprotokoll).
- Einsehbar nur für Administratoren (Filter: Person, Gruppe, Zeitraum); Einträge werden nach 12 Monaten gelöscht.

## Verworfene Alternativen

- **Ein gemeinsamer Bereich für alle Angemeldeten:** Jede der 20 Personen sähe nichtöffentliche Teile fremder
  Gremien.
- **Eigene Sitzungen mit Einzelfreigabe:** Vertretung scheitert an vergessenen Freigaben.
- **OIDC:** Kein Anmeldedienst vorhanden. **LDAP sofort:** bewusst auf später verschoben.
- **Kontosperre nach Fehlversuchen:** Jeder Kollege könnte ein Konto vor einer Sitzung sperren.
- **Einrichtungsseite beim ersten Aufruf / Admin-Passwort in `.env`:** Wettrennen bzw. Klartextpasswort in Backups.
- **Verschlüsselung in der Anwendung:** Schlüssel läge auf demselben Server; hoher Umbau (Streaming, `Range`).

## Folgen

- Alle Daten unter `./data` werden gruppenbezogen: Sitzungen tragen eine Gruppe, Sprecherprofile und Einstellungen
  liegen pro Gruppe. Neu sind Konten, Gruppen, Anmeldungen und das Änderungsprotokoll (JSON-Dateien wie bisher).
- Administratoren haben Zugriff auf alle Inhalte; die Rolle ist sparsam zu vergeben.
- Organisatorisch beim Betreiber: Beteiligung des Personalrats (Änderungsprotokoll) und der
  Datenschutzbeauftragten (Aufbewahrungsfristen, Sprecherprofile).
- Ein späterer LDAP-Anschluss ersetzt nur die Passwortprüfung; Passwortregeln, Ablauf und Einmalpasswörter
  entfallen dann für AD-Konten.
