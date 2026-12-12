# Datenschutz-Folgenabschätzung (Art. 35 DSGVO)

Stand: 2026-12-12 · Entwurf auf Grundlage der Anwendung bis Anforderung 35

Dieser Entwurf beschreibt das Verfahren so, wie die Software es umsetzt, und bewertet die Risiken. Rechtsgrundlagen,
Einsatzentscheidungen und die abschließende Bewertung trifft der Verantwortliche; Felder in `[eckigen Klammern]`
füllt er aus. Die Stellungnahme der/des Datenschutzbeauftragten (Art. 35 Abs. 2) gehört in Abschnitt 9.

Zugehörige Unterlagen: [Berechtigungskonzept](berechtigungskonzept.md),
[IT-Sicherheitskonzept mit TOMs](it-sicherheitskonzept.md), [Löschkonzept](loeschkonzept.md). Begriffe:
[`CONTEXT.md`](../../CONTEXT.md).

| | |
|---|---|
| Verantwortlicher | `[Behörde]` |
| Verfahren | Protokollierungsassistenz |
| Fachlich verantwortlich | `[Name, Funktion]` |
| Datenschutzbeauftragte(r) | `[Name]` |
| Erstellt von / am | `[Name]`, `[Datum]` |
| Nächste Überprüfung | `[Datum, spätestens 12 Monate]` und bei jeder wesentlichen Änderung |

## 1. Erforderlichkeit der Folgenabschätzung

Nach den Kriterien der Leitlinien der Artikel-29-Gruppe (WP 248) und der Liste der Aufsichtsbehörden („Muss-Liste“
nach Art. 35 Abs. 4) treffen zu:

| Kriterium | trifft zu | Begründung |
|---|---|---|
| Besondere Kategorien personenbezogener Daten (Art. 9) | ja | Stimm-Fingerabdrücke in Sprecherprofilen dienen der Identifizierung (biometrische Daten). Nichtöffentliche Sitzungsteile können Gesundheits-, Sozial- oder Personaldaten Dritter enthalten. |
| Neue Technologien | ja | Spracherkennung, Sprechererkennung und Zusammenfassung durch ein Sprachmodell (KI) |
| Vertrauliche oder höchstpersönliche Daten | ja | nichtöffentliche Beratungen, wörtliche Äußerungen |
| Betroffene in Abhängigkeit oder ohne echte Wahl | teilweise | Beschäftigte der Verwaltung; Mandatsträger in einer Sitzung, die aufgenommen wird |
| Abgleich oder Zusammenführung von Datenbeständen | teilweise | Abgleich der Stimmen einer neuen Sitzung mit gespeicherten Sprecherprofilen |
| Umfang | nein | etwa 20 Nutzer, einige Gremien, kurze Speicherfristen |

Zwei oder mehr Kriterien sind erfüllt, die Verarbeitung biometrischer Daten zur Identifizierung steht auf der
Muss-Liste. **Eine Folgenabschätzung ist erforderlich.**

## 2. Systematische Beschreibung der Verarbeitung

### 2.1 Zweck

Unterstützung bei der Erstellung von Niederschriften (Protokollen) über Sitzungen von Gremien und bei Diktaten:

1. Ton der Sitzung aufnehmen (im Browser) oder eine vorhandene Aufnahme hochladen;
2. automatisch in Text umwandeln (Transkription), Sprecher unterscheiden (Diarisierung);
3. Sätze den Tagesordnungspunkten zuordnen (von Hand oder per Sprachmodell vorgeschlagen);
4. je Tagesordnungspunkt einen **Entwurf** des Protokolltextes vom Sprachmodell erzeugen lassen;
5. den Entwurf prüfen, bearbeiten und als Word- oder Markdown-Datei exportieren.

Die Niederschrift selbst entsteht durch die protokollführende Person und wird im führenden System
(`[Ratsinformationssystem / E-Akte]`) abgelegt. Die Anwendung ist ein Hilfsmittel mit kurzer Speicherdauer, kein
Archiv. Optional, nur auf ausdrückliche Aktion: **Sprecherprofile**, damit wiederkehrende Personen in späteren
Sitzungen automatisch benannt werden.

Nicht Zweck: Leistungs- oder Verhaltenskontrolle der Beschäftigten oder der Mandatsträger, Veröffentlichung von
Aufnahmen, Wortprotokolle für Dritte.

### 2.2 Betroffene Personen

| Gruppe | Wie betroffen |
|---|---|
| Mitglieder des Gremiums (Mandatsträger) | Stimme, Äußerungen, Name als Sprecher, ggf. Sprecherprofil |
| Teilnehmende Beschäftigte der Verwaltung, Sachverständige, Gäste | wie oben |
| Personen, über die in der Sitzung gesprochen wird | Nennung in Ton, Transkript und Protokoll (z. B. Antragsteller, Bewerber, Leistungsempfänger) |
| Nutzer der Anwendung (Beschäftigte) | Konto, Anmeldungen, Einträge im Änderungsprotokoll |
| Bei Videokonferenzen: entfernte Teilnehmende | Ton über die Funktion „Computer-Ton“ (ADR-0011) |

### 2.3 Daten

| Datenart | Inhalt | Art. 9? | Speicherdauer (Standard) |
|---|---|---|---|
| Ton | Aufnahme der Sitzung (MP3), während einer Live-Aufnahme in Abschnitten | möglich (Inhalt) | Frist der Gruppe, Standard 7 Tage nach letzter Änderung |
| Einladung | PDF mit Tagesordnung | möglich | wie Ton |
| Transkript, Korrekturen, Zuordnungen, Sprechernamen | Text jedes Satzes mit Zeit und Sprecher | möglich | wie Ton |
| Zusammenfassungen | Entwurf je Tagesordnungspunkt und eine Vorversion | möglich | wie Ton |
| Stimm-Fingerabdrücke der Sitzung | Zahlenvektoren je erkanntem Sprecher | **ja** (biometrisch) | wie Ton |
| Sprecherprofile | Name und bis zu 10 Stimm-Fingerabdrücke | **ja** (biometrisch) | bis zum Löschen, Widerruf oder Auflösen der Gruppe; jährliche Überprüfung (Löschkonzept) |
| Konten | Benutzername, Anzeigename, Rolle, Gruppen, Passwort-Hash | nein | bis zur Löschung, frühestens 12 Monate nach letztem Protokolleintrag |
| Anmeldungen | Gerät (Browser, Betriebssystem), IP-Adresse, Zeiten | nein | bis zum Ablauf (12 h ohne Nutzung bzw. höchstens 30 Tage) |
| Änderungsprotokoll | Zeit, Ereignis, handelnde Person, IP-Adresse, betroffenes Objekt | nein | 12 Monate |
| Exporte | Word-, Markdown-, Ton-Dateien | möglich | auf dem Server nur während des Downloads; danach beim Nutzer (Löschkonzept) |

Einzelheiten und Löschregeln: [Löschkonzept](loeschkonzept.md).

### 2.4 Systeme und Datenflüsse

```
Browser (Dienst-PC)
   │ https
   ▼
Reverse-Proxy der IT ──► Frontend-Container (nginx, Port 3000, nur für den Proxy erreichbar)
                              │ internes Docker-Netz
                              ▼
                         Backend-Container (FastAPI)
                           ├─ Transkription (WhisperX) und Diarisierung (pyannote) auf der eigenen GPU
                           ├─ Speicher ./data (Dateien, kein Datenbankserver)
                           └─ https/http ──► LLM-Endpunkt (OpenAI-kompatibel)
                                               `[eigener Server / Dienstleister, Standort]`
```

- **Spracherkennung und Sprechererkennung laufen vollständig auf dem eigenen Server.** Die Modelle und Sprachdaten
  sind im Image enthalten, die Bibliotheken sind auf offline gestellt; zur Laufzeit geht nichts an Dritte (geprüft mit
  einer Transkription ohne Netz).
- **An den LLM-Endpunkt** gehen Texte: der Text der Einladung (Tagesordnung auslesen), Sätze des Transkripts mit
  Sprechernamen (Zuordnungsvorschlag, Zusammenfassung), Titel der Tagesordnungspunkte und die Prompts. Kein Ton,
  keine Stimm-Fingerabdrücke, keine Konten.
- Keine Telemetrie, keine externen Schriften oder Skripte im Browser.
- Im Browser bleiben nur Darstellungsvorlieben (Spaltenbreiten, gewählte Gruppe) und eine zufällige Browser-ID.
  Eine laufende Aufnahme puffert Abschnitte nur im Arbeitsspeicher, bis der Server sie bestätigt.

### 2.5 Empfänger

| Empfänger | Daten | Rolle |
|---|---|---|
| Mitglieder der Gruppe | alle Daten der Sitzungen und Sprecherprofile der Gruppe | intern |
| Administratoren der Anwendung | alle Sitzungen; Konten; Änderungsprotokoll | intern, Zugriffe auf fremde Gruppen protokolliert |
| Serverbetrieb | alle Daten auf Dateiebene | intern `[oder Auftragsverarbeiter]` |
| Betreiber des LLM-Endpunkts | Texte, siehe 2.4 | `[intern / Auftragsverarbeiter mit Vertrag nach Art. 28]` |
| Gremium, Öffentlichkeit | nur die fertige Niederschrift über das führende System | außerhalb des Verfahrens |

Keine Übermittlung in Drittländer, sofern der LLM-Endpunkt in der EU bzw. im eigenen Haus betrieben wird.
`[prüfen und eintragen]`

## 3. Rechtsgrundlagen

Vom Verantwortlichen zu prüfen und zu ergänzen. Vorschlag:

| Verarbeitung | Rechtsgrundlage |
|---|---|
| Aufnahme, Transkription und Entwurf zur Erstellung der Niederschrift | Art. 6 Abs. 1 lit. e, Abs. 3 DSGVO i. V. m. der Pflicht zur Niederschrift `[§ … Gemeinde-/Landkreisordnung]` und `[§ … Geschäftsordnung des Gremiums: Zulässigkeit von Tonaufnahmen zur Protokollerstellung]` |
| Besondere Kategorien in Sitzungsinhalten | Art. 9 Abs. 2 lit. g DSGVO i. V. m. `[§ … Landesdatenschutzgesetz]`, soweit für die Niederschrift erforderlich |
| Sprecherprofile (biometrisch) | **Einwilligung** nach Art. 9 Abs. 2 lit. a DSGVO, schriftlich oder elektronisch, freiwillig, jederzeit widerruflich (Vorlage: Anhang A). Ohne Einwilligung kein Profil. |
| Konten, Anmeldungen, Änderungsprotokoll | Art. 6 Abs. 1 lit. c/e i. V. m. Art. 32 DSGVO; für Beschäftigte `[§ … Landesdatenschutzgesetz / Beschäftigtendatenschutz]` und `[Dienstvereinbarung]` |

**Strafrecht:** Das nichtöffentlich gesprochene Wort darf nur mit Befugnis aufgenommen werden (§ 201 StGB).
Öffentliche Sitzungsteile und solche, in denen die Geschäftsordnung die Aufnahme zur Protokollerstellung erlaubt,
sind abgedeckt; sonst braucht es das Einverständnis aller Anwesenden, auch der entfernten Teilnehmenden einer
Videokonferenz. Die Anwendung weist bei der Live-Aufnahme mit Computer-Ton darauf hin.

## 4. Notwendigkeit und Verhältnismäßigkeit

| Grundsatz | Umsetzung |
|---|---|
| Zweckbindung | Gruppen trennen die Arbeitsbereiche; Sprecherprofile gelten nur in ihrer Gruppe und sind nicht übertragbar. Keine Auswertung über Sitzungen hinweg außer dem ausdrücklichen Profilabgleich. |
| Datenminimierung | Stimm-Fingerabdrücke entstehen nur bei der Sprechererkennung; „Nur eine Person spricht“ (Diktat) überspringt sie. Profile nur auf ausdrückliche Aktion. Das Änderungsprotokoll erfasst keine Lesezugriffe von Gruppenmitgliedern. |
| Speicherbegrenzung | automatische Löschung nach der Frist der Gruppe (Standard 7 Tage nach letzter Änderung, Höchstwert vom Betreiber festgelegt); Abschnittsdateien werden nach dem Zusammenfügen gelöscht. Siehe Löschkonzept. |
| Richtigkeit | Transkript und Entwurf sind ausdrücklich Entwürfe; Korrekturen von Hand, Zuordnungen und Texte sind vor dem Export prüfbar; automatisch eingetragene Sprechernamen sind gekennzeichnet. Verantwortlich für den Inhalt der Niederschrift bleibt die protokollführende Person. |
| Integrität und Vertraulichkeit | Anmeldung, Gruppen, Verschlüsselung auf dem Transportweg und am Speicherort (Betreiber), siehe IT-Sicherheitskonzept |
| Transparenz | Information der Teilnehmenden vor der Aufnahme (Anhang B); Information der Nutzer über das Änderungsprotokoll (Dienstvereinbarung) |
| Kein milderes Mittel | Ohne Aufnahme bleibt nur die Mitschrift von Hand. Die Aufnahme verkürzt die Protokollerstellung erheblich und verbessert die Vollständigkeit; die kurze Speicherdauer begrenzt den Eingriff. Externe Cloud-Dienste zur Transkription sind bewusst nicht vorgesehen. |

### 4.1 Rechte der Betroffenen

| Recht | Umsetzung |
|---|---|
| Information (Art. 13/14) | Hinweis vor der Aufnahme bzw. in der Einladung (Anhang B); Einwilligungstext für Profile (Anhang A) |
| Auskunft (Art. 15) | Die Anwendung hat keine Personensuche über alle Sitzungen. Vorgehen: Sitzungen der betreffenden Zeit in der Gruppe öffnen, Transkriptsuche nach dem Namen, Sprecherprofil in den Einstellungen. Wegen der kurzen Frist meist nur wenige Sitzungen. |
| Berichtigung (Art. 16) | Korrektur von Sätzen und Sprechernamen in der Sitzung; Umbenennen von Profilen |
| Löschung, Widerruf (Art. 17, Art. 7 Abs. 3) | Sprecherprofil sofort löschbar; Sitzung löschbar; im Übrigen automatische Löschung nach Frist |
| Widerspruch (Art. 21) | Einzelfallprüfung durch `[Stelle]`; bei Widerspruch gegen die Aufnahme wird für diesen Sitzungsteil nicht aufgenommen |
| Keine automatisierte Einzelentscheidung (Art. 22) | Es werden keine Entscheidungen über Personen getroffen; alle Texte prüft ein Mensch. |

## 5. Risikobewertung

Bewertung nach Eintrittswahrscheinlichkeit und Schwere des Schadens für die Betroffenen (je: gering, begrenzt,
substanziell, groß), Risiko daraus: **gering**, **mittel**, **hoch**. „Vorher“ ohne die Maßnahmen, „nachher“ mit den
umgesetzten und den als Pflicht vorgesehenen Maßnahmen.

| Nr. | Risiko | Schwere | Wahrscheinl. vorher | Risiko vorher | Maßnahmen (Kurzform, Nummern aus dem IT-Sicherheitskonzept) | Wahrscheinl. nachher | Risiko nachher |
|---|---|---|---|---|---|---|---|
| R1 | Unbefugte Kenntnis nichtöffentlicher Inhalte durch Beschäftigte anderer Bereiche | groß | substanziell | hoch | Anmeldung, Gruppen, Prüfung im Backend (Z1–Z4, Z6); Rezertifizierung (O3) | gering | mittel |
| R2 | Kontoübernahme oder Angriff aus dem internen Netz | groß | begrenzt | hoch | Passwortregeln, Wartezeiten, https, Cookie-Schutz, keine offenen Ports, Firewall, Updates, Sicherheits-Header (Z1, Z2, N1–N4, B1, B3) | gering | mittel |
| R3 | Zweckentfremdung der Stimmprofile (Identifizierung ohne Einwilligung, Auswertung über Gruppen hinweg) | groß | begrenzt | hoch | Profile nur ausdrücklich, nur mit Einwilligung, nur in der Gruppe, löschbar, protokolliert (Z5, O5); jährliche Überprüfung (Löschkonzept) | gering | mittel |
| R4 | Falsche Inhalte im Protokoll (Hörfehler, falscher Sprecher, erfundene Aussagen des Sprachmodells) mit Folgen für den Ruf oder Rechtsfolgen | substanziell | substanziell | hoch | Entwurfscharakter, Prüfung durch die protokollführende Person, Kennzeichnung automatischer Namen, Zugriff auf den Ton je Satz (T3, T4); Einweisung (O6) | begrenzt | mittel |
| R5 | Abfluss von Sitzungsinhalten an den Betreiber des Sprachmodells oder Speicherung dort | groß | begrenzt | hoch | LLM im eigenen Haus oder mit Vertrag nach Art. 28, keine Speicherung von Anfragen, verschlüsselte Verbindung, kein Internetzugang des Servers (N5–N7, O4) | gering | mittel ¹ |
| R6 | Zu lange Speicherung, Kopien außerhalb der Anwendung (Downloads, Backups, Browser-Cache) | substanziell | substanziell | hoch | automatische Löschung, kurze Backup-Rotation, Regeln für Exporte, kein Caching der Inhalte, begrenzte Logs (Löschkonzept, S2–S4, V2) | begrenzt | mittel |
| R7 | Leistungs- und Verhaltenskontrolle der Beschäftigten über das Änderungsprotokoll | begrenzt | begrenzt | mittel | keine Lesezugriffe von Mitgliedern protokolliert, Einsicht nur für Administratoren, 12 Monate, Dienstvereinbarung (O2) | gering | gering |
| R8 | Heimliche oder nicht befugte Aufnahme (§ 201 StGB), v. a. entfernter Teilnehmender bei Videokonferenzen | groß | begrenzt | hoch | Hinweis in der Anwendung, Information vor der Sitzung (Anhang B), Regelung in der Geschäftsordnung, Dienstanweisung (O1) | gering | mittel |
| R9 | Missbrauch durch Administratoren oder Serverbetrieb (Zugriff auf alle Inhalte) | groß | gering | mittel | wenige benannte Personen, Protokollierung jedes Zugriffs auf fremde Gruppen, Serverzugang beschränkt, Rezertifizierung, Log außerhalb des Servers (Z7, Z8, O3, T5) | gering | mittel ² |
| R10 | Verlust oder Nichtverfügbarkeit der Aufnahme, bevor die Niederschrift fertig ist | substanziell | begrenzt | mittel | Abschnitte laufend auf dem Server, Backup, Jobs überstehen Neustarts (V1, V2, V4) | gering | gering |
| R11 | Betroffenenrechte nicht oder zu spät erfüllt (Auskunft ohne Personensuche) | begrenzt | begrenzt | mittel | kurzer Bestand wegen kurzer Frist, beschriebenes Vorgehen (4.1) | gering | gering |

¹ Wird der LLM-Endpunkt von einem externen Anbieter außerhalb der eigenen Kontrolle betrieben, bleibt R5 **hoch**;
dann ist eine Konsultation der Aufsichtsbehörde (Art. 36) zu prüfen.
² Lässt sich nicht weiter senken, weil der Serverbetrieb technisch alle Daten lesen kann; organisatorisch begrenzt.

## 6. Maßnahmen

Die technischen und organisatorischen Maßnahmen sind im [IT-Sicherheitskonzept](it-sicherheitskonzept.md)
(Abschnitt 4) mit Nummer und Stand aufgeführt. **Voraussetzung für den Betrieb** sind insbesondere:

1. Einwilligungsverfahren für Sprecherprofile (Anhang A) – oder Sprecherprofile organisatorisch nicht nutzen.
2. Information der Teilnehmenden vor jeder Aufnahme (Anhang B) und Regelung in der Geschäftsordnung.
3. LLM-Endpunkt im eigenen Haus oder Auftragsverarbeitungsvertrag; Protokollierung von Anfragen dort abgeschaltet.
4. https über den Reverse-Proxy, Firewall für Port 3000, verschlüsselte Datenträger für `./data` und Backups.
5. Dienstvereinbarung mit dem Personalrat zum Änderungsprotokoll.
6. Benannte Administratoren und Serverbetreuer, Berechtigungskonzept in Kraft.
7. Einweisung der Nutzer: Entwurfscharakter der KI-Texte, Prüfpflicht, Umgang mit Exporten (auch Art. 4 KI-VO,
   KI-Kompetenz).

## 7. Restrisiko und Ergebnis

Mit den Maßnahmen aus Abschnitt 6 verbleiben **mittlere** Restrisiken (R1–R6, R8, R9), keine hohen. Eine vorherige
Konsultation der Aufsichtsbehörde nach Art. 36 DSGVO ist dann nicht erforderlich (Ausnahme: Fußnote 1 zu R5).

Entscheidung des Verantwortlichen:

☐ Die Verarbeitung wird mit den genannten Maßnahmen aufgenommen.
☐ Die Verarbeitung wird ohne Sprecherprofile aufgenommen.
☐ Die Verarbeitung wird nicht aufgenommen / zurückgestellt.

`[Ort, Datum, Unterschrift Behördenleitung oder Beauftragte(r)]`

## 8. Überprüfung

Die Folgenabschätzung wird überprüft, wenn sich das Verfahren wesentlich ändert, insbesondere:

- anderer LLM-Endpunkt oder Anbieter, Wechsel in eine Cloud;
- neue Funktionen, die Daten über Gruppen oder Sitzungen hinweg auswerten;
- Anschluss an das Active Directory oder andere Systeme;
- längere Speicherfristen als `[Höchstwert SESSION_RETENTION_DAYS_MAX]`;
- Sicherheitsvorfälle;

sonst spätestens nach `[12 Monaten]`.

## 9. Stellungnahme der/des Datenschutzbeauftragten

`[Text, Datum, Name]`

## 10. Beteiligung

| Beteiligte | Datum | Ergebnis |
|---|---|---|
| Personalrat | | |
| IT-Sicherheitsbeauftragte(r) | | |
| Gremium / Vorsitz (Geschäftsordnung) | | |
| Betroffene bzw. ihre Vertreter (Art. 35 Abs. 9), z. B. Fraktionsvorsitzende | | |

## Anhang A: Einwilligung in ein Sprecherprofil (Vorlage)

> **Einwilligung in die Speicherung eines Stimmprofils**
>
> Um Niederschriften der Sitzungen des `[Gremiums]` schneller zu erstellen, nimmt `[Behörde]` die Sitzungen auf und
> wandelt sie mit einer Software auf eigenen Servern in Text um. Die Software kann Sprecher automatisch erkennen,
> wenn für sie ein **Stimmprofil** gespeichert ist. Das Stimmprofil besteht aus Ihrem Namen und bis zu zehn
> mathematischen Merkmalen Ihrer Stimme. Es ist ein biometrisches Datum (Art. 9 DSGVO).
>
> Das Profil wird nur für die Niederschriften des `[Gremiums]` genutzt, nur von `[Gremienbüro]`, und nicht an Dritte
> weitergegeben. Es wird gelöscht, wenn Sie Ihre Einwilligung widerrufen oder aus dem Gremium ausscheiden.
>
> Die Einwilligung ist freiwillig. Ohne sie werden Sie in der Niederschrift von Hand benannt; Nachteile entstehen
> Ihnen nicht. Sie können die Einwilligung jederzeit ohne Angabe von Gründen widerrufen bei `[Stelle, E-Mail]`; die
> Verarbeitung bis zum Widerruf bleibt rechtmäßig.
>
> ☐ Ich willige ein, dass ein Stimmprofil von mir gespeichert und zur Erkennung in den Sitzungen des `[Gremiums]`
> verwendet wird.
>
> Name, Datum, Unterschrift

Die Einwilligungen werden bei `[Stelle]` aufbewahrt. Vor „Als Profil speichern“ prüft die protokollführende Person,
dass eine Einwilligung vorliegt.

## Anhang B: Hinweis an die Teilnehmenden (Vorlage)

Für die Einladung bzw. zu Beginn der Sitzung:

> Die Sitzung wird zur Erstellung der Niederschrift aufgenommen. Die Aufnahme wird auf Servern von `[Behörde]`
> automatisch in Text umgewandelt; ein Sprachmodell `[im eigenen Haus]` erstellt daraus einen Entwurf, den die
> Protokollführung prüft. Aufnahme und Entwurf werden nach spätestens `[7]` Tagen ohne weitere Bearbeitung gelöscht;
> maßgeblich ist allein die Niederschrift. Wer der Aufnahme eines Redebeitrags widersprechen möchte, sagt dies bitte
> vorher; dieser Teil wird dann nicht aufgenommen. Weitere Informationen nach Art. 13 DSGVO: `[Fundstelle]`.
