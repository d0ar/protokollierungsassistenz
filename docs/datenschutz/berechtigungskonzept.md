# Berechtigungskonzept

Stand: 2026-12-12 · gilt für die Anwendung ab Anforderung 34 (Anmeldung und Gruppen: ADR-0010)

Dieses Dokument beschreibt, wer in der Protokollierungsassistenz was sehen und tun darf, wie Rechte vergeben,
geändert und entzogen werden und wie das kontrolliert wird. Es gehört zu den Datenschutz- und
IT-Sicherheitsunterlagen des Betreibers, zusammen mit der [Datenschutz-Folgenabschätzung](dsfa.md), dem
[IT-Sicherheitskonzept](it-sicherheitskonzept.md) und dem [Löschkonzept](loeschkonzept.md). Felder in `[eckigen Klammern]` füllt der Betreiber aus.

Die Begriffe (Sitzung, Gruppe, Konto, Anmeldung, Administrator, …) sind in [`CONTEXT.md`](../../CONTEXT.md) erklärt.

## 1. Geltungsbereich

| | |
|---|---|
| Verfahren | Protokollierungsassistenz: Transkription von Gremiensitzungen und Diktaten, Zuordnung zur Tagesordnung, Protokollentwurf per LLM |
| Betreiber (Verantwortlicher) | `[Behörde / Organisationseinheit]` |
| Fachlich verantwortlich | `[Name, Funktion]` |
| Technisch verantwortlich (Serverbetrieb) | `[Name / Stelle der IT]` |
| Datenschutzbeauftragte(r) | `[Name]` |
| Nutzerkreis | etwa 20 Beschäftigte, nur im internen Netz (auch über VPN), nie direkt aus dem Internet |

Erfasst sind die Rechte **in der Anwendung** (Abschnitte 4–6) und die Rechte **am Server**, auf dem sie läuft
(Abschnitt 7). Die Rechte am Server lassen sich von der Anwendung nicht einschränken und müssen organisatorisch
geregelt werden.

## 2. Schutzbedarf der Daten

| Daten | Ablage | Schutzbedarf (Vorschlag) | Begründung |
|---|---|---|---|
| Ton der Sitzung, Transkript, Tagesordnung, Zuordnungen, Protokollentwurf, Exporte | Ton in `data/sessions/<id>/`, alles andere in der Datenbank `data/protokoll.db` | hoch | enthält auch nichtöffentliche Sitzungsteile (Personal-, Grundstücks-, Vergabeangelegenheiten) |
| Stimm-Fingerabdrücke in Sitzungen und **Sprecherprofilen** | Datenbank | sehr hoch | biometrische Daten zur Identifizierung, Art. 9 DSGVO (ADR-0004) |
| Konten (Benutzername, Anzeigename, Rolle, Passwort-Hash) | Datenbank | normal bis hoch | Zugangsdaten; Passwörter nur als Argon2id-Hash |
| Anmeldungen (Gerät, IP, letzte Nutzung) | Datenbank | normal | personenbezogene Nutzungsdaten |
| Änderungsprotokoll | Datenbank | hoch | Beschäftigtendaten, eignet sich zur Verhaltenskontrolle (Personalrat) |
| Gruppeneinstellungen (Protokolltypen, Hervorhebungsbegriffe) | Datenbank | normal | keine personenbezogenen Daten vorgesehen |
| Geheimnisse (`HF_TOKEN`, `LLM_API_KEY`) | Secrets-Datei / `.env` des Servers | hoch | Zugang zu externen Diensten |

Die endgültige Schutzbedarfsfeststellung trifft der Betreiber (z. B. nach BSI-Standard 200-2).

## 3. Grundsätze

1. **Kenntnis nur bei Bedarf.** Sitzungen gehören genau einer Gruppe (= Arbeitsbereich, z. B. ein Gremienbüro).
   Nur ihre Mitglieder sehen sie; für alle anderen existieren sie nicht (Antwort 404).
2. **Gruppe statt Einzelfreigabe.** Innerhalb einer Gruppe haben alle Mitglieder dieselben Rechte. Das sichert die
   Vertretung; Einzelfreigaben würden vergessen (ADR-0010).
3. **Wenige Administratoren.** Administratoren sehen alle Sitzungen aller Gruppen. Die Rolle wird sparsam und nur
   namentlich begründet vergeben (Abschnitt 6.2), mindestens zwei Personen zur Vertretung, höchstens `[3]`.
4. **Persönliche Konten.** Keine Sammel- oder Funktionskonten. Benutzername = Windows-Anmeldename.
5. **Zweckbindung der Sprecherprofile.** Ein Profil gilt nur in der Gruppe, in der es angelegt wurde, und ist nicht
   in andere Gruppen übertragbar.
6. **Durchsetzung im Backend.** Jede Anfrage wird im Backend geprüft, nicht in der Oberfläche. Was die Oberfläche
   ausblendet, ist auch über die Schnittstelle nicht erreichbar.
7. **Nachvollziehbarkeit ohne Leistungskontrolle.** Sicherheitsrelevante Änderungen werden protokolliert,
   Lesezugriffe von Gruppenmitgliedern nicht.

## 4. Rollen

### 4.1 Rollen in der Anwendung

| Rolle | Wer | Zweck |
|---|---|---|
| **Nutzer** | Beschäftigte, die Sitzungen protokollieren | Arbeit in den eigenen Gruppen |
| **Administrator** | `[benannte Personen]` | Konten, Gruppen, Mitgliedschaften, Aufbewahrungsfristen; Einsicht ins Änderungsprotokoll; Sitzungen zwischen Gruppen verschieben |

Die Rechte eines Nutzers ergeben sich aus seinen **Gruppenmitgliedschaften**; eine Person kann in mehreren Gruppen
sein. Ein Administrator muss nicht Mitglied einer Gruppe sein, um sie zu verwalten oder ihre Sitzungen zu sehen.

Abstufungen innerhalb einer Gruppe (z. B. nur lesen, nicht löschen) gibt es nicht.

### 4.2 Rollen außerhalb der Anwendung

| Rolle | Wer | Rechte |
|---|---|---|
| **Serverbetrieb** | `[IT-Stelle, benannte Personen]` | Zugriff auf Betriebssystem, Docker und `./data`; kann alle Daten lesen und über die Kommandozeile Administratorkonten anlegen (Notfallzugang) |
| **Betrieb Reverse-Proxy** | `[IT-Stelle]` | Zertifikat und https; sieht den Datenverkehr, falls der Proxy TLS terminiert |
| **Betrieb LLM-Endpunkt** | `[eigene IT / Dienstleister]` | erhält die Texte der Transkripte zum Zusammenfassen; muss diese nicht speichern (vertraglich bzw. technisch sicherstellen) |
| **Datenschutzbeauftragte(r)** | `[Name]` | keine Rechte in der Anwendung; Einsicht in das Änderungsprotokoll auf Anforderung über einen Administrator |
| **Personalrat** | | keine Rechte in der Anwendung; Beteiligung bei Einführung und Auswertung des Änderungsprotokolls |

## 5. Berechtigungsmatrix

✓ erlaubt · – nicht erlaubt (die Anwendung antwortet so, als gäbe es das Objekt nicht) · P = wird im
Änderungsprotokoll festgehalten

| Objekt / Aktion | Nutzer, Mitglied der Gruppe | Nutzer, nicht Mitglied | Administrator |
|---|---|---|---|
| **Eigenes Konto** | | | |
| Anmelden, abmelden | ✓ P | ✓ P | ✓ P |
| Eigenes Passwort ändern | ✓ P | ✓ P | ✓ P |
| Eigene Anmeldungen ansehen und beenden | ✓ | ✓ | ✓ |
| **Sitzungen der Gruppe** | | | |
| In der Liste sehen | ✓ | – | ✓ (alle Gruppen; fremde Gruppen: P) |
| Anlegen (Datei hochladen, Live-Aufnahme) | ✓ P | – | ✓ P (in jeder Gruppe) |
| Öffnen, anhören, Transkript und Protokoll lesen, exportieren | ✓ | – | ✓ (fremde Gruppe: P) |
| Bearbeiten: Tagesordnung, Zuordnung, Korrekturen, Sprechernamen, Zusammenfassungen, Jobs starten und abbrechen | ✓ ¹ | – | ✓ ¹ (fremde Gruppe: P) |
| Löschen | ✓ P | – | ✓ P |
| Automatisch gelöscht nach Ablauf der Frist | durch das System, P | | |
| In eine andere Gruppe verschieben | – | – | ✓ P |
| **Gruppeneinstellungen** | | | |
| Protokolltypen ansehen | ✓ | – | ✓ (fremde Gruppe: P) |
| Protokolltypen anlegen, ändern, löschen, zurücksetzen | ✓ P | – | ✓ P |
| Hervorhebungsbegriffe ändern | ✓ | – | ✓ |
| **Sprecherprofile der Gruppe** | | | |
| Ansehen, mit Sitzungen abgleichen | ✓ | – | ✓ (fremde Gruppe: P) |
| Aus einer Sitzung anlegen | ✓ P | – | ✓ P |
| Umbenennen | ✓ | – | ✓ |
| Zusammenführen | ✓ P | – | ✓ P |
| Löschen | ✓ P | – | ✓ P |
| **Verwaltung** | | | |
| Konten anlegen, Name und Rolle ändern, sperren, entsperren | – | – | ✓ P |
| Einmalpasswort erzeugen (Zurücksetzen) | – | – | ✓ P |
| Gesperrte Konten endgültig löschen ² | – | – | ✓ P |
| Anmeldungen anderer ansehen und beenden | – | – | ✓ P |
| Gruppen anlegen, umbenennen, Mitglieder festlegen | – | – | ✓ P |
| Aufbewahrungsfrist einer Gruppe festlegen | – | – | ✓ P |
| Gruppe auflösen (löscht Sitzungen, Profile, Einstellungen) | – | – | ✓ P |
| Änderungsprotokoll einsehen und filtern | – | – | ✓ |

¹ Pro Sitzung arbeitet höchstens ein Browser-Tab zur Zeit (Sitzungssperre, ADR-0006). Die Sperre verhindert
versehentliches paralleles Bearbeiten, ist aber **keine** Zugriffsbeschränkung: Jedes Mitglied kann sie übernehmen.

² Nur wenn das Änderungsprotokoll nicht mehr auf das Konto verweist, also frühestens 12 Monate nach dem letzten
Ereignis.

In fremden Gruppen (in denen sie nicht Mitglied sind) wird jeder Zugriff eines Administrators festgehalten,
einmal pro Anmeldung und Sitzung bzw. Gruppe, mit der ersten Anfrage (z. B. direkter Abruf des Tons).

Ohne Anmeldung erreichbar sind nur `/health`, die Anmeldeseite und die Abfrage des Anmeldestatus. Solange ein
Passwortwechsel fällig ist, ist außer dem Wechsel nichts erreichbar.

## 6. Vergabe, Änderung und Entzug von Rechten

### 6.1 Neues Konto (Eintritt)

1. Die Leitung der Organisationseinheit beantragt das Konto mit dem Formular in Anhang A (Person,
   Windows-Anmeldename, Gruppen, Rolle, Begründung).
2. `[Fachlich verantwortliche Stelle]` genehmigt; für jede Gruppe zusätzlich `[die Leitung des jeweiligen Gremienbüros]`.
3. Ein Administrator legt das Konto an und trägt die genehmigten Gruppen ein. Die Anwendung zeigt einmalig ein
   **Einmalpasswort** (7 Tage gültig).
4. Das Einmalpasswort wird der Person persönlich oder telefonisch nach Rückruf übergeben, nicht per E-Mail.
   Bei der ersten Anmeldung muss sie ein eigenes Passwort setzen.
5. Der Antrag wird mit Datum der Einrichtung abgelegt: `[Ablageort]`.

### 6.2 Administratorrolle

- Vergabe nur auf schriftliche Anordnung von `[Stelle]` mit Begründung; die Person bestätigt die Kenntnisnahme
  dieses Konzepts.
- Administratoren arbeiten in Gruppen, in denen sie nicht Mitglied sind, nur im Rahmen ihrer Aufgabe
  (z. B. falsch zugeordnete Sitzung verschieben, Unterstützung auf Bitte der Gruppe).
- Wer selbst Sitzungen protokolliert, sollte dafür nach Möglichkeit ein zweites Konto mit der Rolle Nutzer haben.
  `[Betreiber entscheidet]`
- Die Anwendung verhindert, dass das letzte aktive Administratorkonto gesperrt oder herabgestuft wird.

### 6.3 Änderung (Wechsel der Aufgabe)

Neue Gruppen werden wie in 6.1 beantragt und genehmigt. Gruppen, die für die neue Aufgabe nicht mehr nötig sind,
entfernt ein Administrator **am Tag des Wechsels**. Die Person verliert damit sofort den Zugriff, auch in offenen
Browserfenstern (der Ereignisstrom einer geöffneten Sitzung prüft alle 5 s).

### 6.4 Austritt und längere Abwesenheit

- Bei Austritt sperrt ein Administrator das Konto zum letzten Arbeitstag. Sperren beendet alle Anmeldungen sofort.
- Konten werden gesperrt, nicht gelöscht, damit das Änderungsprotokoll zuordenbar bleibt. Endgültig gelöscht wird
  frühestens nach 12 Monaten (Abschnitt 5, Fußnote 2).
- Bei Abwesenheit über `[3 Monate]` (Elternzeit, Abordnung) wird das Konto gesperrt und bei Rückkehr entsperrt.
- Die Personalstelle meldet Austritte und Umsetzungen an `[Administratoren]`: `[Meldeweg]`.

### 6.5 Vergessenes Passwort

Ein Administrator erzeugt ein neues Einmalpasswort, nachdem er die Person zweifelsfrei erkannt hat (persönlich oder
Rückruf unter der dienstlichen Nummer). Das beendet alle Anmeldungen der Person. Ein Zurücksetzen per E-Mail gibt es
nicht.

### 6.6 Regelmäßige Überprüfung (Rezertifizierung)

`[Halbjährlich]` prüft `[fachlich verantwortliche Stelle]` mit den Administratoren:

- Liste aller Konten mit Rolle, Gruppen und letzter Anmeldung (Verwaltung → Konten);
- ob jedes aktive Konto noch gebraucht wird und die Gruppen noch zur Aufgabe passen;
- ob die Zahl der Administratoren noch angemessen ist;
- Stichprobe im Änderungsprotokoll: Ereignis „Zugriff eines Administrators auf eine fremde Gruppe“ – war jeder
  Zugriff begründet?

Das Ergebnis wird mit Datum und Unterschrift abgelegt: `[Ablageort]`.

## 7. Zugriff auf Server und Daten außerhalb der Anwendung

Wer den Server bedient, umgeht alle Rechte der Anwendung: Die Daten unter `./data` liegen unverschlüsselt als
Dateien vor, und `docker compose exec backend python -m auth admin <name>` legt ohne Anmeldung ein
Administratorkonto an.

Deshalb gilt:

- Zugang zum Server (SSH, Konsole, Docker) nur für `[benannte Personen des Serverbetriebs]`, mit persönlichen
  Konten, nicht für Nutzer oder Administratoren der Anwendung, soweit organisatorisch möglich.
- `./data` und alle Backups liegen auf **verschlüsselten Datenträgern** (LUKS, BitLocker). Backups werden wie das
  Original geschützt; wiederhergestellt wird nur auf Anweisung von `[Stelle]`.
- Der Notfallzugang per Kommandozeile wird nur genutzt, wenn kein Administrator sich mehr anmelden kann. Er erscheint
  im Änderungsprotokoll als Akteur „kommandozeile“ und wird zusätzlich schriftlich festgehalten (wer, wann, warum).
- Der Backend-Port ist nicht nach außen freigegeben; Port 3000 ist per Firewall nur für den Reverse-Proxy erreichbar.
  `TRUSTED_PROXY` enthält nur die Adresse dieses Proxys.
- Geheimnisse (`HF_TOKEN`, `LLM_API_KEY`) liegen nur in der Secrets-Datei des Servers, nicht im Repository und nicht
  im Image.
- Server-Logs (`docker compose logs`) enthalten Sitzungs-IDs und Dateinamen von Ton und Einladung (die
  Personennamen enthalten können), aber keine Transkript- oder Protokolltexte; sie sind in der Größe begrenzt
  (Löschkonzept D12).

## 8. Technische Umsetzung

### 8.1 Anmeldung

- Persönliches Konto mit Passwort: mindestens 8 Zeichen, Groß- und Kleinbuchstaben, Ziffer, nicht auf der Sperrliste
  häufiger Passwörter (ergänzbar über `PASSWORD_EXTRA_WORDS`), Wechsel nach 365 Tagen; gespeichert als Argon2id-Hash.
- Ab dem 5. Fehlversuch wachsende Wartezeit (bis 15 Minuten), keine Kontosperre. Die Fehlermeldung verrät nicht, ob
  es den Benutzernamen gibt.
- Die Anmeldung ist ein zufälliges Cookie (`HttpOnly`, `Secure`, `SameSite=Strict`), serverseitig gespeichert;
  ohne „Angemeldet bleiben“ endet sie mit dem Browser bzw. nach 12 h ohne Nutzung, mit höchstens
  `AUTH_REMEMBER_DAYS` (Standard 30). Anmelden geht nur über https.
- Schreibende Anfragen aus dem Browser müssen von derselben Adresse kommen (Prüfung des `Origin`-Headers).
- Sperren, Zurücksetzen und Passwortwechsel beenden alle Anmeldungen der Person.
- Später kann die Passwortprüfung durch das Active Directory (LDAP) ersetzt werden; Konten, Rollen und Gruppen
  bleiben dann in der Anwendung.

### 8.2 Prüfung jeder Anfrage

Eine Middleware im Backend (`app/backend/auth_api.py`) prüft vor jedem Endpunkt Anmeldung, fälligen Passwortwechsel
und für `/api/admin/*` die Administratorrolle. Eine zweite Prüfung (`_access_guard` in `app/backend/main.py`)
gleicht für jede Sitzung, jeden Job und jede Gruppe die Gruppenzugehörigkeit ab. Der nginx im Frontend prüft nichts
und ist nicht Teil der Sicherheitsgrenze.

### 8.3 Änderungsprotokoll

Festgehalten werden: Anmeldung, Fehlversuch, Wartezeit, Abmeldung, beendete Anmeldung, Passwortwechsel; Konto
anlegen, ändern (Name, Rolle, Sperre), zurücksetzen; Gruppe anlegen, umbenennen, Mitglied hinzufügen oder
entfernen, Aufbewahrung ändern, auflösen; Sitzung anlegen, löschen, verschieben; Sprecherprofil anlegen,
zusammenführen, löschen; Protokolltypen ändern; Konto endgültig löschen; Zugriffe eines Administrators auf eine
fremde Gruppe (Sitzung, Einstellungen, Sprecherprofile, Sitzungsliste; einmal pro Anmeldung und Sitzung bzw.
Gruppe). Mit dem Akteur „system“: Sitzungen, die nach Ablauf der Frist gelöscht wurden, und das Löschen alter
Monate des Änderungsprotokolls.

Jeder Eintrag enthält Zeit, Ereignis, handelnde Person und IP-Adresse. Einsicht nur für Administratoren, Löschung
nach 12 Monaten (`AUDIT_RETENTION_DAYS`). Die Anwendung bietet keine Funktion, Einträge zu ändern oder zu löschen.

Auswertungen über einzelne Beschäftigte erfolgen nur aus Anlass (Sicherheitsvorfall, Verdacht auf Missbrauch) und
nach `[Regelung der Dienstvereinbarung mit dem Personalrat]`.

### 8.4 Aufbewahrung und Löschung

- Sitzungen werden automatisch gelöscht, wenn ihre letzte Änderung länger zurückliegt als die Frist ihrer Gruppe
  (Standard `SESSION_RETENTION_DAYS` = 7 Tage, höchstens `SESSION_RETENTION_DAYS_MAX`). Mit der Sitzung werden
  Ton, Transkript, Protokoll und die Stimm-Fingerabdrücke der Sitzung gelöscht.
- Sprecherprofile bleiben bis zum ausdrücklichen Löschen oder bis zum Auflösen der Gruppe. Widerruft eine Person
  ihre Einwilligung, löscht ein Mitglied der Gruppe ihr Profil.
- Das fertige Protokoll gehört nach dem Export in das führende System (`[Ratsinformationssystem / E-Akte]`); die
  Anwendung ist kein Archiv.

## 9. Bekannte Grenzen

Beim Abgleich mit dem Code aufgefallen. Die Lücken im Änderungsprotokoll sind mit Anforderung 34 geschlossen:
Zugriffe von Administratoren auf fremde Gruppen wurden nur teilweise festgehalten, Kontolöschungen und automatische
Löschungen gar nicht. Offen und organisatorisch aufzufangen:

1. **Keine Abstufung innerhalb einer Gruppe:** Jedes Mitglied kann Sitzungen und Sprecherprofile löschen und
   Protokolltypen ändern. Eine Rolle „nur lesen“ gibt es nicht.
2. **Kein Vier-Augen-Prinzip in der Verwaltung:** Ein Administrator kann allein weitere Administratoren ernennen und
   sich selbst in Gruppen eintragen. Beides steht im Änderungsprotokoll und wird bei der Rezertifizierung geprüft.
3. **Das Änderungsprotokoll ist nur gegen die Anwendung geschützt,** nicht gegen den Serverbetrieb (Tabelle in
   `data/protokoll.db`). Wer beides prüfen muss, leitet es zusätzlich an ein zentrales Log-System weiter.
4. **Die Verwaltung zeigt Administratoren Titel fremder Sitzungen** in der Warnung vor einer kürzeren
   Aufbewahrungsfrist (höchstens 20). Das ist für die Aufgabe nötig und wird nicht eigens protokolliert; die
   Friständerung selbst schon.

## Anhang A: Antrag auf Zugang

| Feld | Eintrag |
|---|---|
| Name, Vorname | |
| Organisationseinheit | |
| Windows-Anmeldename | |
| Art | ☐ neu ☐ Änderung ☐ Sperre ☐ Entsperren |
| Rolle | ☐ Nutzer ☐ Administrator (Begründung erforderlich) |
| Gruppen | |
| Begründung / Aufgabe | |
| Befristet bis | |
| Beantragt (Leitung OE), Datum, Unterschrift | |
| Genehmigt (`[Stelle]`, je Gruppe `[Leitung]`), Datum, Unterschrift | |
| Eingerichtet (Administrator), Datum | |
| Einmalpasswort übergeben am, durch | |

## Anhang B: Verzeichnis der Administratoren und Gruppen

Vom Betreiber zu führen und bei jeder Änderung fortzuschreiben.

| Administrator | seit | angeordnet durch | Serverzugang ja/nein |
|---|---|---|---|
| | | | |

| Gruppe | Zweck / Gremien | verantwortlich (genehmigt Mitgliedschaften) | Aufbewahrung (Tage) |
|---|---|---|---|
| | | | |
