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

- Zeitzone fest `Europe/Vienna`. RRULE-`UNTIL` wird in `build_rrules()` selbst nach UTC umgerechnet,
  weil dateutil sonst Ganztags-/Floating-Serien mit Enddatum ablehnt (früherer Bug: Serien fehlten still).
- Fehlermeldungen dürfen **keine Secret-URLs** enthalten (öffentliche Logs): keine Exception-Texte von
  `requests` ausgeben, curl für Secret-URLs ohne `-S`.
- Paketversionen sind im Workflow fest (`requests`, `icalendar`, `python-dateutil`); Python 3.11.
- Fehlerverhalten: Kalender nicht erstellbar → veröffentlichter Stand wird übernommen. Snapshot nicht ladbar
  → altes Bild bleibt (`::warning::`). Pages-Deploy wird bei Fehler nach 60 s einmal wiederholt.
- Am Wochenende zeigt der Kalender die vergangene Woche (bisher so akzeptiert).

## Bekanntes Problem: unregelmäßige Läufe

Geplante GitHub-Läufe sind unzuverlässig (vor dem Umbau ~3/Tag statt 48/Tag, Lücken bis 22 h).
Cron steht deshalb auf `7,22,37,52 * * * *`, also abseits der vollen/halben Stunde.
Wirklich zuverlässig nur mit externem Auslöser, z. B. cron-job.org →
`POST /repos/workplaceat/snapshots/actions/workflows/snapshots.yml/dispatches` mit `{"ref":"main"}`
und einem fine-grained Token (nur dieses Repo, Actions: Read & Write). Noch nicht eingerichtet.

## Testen

Keine Tests im Repo. Bewährt: das Kalender-Skript lokal mit präparierter ICS ausführen und
`requests.get` mocken (`ICS_URL` setzen). Den Workflow mit `actionlint` prüfen und `safe_fetch.sh`
aus dem YAML extrahieren und gegen `python3 -m http.server` testen. Die Snapshot-HTML-Ausgabe muss
byte-identisch bleiben.

## Offene Punkte aus dem Audit (Dezember 2026, niedrige Priorität)

- Actions per Tag statt Commit-SHA eingebunden
- Logo von externem CDN (`cdn.riverty.design`)
- Keepalive kommentiert jede Woche im Issue „keepalive“ (Benachrichtigungen); nur der leere Commit ist nötig
- Hauptfunktion des Kalender-Skripts ist lang; DTEND/DURATION-Logik doppelt
