# CLAUDE.md – snapshots

Kontext für Claude Code. Sprache im Projekt: **Deutsch**.

## Zweck

Erzeugt statische Seiten auf GitHub Pages, die per **EasySignage auf einem Samsung TV (Tizen, 1920×1080)**
angezeigt werden:

- 3 Snapshot-Seiten (`public/<ID>/`): Bild von einer geheimen URL, Vollbild
- Wochenkalender Mo–Fr (`public/calendar/`) aus einer ICS-Quelle
- Startseite mit Links (`public/index.html`)

Repo und Pages sind **öffentlich**, ebenso die Action-Logs.

## Dateien

- `.github/workflows/snapshots.yml` – baut alles und deployt auf Pages. Erzeugt `safe_fetch.sh` inline per Heredoc.
- `.github/workflows/erstelle_kalender.py` – ICS → HTML (`public/calendar/index.html`)
- `.github/workflows/repo-keepalive.yml` – wöchentlich; leerer Commit, wenn `main` ≥ 45 Tage still ist
  (GitHub deaktiviert geplante Workflows nach 60 Tagen ohne Aktivität)
- `.github/workflows/tests.yml` – führt die Regressionstests bei jedem PR und Push auf `main` aus
- `.github/dependabot.yml` – monatlicher Sammel-PR für die per Commit-SHA gepinnten Actions
- `tests/test_erstelle_kalender.py` – Regressionstests für das Kalender-Skript (präparierte ICS je Fall)
- `tests/test_safe_fetch.py` – Tests für `safe_fetch.sh` (aus dem Workflow extrahiert, gegen lokalen HTTP-Server;
  prüft auch, dass die Snapshot-`index.html` byte-identisch bleibt)
- `requirements.txt` – feste Python-Paketversionen (von beiden Workflows installiert)
- `assets/riverty-logomark-green.svg` – Logo, wird als `data:`-URI in den Kalender eingebettet
  (Quelle: `cdn.riverty.design`; kein Abruf zur Laufzeit)

Secrets: `PHANTOMJS_URL_470`, `PHANTOMJS_URL_166`, `PHANTOMJS_URL_287`, `ICS_CALENDAR_URL`.

## Fachliche Entscheidungen (vom Nutzer festgelegt)

- **Kalender zeigt nur Termine mit „Küchendienst“ oder „Materialausgabe“ im Titel**
  (`ANZUZEIGENDE_BEGRIFFE`); `CLASS:PRIVATE`/`CONFIDENTIAL` nie. Gefiltert wird nur nach Titel,
  nicht danach, ob ganztägig.
- **Keine Anzeige des Bildalters** auf den Snapshot-Seiten. Die Fußzeile „Kalender zuletzt aktualisiert am …“
  dient als Kontrolle, wann der Workflow zuletzt lief.
- **Aussehen nicht ändern** – Snapshots und Kalender füllen das Bild auf dem TV korrekt.
  Hinweis: In `safe_fetch.sh` steht im CSS `100%%` (durch `printf '%s'` wörtlich, eigentlich ungültig).
  Auf dem TV passt es trotzdem → bewusst so gelassen; nicht ohne Rückfrage „reparieren“.

## Technische Hinweise

- Anzeige-Zeitzone fest `Europe/Vienna`. RRULE-`UNTIL` wird in `build_rrules()` selbst nach UTC umgerechnet,
  weil dateutil sonst Ganztags-/Floating-Serien mit Enddatum ablehnt (früherer Bug: Serien fehlten still).
- Serien werden **in der Zeitzone ihres DTSTART** expandiert (`serien_start()`, RFC 5545): eine UTC-Serie
  bleibt auf derselben UTC-Zeit (in Wien nach der Zeitumstellung 1 h verschoben), eine TZID-Serie behält
  ihre Ortszeit. Erst die einzelnen Vorkommen werden nach Wien umgerechnet. Ganztägige und „floating“
  Termine gelten als Wiener Zeit. Früher wurde in Wiener Ortszeit expandiert → UTC-Serien 1 h falsch und
  verschobene Einzeltermine (RECURRENCE-ID) doppelt.
- Overrides werden über (UID, Zeitpunkt der RECURRENCE-ID) zugeordnet; verglichen wird der Zeitpunkt,
  nicht die Uhrzeit-Schreibweise, daher auch zonenübergreifend korrekt.
- `EXDATE;VALUE=DATE` schließt **alle Vorkommen an diesem Kalendertag** (Wiener Datum) aus;
  EXDATE mit Uhrzeit nur genau dieses Vorkommen.
- Geänderte Einzeltermine **erben CLASS der Serie** über die UID: Overrides einer Serie mit
  `CLASS:PRIVATE`/`CONFIDENTIAL` werden nie angezeigt, auch ohne eigenes CLASS.
- Fehlermeldungen dürfen **keine Secret-URLs und keine Termininhalte** enthalten (öffentliche Logs):
  keine Exception-Texte von `requests` oder des ICS-Parsers ausgeben, nur den Fehlertyp; Termine nur über
  ihre laufende Nummer in der ICS-Datei benennen („Termin Nr. 3“), nie Titel, Ort o. Ä.;
  curl für Secret-URLs ohne `-S`.
- Paketversionen sind in `requirements.txt` fest (`requests`, `icalendar`, `python-dateutil`); Python 3.11.
  Nur von Hand aktualisieren, danach Tests laufen lassen.
- Actions sind per Commit-SHA gepinnt (Kommentar `# v4` usw. dahinter); Dependabot schlägt Updates vor.
- Aufbau Kalender-Skript: `lade_ics()` → `parse_ics()` → `WochenSammler(...).sammeln()` → `render_html()`.
- Fehlerverhalten: Kalender nicht erstellbar → veröffentlichter Stand wird übernommen (nur wenn er die
  Kalenderstruktur `class="grid"` enthält). Ist auch der nicht abrufbar, bricht der Lauf **bewusst** ab: Ein
  Deploy ohne Kalender würde die Kalenderseite durch einen 404 ersetzen; so bleibt die zuletzt
  veröffentlichte Seite komplett online. Snapshot nicht ladbar
  → altes Bild bleibt (`::warning::`). Pages-Deploy wird bei Fehler nach 60 s einmal wiederholt.
- Snapshot-Platzhalter (schwarzes 1×1-PNG) nur beim echten Erstlauf, also wenn das veröffentlichte Bild
  HTTP 404 liefert. Ist es aus anderem Grund nicht abrufbar (Netzwerk, 5xx) und die Quelle liefert auch nichts,
  bricht der Lauf ab (`::error::`), damit kein gutes Bild durch den Platzhalter ersetzt wird.
- Einzelne fehlerhafte Termine werden übersprungen und als `::warning::` gezählt (nur Anzahl, keine Inhalte).
  Scheitert mehr als die Hälfte (`MAX_FEHLERANTEIL`), endet das Skript mit Code 3 → alter Kalender bleibt,
  statt eines leeren. Unerwartete Ausnahmen fängt `main()` ab und meldet nur den Typ (kein Traceback im Log).
- Am Wochenende zeigt der Kalender die vergangene Woche (bisher so akzeptiert).
- Alle Seiten (Snapshots und Kalender) laden sich per `<meta http-equiv="refresh" content="1800">` alle
  30 Minuten selbst neu, unabhängig davon, ob EasySignage neu lädt.

## Bekanntes Problem: unregelmäßige Läufe

Geplante GitHub-Läufe sind unzuverlässig (vor dem Umbau ~3/Tag statt 48/Tag, Lücken bis 22 h).
Cron steht deshalb auf `7,22,37,52 * * * *`, also abseits der vollen/halben Stunde.
Wirklich zuverlässig nur mit externem Auslöser. **Seit 02.12.2026 eingerichtet:** cron-job.org-Job „Snapshots“
→ `POST /repos/workplaceat/snapshots/actions/workflows/snapshots.yml/dispatches` mit `{"ref":"main"}`,
Zeitplan `*/30 7-18 * * 1-5` (Europe/Vienna, also Mo–Fr 7:00–18:30). Token: fine-grained
`snapshots-cron-job-org` (nur dieses Repo, Actions: Read & Write). Läufe dieses Auslösers erscheinen als
`workflow_dispatch`. Außerhalb dieser Zeiten (Nacht, Wochenende) läuft nur der GitHub-Cron.
Läuft das Token ab oder wird es neu erzeugt, muss es in cron-job.org im Header `Authorization` ersetzt werden.
Die neuen Cron-Zeiten sind seit 02.12.2026, 17:11 UTC auf `main`; ihre Wirkung ist noch nicht bewertet.
Dafür nur geplante Läufe ab diesem Zeitpunkt zählen (mindestens eine Woche abwarten):
`gh api "repos/workplaceat/snapshots/actions/runs?event=schedule&per_page=100"`.

## Wetterseiten (seit Dezember 2026)

Ersetzt das Wetter-Widget von EasySignage (dessen Werte für Wien oft falsch waren). Vier eigenständige Seiten,
durch die EasySignage wechseln kann: `public/wetter/jetzt/`, `stunden/` (nächste 12 h), `woche/` (7 Tage),
`uebersicht/` (alles auf einen Blick); dazu die Linkliste `public/wetter/index.html`.

- Code modular in `.github/workflows/wetter/` (`quelle` → `modell` → `seiten/<seite>.py`, dazu `wettercodes`,
  `symbole`, `format`, `layout`); Einstieg `.github/workflows/erstelle_wetter.py`, Workflow-Schritt **5b**
  (eigener Schritt, unabhängig von Kalender und Snapshots). Neue Seite = neues Modul in `seiten/` + Eintrag in
  `SEITEN`; der Workflow liest die Liste über `erstelle_wetter.py --liste`.
- Daten: Open-Meteo, Modell `geosphere_seamless` (GeoSphere Austria C-LAEF 1 km, danach ECMWF), Wien
  Stephansplatz, Zeitzone `Europe/Vienna`. Quellenangabe (CC BY 4.0) steht in der Fußzeile jeder Seite.
  **Lizenz:** Die freie API ist laut Bedingungen nur für nicht-kommerzielle Nutzung. Optionales Secret
  `OPEN_METEO_API_KEY` → Abo-Endpunkt `customer-api.open-meteo.com`; ohne Secret die freie API.
- Für Tizen 4.0 (≈ Chromium 56): kein JavaScript, kein CSS-Grid, kein `gap`, keine externen Abrufe (Symbole als
  Inline-SVG); feste 1920×1080. `tests/test_wetter.py` prüft das.
- Tagessymbol nicht direkt aus Open-Meteos `daily.weather_code` (das ist der „schwerste“ Code des ganzen Tages,
  eine bedeckte Nachtstunde macht sonst jeden Tag „bedeckt“): Niederschlag/Nebel/Gewitter des Tages haben
  Vorrang, sonst der Median der Bewölkung bei Tageslicht (`modell.tagescode()`).
- Kopf zeigt „Stand hh:mm Uhr“ (Zeitpunkt der aktuellen Werte), damit ein veralteter Stand auf dem TV erkennbar
  ist.
- Fehlerverhalten wie beim Kalender: Daten nicht ladbar/unplausibel → je Seite veröffentlichten Stand übernehmen
  (nur mit Merkmal `class="wetter"`); HTTP 404 (Erstlauf) → Platzhalter; sonst Abbruch des Laufs.
  Meldungen ohne API-Key und ohne Traceback.
- Tests: `tests/test_wetter.py` (echte Antwort vom 03.12.2026 in `tests/daten/`), `tests/test_wetter_workflow.py`
  (Bash-Teil von Schritt 5b gegen lokalen HTTP-Server).

## Testen

Kalender-Skript: Regressionstests in `tests/` (nur Standardbibliothek, `unittest`; laufen auch mit pytest).
Jeder Test baut eine präparierte ICS, mockt `requests.get` und erzeugt die Woche 30.11.–04.12.2026
über `erstelle_kalender_html(jetzt=...)`. Ausführen mit den festen Paketversionen:

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Neue Fälle (Serienlogik, Filter) immer als Test ergänzen. Die Tests laufen automatisch über
`.github/workflows/tests.yml` (bei PRs und Push auf `main`).
Den Workflow mit `actionlint` prüfen. `safe_fetch.sh` testet `tests/test_safe_fetch.py` automatisch
(extrahiert aus dem YAML, lokaler HTTP-Server; braucht `bash`, `curl`, `file`). Die Snapshot-HTML-Ausgabe muss
byte-identisch bleiben.

## Offene Punkte aus dem Audit (Dezember 2026, niedrige Priorität)

- Snapshot-Prüfung nur über Dateityp und Größe ≥ 20 KB: Eine als PNG gerenderte Fehler- oder Login-Seite
  würde das gute Bild ersetzen. Bleibt bewusst so (Entscheidung des Nutzers); die Snapshots werden später
  ohnehin umgebaut.
