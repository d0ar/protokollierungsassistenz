# Löschkonzept

Stand: 2026-12-18 · Entwurf auf Grundlage der Anwendung bis Anforderung 43 (Datenbank)

Strukturierte Daten liegen seit Anforderung 43 in der Datenbank `data/protokoll.db` (SQLite, ADR-0013); Ton und
Einladungen bleiben Dateien unter `data/sessions/<id>/`. Die Datenbank überschreibt gelöschte Einträge
(`secure_delete`), sie bleiben also nicht als freie Seiten in der Datei lesbar.

Das Löschkonzept legt fest, welche Daten die Protokollierungsassistenz wie lange aufbewahrt, wodurch die Löschung
ausgelöst wird, wer verantwortlich ist und wie die Löschung nachgewiesen wird (Art. 5 Abs. 1 lit. e, Art. 17
DSGVO). Es folgt dem Aufbau der DIN 66398 (Löschklassen, Löschregeln). Felder in `[eckigen Klammern]` füllt der
Betreiber aus.

Zugehörige Unterlagen: [Berechtigungskonzept](berechtigungskonzept.md),
[Datenschutz-Folgenabschätzung](dsfa.md), [IT-Sicherheitskonzept](it-sicherheitskonzept.md).

## 1. Grundsätze

- Die Anwendung ist ein **Arbeitsmittel**, kein Archiv. Was dauerhaft aufbewahrt werden muss, ist die fertige
  Niederschrift; sie gehört in das führende System `[Ratsinformationssystem / E-Akte]` und unterliegt dessen
  Aufbewahrungsregeln (Aktenplan, Archivgesetz). Ton, Transkript und Entwürfe sind danach nicht mehr erforderlich.
- Gelöscht wird **automatisch**, wo es möglich ist; manuelle Löschungen und automatische Löschungen stehen im
  Änderungsprotokoll.
- Kopien außerhalb der Anwendung (Downloads, Backups) folgen denselben Fristen, soweit technisch möglich.

## 2. Datenarten, Fristen und Löschregeln

| Nr. | Datenart (Löschobjekt) | Ablage | Frist / Auslöser | Löschung | Nachweis |
|---|---|---|---|---|---|
| D1 | **Sitzung**: Ton (`audio.mp3`), Einladung (PDF), Transkript, Arbeitsstand (Tagesordnung, Zuordnungen, Korrekturen, Sprechernamen), Zusammenfassungen samt Vorversion, Stimm-Fingerabdrücke der Sitzung, Jobs | Datenbank (Sitzung und alle abhängigen Einträge in einem Schritt), Ton und Einladung in `data/sessions/<id>/` | Frist der Gruppe nach der **letzten Änderung** (Standard `SESSION_RETENTION_DAYS` = 7 Tage, höchstens `SESSION_RETENTION_DAYS_MAX`). Ansehen allein verlängert die Frist nicht; Verschieben in eine andere Gruppe auch nicht. | automatisch, stündliche Prüfung; vorher von Hand („Löschen“) durch jedes Mitglied | `session_expired` (Akteur „system“) bzw. `session_deleted` |
| D2 | Abschnittsdateien einer Live-Aufnahme | `data/sessions/<id>/` | beim Abschließen der Aufnahme (zu `audio.mp3` zusammengefügt) | automatisch | – (Teil von D1) |
| D3 | Exporte (Word, Markdown, Ton je TOP, ZIP), Uploads während der Übertragung, ausgelesene Einladungen | temporär in `data/tmp` | nach dem Download | automatisch | – |
| D4 | **Sprecherprofile** (Name, bis zu 10 Stimm-Fingerabdrücke) | Datenbank (Tabellen der Sprecherprofile) | Widerruf der Einwilligung, Ausscheiden aus dem Gremium, Ende der Wahlperiode `[oder]` 12 Monate ohne Verwendung; **jährliche Überprüfung** durch die Gruppe | von Hand (Einstellungen → Sprecherprofile → Löschen) durch ein Mitglied, unverzüglich nach Auslöser; automatisch beim Auflösen der Gruppe | `speaker_profile_deleted` bzw. `group_deleted` |
| D5 | Gruppeneinstellungen (Protokolltypen, Hervorhebungsbegriffe) | Datenbank | Auflösen der Gruppe | automatisch mit der Gruppe | `group_deleted` |
| D6 | Gruppe mit allen Sitzungen, Profilen, Einstellungen | Datenbank, D1 | Wegfall der Aufgabe | von Hand durch einen Administrator (Bestätigung durch Eintippen des Namens) | `group_deleted` mit Zahl der Sitzungen |
| D7 | **Konten** | Datenbank | Austritt: **sperren** am letzten Arbeitstag; endgültig löschen, sobald das Änderungsprotokoll nicht mehr auf das Konto verweist (frühestens 12 Monate nach dem letzten Ereignis) | von Hand durch einen Administrator; die Anwendung lässt das Löschen vorher nicht zu | `account_updated` (gesperrt), `account_deleted` |
| D8 | Einmalpasswörter | nur als Hash im Konto | 7 Tage bzw. beim ersten Passwortwechsel | automatisch ungültig, mit dem neuen Passwort überschrieben | `password_changed` |
| D9 | Anmeldungen (Gerät, IP, Zeiten) | Datenbank | Ablauf (Browser geschlossen bzw. 12 h ohne Nutzung; „Angemeldet bleiben“ höchstens 30 Tage), Abmelden, Beenden, Sperren, Passwortwechsel | automatisch, stündliche Bereinigung | `logout`, `signin_revoked` |
| D10 | **Änderungsprotokoll** | Datenbank | 12 Monate nach dem Eintrag (`AUDIT_RETENTION_DAYS` = 365) | automatisch, stündlich je Eintrag | `audit_purged` mit Zahl der Einträge (Akteur „system“) |
| D11 | Sitzungssperre (Gerät, Name) | nur im Arbeitsspeicher | 60 s ohne Herzschlag, Neustart | automatisch | – |
| D12 | Container-Logs (Sitzungs-IDs, Dateinamen, Fehlermeldungen) | Docker bzw. zentrales Log-System | nach Größe: je Container höchstens `LOG_MAX_FILE` × `LOG_MAX_SIZE` (3 × 10 MB), älteres wird überschrieben; im zentralen Log-System `[30 Tage]` | automatisch (IT-Sicherheitskonzept S3) | Konfiguration |
| D13 | Backups von `./data` | `[Backup-System]` | Rotation `[14 Tage]` | automatisch durch das Backup-System | Backup-Protokoll |
| D13a | Tägliche Kopien der Datenbank | `data/backups/protokoll-JJJJ-MM-TT.db` | die letzten `DB_BACKUP_KEEP` (7) Tage | automatisch durch die Anwendung | Log des Backends |
| D13b | Kopien von Hand und vor Schema-Updates | `data/backups/protokoll-manuell-….db`, `protokoll-vor-schema-….db` | `[nach erfolgreichem Update / spätestens 14 Tage]` | von Hand durch den Betreiber | – |
| D17 | JSON-Dateien aus der Zeit vor der Datenbank | `data/auth/`, `data/groups/`, `data/jobs/`, `data/audit/`, JSON-Dateien in `data/sessions/<id>/` | nach der geprüften Übernahme (Anforderung 43) und Freigabe durch den Betreiber; Sitzungsordner verschwinden ohnehin mit der Sitzung | von Hand: `python -m migrate_json --remove-json --yes` | Ausgabe des Befehls |
| D14 | Anfragen an den LLM-Endpunkt (Texte) | LLM-Server | dürfen dort nicht gespeichert werden; nur flüchtig im Arbeitsspeicher | Konfiguration des LLM-Servers (Request-Logging aus), vertraglich bei Dienstleistern | Bestätigung des Betreibers des Endpunkts |
| D15 | Browserdaten am Arbeitsplatz | lokaler Speicher des Browsers | Darstellungsvorlieben und gewählte Gruppe, eine zufällige Browser-ID; keine Inhalte. API-Antworten (Ton, Transkripte) werden nicht zwischengespeichert (`no-store`). | entfällt (keine personenbezogenen Inhalte) | – |
| D16 | Heruntergeladene Exporte beim Nutzer | Dienst-PC, Netzlaufwerk | nach Übernahme in das führende System | von Hand durch den Nutzer; Dienstanweisung | – |

### Begründung der Fristen

- **D1 (7 Tage nach der letzten Änderung):** Die Niederschrift entsteht üblicherweise in den Tagen nach der
  Sitzung. Jede Bearbeitung verlängert die Frist, sodass eine laufende Bearbeitung nicht abgeschnitten wird. Längere
  Fristen je Gruppe nur mit Begründung (z. B. Genehmigung der Niederschrift erst in der nächsten Sitzung), höchstens
  `[SESSION_RETENTION_DAYS_MAX = … Tage]`. Vor einer Verkürzung zeigt die Anwendung, wie viele Sitzungen dadurch
  gelöscht werden.
- **D4:** Die Einwilligung trägt die Speicherung nur, solange der Zweck besteht (Mitgliedschaft im Gremium).
- **D7, D10 (12 Monate):** Nachvollziehbarkeit von Sicherheitsereignissen; mit dem Personalrat abzustimmen.
- **D13:** Backups sollen gelöschte Sitzungen nicht wesentlich länger halten als die Anwendung selbst. Bei
  Standardfrist 7 Tage und Rotation 14 Tage liegt eine Sitzung höchstens etwa 3 Wochen nach der letzten Änderung
  noch in einem Backup.
- **D13a (7 Tage):** Eine gelöschte Sitzung steht bis zu 7 Tage lang noch in den täglichen Kopien der Datenbank
  (Transkript, Arbeitsstand, Zusammenfassungen; der Ton nicht). Das liegt innerhalb der Rotation von D13.

## 3. Verantwortlichkeiten

| Aufgabe | Verantwortlich |
|---|---|
| Fristen je Gruppe festlegen | Administrator auf Weisung von `[fachlich verantwortliche Stelle]` |
| Sitzungen nach Übernahme der Niederschrift vorzeitig löschen (empfohlen) | protokollführende Person bzw. Gruppe |
| Sprecherprofile bei Widerruf oder Ausscheiden löschen; jährliche Überprüfung | Gruppe, `[Leitung Gremienbüro]` |
| Konten sperren und löschen, Gruppen auflösen | Administratoren |
| Backup-Rotation, Log-Begrenzung, Datenträgervernichtung | Serverbetrieb |
| Löschung beim LLM-Betreiber sicherstellen | `[Stelle]`, ggf. über den Auftragsverarbeitungsvertrag |
| Kontrolle dieses Konzepts | Datenschutzbeauftragte(r), `[jährlich]` |

## 4. Besondere Fälle

### 4.1 Widerruf einer Einwilligung, Löschantrag (Art. 17)

1. Eingang bei `[Stelle]`, Weiterleitung an die Gruppe des Gremiums.
2. Sprecherprofil der Person löschen (D4). Stimm-Fingerabdrücke in laufenden Sitzungen fallen mit D1 weg.
3. Auf Wunsch auch Sitzungen löschen, in denen die Person spricht, soweit sie für die Niederschrift nicht mehr
   erforderlich sind.
4. Antwort an die Person innerhalb eines Monats (Art. 12 Abs. 3), Vorgang mit Datum festhalten.

Backups werden nicht einzeln bereinigt; die Daten fallen mit der Rotation weg. Wird ein Backup vorher
wiederhergestellt, gilt 4.2.

### 4.2 Wiederherstellung aus einem Backup

- Abgelaufene Sitzungen löscht die Anwendung nach dem Start innerhalb einer Stunde von selbst, weil die Frist an der
  gespeicherten letzten Änderung hängt.
- **Von Hand gelöschte** Sitzungen und Sprecherprofile kämen mit dem Backup zurück. Nach jeder Wiederherstellung
  prüft der Serverbetrieb mit einem Administrator im Änderungsprotokoll die Ereignisse `session_deleted`,
  `speaker_profile_deleted`, `group_deleted` und `account_deleted` seit dem Stand des Backups und löscht die
  betroffenen Objekte erneut. Das Änderungsprotokoll dafür aus dem laufenden System sichern, bevor wiederhergestellt
  wird.

### 4.3 Aufbewahrung über die Frist hinaus

Eine längere Aufbewahrung einzelner Aufnahmen (z. B. bei Einwendungen gegen die Niederschrift) erfolgt nicht in der
Anwendung, sondern durch Export des Tons und Ablage im führenden System nach dessen Regeln. Die Frist einer ganzen
Gruppe wird dafür nicht verlängert.

### 4.4 Außerbetriebnahme

Beim Abschalten des Verfahrens: Export der noch benötigten Niederschriften, danach Löschen von `./data` und
Vernichtung bzw. sicheres Löschen der Datenträger und Backups nach BSI CON.6 / DIN 66399
(Schutzklasse `[3]`). Die Verschlüsselung der Datenträger (IT-Sicherheitskonzept S1) erlaubt das Löschen durch
Vernichten des Schlüssels.

### 4.5 Technische Art der Löschung

Die Anwendung löscht Dateien über das Dateisystem (kein Überschreiben). Auf SSDs ist ein sicheres Überschreiben
ohnehin nicht zuverlässig möglich; den Schutz gelöschter Reste übernimmt die Verschlüsselung des Datenträgers.

## 5. Nachweis und Kontrolle

- Im Änderungsprotokoll (Verwaltung → Änderungsprotokoll, Filter „Ereignis“) sind alle Löschungen aus D1, D4, D6,
  D7 und D10 mit Zeit und Akteur nachvollziehbar; automatische mit dem Akteur „system“. Die Einträge selbst werden
  nach 12 Monaten gelöscht.
- `[Jährlich]` prüft `[Stelle]` stichprobenartig:
  - Liegen in der Sitzungsliste Sitzungen, die älter als die Frist ihrer Gruppe sind? (Erwartung: nein)
  - Gibt es Sprecherprofile ohne vorliegende Einwilligung oder von ausgeschiedenen Mitgliedern?
  - Entspricht die Backup-Rotation D13, die Log-Begrenzung D12?
  - Hat der Betreiber des LLM-Endpunkts bestätigt, dass Anfragen nicht gespeichert werden (D14)?
- Ergebnis mit Datum festhalten: `[Ablageort]`.
