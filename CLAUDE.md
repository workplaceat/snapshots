# CLAUDE.md – snapshots

Kontext für Claude Code. Sprache im Projekt: **Deutsch**.

## Zweck

Erzeugt statische Seiten auf GitHub Pages, die per **EasySignage auf einem Samsung TV (Tizen, 1920×1080)**
angezeigt werden:

- 4 Snapshot-Seiten (`public/<ID>/`): Bild einer geheimen Quellseite, Vollbild. Das Bild rendert der Workflow
  selbst (Chrome auf dem Runner), siehe „Snapshots selbst rendern“. Scheitert das, bleibt das veröffentlichte
  Bild; den früheren Screenshot-Dienst gibt es seit 18.12.2026 nicht mehr
- Küchendienst-Seite (`public/kuechendienst/`): wer diese Woche Küchendienst hat, aus einer ICS-Quelle (siehe
  „Küchendienst-Seite“)
- 10 Störungsseiten (`public/stoerungen/1/` bis `10/`): je Meldung eines RSS-Feeds zum öffentlichen Verkehr in Wien
  eine Seite (siehe „Störungsseiten“)
- Startseite mit Links (`public/index.html`)

Repo und Pages sind **öffentlich**, ebenso die Action-Logs.

**Anzeigegerät** (am 03.12.2026 vom Nutzer am TV gemessen, Bericht von whatismybrowser.com): Samsung Internet
2.1 auf Tizen 4.0, also **Chromium 56** (User-Agent `… SamsungBrowser/2.1 Chrome/56.0.2924.0 TV …`),
Fenster 1920×1080, Pixelverhältnis 1, Sprache Deutsch. JavaScript ist dort zwar eingeschaltet, die Seiten
kommen aber **ohne JavaScript** aus: Entscheidung des Nutzers (03.12.2026), weil JavaScript auf den TVs früher
Schwierigkeiten gemacht hat. Ein Foto des TVs vom 03.12.2026 (mit der damaligen Kalenderseite) zeigt: CSS-Grid
wirkt (fünf Spalten, offenbar hat Samsung es in seinem Chromium 56 schon eingeschaltet), `gap` dagegen nicht
(die Spalten stießen aneinander). Neues CSS deshalb nur, was Chromium 56 sicher kann: Flexbox mit `margin`
statt `gap`, kein `min()`/`clamp()`, kein `aspect-ratio`; Grid ohne Not meiden.

## Dateien

- `.github/workflows/snapshots.yml` – baut alles und deployt auf Pages. Drei Jobs: `rendern` (Snapshots in
  Chrome, Schritt R4, gibt nur die PNGs als Artefakt weiter) und `build-and-publish` (Küchendienst Schritt 5,
  Wetter 5b, Störungen 5c, sichert in 5d das Wetter-Archiv, übernimmt die Bilder in Schritt 6, ruft je Seite
  `safe_fetch.sh` auf (Schritte 7–10), hält in 11b Ausfälle fest, Deploy); danach `melden` (siehe „Ausfälle melden“).
- `.github/workflows/kalender_schritt.sh`, `wetter_schritt.sh`, `stoerungen_schritt.sh` – Schritte 5, 5b und 5c samt
  Ersatz (veröffentlichten Stand übernehmen oder Lauf abbrechen); eine Funktion je Schritt, die Reihenfolge steht am
  Dateiende
- `.github/workflows/erstelle_snapshot.py` – Einstieg zum Rendern der Snapshot-Bilder auf dem Runner
  (vorinstalliertes Chrome über Playwright). Die Arbeit steckt im Paket daneben:
- `.github/workflows/snapshot/` – das Render-Skript, ein Modul je Aufgabe (siehe „Aufbau“ unter „Snapshots
  selbst rendern“)
- `.github/workflows/safe_fetch.sh` – aktualisiert eine Snapshot-Seite (`public/<ID>/image.png` und
  `index.html`): selbst gerendertes Bild, sonst bleibt das veröffentlichte Bild
- `.github/workflows/erstelle_kalender.py` – Einstieg ICS → HTML (`public/kuechendienst/index.html`); die Arbeit
  steckt im Paket `.github/workflows/kalender/` (`filter`, `zeit`, `quelle`, `sammler`, `dienste`, `plan`,
  `takt`, `dienstseite`, `ablauf`). „Kalender“ meint in diesen Namen die ICS-Quelle; eine Kalenderseite gibt es nicht mehr. Daneben
  `kalender/meldungen.txt`: die festen Meldungen, die davon ins öffentliche Log dürfen (siehe „Sperre vor dem Log“)
- `.github/workflows/melde_ausfaelle.py` – Einstieg für die Meldung von Ausfällen als GitHub-Issue, Paket `ausfall/` daneben
- `.github/workflows/wetter-archiv.yml` – jede Nacht: hebt die Wettervorhersagen in `wetter-archiv/` für immer auf (siehe
  „Für immer aufgehoben“ unter „Wetterseiten“); seine Schritte stehen in `wetterarchiv_schritt.sh`, die Arbeit macht
  `sichere_wetterarchiv.py`
- `wetter-archiv/` – die aufgehobenen Vorhersagen, je Monat ein Ordner, je Tag eine Datei; hinein schreibt nur dieser Workflow
- `.github/workflows/repo-keepalive.yml` – wöchentlich; leerer Commit, wenn `main` ≥ 45 Tage still ist
  (GitHub deaktiviert geplante Workflows nach 60 Tagen ohne Aktivität). Seit das Wetter-Archiv jede Nacht dazuschreibt, nur
  noch Reserve
- `.github/workflows/tests.yml` – führt die Regressionstests bei jedem PR und Push auf `main` aus; scheitert
  auch, wenn Tests übersprungen wurden (dann fehlt dem Runner eine Voraussetzung)
- `.github/dependabot.yml` – monatlicher Sammel-PR für die per Commit-SHA gepinnten Actions
- `tests/test_erstelle_kalender.py` – Regressionstests für das Kalender-Skript (präparierte ICS je Fall) und den
  Aufbau des Pakets `kalender/` (welches Modul welches verwenden darf)
- `tests/test_kalender_schritt.py` – Schritt 5 (`kalender_schritt.sh`) gegen lokalen Server; prüft auch, dass weder
  die ICS-Adresse noch fremde Termine ins Log oder in die veröffentlichten Dateien gelangen
- `tests/test_kuechendienst.py` – Küchendienst-Seite (nur Küchendienste aus der ICS-Datei, Titel zerlegen,
  Zusammenfassen, Aussehen für Chromium 56)
- `tests/test_safe_fetch.py` – Tests für `safe_fetch.sh` (gegen lokalen HTTP-Server; prüft auch, dass die
  Snapshot-`index.html` byte-identisch bleibt)
- `tests/test_erstelle_snapshot.py` – Tests für das Render-Skript als Ganzes (nachgebaute Quellseite auf
  lokalem Server, echtes Chrome)
- `tests/test_snapshot_module.py` – Tests für die einzelnen Module des Render-Skripts (ohne Browser) und für
  den Aufbau (welches Modul welches verwenden darf)
- `tests/test_workflow.py` – Tests für die Workflow-Schritte (Installation, Render-Schritt, Aufrufe von
  `safe_fetch.sh`, Verteilung der Secrets), die Trennung der Jobs (Rechte, Artefakt) und den Testlauf in `tests.yml`
- `tests/test_ausfall.py` – Meldung von Ausfällen (lokaler Server spielt GitHub Pages und die GitHub-Schnittstelle)
- `tests/test_wetterarchiv.py` – Workflow „Wetter-Archiv“ (lokaler Server spielt GitHub Pages, ein lokales Repo GitHub)
- `tests/hilfen.py`, `tests/quellseite.py` – Hilfen für die Tests: Pfade, PNG-Werkzeuge und Aufruf des Skripts;
  die nachgebaute Quellseite mit ihren Szenarien
- `requirements.txt` – feste Python-Paketversionen (von beiden Workflows installiert)
- `assets/kuechendienst-mosaik.jpg` – Kachelmosaik der Küchendienst-Seite (Entwurf des Nutzers), als `data:`-URI
  eingebettet (kein Abruf zur Laufzeit)

Secrets:

- `SNAPSHOT_URL_470`, `SNAPSHOT_URL_166`, `SNAPSHOT_URL_287` – Adressen der Quellseiten (seit 03.12.2026),
  `SNAPSHOT_URL_715` für die vierte Seite (seit 16.12.2026). Der Name endet auf die ersten drei Ziffern der
  Seiten-ID; die dürfen sich unter den Seiten nicht wiederholen (Test)
- `ICS_CALENDAR_URL` – ICS-Quelle der Küchendienst-Seite

Jedes Secret steht im Workflow nur an dem Schritt, der es braucht (`env:` am Schritt, nie am Job). Kein anderer
Workflow als `snapshots.yml` nennt überhaupt ein Secret. Beides prüfen Tests, ebenso, dass im Workflow genau diese
Secrets stehen. Die früheren `PHANTOMJS_URL_*` des Screenshot-Dienstes nennt seit 18.12.2026 nichts mehr.

**Weitere Snapshot-Seite ergänzen** (so am 16.12.2026 für die vierte): Der Nutzer legt `SNAPSHOT_URL_<ersten
drei Ziffern>` an (die Adresse bekommt Claude nie zu sehen). Vor dem Merge die
echte Seite einmal in einem Probelauf rendern (siehe „Geheimhaltung“), denn die Prüfungen erwarten den Aufbau
der bisherigen Seiten (`article h1`). Im
Workflow: Secret und Paar `<ID>=SNAPSHOT_URL_<…>` am Render-Schritt R4, Ordner in Schritt 4, ein eigener
`safe_fetch.sh`-Schritt (die Schritte danach rücken eine Nummer weiter), Link auf der Startseite. Dazu
`MAX_NEUSTARTS` in `einstellungen.py` (Seiten minus 1). In den Tests `KENNUNGEN` in `tests/hilfen.py` und die
Schrittnummern in `tests/test_workflow.py` anpassen; die Tests prüfen dann jede dieser Stellen.

## Fachliche Entscheidungen (vom Nutzer festgelegt)

- **Aus der ICS-Datei werden nur Küchendienste veröffentlicht** (22.12.2026): nur Termine, deren Titel mit dem Wort
  „Küchendienst“ beginnt (`ANZUZEIGENDE_BEGRIFFE`; bis dahin auch „Materialausgabe“), `CLASS:PRIVATE`/`CONFIDENTIAL`
  nie. „Besprechung Küchendienst“ oder „Küchendienstplan“ erscheinen nicht, seit 29.12.2026 auch nicht
  „Küchendienst-Besprechung“: Nach dem Wort darf nur ein Leerzeichen folgen, davor höchstens ein Satzzeichen
  („Küchendienst: …“, „Küchendienst- …“). Die Regel steht in `filter.py` und `dienste.py`. Beginnt ein echter Küchendienst anders
  (etwa „Office Küchendienst …“), fehlt er auf der Seite: lieber das als ein fremder Termin. Von
  einem Küchendienst stehen nur Küche, Team und bei einem Wechsel in der Woche die Tage auf der Seite, nie Uhrzeit,
  Ort, Beschreibung oder Teilnehmer (Tests: `NurKuechendienste` in `tests/test_kuechendienst.py`).
- **Quelle → Ablage → Anzeige** (29.12.2026, der Nutzer sagt „Cache“): Wetter, Küchendienst und Störungen erstellen ihre
  Seiten immer aus der Ablage, auch wenn die Quelle da ist. So prüft jeder Lauf den Weg mit, auf den es bei einem Ausfall
  ankommt. Bei den Snapshots ist das veröffentlichte Bild selbst die Ablage.
- **Bei einem Ausfall der Quelle das zeigen, was dann noch stimmt** (29.12.2026, je Seite vom Nutzer festgelegt):
  Küchendienst aus dem Plan für ein Jahr („lang im Voraus geplant“), bei den Störungen nur noch Geplantes
  („aktuelle Meldungen … wegfallen“), Wetter von einem anderen Wetterdienst (siehe
  „Wetterseiten“), zuletzt aus der neuesten abgelegten Vorhersage. Die Snapshots behalten ihr letztes Bild („da
  wir nicht in die Zukunft blicken können“). Fehlt auch die Ablage, bleibt die veröffentlichte Seite stehen, nie ein 404.
  Die Ablagen (`kuechendienst/plan.json`, `stoerungen/geplant.json`, `wetter/vorhersage.json`, dazu das Archiv
  `wetter/archiv.json`) sind öffentlich und müssen in jedem Deploy dabei sein, sonst sind sie weg. Die ICS-Datei selbst
  wird nie abgelegt.
- **Kein öffentlicher Kalender mehr** (22.12.2026: „Kalender wird nicht mehr gebraucht, da Küchendienst diesen sehr
  gut ersetzt.“). Die Wochenübersicht Mo–Fr (`public/calendar/`) ist samt Code und Logo-Datei entfernt.
- **Keine Anzeige des Bildalters** auf den Snapshot-Seiten. Die Zeile „Zuletzt aktualisiert am …“ auf der
  Küchendienst-Seite nennt den letzten Abruf des Kalenders (bis 29.12.2026 den letzten Lauf, siehe „Küchendienst-Seite“).
- **Die Quellseiten („Input-Seiten“) werden über dieses Projekt nicht veröffentlicht.** Ihre Adressen und ihr
  Rechnername stehen im Klartext nur in den Secrets, nie in Dateien des Repos, in Commit-, PR- oder
  Issue-Texten, in Action-Logs, Artefakten oder Lauf-Zusammenfassungen. Öffentlich sind nur die fertigen
  Bilder, so wie die Seite sie zeigt, also samt allem, was darauf zu sehen ist. Dazu gehört der QR-Code eines
  Beitrags: Er verlinkt auf denselben Rechner wie die Quellseiten, der Rechnername lässt sich also aus dem
  veröffentlichten Bild ablesen (schon vor dem Umbau so; vom Nutzer am 03.12.2026 akzeptiert, weil die
  QR-Codes nur mit Anmeldung funktionieren).
- **Kein Screenshot-Dienst mehr** (18.12.2026: „PHANTOMJS kann komplett entfernt werden. Ich bin mit unserem
  Dienst extrem zufrieden!“). Der frühere Dienst ist samt Ersatzweg und Bildvergleich entfernt. Scheitert das
  eigene Rendern, bleibt das veröffentlichte Bild stehen (beim allerersten Lauf ein schwarzer Platzhalter).
  Die Abweichungen im Bildvergleich der Probezeit (03.–18.12.2026; ab 09.12. bei 287, später bei 470) erklärt
  der Nutzer mit Animationen auf den Seiten; kein Handlungsbedarf. Vorher galt: Dienst dauerhaft als Ersatz
  (03.12.2026), für die vierte Seite 715-733-686 schon keiner mehr (16.12.2026).
- **Modularer Aufbau, kein Monolith** (03.12.2026): Das Render-Skript ist ein Paket mit einem Modul je
  Aufgabe, `safe_fetch.sh` eine eigene Datei mit einer Funktion je Schritt. Neues kommt in das Modul, zu dessen
  Aufgabe es gehört, oder in ein neues; nichts wandert zurück in den Workflow oder in eine einzige große Datei.
- **Aussehen nicht ändern** – Die Snapshots füllen das Bild auf dem TV korrekt.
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
  `CLASS:PRIVATE`/`CONFIDENTIAL` werden nie angezeigt, auch ohne eigenes CLASS. Ebenso entfallen die
  Overrides einer Serie, deren Serientermin `STATUS:CANCELLED` trägt (früher blieben sie sichtbar).
- `RDATE` als Datum, Uhrzeit (Dauer wie der Serientermin) oder Zeitraum (`VALUE=PERIOD`, Beginn/Ende oder
  Beginn/Dauer; `zeit.rdate_zeitraum()`). Einen Zeitwert, der weder Datum noch Uhrzeit ist, meldet
  `to_local()` als Fehler (Termin übersprungen und gezählt). Früher stand dort „jetzt“: Ein Zeitraum erschien
  still heute zur Uhrzeit des Laufs (Audit 08.12.2026).
- Fehlermeldungen dürfen **keine Secret-URLs und keine Termininhalte** enthalten (öffentliche Logs):
  keine Exception-Texte von `requests` oder des ICS-Parsers ausgeben, nur den Fehlertyp; Termine nur über
  ihre laufende Nummer in der ICS-Datei benennen („Termin Nr. 3“), nie Titel, Ort o. Ä.;
  curl für Secret-URLs ohne `-S`. Warnungen der Python-Bibliotheken bleiben stumm (`main()` in `kalender/ablauf.py`):
  icalendar nennt darin Werte aus der ICS-Datei, z. B. den Namen einer Zeitzone. Auch Testdaten zeigen außer
  Küchendiensten keine echten Termine, nur erfundene Titel und Zeiten.
- **Sperre vor dem Log** (22.12.2026; Wunsch des Nutzers: Weder die ICS-Adresse noch andere Termine als der
  Küchendienst dürfen nach außen gelangen): `kalender_schritt.sh` siebt alles, was das Kalender-Skript ausgibt. Durch
  kommen nur Zeilen, die ganz auf ein Muster in `kalender/meldungen.txt` passen; den Rest zählt eine Warnung
  (`Ausgabe des Skripts zurückgehalten`), ohne ihn zu zeigen. GitHubs Maskierung allein genügt nicht: Sie ersetzt nur
  die ganze Adresse, Fehlertexte von `requests` nennen Rechner und Pfad aber einzeln. Wer eine Meldung ergänzt oder
  ändert, trägt sie dort ein, mit Platzhaltern nur für Zahlen und Namen von Fehlertypen. Sonst scheitern die Tests:
  `fuehre_aus()` in `tests/test_erstelle_kalender.py` prüft jede Zeile gegen dieselbe Liste. Erscheint die Warnung in
  einem Lauf, den Fehler lokal mit einer erfundenen ICS-Datei nachstellen, nicht die Sperre öffnen.
- Paketversionen sind in `requirements.txt` fest, auch die der nur indirekt gebrauchten Pakete (`urllib3`,
  `certifi` usw.); Python 3.11. Alle Workflows installieren mit `pip install --no-deps`, also nur, was in der Liste
  steht. Bis 22.12.2026 holte jeder Lauf die neueste Fassung der indirekten Pakete: ungeprüften Code in den Job, der
  die ICS-Adresse kennt und veröffentlichen darf. Nur von Hand aktualisieren, danach Tests laufen lassen; fehlt in
  der Liste eine Abhängigkeit, scheitert `pip check` in `tests.yml`.
  Playwright installiert nur der Job `rendern` (Schritt R3), der Build-Job nur die übrigen Pakete (Schritt 3).
  Lässt sich Playwright einmal nicht installieren, gibt es eine `::warning::`, und die veröffentlichten
  Snapshots bleiben; die Küchendienst-Seite ist davon nie betroffen.
- Actions sind per Commit-SHA gepinnt (Kommentar `# v4` usw. dahinter); Dependabot schlägt Updates vor.
- Aufbau Kalender-Skript (Paket `kalender/`, ein Modul je Aufgabe wie bei Snapshots und Wetter):
  `quelle.lade_ics()` → `quelle.parse_ics()` → `sammler.WochenSammler(...).sammeln()` →
  `dienste.kuechendienste()` → `plan.packen()` (Ablage), dann `plan.auspacken()` → `dienstseite.render_dienstseite()`,
  zusammengesetzt in `ablauf.py`.
  Abhängigkeiten nur `ablauf` → `quelle`/`sammler`/`plan`/`takt`/`dienstseite` → `dienste`/`filter`/`zeit` (Test `Aufbau` in
  `tests/test_erstelle_kalender.py`). Der Sammler liefert die Titel als Klartext, für HTML maskiert erst
  `dienstseite`.
- Fehlerverhalten: Küchendienst-Seite nicht erstellbar → aus dem Plan, sonst veröffentlichten Stand übernehmen (nur mit dem
  Merkmal `class="kuechendienst"`). Ist auch der nicht abrufbar, bricht der Lauf **bewusst** ab: Ein Deploy ohne
  die Seite würde sie durch einen 404 ersetzen; so bleibt die zuletzt veröffentlichte Seite komplett online (nur
  beim echten Erstlauf gibt es einen Platzhalter). Snapshot nicht selbst renderbar
  → altes Bild bleibt (Warnung des Render-Skripts). Pages-Deploy wird bei Fehler nach 60 s einmal wiederholt.
- Snapshot-Platzhalter (schwarzes 1×1-PNG) nur beim echten Erstlauf, also wenn das veröffentlichte Bild
  HTTP 404 liefert. Ist es aus anderem Grund nicht abrufbar (Netzwerk, 5xx, Übertragung zweimal abgebrochen)
  und gibt es auch kein neues Bild, bricht der Lauf ab (`::error::`), damit kein gutes Bild durch den
  Platzhalter oder durch ein halbes Bild ersetzt wird.
- Einzelne fehlerhafte Termine werden übersprungen und als `::warning::` gezählt (nur Anzahl, keine Inhalte).
  Scheitert mehr als die Hälfte (`MAX_FEHLERANTEIL`), endet das Skript mit Code 3 → alte Seite bleibt,
  statt einer leeren. Unerwartete Ausnahmen fängt `main()` ab und meldet nur den Typ (kein Traceback im Log).
- Am Wochenende zeigt die Küchendienst-Seite die vergangene Woche (vom Nutzer am 18.12.2026 akzeptiert).
- Alle Seiten (Snapshots, Küchendienst, Wetter) laden sich per `<meta http-equiv="refresh" content="1800">` alle
  30 Minuten selbst neu, unabhängig davon, ob EasySignage neu lädt; die Störungsseiten alle 10 Minuten (`600`).

## Snapshots selbst rendern (seit Dezember 2026)

Früher lieferte ein externer Screenshot-Dienst die Bilder (seit 18.12.2026 ganz entfernt). Jetzt öffnet
Schritt R4 im Job `rendern` von `snapshots.yml` die Quellseiten im vorinstallierten Chrome des Runners
(`erstelle_snapshot.py`) und legt die Bilder unter `${RUNNER_TEMP}/snapshots/<ID>.png` ab. Schritt R5 gibt nur diese PNGs als Artefakt
`snapshots-bilder` weiter (1 Tag Aufbewahrung; im Fehlerfall gibt es keine Datei). Der Job `build-and-publish`
lädt es in Schritt 6 an dieselbe Stelle, `safe_fetch.sh` (Schritte 7–10, ein Aufruf je Seite) bekommt den Pfad als
4. Argument. Reihenfolge je Seite:

1. das selbst gerenderte Bild (wenn die Datei da ist, ein PNG ≥ 20 KB ist und vollständig ankam, siehe unten),
2. sonst bleibt das veröffentlichte Bild (beim echten Erstlauf ein schwarzer Platzhalter).

Der Render-Schritt lässt den Lauf nie scheitern (`timeout 300`, am Ende `exit 0`). Der Build-Job läuft auch,
wenn der Render-Job scheitert (`needs: rendern`, `if: ${{ !cancelled() }}`), und Schritt 6 darf scheitern
(`continue-on-error`): Küchendienst-Seite und Deploy laufen immer weiter, für fehlende Bilder bleibt das
veröffentlichte. Scheitert der Render-Job doch einmal (etwa der Checkout oder ein Zeitlimit), zeigt GitHub den Lauf
als fehlgeschlagen an, auch wenn der Build-Job danach alles veröffentlicht hat.

**Zeitlimits:** Jeder Schritt im Job `rendern` hat ein eigenes `timeout-minutes` (R1–R3 und R5 je 3, R4 6),
zusammen weniger als das Limit des Jobs (20). Ein Schritt, der sein Limit erreicht, scheitert, und nach einem
gescheiterten Render-Job läuft der Build-Job weiter. Ob er das auch täte, wenn der Job selbst in sein Limit
liefe, ist nicht dokumentiert; in den eigenen Schritten kommt es so nicht dazu (für „Set up job“ und
„Complete job“ gibt es kein eigenes Limit; ob die Nacharbeiten der Actions das Limit ihres Schritts erben,
ist nicht dokumentiert). R4 endet durch `timeout 300` von selbst,
sein Limit greift nie. Auch Schritt 6 hat ein Limit (3 Minuten): Ein hängender Download hielte den Lauf sonst
bis zum Limit des Build-Jobs auf, und es gäbe keinen Deploy. Greift eines dieser Limits, bleiben in diesem Lauf
die veröffentlichten Bilder. Auf GitHub nachgestellt ist das nicht (dafür bräuchte es einen Wegwerf-Workflow). Wer im Job
`rendern` einen Schritt ergänzt, gibt ihm einen Namen und ein Limit und trägt die neue Zahl der Schritte im
Test ein (`test_jeder_schritt_im_render_job_hat_ein_zeitlimit`; er prüft auch die Summe der Limits).

**Vollständige Bilder:** Bricht die Übergabe aus dem Job `rendern` mittendrin ab, kann ein Teil einer Datei
liegen bleiben: Dateityp und Größe stimmen, auf dem TV stünde ein halbes Bild. `safe_fetch.sh` übernimmt ein
neues Bild deshalb nur, wenn es mit dem Schlussabschnitt eines PNG endet (`IEND`, `png_vollstaendig`); sonst
Warnung „selbst gerendertes Bild unvollständig“, und das vorherige Bild bleibt.

Für das veröffentlichte Bild (Ausgangsstand) zählt nur eine Antwort, die curl als vollständig meldet: Bricht
die Übertragung ab, nennt curl trotzdem den Status 200. Dann folgt ein zweiter Versuch (`--retry-all-errors`);
scheitert auch der, gilt der Stand als unbekannt (siehe „Snapshot-Platzhalter“ unter „Technische Hinweise“).
Auf den Schlussabschnitt wird dieses Bild bewusst nicht geprüft: Es ist schon online, und ein Abbruch des Laufs
machte es nicht besser. Ein halbes Bild käme hier nur durch, wenn die Antwort keine Länge nennt und vorzeitig
endet; GitHub Pages nennt sie. Ist die veröffentlichte Seite gar nicht erreichbar, steht die Fehlerzeile von
curl wegen des zweiten Versuchs zweimal im Log. Ebenso zählt für den veröffentlichten Stand der Wetterseiten
(`wetter_schritt.sh`) und der Küchendienst-Seite (`kalender_schritt.sh`) nur eine Antwort, die curl als vollständig
meldet; bricht die Übertragung ab, folgen dort ebenfalls weitere Versuche (`--retry-all-errors`).

**Warum das Rendern einen eigenen Job hat** (Audit 03.12.2026): Chrome läuft ohne Sandbox und führt den Code der Quellseiten aus. Im
Job `rendern` gibt es deshalb keine Deploy-Rechte (`pages`, `id-token` hat nur `build-and-publish`), kein
anderes Secret und nichts, was später veröffentlicht würde. Bräche ein Prozess aus Chrome aus, könnte er
die vier Adressen lesen, ins Log dieses Jobs schreiben (siehe „Bekannte Grenzen“) und die PNGs des Artefakts
verfälschen, käme aber nicht an die übrigen Seiten oder an das Token für den Deploy. Aus demselben Grund
nutzt kein Workflow einen Cache (weder `actions/cache` noch `cache:` bei `setup-python`): Einen Cache darf
jeder Job schreiben, auch `rendern`, und der Build-Job oder ein anderer Workflow läse ihn später. Rechte,
Artefakt und Cache prüft die Klasse `Jobs` in `tests/test_workflow.py`, die Secrets die Klasse
`WorkflowSchritt`. Zusätzlich ließe sich der Cache auf GitHubs Seite ganz sperren (Einstellung `cache-mode`
mit dem Wert `none` am Workflow oder am Job, laut GitHub Changelog vom 10.09.2026); das ist hier nicht gesetzt
und nicht erprobt, und `actionlint` 1.7.12 kennt den Schlüssel noch nicht.

Fehlt ein `SNAPSHOT_URL_*`-Secret, wird die Seite nicht selbst gerendert (`::notice::`).
Eine hängende Seite oder ein Absturz von Chrome kostet nur das Bild dieser einen Seite:

- Jede Prüfung in der Seite hat ein Zeitlimit (`trifft_zu()`; ein schlichtes `evaluate()` käme bei einer
  Endlosschleife im Skript der Seite nie zurück). Antwortet die Seite gar nicht mehr, meldet `trifft_zu()` bei
  jeder Frage Nein; bevor daraus ein Befund wird, fragt das Skript deshalb nach, ob die Seite überhaupt noch
  antwortet (`haengt()`): sonst hieße eine hängende Seite „Schriftfehler“ oder „Inhalt fehlt“.
- Playwrights Zeitlimit allein genügt nicht: Blockiert die Seite, während eine Prüfung schon läuft, kommt
  `wait_for_function()` trotz `timeout` nie zurück (mit Playwright 1.65.3 nachgestellt; es wartet dann ohne
  Zeitlimit auf das Aufräumen in der Seite). Deshalb bewacht ein **Wächter** (`waechter.py`) jeden Aufruf an
  den Browser, der an der Seite hängen kann: Ist einer 5 s nach seinem Zeitlimit nicht zurück, beendet der
  Wächter Chrome von außen, und die Seite scheitert mit `seite_haengt`. Der Wächter beendet nie etwas auf
  Verdacht: Die Prozessnummer (von Chrome selbst erfragt, `SystemInfo.getProcessInfo`) gilt nur, wenn der
  Prozess vom Skript abstammt und noch derselbe ist (gleiche Startzeit).
- Ein abgestürztes oder vom Wächter beendetes Chrome wird für die nächste Seite neu gestartet (Klasse `Chrome`,
  höchstens 3 Neustarts je Lauf, einer weniger als Seiten; das reicht, selbst wenn alle vier Seiten hängen).

**Aufbau** (modular, siehe „Fachliche Entscheidungen“): `erstelle_snapshot.py` ist nur der Einstieg. Das Paket
`.github/workflows/snapshot/` hat ein Modul je Aufgabe, jedes mit einer Beschreibung am Dateianfang:

| Modul | Aufgabe |
| --- | --- |
| `einstellungen` | Aussehen des Bildes, Zeitlimits, Grenzwerte (kein Verhalten) |
| `kurzcode` | was über einen Fehler gesagt werden darf: `Fehlschlag` mit festem Kurzcode, nie Fehlertexte |
| `ausgabe` | der einzige Weg ins Log (`sag()`, `melde()`); ersetzt geheime Werte und Adressen |
| `abschottung` | Log und Umgebung vor Playwright, seinem Treiber und Chrome abschotten |
| `adresse` | die geheime Adresse prüfen und als geheim anmelden |
| `waechter` | kein Aufruf an den Browser darf hängen bleiben: beendet notfalls Chrome (`frist()`) |
| `pruefungen` | Prüfungen in der Seite (`BEREIT_JS` usw.) und `trifft_zu()` |
| `netz` | Anfragen der Seite verfolgen (Klasse `Netz`) |
| `aufnahme` | eine Seite laden, abwarten, fotografieren, Bild prüfen (`seite_aufnehmen()`) |
| `browser` | Chrome starten und nach einem Absturz neu starten (Klasse `Chrome`) |
| `ablauf` | vom Aufruf bis zum Exit-Code (`ausfuehren()`, `main()`) |

Abhängigkeiten laufen nur in eine Richtung: `ablauf` → `aufnahme`/`browser` →
`netz`/`pruefungen`/`adresse`/`abschottung` → `waechter` → `ausgabe`/`kurzcode`/`einstellungen`. Playwright
wird erst in `ablauf.ausfuehren()` geladen, nachdem Log und Umgebung abgeschottet sind. Beides prüft ein Test
(`Aufbau` in `tests/test_snapshot_module.py`): Wer ein Modul ergänzt oder eine Abhängigkeit hinzufügt, trägt
sie dort bewusst ein. `safe_fetch.sh` ist genauso gegliedert: eine Funktion je Schritt, die Reihenfolge steht am
Dateiende.

**Geheimhaltung** (Vorgabe des Nutzers, siehe „Fachliche Entscheidungen“; alles hier ist öffentlich):

- Die Adressen stehen nur dem Render-Schritt zur Verfügung (`env:` am Schritt, nicht am Job) und werden dem
  Skript nur als Environment-Variable übergeben, nie als Argument.
- Nur das Skript selbst kann ins Log schreiben: Vor dem Start von Playwright behält es eine eigene, nicht
  vererbte Kopie von stdout und lenkt stdout und stderr des Prozesses ins Leere (`kanaele_abschotten()`).
  Ausgaben von Playwright, seinem Treiber und Chrome erreichen das Log so nie, gleich über welchen
  Diagnose-Schalter (`DEBUG`, `DEBUGP`) oder Fehler sie entstehen. Gelingt das nicht, startet kein Browser.
  (Grenze: ein übernommener Browser, siehe „Bekannte Grenzen“.)
- Der Browser führt den Code der Quellseiten aus und erbt die Umgebung. Deshalb entfernt das Skript vorher die
  Adressen und die Zugangsdaten des Laufs aus der Umgebung (`UMGEBUNG_ENTFERNEN`), und kein anderes Secret
  steht am Render-Schritt (und keines sonst im Job `rendern`). Kein Checkout hinterlegt ein Token im
  Arbeitsverzeichnis (`persist-credentials: false`; das gilt auch für `tests.yml` und `wetter-archiv.yml`, nur
  `repo-keepalive.yml` braucht sein Token zum Pushen).
- Ins Artefakt kommen nur `${RUNNER_TEMP}/snapshots/*.png`: Artefakte eines öffentlichen Repos kann jeder
  angemeldete Nutzer laden. Das Skript legt dort nur fertig geprüfte Bilder ab, die ohnehin veröffentlicht werden.
- Jede eigene Ausgabe läuft durch `sag()` (ersetzt Adressen); Adresse, Rechnername und Ursprung werden vor
  jeder anderen Ausgabe per `::add-mask::` angemeldet, ebenso Zugangsdaten in der Adresse und der Rechnername
  in der Schreibweise des Secrets. Von Ausnahmen wird nur der Typ gemeldet, dazu höchstens der Fehlercode von
  Chrome (`ERR_…`, festes Format), nie der Text und kein Traceback.
- Im Fehlerfall werden weder Bild noch Seiteninhalt gespeichert, ausgegeben oder als Artefakt hochgeladen;
  nichts geht nach `$GITHUB_STEP_SUMMARY`. Fehler erscheinen nur als fester Kurzcode (siehe unten).
- Tests und Beispiele arbeiten mit neutralen Adressen (`127.0.0.1`, Pfad `/GEHEIM/…`), nie mit dem echten
  Rechnernamen oder dem echten Pfadmuster; auch der Name des Herstellers der Seiten und seine Pfade gehören
  nicht ins Repo.
- Probeläufe mit den echten Seiten: nur über die Secrets, nur in einem Wegwerf-Workflow auf einem Arbeits-Branch;
  Ergebnisse nur als Zahlen ins Log (Größe, Zeiten, „identisch“). Danach den Wegwerf-Workflow entfernen:
  Solange er da ist, schlägt der Test `test_kein_anderer_workflow_bekommt_ein_secret` absichtlich fehl. Die
  Probe-Commits gehören nicht in die Historie von `main`: den Branch vor dem PR zu einem Commit zusammenfassen
  (so beim Umbau, vom Nutzer am 03.12.2026 freigegeben) oder den PR mit „Squash and merge“ übernehmen.
- Stünde doch einmal eine Adresse in einem Log: dem Nutzer sofort Bescheid geben. Das Log eines Laufs lässt sich
  auf GitHub löschen (Lauf öffnen, „Delete all logs“), der Lauf selbst ebenfalls.

**Aussehen:** pixelgenau wie beim früheren Dienst. Dafür maßgeblich: Playwright mit `channel="chrome"`
(vorinstalliertes Google Chrome, neuer Headless-Modus), Fenster 1920×1080, `device_scale_factor=1`, Sprache
`de-AT`, Zeitzone `Europe/Vienna`, `page.screenshot(type="png")`, keine eigenen Start-Schalter für Chrome.
Am 03.12.2026 in vier Probeläufen auf je drei Runnern gemessen (Chrome 158.0.8127.36 und 158.0.8127.88, zwei
Stände des Runner-Abbilds): alle 36 Bilder byte-identisch mit denen des Dienstes. Nicht ohne erneuten
Bildvergleich ändern (Probelauf, die Bilder mit den veröffentlichten vergleichen). Playwrights „Headless Shell“ (Start ohne `channel`) rendert die Schrift anders (Zeilen
bis 8 px versetzt). Reserve, falls Chrome auf dem Runner einmal fehlt: Playwrights volles Chromium
(`channel="chromium"` nach `playwright install chromium`) war ebenfalls pixelgleich.

**Wann wird fotografiert?** Die Seite baut sich per JavaScript auf und blendet Text und Foto rund 0,5 s ein;
das Foto ist ein CSS-Hintergrundbild (kein `<img>`). Fotografiert wird erst, wenn alles zutrifft:

- `BEREIT_JS`: Der Titel eines Beitrags (`article h1`) ist voll sichtbar, die Schriften sind geladen, alle
  sichtbaren `<img>` fertig, und kein Ablauf endet in den nächsten 3 s (also keine Einblendung mehr). Es zählt
  nur, was gerade zu sehen ist: Zeigt eine Seite mehrere Beiträge im Wechsel, halten die gerade verborgenen die
  Aufnahme nicht auf, ebenso wenig lange Abläufe wie ein Fortschrittsbalken. Ohne sichtbaren Beitragstitel ist
  die Seite nie bereit, auch nicht mit einem großen Bild: Eine Anmelde- oder Fehlerseite sähe genauso aus;
- Netzwerk ruhig (Klasse `Netz`): keine Anfrage der Arten in `WICHTIGE_ARTEN` mehr unterwegs und 0,5 s Ruhe.
  Nur das schützt vor einem Bild ohne Foto, denn `BEREIT_JS` kann das Hintergrundfoto nicht sehen. Bewusst
  selbst gezählt und nicht Playwrights `networkidle`: Das meldet nur die erste ruhige halbe Sekunde und bemerkt
  nicht, wenn die Seite danach erst ihre Daten und das Foto holt;
- Schriften brauchbar (`SCHRIFTEN_GUT_JS`): Eine beschädigte Schriftdatei kommt mit Status 200 an, die Seite
  zeigte dann eine Ersatzschrift;
- Kontrollaufnahme: Zwei Aufnahmen im Abstand von 0,7 s müssen byte-gleich sein, und seit Beginn der ersten darf
  keine Anfrage begonnen oder geendet haben (höchstens 6 Aufnahmen; bewegt sich die Seite dauerhaft, wird die
  letzte mit `::notice::` übernommen).

**Wann wird ein Bild verworfen?** Dann gibt es keine Datei und eine Warnung
`Snapshot <ID>: Rendern fehlgeschlagen (<Kurzcode>).` Je Seite gibt es zwei Versuche; nicht wiederholt wird,
wo ein zweiter Versuch nichts ändert (`bot_schutz`, `umleitung`, `kein_beitrag`, `seite_haengt`,
`http_<Status>` unter 500, `zeitbudget`, `chrome_abgestuerzt`).

| Kurzcode | Bedeutung |
| --- | --- |
| `adresse_ungueltig` | Secret ist keine `https`-Adresse (Secret prüfen). Auch bei einem Rechnernamen mit Umlauten: Er muss in der Form `xn--…` im Secret stehen |
| `bot_schutz` | Statt der Seite oder statt ihrer Daten kam eine Bot-Abfrage. Sie wird nicht umgangen, das Bild nur verworfen |
| `umleitung` | Die Seite führt auf einen anderen Rechner (z. B. Anmeldung) |
| `http_<Status>` | Die Seite selbst antwortet nicht mit 200 |
| `laden_<Grund>` | Seite nicht ladbar. Grund: Fehlercode von Chrome (z. B. `ERR_CONNECTION_REFUSED`), sonst der Typ der Ausnahme (`TimeoutError`; `TargetClosedError`: Chrome oder die Seite ist beim Laden abgestürzt) |
| `ressource_<Art>_<Grund>_<Ort>` | Eine Anfrage der Seite ist gescheitert. Art: wie Chrome sie nennt (`script`, `stylesheet`, `font`, `image`, `fetch`, `xhr`, `document` für ein eingebettetes Dokument). Grund: HTTP-Status, Fehlercode von Chrome oder `abgebrochen` (Chrome nennt keinen Fehlercode, etwa wenn die Content-Security-Policy der Seite die Anfrage blockiert). Ort: `eigen` (Rechner der Seite) oder `fremd` |
| `kein_beitrag` | Die Seite hat fertig geladen, enthält aber keinen Beitragstitel (`article h1`): kein Beitrag vorhanden, Anmelde- oder Hinweisseite, oder die Seite wurde umgebaut |
| `inhalt_fehlt` | Nach 25 s ist die Seite nicht bereit (`BEREIT_JS`), obwohl sie antwortet. Meist: kein voll sichtbarer Beitragstitel (per CSS verborgen oder außerhalb des Fensters, blendet nicht ein, Seite lädt noch). Sonst trotz sichtbarem Titel: ein sichtbares `<img>` ist noch nicht fertig geladen oder lässt sich nicht anzeigen, eine Schrift lädt noch, oder es endet laufend eine Einblendung |
| `seite_haengt` | Die Seite antwortet nicht mehr (ihr Skript blockiert den Hauptthread), oder ein Aufruf an den Browser kam nicht zurück und der Wächter hat Chrome beendet |
| `netz_unruhig` | Beitrag da, aber es laufen dauerhaft Anfragen (z. B. das Foto kommt nicht). Auch ein Abruf mit `fetch()`, dessen Antwort die Seite nie liest, gilt als unterwegs (Chrome meldet ihn erst danach als beendet) |
| `schrift_fehler` | Eine Schrift der Seite ist unbrauchbar (beschädigte Datei) |
| `bild_ungueltig`, `bild_groesse` | Aufnahme kein PNG ≥ 20 KB in 1920×1080 |
| `zeitbudget` | 150 s für alle Seiten aufgebraucht |
| `chrome_abgestuerzt` | Chrome lief nicht mehr (abgestürzt oder vom Wächter beendet) und ließ sich nicht wieder starten, oder die 3 Neustarts je Lauf sind verbraucht |
| `fehler_<Typ>` | Unerwarteter Fehler beim Rendern (`fehler_TargetClosedError`: Chrome oder die Seite ist abgestürzt. Ein Absturz nur der Seite erscheint je nach Zeitpunkt auch als `fehler_Error`, dem allgemeinen Fehlertyp von Playwright, der auch andere Ursachen hat. War es Chrome selbst, folgt vor dem nächsten Versuch die Zeile `Chrome lief nicht mehr und wurde neu gestartet.`) |

Daneben:

- Warnungen: `Snapshots: Chrome konnte nicht gestartet werden (nicht_gefunden)` (sonst der Typ der Ausnahme),
  `Snapshots: Playwright ist nicht verfügbar (…)`, `Snapshots: Rendern abgebrochen (…)`,
  `Snapshots: Ausgaben ließen sich nicht abschotten`.
- Hinweise (`::notice::`): `Snapshot <ID>: Versuch 1 gescheitert (<Kurzcode>), Versuch 2 erfolgreich.` und
  `Snapshot <ID>: Die Seite bewegt sich dauerhaft – letzte Aufnahme übernommen.`
- Die Zeile `Chrome <Version>, Playwright <Version>, Start … ms, Abbild <Runner-Abbild>.` zeigt, womit
  gerendert wurde. Ändert sich das Bild, lässt es sich so einer neuen Version zuordnen. Endet sie auf
  `, ohne Wächter`, ließ sich die Prozessnummer von Chrome nicht sicher ermitteln: Gerendert wird trotzdem,
  aber ein hängender Aufruf endete dann erst mit dem `timeout 300` des Schritts (dann blieben die
  veröffentlichten Bilder). Träte das auf dem Runner auf, zuerst `prozessnummer()` in `browser.py` ansehen.
- `Chrome lief nicht mehr und wurde neu gestartet.` (einfache Zeile) nach einem Absturz oder Eingriff des Wächters.

**Probezeit** (03.12.–18.12.2026, abgeschlossen): In dieser Zeit holte `safe_fetch.sh` bei jedem Lauf zusätzlich
das Bild des Dienstes zum Vergleich. Danach hat der Nutzer den Dienst ganz entfernen lassen (siehe „Fachliche
Entscheidungen“). Wie oft das eigene Rendern scheitert, zeigen weiter die Meldungen der Läufe; Auswertung je Tag
(die Zahl der Läufe ist die Bezugsgröße):

```bash
TAG=2026-12-04
for SEITE in 1 2 3; do
  gh api "repos/workplaceat/snapshots/actions/workflows/snapshots.yml/runs?per_page=100&page=${SEITE}&created=${TAG}" \
    --jq '.workflow_runs[].id'
done > laeufe.txt
echo "Läufe am ${TAG}: $(wc -l < laeufe.txt)"
# Alle Jobs: Die Meldungen zum Rendern stehen im Job „rendern“, die zur Übernahme im Build-Job
while read -r RUN; do
  for JOB in $(gh api "repos/workplaceat/snapshots/actions/runs/${RUN}/jobs" --jq '.jobs[].id'); do
    gh api "repos/workplaceat/snapshots/check-runs/${JOB}/annotations?per_page=100" --jq '.[].message'
  done
done < laeufe.txt | sed -E 's/[0-9]+ Bytes/N Bytes/g' | sort | uniq -c | sort -rn
```

Mit welchen Chrome-Versionen gerendert wurde und wie oft ein Bild übernommen wurde, steht nur als einfache Zeile
im Log:

```bash
MUSTER='Snapshot [0-9-]+: selbst gerendertes Bild übernommen\.|Chrome [0-9.]+, Playwright [0-9.]+'
while read -r RUN; do
  for JOB in $(gh api "repos/workplaceat/snapshots/actions/runs/${RUN}/jobs" --jq '.jobs[].id'); do
    gh api "repos/workplaceat/snapshots/actions/jobs/${JOB}/logs" | grep -o -E "${MUSTER}"
  done
done < laeufe.txt | sort | uniq -c
```

**Bekannte Grenzen:**

- Die Prüfung hängt am Aufbau der Seite (`article h1`). Baut der Hersteller die Seite um oder zeigt eine Seite
  einen Inhalt ohne Beitragstitel (z. B. eine reine Bild- oder Video-Folie), gilt sie als nicht bereit
  (`kein_beitrag`, bei verborgenem Titel `inhalt_fehlt`): Das veröffentlichte Bild bleibt dann stehen, bis die
  Prüfungen in `pruefungen.py` angepasst sind. Bewusst so: lieber kein eigenes Bild als ein falsches. Eine Regel „großes
  sichtbares Bild genügt“ gab es kurz; sie hätte auch Anmelde- und Fehlerseiten übernommen und ist deshalb
  wieder entfernt.
- Was über dem Beitrag liegt, wird mitfotografiert: Ein Hinweis, der den fertigen Beitrag überdeckt (Abfrage
  zu Cookies, „Sitzung abgelaufen“, Wartungshinweis), hält die Aufnahme nicht auf. Geprüft wird, ob der Titel
  per CSS sichtbar ist und im Fenster liegt, nicht, ob etwas darüber liegt. Der frühere Dienst zeigte dasselbe
  Bild. Eine Prüfung dafür (`document.elementFromPoint()`)
  bräuchte erst einen Probelauf mit den echten Seiten: Läge dort eine durchsichtige Ebene über dem Text,
  scheiterte sonst jeder Lauf.
- Mehrere Beiträge auf einer Seite (heute hat jede genau einen; am 03.12.2026 mit künstlich vervielfachten
  Daten geprüft): Die Seite wechselt dann alle 30 s und zeigt eine laufende Fortschrittsanzeige. Fotografiert
  wird der Beitrag, der nach dem Laden zuerst erscheint. Das Bild steht nie still, deshalb erscheint in jedem
  Lauf der Hinweis „bewegt sich dauerhaft“.
- Scheitert ein Bild, eine Schrift oder ein Datenabruf der Seite dauerhaft (`ressource_…`), wird ebenfalls
  nicht selbst gerendert. Heute lädt die Seite nur, was sie für die Anzeige braucht (Skripte, Schriften, einen
  Datenabruf, Logo und Foto), die Strenge kostet also nichts. Kämen später Nebenabrufe dazu (z. B. Statistik),
  die scheitern dürfen, würde über `WICHTIGE_ARTEN` gelockert. Dabei nie `image` streichen: Das ist der Schutz
  vor Bildern ohne Foto.
- Ein Foto, das mit einem Status unter 400 ankommt, aber kein brauchbares Bild ist (Fehler- oder Anmeldeseite,
  leere, beschädigte oder schon auf dem Server abgeschnittene Datei), fällt nicht auf: Das Bild entsteht so,
  wie die Seite dann aussieht, also ohne Foto oder mit einem halben (das gilt auch für ein abgeschnittenes
  sichtbares `<img>`). Beim früheren Dienst war das genauso. Bemerkt werden gescheiterte Anfragen (Status ab 400,
  Netzfehler, abgebrochene Übertragung, sofern die Antwort ihre Länge nennt oder stückweise kommt), ein
  sichtbares `<img>`, das sich nicht anzeigen lässt, sofern es dann noch Platz belegt (feste Größe oder
  Ersatztext; ein `<img alt="">` ohne feste Größe schrumpft auf 0×0 und fällt nicht auf), und unbrauchbare
  Schriften. Eine Prüfung allein an den Kopfzeilen der Antwort (`Content-Type` als Text,
  `Content-Length: 0`) war im Dezember 2026 entworfen und ist nicht übernommen: Sie beanstandet auch, was die
  Seite gar nicht stört (ein echtes Rasterbild, das der Server als Text beschriftet; einen verborgenen Platzhalter
  wie `<img src="#">`, bei dem Chrome die Adresse der Seite selbst als Bild anfragt; ein Zählpixel), und
  übersieht Fehlerseiten ohne Typangabe. Das hält ein Test fest
  (`test_kopfzeilen_allein_machen_eine_antwort_nicht_zum_fehlschlag`). Wer das Foto prüfen will, prüft den
  Inhalt und macht vorher einen Probelauf mit den echten Seiten.
- Ein Foto, das die Seite erst mehr als etwa 1,5 s nach dem fertigen Text anfordert, würde verpasst.
- Ein einzelner Fehlschlag erscheint nur als Warnung am Lauf. Scheitert das Rendern einer Seite drei Stunden lang, kommt
  ein Issue (siehe „Ausfälle melden“); bis dahin steht auf dem TV das zuletzt veröffentlichte Bild.
- Chrome auf dem Runner wird von GitHub laufend aktualisiert, Playwright ist fest (`requirements.txt`). Startet
  Chrome nicht mehr oder häufen sich `fehler_…`, zuerst Playwright von Hand anheben und Tests laufen lassen.
  Playwright bestimmt die Start-Schalter von Chrome und damit das Bild mit: Nach dem Anheben einen Probelauf wie
  unter „Geheimhaltung“ machen und die Bilder ansehen (einen Vergleich mit dem Dienst gibt es nicht mehr).
- Die Tests laufen nur bei PRs und Pushes auf `main`. Verträgt sich ein neues Chrome des Runners nicht mehr mit
  dem festen Playwright, fällt das erst an den Warnungen der Läufe auf (bis dahin bleiben die veröffentlichten Bilder). Wer
  das früher erfahren will, startet `tests.yml` regelmäßig über den externen Auslöser (`workflow_dispatch` ist
  vorhanden): Ein fehlgeschlagener Lauf benachrichtigt dann das Konto, das ihn ausgelöst hat (sofern dort
  Benachrichtigungen für Actions eingeschaltet sind).
- Chrome läuft ohne seine eigene Sandbox (Standard von Playwright). Deshalb erbt der Browser weder die Adressen
  noch Zugangsdaten des Laufs (siehe Geheimhaltung), und er läuft in einem eigenen Job ohne Deploy-Rechte
  (siehe „Warum das Rendern einen eigenen Job hat“). Das Bereinigen der Umgebung und das Abschotten des Logs schützen vor
  versehentlichen Ausgaben, nicht vor einem übernommenen Browser: Ein Prozess desselben Benutzers kann unter
  `/proc` die Start-Umgebung des Skripts und des Schritts lesen (also die vier Adressen) und über die offenen
  Kanäle des Skripts ins Log des Jobs schreiben. Vor mehr schützt die Trennung der Jobs, nicht das Skript.
  Chromes eigene Sandbox (`chromium_sandbox=True`) könnte ein weiterer Schutz sein, ist auf dem Runner aber
  nicht erprobt; sie ändert die Start-Schalter und bräuchte einen neuen Bildvergleich.
- Dem Runner fehlen CJK-Schriften (für die deutschen Beiträge ohne Belang); Emoji sind vorhanden.

## Küchendienst-Seite (seit Dezember 2026)

Wunsch des Nutzers (18.12.2026): eine Seite, die nur zeigt, wer diese Woche Küchendienst hat, für den TV und nach
dem Riverty-Styleguide. Zuerst war sie eine Alternative zum Kalender, seit 22.12.2026 ersetzt sie ihn.
`public/kuechendienst/index.html`, entsteht in Schritt 5 aus der ICS-Quelle.

- Grundlage sind die Termine der Woche aus dem Sammler: nur Titel, die mit „Küchendienst“ beginnen, nie privat oder
  vertraulich; Serien, Absagen und Ausnahmen sind berücksichtigt. `dienste.titel_zerlegen()` verwirft andere Titel
  noch einmal.
- Titelform im Kalender: „Küchendienst <Küche>- <Wer>“. Getrennt wird am ersten Bindestrich (oder
  Gedankenstrich) mit Leerzeichen auf mindestens einer Seite, damit „E-Commerce“ ganz bleibt. Ohne Trenner
  steht alles nach „Küchendienst“ als „Wer“ da, ohne Küche (`dienste.titel_zerlegen()`).
- Je (Küche, Wer) eine Karte; gleiche Einträge an mehreren Tagen werden zusammengefasst. Die Tage stehen nur
  dann auf der Karte, wenn es nicht die ganze Woche ist („Montag bis Mittwoch“, „Montag, Mittwoch“): Mo–Fr ist
  der Normalfall, das wissen die Teams (Nutzer, 18.12.2026). Wechselt der Dienst in der Woche, stehen zwei Karten da.
- Angezeigt wird die Woche Mo–Fr (am Wochenende die vergangene). Keine Termine: „Diese Woche ist kein
  Küchendienst eingetragen.“
- Aussehen (18.12.2026 vom Nutzer so gewünscht, nach seiner Vorlage der OurRiverty-Seiten): oben ein grüner
  Streifen (9 px, Vanguard), unten eine grüne Fußleiste (65 px) mit Logo-Zeichen (24 px), Kalenderwoche und
  Datum; keine Kopfzeile. Die beiden grünen Leisten bleiben so (Nutzer); die Aufteilung grau/weiß darf sich
  ändern. Links auf Grau (#F3F3F4) die Überschrift „Folgendes Team hat diese Woche Küchendienst:“ (bei mehreren
  Teams „Folgende Teams haben …“) in Vanguard und die Karten untereinander, rechts auf Weiß sein Kachelmosaik mit
  Pixel-Symbolen als Bild (`assets/kuechendienst-mosaik.jpg`, 920×920, aus seinem Entwurf; als `data:`-URI
  eingebettet, also kein Abruf, und auch ein übernommener Stand ist vollständig). Grau 920 px breit, damit das
  Mosaik ringsum gleich viel weißen Rand hat. Selbst gezeichnete SVG-Symbole gab es kurz; Michael wollte sein
  Bild, weil es besser erkennbar ist. Jede Karte ist eine breite Zeile: links die Küche im Vanguard-Feld, rechts
  wer (und welche Tage, siehe oben). Untereinander, weil es immer zwei Küchen gibt und die Teams wöchentlich
  wechseln. Farben und Maße in `dienstseite.py`. Schriftgröße und Abstände richten sich nach der Zahl der Karten
  und der Länge der Namen (`_groesse_wer()`: das längste Wort bricht nie um; alle Namen möglichst gleich groß).
  Für Chromium 56: kein JavaScript, nur Flexbox mit `margin`, kein `gap`/Grid/`min()`/`clamp()` (prüft
  `test_tv_tauglich`).
- Styleguide-Schrift (GT Ultra) gibt es auf dem TV nicht; wie bei den Wetterseiten die Systemschrift.
- **Plan für ein Jahr** (`plan.py`, Wunsch des Nutzers, 29.12.2026): Jeder gute Lauf veröffentlicht die Dienste dieser
  und der 52 folgenden Wochen (`WOCHEN`; bis zu einem Jahr, weil der Küchendienst „so vorhersehbar“ ist) als
  `kuechendienst/plan.json`, und die Seite entsteht immer daraus. Ist die ICS-Quelle nicht verwendbar, gilt der zuletzt
  veröffentlichte Plan (`erstelle_kalender.py --aus-plan`, `::warning::`), auch nach einem Wochenwechsel. In der
  Datei stehen nur Küche, Wer und Tage, aus demselben Filter wie die Seite (Test
  `test_nur_der_kuechendienst_wird_veroeffentlicht`); damit sind auch die Dienste des nächsten Jahres öffentlich abrufbar,
  soweit sie im Kalender stehen.
- **Abruf nur zweimal täglich** (`takt.py`, Nutzer, 29.12.2026: „Es genügt, wenn das täglich zweimal gemacht wird“): Der
  erste Lauf ab 7 und der erste ab 13 Uhr rufen den Kalender ab (`ABRUF_AB`; meist 7:15 und 13:15), alle anderen
  erstellen die Seite aus dem veröffentlichten Plan. Scheitert ein Abruf, versucht es jeder Lauf wieder, bis er gelingt.
  „Zuletzt aktualisiert“ nennt immer die Zeit des letzten guten Abrufs, nicht die des Laufs (Nutzer, 29.12.2026: „die
  tatsächliche Aktualisierung bevorzugen“): Nachmittags steht dort also 13:15. Muss eine Änderung sofort auf die
  Seite (auch nach einer Änderung an `filter.py` oder `dienste.py`, oder wenn ein Eintrag weg muss): Lauf von Hand starten
  und `kalender_neu` ankreuzen. Den Plan liefert GitHub Pages bis zu zehn Minuten alt aus; ein Lauf, der so kurz danach
  startet, könnte noch den vorigen übernehmen.
- Fehlerverhalten (`kalender_schritt.sh`): Lässt sich die Seite auch aus dem Plan nicht erstellen, wird der
  veröffentlichte Stand übernommen (Merkmal `class="kuechendienst"`); beim echten Erstlauf (404) ein Platzhalter
  (`erstelle_kalender.py --platzhalter`), sonst Abbruch des Laufs.

## Bekanntes Problem: unregelmäßige Läufe

Geplante GitHub-Läufe sind unzuverlässig (vor dem Umbau ~3/Tag statt 48/Tag, Lücken bis 22 h).
Cron steht deshalb auf `7,22,37,52 * * * *`, also abseits der vollen/halben Stunde.
Wirklich zuverlässig nur mit externem Auslöser. **Seit 02.12.2026 eingerichtet:** cron-job.org-Job „Snapshots“
→ `POST /repos/workplaceat/snapshots/actions/workflows/snapshots.yml/dispatches` mit `{"ref":"main"}`,
Zeitplan `15,45 * * * *` (Europe/Vienna), also rund um die Uhr alle 30 Minuten; :00/:30 bleibt für einen zweiten
Auslöser frei. Vom 03. bis 30.12.2026 galt `15,45 7-18 * * 1-5` (Mo–Fr 7:15–18:45): Nachts und am Wochenende lief nur der
GitHub-Cron, vier- bis sechsmal am Tag mit Lücken bis zu sieben Stunden. Umgestellt hat der Nutzer das für das
Wetter-Archiv, das alle drei Stunden einen Eintrag bekommen soll. Ein Auslöser genau alle drei Stunden wäre zu knapp:
Läuft Schritt 5b ein paar Sekunden früher als beim vorigen Mal, sind die drei Stunden (`ABSTAND` in `archiv.py`) noch nicht
um, und der Eintrag entfällt. Token: fine-grained
`snapshots-cron-job-org` (nur dieses Repo, Actions: Read & Write). Läufe dieses Auslösers erscheinen als
`workflow_dispatch`. Scheitert ein Aufruf, schickt cron-job.org eine Mail (schon nach dem ersten Fehlschlag; Stand 30.12.2026).
Läuft das Token ab oder wird es neu erzeugt, muss es in cron-job.org im Header `Authorization` ersetzt werden.
Die neuen Cron-Zeiten sind seit 02.12.2026, 17:11 UTC auf `main`; ihre Wirkung ist noch nicht bewertet.
Dafür nur geplante Läufe ab diesem Zeitpunkt zählen (mindestens eine Woche abwarten):
`gh api "repos/workplaceat/snapshots/actions/runs?event=schedule&per_page=100"`.
Nach dieser Änderung kam rund 46 h lang kein geplanter Lauf (02.12. 09:14 bis 04.12. 07:17 UTC). Am 03.12.2026
um 10:49 UTC hat Michael den Workflow als workplaceat aus- und wieder eingeschaltet (Tipp des GitHub-Supports,
wenn GitHub einen Zeitplan nicht neu einliest); der nächste geplante Lauf kam 20 h später. Bleiben geplante
Läufe wieder länger als einen Tag aus: erneut aus- und einschalten, sonst die cron-Zeile als workplaceat im
Browser ändern. Workflows nicht per API aus-/einschalten (sonst hängt der Zeitplan evtl. an der App-Identität).

**Zurückgestellt (Entscheidung des Nutzers, 04.12.2026):** IFTTT als zweiter externer Auslöser um :00/:30
(wie in `Origamihase/wien-oepnv`). „Alle 30 min genügt vollkommen“; die paar GitHub-Läufe am Tag reichen als
Ersatz. Falls doch einmal gewünscht: Webhook-Aktion mit demselben `POST` wie oben und eigenem fine-grained
Token von workplaceat (nur dieses Repo, Actions: Read & Write).

## Wetterseiten (seit Dezember 2026)

Ersetzt das Wetter-Widget von EasySignage (dessen Werte für Wien oft falsch waren). Vier eigenständige Seiten,
durch die EasySignage wechseln kann: `public/wetter/jetzt/`, `stunden/` (nächste 12 h), `woche/` (7 Tage),
`uebersicht/` (alles auf einen Blick); dazu die Linkliste `public/wetter/index.html`.

- Code modular in `.github/workflows/wetter/`, Aufbau **Quellen → Ablage → Anzeige** (Nutzer, 29.12.2026: „Quellen -> Cache ->
  Anzeige“, „sehr modular und clever“): `sammeln.py` holt alle `quellen/` gleichzeitig (`geosphere`, `dwd`, `metno`,
  `nowcast`, `station`, `beobachter`; gemeinsam `abruf`, `datahub`) und füllt die Ablage (`ablage.py`), `auswahl.py` entscheidet
  allein aus ihr, was gezeigt wird → `modell.zusammenfuehren()` → `seiten/<seite>.py`; dazu `wettercodes`, `sonne`, `symbole`,
  `format`, `layout`, `farben`, `ort`. Welches Modul welches verwenden darf, prüft `Aufbau` in `tests/test_wetter.py`.
  Neue Quelle = neues Modul in `quellen/` + Name in `modell.py` + Eintrag in `VORHERSAGEN` (`quellen/__init__.py`): Damit
  steht sie in Ablage und Archiv; gezeigt wird sie erst, wenn `auswahl.py` sie nimmt. `abgleich.py` stimmt Messwert, Nowcast
  und Vorhersage aufeinander ab, `bewoelkung.py` sagt, wie bewölkt eine trockene Stunde aussieht, `himmel.py` richtet Symbol
  und Bewölkung danach, was gerade zu sehen ist.
  Einstieg `.github/workflows/erstelle_wetter.py`, Workflow-Schritt **5b** (eigener Schritt, ohne Secrets).
  Neue Seite = neues Modul in `seiten/` + Eintrag in `SEITEN`; der Workflow liest die Liste über
  `erstelle_wetter.py --liste`.
- **Datenquellen (Entscheidung des Nutzers, 03.12.2026):** Open-Meteo wurde verworfen (freie API nur
  nicht-kommerziell). Stattdessen frei und auch kommerziell nutzbar (CC BY 4.0, Quellenangabe in der Fußzeile):
  - Vorhersagepunkt für alle Quellen: Wien Hauptbahnhof (`ort.py`, Wunsch des Nutzers). Dort gibt es
    keine Messstation; die nächste ist Innere Stadt (etwa 1,6 km), alle anderen liegen über 7 km entfernt.
  - Warum nicht die Hohe Warte, die in Wien einen hohen Stellenwert hat (Nutzer, 30.12.2026)? Ein Jahr lang mit der Analyse
    der GeoSphere für den Hauptbahnhof verglichen (Oktober 2025 bis September 2026): Temperatur der Inneren Stadt im Mittel
    0,5 °C daneben, mehr als 1 °C in 2 % der Stunden; Hohe Warte 0,9 °C (nachts 1,2) und 31 %. Auch Feuchte, Wind, Regen und
    Sonnenschein passen in der Inneren Stadt besser, beide zu mischen bringt nichts. Von der Hohen Warte kommen die gemeldete
    Bewölkung und der Ersatz, wenn die Innere Stadt nichts misst.
  - Das Messnetz der Stadt Wien (`data.wien.gv.at`, Hinweis des Nutzers, am 30.12.2026 geprüft) hilft nicht: Die Temperatur
    misst es erst 2,7 km vom Hauptbahnhof entfernt, in ganzen Graden und ohne Uhrzeit.
  - Temperatur: immer vom Deutschen Wetterdienst (siehe „Temperatur vom Deutschen Wetterdienst“).
  - GeoSphere Austria: aktuelle Werte von der Messstation Wien Innere Stadt (11034, Ersatz Hohe Warte 11035),
    Stunden und die ersten Tage aus dem Modell `nwp-v2-1h-1km` (1 km, etwa 61 h ab Modelllauf). Ein Tag kommt
    von GeoSphere, solange die Stunden ihn bis 18 Uhr abdecken (meist heute bis übermorgen).
  - Gemeldete Bewölkung: von der Wetterwarte Hohe Warte, aus den Wetterbeobachtungen des DWD (`quellen/beobachter.py`, 7 KB).
  - MET Norway (`locationforecast/2.0/complete`): 6-Stunden-Blöcke für die restlichen Tage der Woche, Stundenwerte als eine der
    drei Stimmen bei Regen und Bewölkung (siehe „Über Regen und Sonne entscheidet die Mehrheit“ und „Bei Tag zählt der
    Sonnenschein“).
    Verlangt einen User-Agent mit Kontakt: nur die Repo-Adresse, keine Personendaten. Und dieselbe Vorhersage darf man erst
    wieder abrufen, wenn die Zeit in der Kopfzeile `Expires` vorbei ist (am 30.12.2026 zwischen 3 und 32 Minuten nach dem Abruf,
    manchmal also mehr als der Abstand zweier Läufe). Sie steht deshalb als `gueltig_bis` in der Ablage, und bis dahin fragt
    `sammeln.py` nicht. Der abgelegte Stand zählt so lange wie ein neuer (kein Ausfall, keine Warnung, auch
    im Archiv), im Log steht „MET Norway vom … gilt noch bis …“.
- Wettercodes sind die GeoSphere-Symbolcodes `sy` 1–32 (Liste aus der „Hilfestellung“-PDF zum Datensatz);
  MET-Symbole werden darauf abgebildet (`metno.symbolcode()`). Keine Regenwahrscheinlichkeit verfügbar → die
  Seiten zeigen Niederschlagsmengen (mm). „Gefühlt“ = Windchill aus Messwerten (ab 5 km/h, bis 10 °C).
  Auch die Grenzen sind die der GeoSphere (an ihren Läufen vom 30.12.2026 nachgerechnet): Niederschlag ab 0,1 mm in der Stunde,
  „normal“ ab 1 mm, „stark“ ab 5 mm; Bewölkung bis 10, 30, 60 und unter 90 %. Die Stärke richtet sich immer nach der gezeigten
  Menge, die Art (Regen, Schauer, Schnee) nach der Vorhersage (`wettercodes.zur_menge()`).
- Tagessymbol: Niederschlag/Gewitter des Tages haben Vorrang, sonst der Median der Bewölkung bei Tageslicht
  (`modell.tagescode()`), damit eine bedeckte Nachtstunde nicht jeden Tag „bedeckt“ macht. Unter mehreren
  Niederschlagscodes zählt das stärkste Wetter, nicht der höchste Code (die Codes sind nicht nach Stärke
  geordnet): Gewitter vor Niederschlag, dann stark vor normal vor leicht (`wettercodes.staerke()`), dann der
  häufigste Code, zuletzt Dauerniederschlag vor Schauer. Früher zeigte ein Tag mit Starkregen und einem
  leichten Schauer „Regenschauer“ (Audit 03.12.2026).
- Sonne oder Mond im Symbol (Stunden und „Jetzt“) nach dem Sonnenstand am Hauptbahnhof zur angezeigten Zeit
  (`sonne.py`, NOAA-Formeln, gegen das Paket astral auf ±20 s geprüft; Grenze −0,833° wie bei den üblichen
  Auf-/Untergangszeiten). Früher zählte die GeoSphere-Strahlung `ssrd`; sie ist aber das Mittel der Stunde
  davor, sodass z. B. 21 Uhr im Sommer noch die Sonne zeigte (07.12.2026 geändert).
- „Heute“ umfasst nur die Zeit vom Stand bis Mitternacht: Die Vorhersage beginnt jetzt, gefallene Mengen
  liefert keine Quelle. Deshalb heißt die Zeile auf der Seite „Jetzt“ „Niederschlag bis 24 Uhr“; Min/Max von
  „Heute“ gelten ebenso nur für den Rest des Tages.
- Menge und Symbol gelten für die Stunde bis zur genannten Uhrzeit. Der Wert von 0 Uhr zählt deshalb noch zum Vortag, nur die
  Temperatur zum neuen Tag (`modell._tage_aus_stunden()`; bis 30.12.2026 zählte alles zum neuen Tag).
- **Temperatur vom Deutschen Wetterdienst** (`modell.TEMPERATUR`, seit 30.12.2026; Idee des Nutzers vom 29.12.: „wir zeigen
  immer den besseren Wert“ je Größe): alle Stunden und Tage, auch die von MET Norway (`abgleich.mit_temperatur()`). Woher
  Symbol und Niederschlag kommen, steht im nächsten Punkt.
  - Nachgerechnet von 2020 bis 2026 (Innere Stadt, jede Stunde, 1 bis 24 Stunden voraus): Der DWD lag in jedem Jahr im Mittel
    0,60 bis 0,69 °C daneben (Winter 0,6, Sommer 0,7), nie einseitig zu warm oder zu kalt, mehr als 2 °C in 3 bis 5 % der
    Stunden. Die GeoSphere lag dort im November und Dezember 2026 1,3 °C daneben (meist zu kalt), MET Norway 1,8 °C.
  - Direkt verglichen am 29. und 30.12.2026, mit Läufen, die mindestens 4 Stunden alt waren: Innere Stadt GeoSphere 1,6 °C, DWD
    0,4 °C, der DWD in allen 26 Stunden näher; 39 Stationen in Österreich 2,0 und 1,2 °C, an 34 davon der DWD besser. Für die
    späteren Tage gibt es noch keine Zahlen.
  - **Höchst- und Tiefstwert eines Tages** nennt der DWD selbst, je für zwölf Stunden (`TX`, `TN`; auf den Seiten seit Ende
    Dezember 2026). Am wärmsten ist es meist zwischen zwei vollen Stunden: Aus den Stundenwerten allein stand der Höchstwert im
    Mittel 0,8 °C zu tief auf den Seiten (2176 Tage seit 2020, Innere Stadt; Dezember 0,4, Juli 1,2), der Tiefstwert 0,4 °C zu
    hoch. Der Abstand steht bei der wärmsten und der kältesten Stunde (`Stunde.waermer`, `kaelter`; `dwd._abstand()`): So
    wandert er mit, wenn der Messwert den Verlauf verschiebt, und zählt für „Heute“ nur, solange die Stunde noch kommt. Die
    Stunden selbst zeigen weiter die volle Stunde, der Höchstwert des Tages darf also darüber liegen.
    - Alte `TX` hebt niemand auf, geprüft ist es deshalb nur Ende Dezember 2026. Fehler vorher → nachher: 100 Stationen in
      Mitteleuropa Max 1,05 → 0,72 °C (einseitig −0,85 → −0,08), Min 1,06 → 0,95; 27 Orte mit 15 bis 35 °C Max 0,67 → 0,55; 40
      Stationen in Österreich (drei Tage, echter Code) Max 1,37 → 1,17 (einseitig −0,82 → +0,14), Min 1,05 → 0,91. In der
      Inneren Stadt allein stand es beim Max an diesen drei Tagen unentschieden: 0,4 °C zu tief, mit `TX` 0,2 zu hoch.
    - `TX` lag dort für Jänner im Mittel 0,6 °C über den Stundenwerten, gefehlt haben im Jänner seit 2020 im Mittel 0,5. Im
      südlichen Afrika, wo gerade Sommer ist, sind es 1,3 °C: etwa so viel, wie in Wien im Sommer fehlt.
    - Ein fester Zuschlag je Jahreszeit brächte in der Inneren Stadt 0,94 → 0,63 °C (Max) und 0,53 → 0,45 (Min). An den 100
      Stationen war `TX` mindestens so gut wie der beste feste Zuschlag, also zählt `TX`. Ende Jänner nachsehen, ob er etwas zu
      hoch liegt (Archiv, „tage“).
  - Eine Mischung lohnt sich nicht: Der DWD zur Hälfte, GeoSphere und MET Norway zu je einem Viertel wären in Wien höchstens
    0,07 °C genauer, und das nur, wenn man deren Fehler laufend herausrechnet. Ohne das lag diese Mischung vom 27. bis 30.12.2026
    in der Inneren Stadt für die Stunden 7 bis 24 um 0,76 °C daneben, der DWD allein um 0,50 °C. Am Abend des 30.12. allein war sie
    besser: Es wurde schneller kühl als vorhergesagt, der DWD lag um 1 bis 2 °C zu hoch, die GeoSphere um 2 bis 3 °C zu tief.
  - Vermutlicher Grund: MOSMIX ist eine statistisch nachbearbeitete Vorhersage für genau diese Station, GeoSphere und
    MET Norway liefern den Wert einer Rasterzelle ihres Modells.
  - In der Fußzeile steht er nur als eine der Datenquellen, ohne „Temperatur:“ davor (Nutzer, 30.12.2026: „Die Angabe der
    Datenquellen genügt.“).
  - Fällt er aus, gilt seine letzte abgelegte Vorhersage noch 24 Stunden (`MAX_ALTER_ERGAENZUNG`), danach die Temperatur der
    übrigen Vorhersage (`::warning::`); ebenso, wenn ihm eine kommende Stunde fehlt (sonst gäbe es einen Sprung).
  - Schnee und Schneeregen werden ab 3 °C zu gleich starkem Regen (`wettercodes.zur_temperatur()`): Die GeoSphere kann es für
    kälter halten, und „Schnee, 4 °C“ passt nicht zusammen. Umgekehrt (Regen bei Frost) wird nichts geändert. Es zählt die
    gezeigte Temperatur, also nach dem Abgleich mit dem Messwert, gleich von welcher Quelle sie kommt. An den späteren Tagen
    zählt sie zu der Zeit, für die MET Norway den Schnee nennt: Jeder seiner 6-Stunden-Blöcke wird für sich geprüft, mit dem
    Mittel seiner Stunden (`Tag.bloecke`). Bis 30.12.2026 zählte der kälteste Wert des Tages; so stand für den 3.1.2027
    Schneeregen bei 3 bis 5 °C auf den Seiten, weil es erst um 23 Uhr unter 3 °C hatte.
- **Über Regen und Sonne entscheidet die Mehrheit** (`abgleich.nach_mehrheit()`, seit 30.12.2026; Wünsche des Nutzers: „Finde
  den Sweetspot bei der Kombination der Quellen“, „Prüfe, ob du den Sweetspot … gefunden hast“). GeoSphere, DWD und MET Norway
  sagen allein alle zu oft Regen voraus. Regen steht nur da, wenn ihn zwei von ihnen sehen (ab 0,1 mm in der
  Stunde) und das Mittel aller Mengen mindestens 0,15 mm ist (`EINIG_AB`; zwischen 0,10 und 0,25 kaum Unterschied), oder wenn die
  GeoSphere allein mindestens 1 mm ansagt. Gezeigt wird das Mittel, die Art (Regen, Schnee, Gewitter) von der GeoSphere, wenn sie
  Niederschlag sieht. Bei den Wolken gilt die mittlere Meinung, bei zweien die trübere. Zuerst (PR 65, ebenfalls
  30.12.2026) stimmten nur GeoSphere und MET Norway ab: Das zeigte zu wenig Regen.
  - Nachgerechnet mit den echten Vorhersagen des DWD, GeoSphere allein → Mehrheit. „Falsch“: Regen angesagt und trocken oder
    umgekehrt. Nov/Dez mit allen Läufen von GeoSphere und MET Norway, Blick um 7 Uhr auf heute und morgen; davor mit dem jeweils
    neuesten Lauf (im Herbst 2025 ICON-D2 an Stelle der GeoSphere).

    | | Okt–Dez 2025 | Apr/Mai 2026 | Juni–Aug | Sep/Okt | Nov/Dez heute | Nov/Dez morgen |
    | --- | --- | --- | --- | --- | --- | --- |
    | Wien: Tage falsch (%) | 20 → 14 | 9 → 6 | 17 → 11 | 10 → 7 | 18 → 10 | 18 → 11 |
    | Österreich: Tage falsch (%) | 14 → 12 | 15 → 8 | 18 → 13 | 11 → 7 | 15 → 11 | 13 → 11 |
    | Wien: Tagesmenge daneben (mm) | 0,44 → 0,31 | 0,47 → 0,35 | 1,42 → 0,79 | 0,93 → 0,53 | 0,61 → 0,56 | 0,90 → 0,75 |
    | Österreich: Tagesmenge daneben (mm) | 0,41 → 0,35 | 0,88 → 0,65 | 1,65 → 1,19 | 0,76 → 0,53 | 0,80 → 0,65 | 1,16 → 0,96 |
    | Wien: gezeigte Menge zur gemessenen (%) | 131 → 107 | 136 → 78 | 161 → 81 | 203 → 125 | 87 → 76 | 106 → 90 |
    | Österreich: gezeigte zur gemessenen (%) | 110 → 94 | 121 → 81 | 118 → 81 | 118 → 100 | 97 → 92 | 102 → 93 |

    Wien sind vier Stationen, Österreich bis zu 41; dort ist der Gewinn in jeder Spalte gesichert (Tage zufällig neu gezogen).
    Dafür fehlen in Österreich etwas mehr Tage ab 1 mm (2 bis 8 → 4 bis 10 % davon). Gegen zwei Stimmen (PR 65) sind es im Nov/Dez
    in Österreich 1,4 und 2,2 Punkte weniger falsche Tage (gesichert), in Wien je einer. Alte Vorhersagen des DWD gibt es
    nur bis 24 Stunden voraus, hier ist er also frischer als in Wirklichkeit. Mit seinem Modell ICON-EU, so alt wie um 7 Uhr,
    kam aber dasselbe heraus (höchstens ein Punkt Unterschied).
  - Ein Gewitter der GeoSphere stimmt seit 30.12.2026 mit ab wie jeder Regen; bis dahin galt es immer. Juni bis August an allen
    Stationen: 14,9 → 13,4 % falsche Tage (gesichert), Tagesmenge 1,32 → 1,19 mm daneben, dafür fehlen 8,0 → 9,6 % der Tage ab
    1 mm; in Wien 12,6 → 10,9 % und 1,01 → 0,79 mm. Im Frühling und Herbst macht es kaum einen Unterschied. Gewitter selbst (fünf
    Stationen mit Beobachtern, April bis Oktober 2026): an 34 statt 40 von 89 Gewittertagen angesagt, umsonst an 39 statt 56 Tagen.
  - **Gegenprobe über dreieinhalb Jahre** (Mai 2023 bis November 2026; Frage des Nutzers, 30.12.2026: „Ist es sinnvoll auch die
    letzten vier Jahre gegenrechnen zu lassen, um die optimale Regel zu finden?“), mit ICON-D2 an Stelle der GeoSphere, deren
    Vorhersagen erst ab März 2026 vorliegen. Falsche Tage 2023, 2024, 2025, 2026: Wien 7,8, 9,2, 8,7, 7,1 % (beste einzelne Quelle
    10,8, 11,7, 13,3, 10,1), Österreich 9,3, 10,3, 9,0, 7,9 % (10,4, 11,9, 11,2, 10,6). 0,15 mm ist in Österreich in jedem Jahr
    die beste Grenze, in Wien höchstens einen halben Punkt daneben; andere Gewichte oder „allein ab 1 mm“ ändern kaum etwas.
  - **Ein lernendes Verfahren ist nicht besser** (drei Vorhersagen samt Nachbarstunden, an anderen Jahren trainiert): mit ICON-D2
    in Österreich 9,1 → 8,7 % falsche Tage, in Wien kein gesicherter Unterschied. Auf die echten Vorhersagen der GeoSphere
    angewandt war es schlechter (Wien 8,1 → mindestens 9,2 %), an ihnen selbst trainiert nicht gesichert besser.
  - Jede der drei zählt aus der Ablage noch 24 Stunden (`MAX_ALTER_ERGAENZUNG`). Danach oder ohne Stundenwerte stimmen nur
    die übrigen ab (`::warning::`); sind es zwei, müssen beide Regen sehen.
  - Fällt die GeoSphere aus, führt der DWD, und ihr letzter Lauf aus der Ablage stimmt mit. Falsche Tage (%) im November und
    Dezember 2026, DWD allein → so, mit einem um 6, 12 oder 18 Stunden älteren Lauf: Wien heute 13,9 → 9,1, 10,6, 11,1, morgen
    15,5 → 10,6, 12,6 (weiter reicht ein älterer nicht); Österreich heute 13,4 → 10,6, 10,9, 10,5, morgen 11,7 → 11,3, 12,0. Die
    Mengen treffen dann immer besser. Bis 30.12.2026 galt der DWD dann allein.
  - Verworfen: ein Spielraum von ein bis drei Stunden, in denen die anderen den Regen sehen dürfen (hilft nur bei zwei Stimmen),
    und die vorigen Läufe der GeoSphere mitteln (kaum besser). An den späteren Tagen ist nichts zu tun: MET Norway zeigt Regen
    dort erst ab 0,5 mm in sechs Stunden.
  - Idee für Ende Jänner: MOSMIX nennt auch eine Regenwahrscheinlichkeit (`R101`). Sie war an drei Tagen etwas besser als die
    Menge. Gezeigt wird sie nirgends, sie steht aber seit 30.12.2026 im Archiv („regenchance“), damit sich das nachrechnen lässt.
- **Bei Tag zählt der Sonnenschein** (`bewoelkung.py`, seit 30.12.2026; Nutzer: „Sorge für das beste Ergebnis“): Eine
  trockene Stunde bekommt ihr Symbol danach, wie lange die Sonne scheinen soll, nicht nach der Gesamtbewölkung. Bei der zählen auch
  dünne hohe Wolken voll, durch die die Sonne scheint, und dann stand „Bedeckt“ an einem sonnigen Tag.
  - Ab 90 % Sonnenschein sonnig, ab 70 überwiegend sonnig, ab 40 teilweise bewölkt, über 10 stark bewölkt, sonst bedeckt
    (`wettercodes.nach_sonne()`, dieselben Grenzen wie bei der Bewölkung). Erst bekommt jede Quelle ihre Stufe, dann gilt die mittlere.
    Nachts und unter 6° Sonnenhöhe bleibt es bei der Bewölkung, Nebel bleibt, solange die Sonne kaum durchkommt.
  - Die GeoSphere (`sund`) und der DWD (`SunD1`) nennen den Sonnenschein, MET Norway nur Wolken in drei Höhen. Daraus wird er
    geschätzt (`metno._sonnenschein()`): Tiefe und mittelhohe verdecken die Sonne ganz, hohe zu 20 %, wenn sie senkrecht steht, und
    umso mehr, je tiefer sie steht (`HOHE_WOLKEN`). Ebenso für die späteren Tage, je 6-Stunden-Block aus Anfang und Ende.
    Fehlt die Angabe, gilt die Bewölkung.
  - Nachgerechnet mit dem echten Code, Innere Stadt, vorher → nachher. „Falsch“: Das Symbol zeigt Sonne bei unter 10 %
    gemessenem Sonnenschein oder keine bei über 70 % (beim ganzen Tag unter 15 und über 60 %). DWD mit echten Vorhersagen,
    GeoSphere und MET Norway wie in der Tabelle oben.

    | Falsche Symbole in % | Nov/Dez 2026 | Nov–Feb | März–Mai | Juni–Aug | Sep/Okt |
    | --- | --- | --- | --- | --- | --- |
    | 1 bis 3 Stunden voraus | 4,4 → 4,0 | 4,2 → 3,4 | 3,7 → 3,5 | 5,5 → 4,8 | 6,8 → 5,0 |
    | 4 bis 6 Stunden voraus | 8,6 → 6,3 | 7,7 → 5,1 | 8,1 → 6,0 | 9,3 → 6,6 | 11,4 → 5,7 |
    | 7 bis 9 Stunden voraus | 10,5 → 7,5 | 7,5 → 4,9 | 8,7 → 6,1 | 10,0 → 6,6 | 11,3 → 5,0 |
    | trockener Tag, aus den Stunden (13 Stationen) | | 7,9 → 5,5 | 5,7 → 2,1 | 0,5 → 0,2 | 6,4 → 1,9 |
    | trockener Tag von MET Norway (alle Stationen) | 25,0 → 24,0 | 14,9 → 14,1 | 7,4 → 3,6 | 2,1 → 0,4 | 12,2 → 6,1 |

    Die erste Spalte mit allen echten Läufen und ihrem Verzug (Tage von MET Norway 3 bis 4 Tage voraus). In den Jahreszeiten
    daneben ist der Gewinn ab der vierten Stunde überall gesichert; mit den Messwerten der Hohen Warte und von Schwechat kam
    dasselbe heraus. Am meisten bringt es von März bis Oktober; im Winter ist der Gewinn klein, und über alle Stationen in
    Österreich waren im November und Dezember 2026 etwa so viele Symbole falsch wie vorher.
  - Gegenprobe von Mai 2023 bis November 2026 (wie beim Regen, trockene helle Stunden, alle Quellen gleich frisch), falsche Symbole
    vorher → nachher: Innere Stadt 2023 16,6 → 5,2 %, 2024 20,1 → 6,3, 2025 12,1 → 4,5, 2026 12,3 → 4,4; 23 Stationen 15,1 → 6,0,
    besser in jeder Jahreszeit jedes Jahres. Andere Grenzen, Gewichte oder geglättete Stunden bringen mit den echten
    Vorhersagen der GeoSphere keinen gesicherten Gewinn.
  - Verworfen: die Gesamtbewölkung nur anders einteilen (selbst mit den besten Grenzen je Jahreszeit von März bis Oktober 8 bis
    10 statt 5 bis 6 % falsche Symbole), beim Tagessymbol der Mittelwert statt des Medians (nicht besser).
- **Alte Vorhersagen zum Nachrechnen:** Jeder Lauf der Modelle seit 1.11.2026 liegt im offenen Archiv von Open-Meteo
  (`https://openmeteo.s3.amazonaws.com/data_run/<modell>/…/<variable>.om`, CC BY 4.0, Python-Paket `omfiles`):
  `geosphere_claef_austria` ist das Modell der GeoSphere, `ecmwf_ifs` das hinter MET Norway (auf 1 % Bewölkung gleich),
  `dwd_icon_eu_native` und `dwd_icon_d2_native` sind zwei des DWD. Nur für
  Auswertungen, keine Quelle der Seiten. Mengen sind dort auf 0,1 mm gerundet, aus 0,05 wird also „nass“: Bei der GeoSphere
  zählt deshalb ihr Symbol. Aneinandergereihte neueste Läufe gibt es dort unter `data/` auch für frühere Jahre: ICON-D2 und
  ICON-EU ab Mai 2023, `ecmwf_ifs` ab 2017, die GeoSphere nur vom 21.3. bis 5.11.2026 (noch ihr altes Modell AROME).
  Alte Vorhersagen des DWD stehen bei Meteostat (Hinweis des Nutzers, 30.12.2026; CC BY 4.0): In
  `https://data.meteostat.net/hourly/<Jahr>/11034.csv.gz` ist jeder Wert mit Quelle `dwd_mosmix` aus MOSMIX, vom Lauf um 9 Uhr UTC
  für die nächsten 24 Stunden (Temperatur und Wetter seit 2020, Sonnenschein und Bewölkung seit August 2022, die Menge erst
  seit Juli 2025; „tmax“ ist dort nur der höchste Stundenwert, nicht `TX`). Vorsicht bei
  anderen Stationen: Dort stehen zum Teil Meldungen von Menschen darin. Vom Nowcast gibt es kein Archiv außer unserem.
- **Ausfall der GeoSphere-Vorhersage** (`auswahl.py`, Wunsch des Nutzers, 29.12.2026: „DWD Open Data (opendata.dwd.de) als Failover“).
  Antwortet sie nicht oder unbrauchbar, führt der Reihe nach (`::warning::`; über Regen und Bewölkung stimmen auch dann alle ab):
  1. Deutscher Wetterdienst (`quellen/dwd.py`): MOSMIX_L, die Stationsvorhersage für Wien Innere Stadt (11034), also
     dieselbe Station wie die Messwerte; stündlich, zehn Tage, alle 6 Stunden neu, ein Abruf mit 17 KB. Auch die Tage
     kommen dann von dort. Älter als 24 Stunden gilt sie nicht.
  2. MET Norway (`metno.stunden_einlesen()`): Stundenwerte für rund 2,5 Tage, ohne Böen (globales Modell, 9 km).
  3. die neueste abgelegte Vorhersage (nächster Punkt).
- **Ablage aller Quellen** (`ablage.py`, Idee des Nutzers, 29.12.2026: „unseren Cache immer mit allen
  verfügbaren Daten aller Quellen befüllen“): Jeder Lauf holt GeoSphere, DWD und (nach Ablauf) MET Norway und veröffentlicht,
  was kam, mit Abrufzeit als `wetter/vorhersage.json`; von einer ausgefallenen Quelle bleibt der vorige Stand. Antwortet keine,
  entstehen die Seiten aus der neuesten abgelegten (`::warning::`); Messwert, Stunden und Tage bleiben aktuell, und in der
  Fußzeile steht „Vorhersage vom …“. Fehlt nur MET Norway, kommen die späteren Tage der Woche vom letzten Abruf. Auch die
  letzte Messung steht darin und gilt bis zu zwei Stunden, wenn die Station nicht antwortet, dazu die zuletzt gemeldete
  Bewölkung (sechs Stunden). Die Fußzeile nennt jeden Wetterdienst, von dem etwas auf der Seite steht. Anlass: Am
  28./29.12.2026 scheiterten 13 von 23 Läufen an der Vorhersage, die Seiten waren bis zu 12 Stunden alt. Die Datei muss in
  jedem Deploy dabei sein, sonst ist sie weg; `wetter_schritt.sh` nimmt sie mit, wenn es den veröffentlichten Stand
  übernimmt. Mindestens 12 Stunden müssen noch vor ihr liegen (`MIN_STUNDEN`).
- **Nowcast der GeoSphere** (`quellen/nowcast.py`, vom Nutzer am 29.12.2026 gewünscht): die nächsten drei Stunden, alle 15
  Minuten neu aus Messwerten und Modell, also die aktuellste Quelle. Er hat kein Wettersymbol und ist nie Ersatz für eine
  Vorhersage, sondern ergänzt sie (nächster Punkt); aus der Ablage zählt er noch eine Stunde (`MAX_ALTER_ERGAENZUNG`). Fehlt er,
  gibt es nur eine Zeile im Log. Er antwortete am 29.12.2026 auch, während die Vorhersage der GeoSphere hing.
- **Abgleich** (`abgleich.py`, Wunsch des Nutzers, 29.12.2026: „finde den Sweetspot, damit die Quellen möglichst exakt
  harmonieren“): Messwert, Nowcast und Vorhersage gehen ohne Sprung ineinander über; Ablage und Archiv behalten die Rohwerte.
  - Temperatur: Der Verlauf beginnt beim Messwert, der Unterschied zur Vorhersage klingt je Stunde auf 75 % ab (`ABKLINGEN`);
    nach einem Tag gilt die Vorhersage allein. Anlass: Am 29.12.2026 um 22 Uhr waren 9,6 °C gemessen, die GeoSphere sagte
    7,4 °C, der DWD 9,7 °C.
  - Die 75 % sind an den Vorhersagen des DWD von 2020 bis 2025 bestimmt (Innere Stadt): In jedem Jahr und jeder Jahreszeit war
    ein Wert zwischen 66 und 76 % am besten, ebenso 2023 bis 2025 an 18 Stationen in Österreich und mit den zwölf Läufen vom
    27. bis 30.12.2026. Mittlerer Fehler nach einer, drei und sechs Stunden: ohne Abgleich 0,63, 0,63 und 0,59 °C, mit ihm
    0,41, 0,59 und 0,58 °C. Davor galten 85 % (0,41, 0,61 und 0,61 °C), bestimmt an drei Tagen und als Mittelweg für die
    GeoSphere, die gleichmäßiger danebenliegt.
  - Warum der Nowcast bei der Temperatur nicht zählt: Er kennt zwar den Messwert, fällt aber binnen einer Viertelstunde zum
    Modell der GeoSphere zurück und bringt dessen Fehler mit. An denselben Stationen am 29.12.2026 abends, 60 bis 90 Minuten
    voraus (117 Vergleiche, noch mit 85 %): Vorhersage der GeoSphere ohne ihn 0,75 °C, mit einem Viertel seines Unterschieds 0,94,
    mit der Hälfte 1,23; DWD 0,45, 0,58 und 0,82. Das war nur ein Abend: Abgelegt und archiviert wird seine Temperatur weiter.
  - Niederschlag: die Menge vom Nowcast. Widerspricht ihr das Symbol der Vorhersage, wird es angepasst
    (`wettercodes.zur_menge()`): Wolken, wenn es trocken bleibt, sonst Regen, Schneeregen oder Schnee nach Temperatur. Ein
    vorhergesagtes Gewitter bleibt, weil der Nowcast nur verschiebt, was schon da ist. Ob er beim Regen besser trifft, ist
    noch nicht gemessen. In der laufenden Stunde zählt mindestens, was die Station in den letzten zehn Minuten gemessen hat.
- **„Jetzt“ und die nächsten Stunden nach dem, was zu sehen ist** (`himmel.py`, seit 30.12.2026; Idee des Nutzers: „Es gibt auch
  öffentliche, aktuelle Daten von Wetterstationen, die wir verwenden könnten“). Davor kam das Symbol für „Jetzt“ aus der Vorhersage.
  - Ob es regnet, sagt die Station Innere Stadt: ab 0,1 mm in den letzten zehn Minuten, oder wenn ihr Regenmelder mindestens fünf
    davon anschlägt. Beides und der Sonnenschein kommen mit den übrigen Messwerten, ohne weitere Anfrage.
  - Wie bewölkt es ist, sagt bei Tageslicht der Sonnenschein dieser zehn Minuten: ab 80 % sonnig oder heiter, ab 10 % teilweise
    bewölkt, darunter stark bewölkt oder bedeckt (was davon, sagt die Meldung oder die Vorhersage). Das gilt erst ab 6° Sonnenhöhe:
    Darunter misst die Station auch an klaren Tagen oft zu wenig Sonnenschein. An Sommerabenden tut sie das bis etwa 9°, dort steht
    dann manchmal „teilweise bewölkt“ statt „heiter“. Sonst zählt die gemeldete Bewölkung: stündlich, etwa 45 Minuten nach der
    vollen Stunde, nachts mit Lücken. Fehlt sie, gilt die Vorhersage, und im Log steht eine Zeile (keine Warnung).
  - Danach geht die Bewölkung in die vorhergesagte über: Nach einer Stunde zählt das Gesehene noch 70 % (`ABKLINGEN`), nach zwei 49 %.
    Regen in den nächsten Stunden bleibt Sache der Vorhersage und des Nowcasts.
  - Nachgerechnet mit dem echten Code, alle halben Stunden, in % der Fälle, vorher → nachher. Verglichen mit dem, was die Station
    danach maß („Jetzt“: die nächste halbe Stunde). „Widerspricht“ heißt: Das Symbol zeigt Sonne bei unter 10 % Sonnenschein oder
    keine bei über 70 %.

    | | Nov/Dez 2026 | Nov–Jän | Feb–Apr | Mai–Juli | Aug–Okt |
    | --- | --- | --- | --- | --- | --- |
    | „Jetzt“: Regen falsch | 4,9 → 3,1 | 3,4 → 2,6 | 5,3 → 3,0 | 4,7 → 2,5 | 4,7 → 3,0 |
    | „Jetzt“: Symbol widerspricht der Sonne | 8,5 → 1,7 | 9,4 → 3,2 | 14,4 → 3,4 | 17,2 → 3,1 | 15,3 → 3,6 |

    Die erste Spalte mit allen echten Läufen, die Jahreszeiten (Oktober 2025 bis September 2026) mit ICON-D2, ICON-EU und ECMWF an
    Stelle unserer drei Vorhersagen. Jeder Gewinn ist gesichert; in Schwechat kam mit den dortigen Messwerten dasselbe heraus
    (Nov/Dez 2026). Auch den nächsten sechs Stunden hilft die Beobachtung: Das Symbol widersprach der Sonne danach in 6 bis 9
    statt 7 bis 17 % der Fälle. Der Nowcast fehlt überall, weil es davon kein Archiv gibt.
  - `ABKLINGEN`: bis 30.12.2026 0,8. Seit bei Tag der Sonnenschein zählt, ist die Vorhersage besser, und die Beobachtung darf
    schneller verblassen: Über ein Jahr sind 0,65 bis 0,75 an allen drei Wiener Stationen gleich gut, 0,8 und mehr schlechter. Mit den
    echten Läufen vom November und Dezember 2026 machen 0,7 bis 0,8 keinen Unterschied.
  - Verworfen: Mittel des Sonnenscheins über 20, 30 oder 60 Minuten (in jeder Jahreszeit schlechter), eine Regel für gemeldeten
    Nebel (15 Fälle, nach zwei Stunden nur noch ein Viertel davon), Regen an Nachbarstationen und gemessener Regen für die Stunden
    danach (hilft kaum).
- **ICON-D2**, das feinste Modell des DWD (2 km), ist als vierte Stimme geprüft und zurückgestellt (30.12.2026). Mit den echten
  Läufen vom November und Dezember 2026 gäbe es beim Regen nicht gesichert weniger falsche Tage (Österreich 10,6 → 10,2 % heute,
  10,8 → 10,5 % morgen), bei den Wolken in der Inneren Stadt keinen Unterschied (Österreich 13,0 → 12,2 %, nicht gesichert). Von
  März bis November, alle gleich frisch, wären es in Wien 8,1 → 6,4 % falsche Tage, in Österreich 10,2 → 9,0 % (gesichert):
  Es sieht Schauer besser. Dafür bräuchte es alle drei Stunden etwa 50 Rasterdateien mit 28 MB und eine Bibliothek für GRIB2.
  Im Frühling neu bewerten.
- **Weitere Wetterdienste** lohnen sich nicht (Frage des Nutzers, 29.12.2026): MOSMIX verbindet schon ICON und das ECMWF,
  MET Norway zeigt für Wien das ECMWF. Dessen offene Daten gibt es nur in Schritten von drei Stunden und als GRIB2.
  Auch das Ensemble der GeoSphere nicht (`ensemble-v2-1h-1km`, am 30.12.2026 geprüft): Es ist erst 7,5 Stunden nach Beginn des
  Laufs da (`nwp-v2` nach 4,5), und die Temperatur lag an diesem Tag nicht näher. Als vierte Stimme beim Regen brachte ein Ersatz
  dafür (der Median ihrer vier vorigen Läufe, zwei Monate) fast nichts: Trefferquote der Regenstunden (ETS) in Wien 0,61 → 0,61
  heute und 0,54 → 0,53 morgen, in Österreich 0,56 → 0,56 und 0,51 → 0,50. Bei einem Ausfall hilft ihr letzter Lauf aus der Ablage. Mit
  dem echten Ensemble ist der Regen noch nicht verglichen: Abrufbar sind nur die letzten vier Läufe, und an dem Tag regnete es nirgends.
- **Archiv für den Vergleich** (`archiv.py`, `wetter/archiv.json`; Wunsch des Nutzers, 29.12.2026: „Lege gerne eine History
  an und merke dir einen Monat, damit wir später nachbessern können“): was jede Quelle in den letzten 31 Tagen vorhergesagt
  hat und was die Seiten nach dem Abgleich zeigten („Angezeigt“, dazu die Messung, von der sie ausgingen, und die Woche mit
  Höchst- und Tiefstwerten, wie sie zu sehen war). Alle drei Stunden ein Eintrag für alle zugleich mit 48 Stunden (Nowcast: drei;
  DWD: sieben Tage, weil es seine alten Vorhersagen sonst nirgends vollständig gibt), je Größe getrennt (Temperatur,
  Niederschlag, Symbolcode, Wind, Sonnenschein, vom DWD auch die Regenwahrscheinlichkeit), zusammen rund 2 MB. Die Datei muss wie
  die Ablage in jedem Deploy dabei sein. Lässt sie sich einmal nicht holen, beginnt sie neu (`::notice::`); deshalb sichert
  Schritt 5d sie bei jedem Lauf 31 Tage lang als Artefakt `wetter-archiv`. Kein Workflow liest das Artefakt; von Hand legt
  `vergleiche_wetter.py --datei` mehrere Stände zusammen. Zweck: je Größe die Quelle zeigen, die in Wien besser trifft, und den
  Abgleich nachstellen, mit Zahlen aus `python .github/workflows/vergleiche_wetter.py` (Fehler je Quelle und Vorlaufzeit, gegen
  die Messwerte der Station Innere Stadt). Dabei beachten: Symbol und Niederschlag müssen zusammenpassen, sonst steht eine Sonne
  neben 2 mm Regen. Feuchte und Wind zeigen die Seiten nur als Messwert.
  Kleine Unterschiede sagen nichts: Die GeoSphere sagt für den Hauptbahnhof vorher, gemessen wird 1,6 km weiter (am
  29.12.2026 um 20 Uhr war es am Hauptbahnhof laut Analyse der GeoSphere rund 0,3 °C kühler).
- **Für immer aufgehoben** wird das Archiv in `wetter-archiv/` (Frage des Nutzers, 30.12.2026: „Sollten wir mehr als nur ein
  Monat aufheben? Vielleicht ein Jahr oder sogar noch mehr?“). Ein Monat zeigt nur eine Jahreszeit, und die Woche des DWD, den
  Nowcast und das, was die Seiten zeigten, hebt sonst niemand auf.
  - Aufbau nach seinem Wunsch vom selben Abend: „einen einfachen Unterordner für das Archiv auf main“, „modular. Jedes Monat zB für
    sich“. Jeder Monat hat also seinen Ordner und jeder Tag seine Datei, etwa `wetter-archiv/2027-01/2027-01-15.json` mit rund
    55 KB, gepackt 7 KB; ein Jahr sind gepackt etwa 2,5 MB. Kein eigener Branch: Den gab es nur an diesem Abend (PR 71).
  - Der Workflow „Wetter-Archiv“ ergänzt jede Nacht mit einem Commit auf `main` die abgeschlossenen Tage, die noch fehlen
    (`tagesarchiv.py`), und fasst keine vorhandene Datei an. Fällt er aus oder kommt ihm ein Merge dazwischen, holt der nächste Lauf
    alles nach, was noch im Archiv der Seiten steht. Er installiert keine Pakete, und nur sein letzter Schritt hat ein Token. Kam
    eine Woche lang nichts dazu, gibt es ein Issue (siehe „Ausfälle melden“).
  - Auf die Seiten kommt der Ordner nicht. Deren Archiv bleibt bei 31 Tagen: Jeder Lauf holt es und lädt es wieder hoch, und geht
    es einmal verloren, ist nur der laufende Tag betroffen. Jeder Checkout holt den Ordner mit; stört das in ein paar Jahren, hilft
    `sparse-checkout` in den Workflows.
  - Auswerten, einen Monat oder alles (mit einem nachgestellten Jahr erprobt):

    ```bash
    python .github/workflows/vergleiche_wetter.py --datei wetter-archiv/2027-01/*.json
    python .github/workflows/vergleiche_wetter.py --datei wetter-archiv/*/*.json
    ```

    Die Messwerte dazu kommen aus dem Klimadatensatz der GeoSphere (`klima-v2-10min`, seit 1994). Bis 30.12.2026 kamen sie aus
    dem der aktuellen Werte (`tawes-v1-10min`): Der reicht nur drei Monate zurück, und falsche Regenmengen bleiben dort stehen (von
    Oktober bis Dezember 2026 waren 58 von 13.202 Werten anders, um bis zu 4,9 mm in zehn Minuten).
- Fehlerverhalten: Ohne Vorhersage eines Wetterdienstes und ohne brauchbare Ablage → je Seite veröffentlichten Stand übernehmen
  (nur mit Merkmal `class="wetter"` und nur vollständig angekommen: nach einer abgebrochenen Übertragung
  folgen weitere Versuche, siehe „Vollständige Bilder“); HTTP 404 (Erstlauf) → Platzhalter; sonst Abbruch
  des Laufs. Fallen nur Messstation (oder Messung älter als 2 h) oder MET Norway aus → `::warning::`, Seiten
  trotzdem (aus der Ablage, sonst Werte aus der Vorhersage bzw. Woche kürzer). Meldungen nur mit Fehlertyp, ohne Traceback. Der
  Abbruch, wenn eine Wetterseite weder neu noch veröffentlicht zu haben ist, hält auch Snapshots und Küchendienst
  dieses Laufs auf. Bewusst so belassen (Audit 03.12.2026): Beides zugleich ist selten, der nächste Lauf holt
  es nach, und ein Deploy ohne die Seite ersetzte sie auf dem TV durch einen 404.
- **Eigene Symbole** (Nutzer, 29.12.2026: „Wir bleiben bei unseren eigenen“): Das Aussehen der Wettersymbole (`symbole.py`)
  und das Layout nicht ändern, wenn Quellen dazukommen oder wechseln, und keine Symbole der Wetterdienste übernehmen. Jede
  Quelle liefert nur den Code. Die Form der Wolke hat er am 30.12.2026 ändern lassen (die alte war missverständlich): fünf
  Bögen, flach und breit, nachgezeichnet nach seiner Vorlage. Nicht zu einem hohen Bogen zwischen zwei gleichen zurück.
- **Firmenfarben** (Wunsch des Nutzers, 03.12.2026): `wetter/farben.py` mit den Riverty-Farben (Vanguard #527A42,
  Charcoal, Haze, Ember und Abstufungen). Kopfzeile Vanguard mit Logo-Zeichen. Zwei Schemata
  `HELL` (Haze-Fläche) und `DUNKEL` (Charcoal-Fläche), gültig ist `AKTIV`. Regen blau und Sonne gelb/orange
  bleiben bewusst in Wetterfarben. Nur Farbwerte übernehmen, keine Texte aus dem (internen) Styleguide.
- Für Tizen 4.0 (Chromium 56, siehe „Anzeigegerät“ oben): kein JavaScript, kein CSS-Grid, kein `gap`, keine
  externen Abrufe (Symbole als Inline-SVG); feste 1920×1080. Kopf zeigt „Stand hh:mm Uhr“ (Zeit der Messung), damit Veraltetes auffällt.
- Grenzen: GeoSphere 240 Anfragen/h (ein Lauf braucht drei), MET Norway 20/s (ein Lauf braucht höchstens eine, siehe
  `Expires` oben), DWD keine genannt (ein Lauf braucht zwei).
- Aus Cloud-Sessions sind die APIs erreichbar, seit der Nutzer sie am 29.12.2026 in der Umgebung freigegeben hat.
  Beispieldaten in `tests/daten/wien-2026-12-03/` und (Ausfall der GeoSphere) `wien-2026-12-29/`.
- Tests: `tests/test_wetter.py`, `tests/test_wetter_workflow.py` (Schritt 5b, `wetter_schritt.sh`, gegen lokalen Server),
  `tests/test_wetterlagen.py`: jede Seite mit jeder Wetterlage aus `tests/wetterlagen.py` (alle 32 Codes, Nacht,
  Hitze/Kälte, Starkregen, Station/Wind/MET ausgefallen). Vorschau zum Ansehen im Browser:
  `python tests/wetterlagen.py ZIEL` (schreibt `ZIEL/<wetterlage>/<seite>.html`). Nach Layout-Änderungen die
  Vorschau im Browser auf Überlauf prüfen (dreistellige Temperaturen, längster Text „Schweres Gewitter mit Schneeregen“).

## Störungsseiten (seit Dezember 2026)

Ersetzen das RSS-Widget von EasySignage: Es lud den Feed zu selten neu, sodass die TVs alte Meldungen zeigten, und hat
anders als Webseiten keine Einstellung dafür (Nutzer, 22.12.2026). So umgesetzt wie von ihm vorgeschlagen: je Meldung
eine Seite, alle zusammen in einer Playlist, Full HD, kein JavaScript. `public/stoerungen/1/` bis `10/`, dazu die
Linkliste `public/stoerungen/index.html`; Workflow-Schritt **5c** (ohne Secrets).

- **Quelle:** `https://origamihase.github.io/wien-oepnv/feed.xml`, ein eigenes Projekt des Nutzers
  (`Origamihase/wien-oepnv`), öffentlich. Der Feed wird Tag und Nacht alle 30 Minuten neu erstellt (kurz nach :00 und
  :30) und enthält immer 10 Meldungen (in allen 867 Ständen vom 14.10. bis 22.12.2026). Auswahl, Reihenfolge und
  Kürzung der Texte sind Sache des Feeds; hier wird nichts aussortiert oder umgeschrieben.
- **Zwei Adressen, die neuere Fassung zählt** (`quelle.neuester_feed()`): die offizielle auf GitHub Pages und dieselbe
  Datei direkt im Repo des Feeds (`raw.githubusercontent.com`, `docs/feed.xml`). Auf GitHub Pages kommt eine neue
  Fassung erst mit dem nächsten Pages-Build an, und davor sitzt ein Zwischenspeicher (10 Minuten), den ein Zusatz in der
  Adresse (`?t=…`) nicht umgeht. Am 22.12.2026 bekam der Lauf von 12:45 von dort noch den Feed von 12:00, obwohl der von
  12:32 im Repo lag; so stand auf den TVs bis 13:16 ein veralteter Stand (dem Nutzer aufgefallen; sein Ziel: alle 30
  Minuten der neueste Feed). Ist eine Adresse nicht verwendbar, genügt die andere (`::notice::`). Was von wo kam, steht
  im Log (`Störungs-Feed: Repo 22.12. 12:32, GitHub Pages 22.12. 12:00`).
- **Aktualität:** Die Seiten sind so aktuell wie der letzte Lauf von `snapshots.yml` (siehe „Bekanntes Problem“). Bei
  den Auslösern um :15/:45 ist der Feed dann etwa 15 Minuten alt. „Stand“ in der Fußleiste ist die Zeit, zu der der
  Feed erstellt wurde (`lastBuildDate`), nicht die des Laufs. Ist der Feed älter als 3 Stunden, warnt der Lauf
  (`FEED_ALT_AB`). Neu laden sich die Seiten alle 10 Minuten (`NEU_LADEN`), passend zur „Refresh rate“ von 10 Minuten
  in EasySignage; so lange darf der Browser eine Seite von GitHub Pages auch behalten.
- **Immer 10 Seiten**, weil in der Playlist feste Adressen stehen. Hat der Feed einmal weniger Meldungen, beginnen die
  übrigen Seiten wieder von vorn; ohne Meldungen steht auf allen „Derzeit sind keine Störungen gemeldet.“.
- Aufbau: Einstieg `erstelle_stoerungen.py`, Paket `.github/workflows/stoerungen/` mit einem Modul je Aufgabe
  (`meldung`, `quelle`, `ablage`, `geplant`, `linien`, `herkunft`, `masse`, `seite`, `ablauf`); Abhängigkeiten nur `ablauf` →
  `quelle`/`ablage`/`geplant`/`seite` → die übrigen (Test `Aufbau` in `tests/test_stoerungen.py`).
- Aussehen wie die Küchendienst-Seite (grüne Leisten). Links auf Grau die Linien als Kacheln in den in Wien üblichen
  Farben (`linien.py`); nennt die Meldung keine Linie, steht dort „Bahn“ (ÖBB), „S-Bahn“ (Verspätungen der
  Stammstrecke) oder „Baustelle“ (Stadt Wien: Der Titel ist dort nur die Straße). Rechts Überschrift, Text und
  Zeitraum. Der Zeitraum ist rot, wenn die Störung heute begonnen hat („Seit 09:32“, „Seit heute“), sonst grün.
  Pfeile (→ ↔) sind als SVG gezeichnet, weil „↔“ auf manchen Geräten als buntes Emoji erscheint.
- **Farben der Bahn** wie bei der ÖBB (Frage des Nutzers, 22.12.2026), nach dem Netzplan „Nahverkehr Ostregion“ von ÖBB
  und VOR: S-Bahn blau, S45 gelbgrün, REX dunkelgrau, R hellgrau, CJX rot; Fernzüge (RJ, IC, NJ …) stehen dort nicht und
  sind grau wie REX. Auf Gelbgrün und Hellgrau ist die Schrift dunkel statt weiß wie im Plan, sonst wäre sie am TV kaum
  zu lesen.
- Ohne JavaScript kann die Seite nicht nachmessen, was hineinpasst: `masse.py` schätzt die Größen aus der Textlänge,
  großzügig, weil die Schrift des TVs nicht genau bekannt ist. Wer Größen ändert, misst wieder nach (`PasstInsBild` in
  `tests/test_stoerungen.py` tut das mit Extremfällen).
- **Alle Linien, alle Arten von Meldungen** (Frage des Nutzers, 22.12.2026) geprüft: mit der Linienliste der Wiener
  Linien (204 Linien) und allen Meldungen seit September 2025, in die heutige Form gebracht (12.792 verschiedene
  Seiten, in Chromium nachgemessen, die längsten auch mit einer viel breiteren Schrift, je Art eine in Chromium 56).
  Eine Linie, deren Bezeichnung `linien.py` nicht kennt, erscheint auf einer grauen Kachel, sonst ändert sich nichts.
  Vergangene Meldungen stehen in der Git-Historie des Feed-Repos: `docs/feed.xml` (fertig) und `cache/` (roh).
- Unter jeder Meldung steht die Quelle (`herkunft.py`, nach `NOTICE.md` im Repo des Feeds): Wiener Linien und Stadt Wien
  unter CC BY 4.0 (Quelle, Lizenz und Hinweis auf die Bearbeitung sind Pflicht), © ÖBB. Für die Texte der ÖBB gibt es
  keine offene Lizenz: In Tests und Beispielen stehen deshalb nur erfundene Meldungen (`tests/stoerungsfeed.py`).
- **Ablage** (`ablage.py`): Jeder gute Lauf veröffentlicht alle Meldungen des Feeds mit ihren Zeitpunkten als
  `stoerungen/geplant.json` und erstellt die Seiten daraus. Der Dateiname stammt aus der Zeit, als nur Geplantes darin stand.
- **Bei einem Ausfall des Feeds nur Geplantes** (`geplant.py`, Wunsch des Nutzers, 29.12.2026; „Baustellen waren hier
  jedoch nur ein Beispiel“): Ist der Feed an keiner Adresse verwendbar, zeigen die Seiten aus der Ablage nur die geplanten
  Meldungen, solange ihr Ende nicht vorbei ist, mit „(nur Geplantes)“
  in der Fußleiste; gibt es keine, steht dort „Störungsmeldungen derzeit nicht verfügbar“. Der Feed kennzeichnet Geplantes
  nicht, `ist_geplant()` erkennt es an den Zeiten: keine Uhrzeit in der Zeitangabe („Seit 09:32“), und dazu am Vortag
  angekündigt, Ende mindestens 14 Tage nach dem Beginn oder Beginn um Mitternacht (nicht bei der ÖBB). Was nur „Heute“
  gilt, entfällt um Mitternacht. Geprüft mit allen 3801 Fassungen vom 14.10. bis 29.12.2026: im Mittel sieben von zehn
  Meldungen sind geplant, vier akute wären fälschlich dabei gewesen. Im Zweifel fehlt lieber eine Baustelle.
- Fehlerverhalten (`stoerungen_schritt.sh`) wie bei Küchendienst und Wetter: Feed und Ablage nicht verwendbar → je
  Seite veröffentlichten Stand übernehmen (nur mit Merkmal `class="stoerung"` und vollständig angekommen); HTTP 404
  (Erstlauf) → Platzhalter; sonst Abbruch des Laufs. Meldungen nur mit Fehlertyp, ohne Traceback.
- Vorschau: `python .github/workflows/erstelle_stoerungen.py --ziel ZIEL`. Das geht auch in Cloud-Sessions: Dort ist zwar
  GitHub Pages gesperrt (Proxy), die Adresse im Repo des Feeds aber erreichbar. Mit `--datei feed.xml` aus einer Datei.
- Tests: `tests/test_stoerungen.py`, `tests/test_stoerungen_workflow.py` (Schritt 5c gegen lokalen Server, der auch den
  Feed spielt).

## Ausfälle melden (seit Dezember 2026)

Anlass: Am 28./29.12.2026 fiel die GeoSphere stundenlang aus, die Läufe blieben grün, und niemand merkte es. Seitdem legt der
Workflow ein Issue an und weist es Michael zu (`ZUSTAENDIG` am Schritt M2); GitHub schickt ihm dann eine Mail (seine Wahl,
29.12.2026: „das klingt gut“).

- **Gemeldet wird**, wenn eine Seite über mindestens 3 Läufe in Folge und so lange keine frischen Daten bekam
  (`bereiche.py`): Wetter 3 Stunden (vom Nutzer bestätigt), gezählt erst, wenn auch DWD und MET Norway nichts liefern;
  Störungen und Snapshots ebenfalls 3 Stunden, Küchendienst 24 Stunden (der Plan reicht ein Jahr voraus). Die 3 Läufe
  verhindern, dass zwei gescheiterte Läufe mit Stunden dazwischen eine Meldung auslösen, falls der externe Auslöser
  ausfällt. Der Feed der Störungen gilt ab 90 Minuten Alter als nicht frisch, der Küchendienst, wenn ein fälliger Abruf scheiterte (`kalender/takt.py`). Ein einziger guter Lauf beendet den Ausfall.
- **Eine Meldung je Ausfall:** höchstens ein offenes Issue je Bereich (alle vier Snapshots teilen sich eines). Es schließt
  sich, sobald alle Seiten des Bereichs wieder frisch sind. Von Hand geschlossen kommt zum selben Ausfall kein neues.
- **Bricht der Lauf ab** oder scheitert der Deploy, meldet das ein eigenes Issue nach denselben Regeln, gezählt an den
  früheren Läufen auf GitHub. Startet der Workflow gar nicht, meldet niemand etwas.
- **Weg:** Schritt 11b (`melde_ausfaelle.py pruefen`) liest an den Ablagen ab, wann eine Quelle zuletzt antwortete
  (`frische.py`), und zählt in `public/ausfaelle.json` weiter; die Datei muss in jedem Deploy dabei sein, sonst beginnt die
  Zählung neu. Der Job `melden` schreibt die Issues; nur er hat `issues: write`, ohne Deploy-Rechte und ohne Secrets.
  Scheitert er, wird der Lauf rot, obwohl alles online ist: Eine still ausfallende Überwachung wäre keine.
- **Wetter-Archiv:** Kam in `wetter-archiv/` mindestens 7 Tage lang nichts dazu (letzter Commit dort), gibt es ebenfalls ein Issue
  (`SICHERUNG` in `bereiche.py`). Den TVs fehlt dann nichts, aber nach einem Monat gingen Vorhersagen verloren.
- Issues sind öffentlich: nur Seite und Zeiten, nie Quelladressen, Fehlertexte oder Termine. Es zählen nur Issues von
  `github-actions[bot]`, denn in einem öffentlichen Repo kann jeder eines eröffnen.
- Neue Snapshot-Seite: auch in `SNAPSHOTS` in `ausfall/bereiche.py` eintragen (Test). Neuer Wetterdienst, der eine Vorhersage
  ersetzt: auch in `VORHERSAGEN` in `ausfall/frische.py` (Test).
- Am 29.12.2026 auf GitHub erprobt (Issue 55: angelegt, zugewiesen, geschlossen).

## Testen

Kalender-Skript: Regressionstests in `tests/` (nur Standardbibliothek, `unittest`; laufen auch mit pytest).
Jeder Test baut eine präparierte ICS, mockt `requests.get` und erzeugt die Woche 30.11.–04.12.2026
über `erstelle_dienstseite(jetzt=...)`. `test_erstelle_kalender.py` prüft, was der Sammler an die Seite übergibt
(mit dem Beginn der Termine: Die Seite zeigt keine Uhrzeiten und fasst gleiche Einträge zusammen, dort fielen
Fehler nicht auf), `test_kuechendienst.py` die Seite selbst. Ausführen mit den festen Paketversionen:

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Neue Fälle (Serienlogik, Filter) immer als Test ergänzen. Die Tests laufen automatisch über
`.github/workflows/tests.yml` (bei PRs und Push auf `main`).
Die Workflows mit `actionlint` prüfen, `safe_fetch.sh` mit `shellcheck`. `safe_fetch.sh` testet
`tests/test_safe_fetch.py` (lokaler HTTP-Server statt Pages, auch mit abgeschnittenen Bildern und abgebrochenen
Übertragungen; braucht `bash`, `curl`, `file`).
Die Snapshot-HTML-Ausgabe muss byte-identisch bleiben.

Das Render-Skript hat drei Arten von Tests:

- `tests/test_erstelle_snapshot.py` startet das Skript wie der Workflow, mit echtem Chrome gegen eine
  nachgebaute Quellseite (`tests/quellseite.py`: Einblenden, auch verzögert; langsames, spät nachgeladenes und
  hängendes Foto; später Datenabruf; strenge Content-Security-Policy; Bot-Abfrage auf Seite oder Datenabruf,
  Umleitung, Seite ohne Beitrag, unbrauchbare Schrift, Skript, das vor oder mitten in einer Prüfung hängen
  bleibt, Absturz von Chrome, Fehler der Seite) und prüft bei jedem Fall, dass keine Adresse in der Ausgabe
  steht. Zusätzlich muss jede Zeile, die das Skript ausgibt, auf eine der festen Meldungen in `tests/hilfen.py`
  passen (`EIGENE_ZEILE`): Wer eine Meldung ergänzt oder ändert, trägt sie dort bewusst ein; Seiteninhalt oder
  Fehlertexte kämen so nicht unbemerkt ins Log. Eigene Tests belegen, dass weder Playwright noch Chrome ins Log
  schreiben können und dass der Browser keine Adressen oder Zugangsdaten erbt (Ersatz-Treiber über
  `PLAYWRIGHT_NODEJS_PATH`). Zeitlimits lassen sich für diese Tests über die Umgebung ändern
  (`SNAPSHOT_ZEIT_…`, `SNAPSHOT_KULANZ_S`, siehe `einstellungen.py`); der Workflow setzt sie nie.
- `tests/test_snapshot_module.py` prüft die Module einzeln und ohne Browser (in Sekunden): Adressen, Ausgabe,
  Kurzcodes, Netz, Kontrollaufnahme, Bildprüfung, Neustart von Chrome, Aufruf und den Wächter (mit einem
  schlafenden Prozess an Stelle von Chrome). Dazu die Angaben, die das Aussehen bestimmen (Fenster, Skalierung,
  Sprache, Zeitzone), und der Aufbau: welches Modul welches verwenden darf, und dass Playwright erst nach dem
  Abschotten geladen wird. Kein Modultest schreibt ins echte Log (`setUpModule()`; was ein Test prüfen will,
  liest er über `aufgefangen()`): Im Testlauf auf GitHub wäre eine Zeile `::add-mask::…` sonst ein echtes
  Kommando an den Runner, und die Beispielwerte der Tests stünden im öffentlichen Protokoll.
- `tests/test_workflow.py` prüft die Schritte in `snapshots.yml`: Der Render-Schritt lässt den Lauf nie
  scheitern und läuft unter seinem Zeitlimit (`timeout 300`), jedes Secret steht nur an einem Schritt und nie
  am Job (das gilt auch für Secrets künftiger Schritte) und kommt dort unter dem Namen an, den der Schritt
  liest, am Render-Schritt stehen nur die Adressen der Quellseiten, kein Checkout hinterlegt ein Token,
  nur der Build-Job hat Deploy-Rechte, nur PNGs gehen ins Artefakt, alle Actions sind per SHA gepinnt,
  jeder Schritt im Job `rendern` und der Download in Schritt 6 haben ein Zeitlimit, kein Workflow nutzt einen
  Cache, und kein anderer Workflow nennt ein Secret. Dazu der Testlauf selbst (`tests.yml`): Er scheitert bei
  gescheiterten und bei übersprungenen Tests.

Auf GitHub ist Chrome vorinstalliert; fehlt es dort, schlagen die Tests fehl. Fehlt dem Runner ein anderes
Werkzeug (`bash`, `curl`, `file`), überspringen sich die betroffenen Tests; `tests.yml` lässt den Lauf
dann scheitern, damit das auffällt. Lokal werden die Tests, die Chrome brauchen, ohne Chrome übersprungen;
`SNAPSHOT_CHROME_PFAD` kann auf eine Chrome- oder Chromium-Datei zeigen. Neue Fälle (Seitenverhalten,
Fehlerarten) immer als Szenario in `tests/quellseite.py` ergänzen, neue Logik in einem Modul zusätzlich als
Modultest. Wer eine Prüfung im Skript ändert, baut sie einmal probeweise aus und sieht nach, ob ein Test das
bemerkt: Ein Test, der dann grün bleibt, prüft nichts. So sind u. a. der Schutz vor Bildern ohne Foto
(`Netz.ruhig()`), das Abschotten der Ausgaben, die Schriftprüfung, die Kontrollaufnahme und der Wächter
abgesichert (vor dem Merge mit 69 solchen Kontrollversuchen geprüft).

Tests, die vom Zeitverhalten abhängen (hängende Seite, Absturz), müssen auch auf einem ausgelasteten Rechner
dasselbe Ergebnis liefern: vor dem Merge mehrfach gleichzeitig laufen lassen (beim Umbau 24 Durchläufe, je
sechs zugleich auf vier Kernen).
