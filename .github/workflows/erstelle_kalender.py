#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erstellt eine statische Wochenübersicht (Mo–Fr) als HTML aus einer ICS-Quelle.

- Zielauflösung: 1920×1080 (Full-HD TV)
- Reines HTML + CSS, kein JavaScript
- Lädt sich alle 30 Minuten selbst neu (wie die Snapshot-Seiten)
- Performance: ein eingebetteter CSS-Block, Systemschriften
- Aktueller Tag: dezente grüne Umrandung
- Fußzeile: steht immer am Seitenende (Sticky-Footer)
- Branding: Kopfzeilen-Grün fest im Code (#527A42), Logo aus assets/ eingebettet

- Angezeigt werden nur Termine, deren Titel einen der Begriffe aus
  ANZUZEIGENDE_BEGRIFFE enthält; als privat/vertraulich markierte Termine nie.

Voraussetzung: Environment-Variable ICS_URL mit der öffentlich erreichbaren ICS-Datei.
Ausgabe: public/calendar/index.html
"""

from __future__ import annotations

import base64
import os
import sys
import html
import time as time_mod
import unicodedata
import requests
from icalendar import Calendar
from zoneinfo import ZoneInfo
from dateutil.rrule import rrulestr
from datetime import datetime, date, time, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

OUTPUT_HTML_FILE = "public/calendar/index.html"

# Logo liegt im Repo und wird als data:-URI eingebettet (keine Abhängigkeit von einem fremden CDN).
# Quelle: https://cdn.riverty.design/logo/riverty-logomark-green.svg
LOGO_DATEI = Path(__file__).resolve().parents[2] / "assets" / "riverty-logomark-green.svg"


def logo_data_uri() -> str:
    daten = base64.b64encode(LOGO_DATEI.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{daten}"

# Nur Termine mit diesen Begriffen im Titel werden angezeigt (Groß-/Kleinschreibung egal).
ANZUZEIGENDE_BEGRIFFE = ("Küchendienst", "Materialausgabe")

# Termine mit dieser Klassifizierung werden nie angezeigt.
AUSGEBLENDETE_KLASSEN = {"PRIVATE", "CONFIDENTIAL"}


def _normalisieren(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


_BEGRIFFE_NORMALISIERT = tuple(_normalisieren(b) for b in ANZUZEIGENDE_BEGRIFFE)


def ist_ausgeblendete_klasse(component) -> bool:
    klasse = str(component.get("class") or "").strip().upper()
    return klasse in AUSGEBLENDETE_KLASSEN


def soll_angezeigt_werden(component, ausgeblendete_uids: set[str] | frozenset[str] = frozenset()) -> bool:
    """
    Filter: nur gewünschte Titel, nie private/vertrauliche Termine.

    ausgeblendete_uids: UIDs von Serien mit CLASS:PRIVATE/CONFIDENTIAL. Geänderte
    Einzeltermine (RECURRENCE-ID) tragen oft kein eigenes CLASS und erben die Klasse
    der Serie über die UID.
    """
    if ist_ausgeblendete_klasse(component):
        return False
    uid = str(component.get("uid") or "").strip()
    if uid and uid in ausgeblendete_uids:
        return False
    titel = _normalisieren(str(component.get("summary") or ""))
    return any(begriff in titel for begriff in _BEGRIFFE_NORMALISIERT)


# ----------------------------- Hilfsfunktionen (Zeit) -----------------------------

def to_local(dt_raw: date | datetime, tz_local: ZoneInfo) -> datetime:
    """
    Normalisiert ICS-Zeitwerte nach lokaler Zeit.
    - DATE (Ganztag): 00:00 lokale Zeit
    - DATETIME mit/ohne tzinfo: in lokale Zeit umrechnen (naiv = lokal)
    """
    if isinstance(dt_raw, date) and not isinstance(dt_raw, datetime):
        return datetime.combine(dt_raw, time.min, tzinfo=tz_local)
    if isinstance(dt_raw, datetime):
        if dt_raw.tzinfo is None:
            return dt_raw.replace(tzinfo=tz_local).astimezone(tz_local)
        return dt_raw.astimezone(tz_local)
    # Fallback (sollte nicht passieren)
    return datetime.now(tz_local)


def is_all_day_component(component) -> bool:
    """Erkennt All-Day-Events am dtstart-Typ."""
    dtstart = component.get("dtstart")
    if not dtstart:
        return False
    v = dtstart.dt
    return isinstance(v, date) and not isinstance(v, datetime)


def serien_start(dt_raw: date | datetime, tz_local: ZoneInfo) -> datetime:
    """
    DTSTART für die Expansion einer Serie, in der Zeitzone des DTSTART.

    Laut RFC 5545 wird eine Serie in der Zeitzone ihres DTSTART expandiert: Eine Serie
    in UTC bleibt über die Zeitumstellung hinweg auf derselben UTC-Zeit (in Wien also
    eine Stunde verschoben), eine Serie mit TZID behält ihre Ortszeit. Erst die
    einzelnen Vorkommen werden danach nach Europe/Vienna umgerechnet.
    - DATE (Ganztag) und "floating" Zeiten (ohne Zone) gelten als lokale Zeit.
    """
    if isinstance(dt_raw, datetime):
        if dt_raw.tzinfo is None:
            return dt_raw.replace(tzinfo=tz_local)
        return dt_raw
    return datetime.combine(dt_raw, time.min, tzinfo=tz_local)


def build_rrules(rrule_prop, start: datetime) -> list:
    """
    Baut dateutil-Regeln aus RRULE-Properties.

    start ist der Serienbeginn in der Zeitzone des DTSTART (siehe serien_start).

    dateutil verlangt bei zeitzonenbehaftetem DTSTART ein UNTIL in UTC. Laut RFC 5545
    ist UNTIL bei Ganztagsserien aber ein reines Datum, bei "floating" Terminen eine
    Zeit ohne Zone. UNTIL wird deshalb hier selbst nach UTC umgerechnet.
    """
    props = rrule_prop if isinstance(rrule_prop, list) else [rrule_prop]
    rules = []
    for prop in props:
        recur = prop.copy()
        until_raw = None
        for key in list(recur.keys()):
            if key.upper() == "UNTIL":
                values = recur.pop(key)
                until_raw = values[0] if isinstance(values, list) else values

        rule = rrulestr(recur.to_ical().decode(), dtstart=start)
        if until_raw is not None:
            if isinstance(until_raw, datetime):
                # UNTIL ohne Zone gilt in der Zeitzone des Serienbeginns
                until_aware = until_raw if until_raw.tzinfo else until_raw.replace(tzinfo=start.tzinfo)
            else:
                # Datum: UNTIL ist inklusive → bis Tagesende
                until_aware = datetime.combine(until_raw, time.max, tzinfo=start.tzinfo)
            rule = rule.replace(until=until_aware.astimezone(timezone.utc))
        rules.append(rule)
    return rules


# -------------------------- Termin in Wochenstruktur schreiben --------------------------

def add_event_local(
    week_events: Dict[date, List[Dict[str, Any]]],
    component,
    start_local: datetime,
    end_local: datetime,
    summary: str,
    location: str,
    week_days_local: set[date],
    event_uid: str | None,
) -> None:
    """Fügt ein (ggf. mehrtägiges) Ereignis allen betroffenen lokalen Tagen hinzu."""
    all_day = is_all_day_component(component)

    # DTEND ist exklusiv: wenn 00:00 und Dauer > 0, gilt der Vortag als letzter voller Tag
    loop_end_date = end_local.date()
    if (all_day or end_local.time() == time.min) and end_local > start_local:
        loop_end_date -= timedelta(days=1)

    same_day = (start_local.date() == end_local.date())
    ends_midnight_next = (
        end_local.time() == time.min
        and end_local.date() == start_local.date() + timedelta(days=1)
    )

    current = start_local.date()
    while current <= loop_end_date:
        if current in week_days_local:
            if all_day:
                time_str = "Ganztägig"
                is_all = True
            else:
                if same_day:
                    time_str = f"{start_local:%H:%M} – {end_local:%H:%M}"
                elif ends_midnight_next and current == start_local.date():
                    # 24h-Block: 00:00 – 00:00 → Ganztägig
                    time_str = "Ganztägig" if start_local.time() == time.min else f"{start_local:%H:%M} – 00:00"
                elif current == start_local.date():
                    time_str = f"Start: {start_local:%H:%M}"
                elif current == loop_end_date and end_local.time() > time.min:
                    time_str = f"Ende: {end_local:%H:%M}"
                else:
                    time_str = "Ganztägig"
                is_all = (time_str == "Ganztägig")

            event_data = {
                "summary": summary,
                "location": location,
                "time": time_str,
                "is_all_day": is_all,
                "start_time": start_local,  # für Sortierung
            }
            if event_uid:
                event_data["uid"] = event_uid
            week_events[current].append(event_data)
        current += timedelta(days=1)


# ------------------------------------ HTML rendern -------------------------------------

def render_html(
    week_events: Dict[date, List[Dict[str, Any]]],
    monday_local: date,
    friday_local: date,
    now_local_dt: datetime,
) -> str:
    calendar_week = now_local_dt.isocalendar()[1]
    tz_local = now_local_dt.tzinfo  # type: ignore
    timestamp_local = datetime.now(tz_local).strftime("%d.%m.%Y um %H:%M:%S Uhr")

    def fmt_short(d: date) -> str:
        return d.strftime("%d.%m.")

    date_range_str = f"{fmt_short(monday_local)}–{fmt_short(friday_local)}"
    today_local_date = now_local_dt.date()

    days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]

    parts: List[str] = []
    parts.append(f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=1920, initial-scale=1">
<meta http-equiv="refresh" content="1800">
<title>Öffentlicher Wochenplan</title>
<style>
:root {{
  --bg: #f5f6f8;
  --card: #ffffff;
  --text: #1f2937;
  --muted: #6b7280;
  --border: #e5e7eb;
  --radius: 12px;

  --brand: #527A42;      /* Kopfzeilen-Grün (R82 G122 B66 / #527A42) */
  --brand2: #527A42;
  --accent: #4f9f5a;     /* Badges/Hervorhebung */
  --accent-soft: #eaf6ee;
}}

* {{ box-sizing: border-box; }}
html, body {{ height: 100%; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 21px/1.42 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial;
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}}

header.topbar {{
  background: linear-gradient(135deg, var(--brand), var(--brand2));
  color: #fff;
  padding: 48px 32px 56px;
}}
.topbar-inner {{
  display: flex;
  align-items: center;
  gap: 72px;
  margin-left: 0;
  margin-right: auto;
  flex-wrap: wrap;
  row-gap: 36px;
}}
.logo {{
  background: rgba(255, 255, 255, .9);
  border-radius: 999px;
  padding: 26px;
  min-width: 132px;
  min-height: 132px;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 20px 44px rgba(0,0,0,.18);
}}
.logo img {{ width: 74px; height: 74px; display: block; }}
.headline {{
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: min(560px, 100%);
  padding-left: 8px;
}}
.headline-text {{
  display: flex;
  flex-direction: column;
  gap: 12px;
}}
.title-meta {{
  font-size: 30px;
  font-weight: 600;
  letter-spacing: .24px;
  line-height: 1.14;
  opacity: .94;
}}
.title {{
  font-weight: 700;
  font-size: 48px;
  line-height: 1.08;
  letter-spacing: .3px;
}}
.sub {{
  font-size: 24px;
  font-weight: 500;
  letter-spacing: .18px;
  opacity: .92;
}}

main.container {{ padding: 16px 20px 8px; flex: 1; }}

.grid {{
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 24px;
  align-items: stretch;
}}

.day {{
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: 0 6px 18px rgba(0,0,0,.06);
  min-height: 380px;
  display: flex; flex-direction: column;
}}
.day-header {{
  padding: 22px 24px;
  border-bottom: 1px solid var(--border);
  display: flex; align-items: baseline; justify-content: space-between;
  background: linear-gradient(180deg, rgba(0,0,0,.02), transparent);
}}
.day-name {{ font-weight: 700; font-size: 24px; }}
.day-date {{ color: var(--muted); font-size: 18px; }}

.day.today {{
  border-color: rgba(79,159,90,.55);
  box-shadow: 0 0 0 3px rgba(79,159,90,.14), 0 6px 18px rgba(0,0,0,.06);
}}
.day.today .day-header {{
  background: linear-gradient(180deg, var(--accent-soft), transparent);
  border-bottom-color: rgba(79,159,90,.35);
}}

.events {{
  padding: 22px 24px 26px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}}
.event {{
  background: linear-gradient(180deg, rgba(79,159,90,.08), rgba(79,159,90,.02));
  border: 1px solid rgba(79,159,90,.28);
  border-radius: var(--radius);
  padding: 20px 22px 22px;
  box-shadow: 0 10px 24px rgba(0,0,0,.06);
  display: flex;
  flex-direction: column;
  gap: 12px;
}}
.event-time {{
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: .2px;
  color: var(--brand);
}}
.event-body {{
  font-size: 18px;
  line-height: 1.55;
  color: var(--text);
}}
.summary {{
  margin: 0;
  font-weight: 600;
}}
.event-body .meta {{ font-size: 16px; color: var(--muted); margin-top: 6px; }}

.no-events {{
  color: var(--muted);
  text-align: center;
  padding: 28px 16px 32px;
  font-style: italic;
}}

footer.foot {{
  color: #6b7280; font-size: 13px; text-align: center; padding: 6px 0 12px;
  margin-top: auto;
}}
</style>
</head>
<body>
<header class="topbar" role="banner">
  <div class="topbar-inner">
    <div class="logo" aria-hidden="true">
      <img src="{logo_data_uri()}" alt="Riverty Logo">
    </div>
    <div class="headline">
      <div class="headline-text">
        <div class="title">Öffentlicher Wochenplan</div>
        <div class="title-meta">Kalenderwoche {calendar_week}</div>
      </div>
      <div class="sub">{date_range_str}</div>
    </div>
  </div>
</header>

<main class="container" role="main">
  <section class="grid" aria-label="Wochentage">""")

    for i, day_name in enumerate(days):
        current_date = monday_local + timedelta(days=i)
        events = week_events.get(current_date, [])
        # Ganztägig zuerst, dann Startzeit, dann Titel
        events.sort(key=lambda x: (not x["is_all_day"], x["start_time"], x["summary"].lower()))
        is_today_cls = " today" if current_date == today_local_date else ""

        parts.append(
            "".join(
                [
                    f'<article class="day{is_today_cls}" aria-labelledby="d{i}-label">',
                    f'<div class="day-header"><div id="d{i}-label" class="day-name">{day_name}</div>',
                    f'<div class="day-date">{current_date.strftime("%d.%m.")}</div></div>',
                    '<div class="events">',
                ]
            )
        )

        if not events:
            parts.append('<div class="no-events">–</div>')
        else:
            for ev in events:
                loc_html = ""
                if ev.get("location"):
                    loc_html = f'<div class="meta">{html.escape(ev["location"])}</div>'
                body_html = f'<div class="summary">{ev["summary"]}</div>{loc_html}'
                parts.append(
                    "".join(
                        [
                            f'<article class="event"><h3 class="event-time">{ev["time"]}</h3>',
                            f'<div class="event-body">{body_html}</div></article>',
                        ]
                    )
                )

        parts.append("</div></article>")

    parts.append(
        f'</section></main><footer class="foot" role="contentinfo">Kalender zuletzt aktualisiert am {timestamp_local}</footer></body></html>'
    )
    return "".join(parts)


# ------------------------------------ ICS laden --------------------------------------

def lade_ics(ics_url: str) -> bytes:
    """
    Lädt die ICS-Datei mit bis zu drei Versuchen; beendet das Skript, wenn es nicht gelingt.

    Fehlermeldungen bewusst ohne Exception-Text: dieser enthält bei requests die
    (geheime) URL, und die Action-Logs sind öffentlich.
    """
    for versuch in range(1, 4):
        try:
            response = requests.get(ics_url, timeout=(10, 30))
            response.raise_for_status()
            return response.content  # WICHTIG: Bytes, nicht .text
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            print(f"Versuch {versuch}: ICS-Download fehlgeschlagen (HTTP {status})", file=sys.stderr)
        except requests.RequestException as e:
            print(f"Versuch {versuch}: ICS-Download fehlgeschlagen ({type(e).__name__})", file=sys.stderr)
        if versuch < 3:
            time_mod.sleep(5 * versuch)

    print("Fehler: ICS-Datei konnte nicht geladen werden.", file=sys.stderr)
    sys.exit(2)


def parse_ics(content: bytes) -> Calendar:
    """Parst die ICS-Datei; beendet das Skript bei ungültigem Inhalt."""
    try:
        return Calendar.from_ical(content)
    except Exception as e:
        # Nur den Fehlertyp ausgeben: der Fehlertext kann Kalenderinhalte enthalten,
        # und die Action-Logs sind öffentlich.
        print(f"Fehler beim Parsen der ICS-Datei ({type(e).__name__})", file=sys.stderr)
        sys.exit(2)


# ------------------------------------ Termine sammeln --------------------------------

def _uid(component) -> str:
    return str(component.get("uid") or "").strip()


def _als_liste(prop) -> list:
    return prop if isinstance(prop, list) else ([prop] if prop else [])


def termin_ende(component, start_local: datetime, tz_local: ZoneInfo) -> datetime:
    """Ende eines Termins (lokal): DTEND, sonst DTSTART + DURATION, sonst DTSTART."""
    dtend_prop = component.get("dtend")
    duration_prop = component.get("duration")
    if not dtend_prop and duration_prop:
        return start_local + duration_prop.dt
    dtend_raw = dtend_prop.dt if dtend_prop else component.get("dtstart").dt
    return to_local(dtend_raw, tz_local)


def ausnahmen(component, tz_local: ZoneInfo) -> tuple[set[datetime], set[date]]:
    """
    EXDATE einer Serie: Zeitpunkte (exakt) und reine Datumswerte (VALUE=DATE). Ein Datum
    schließt alle Vorkommen an diesem Kalendertag (Wiener Zeit) aus.
    """
    zeitpunkte: set[datetime] = set()
    tage: set[date] = set()
    for ex in _als_liste(component.get("exdate")):
        for d in ex.dts:
            if isinstance(d.dt, datetime):
                zeitpunkte.add(to_local(d.dt, tz_local))
            else:
                tage.add(d.dt)
    return zeitpunkte, tage


class WochenSammler:
    """
    Sammelt die Termine einer Woche (Mo–Fr, lokale Zeit) aus den VEVENTs einer ICS-Datei.

    Reihenfolge: zuerst Einzeltermine, Serien und Absagen, danach die geänderten
    Einzeltermine (RECURRENCE-ID). Fehlermeldungen nennen nur die laufende Nummer des
    Termins in der ICS-Datei, nie Titel oder andere Inhalte (die Action-Logs sind öffentlich).
    Ein fehlerhafter Termin wird übersprungen; die Nummern stehen danach in self.fehlerhafte.
    """

    def __init__(self, vevents: list, woche_start: datetime, tz_local: ZoneInfo):
        self.vevents = vevents
        self.tz = tz_local
        self.woche_start = woche_start
        # Mo 00:00 – Fr 23:59:59
        self.woche_ende = woche_start + timedelta(days=4, hours=23, minutes=59, seconds=59)
        self.wochentage = {woche_start.date() + timedelta(days=i) for i in range(5)}
        self.week_events: Dict[date, List[Dict[str, Any]]] = {d: [] for d in self.wochentage}

        # De-Duping über (UID oder summary|location, Startzeit lokal)
        self.dedup_keys: set[tuple[str, str]] = set()
        self.abgesagt: set[tuple[str, str]] = set()

        # Laufende Nummern (ab 1) der Termine, die nicht verarbeitet werden konnten
        self.fehlerhafte: set[int] = set()

        # UIDs privater/vertraulicher Serien: deren Overrides erben die Klasse
        self.ausgeblendete_uids: set[str] = set()
        # Overrides (RECURRENCE-ID), zugeordnet über (UID, Zeitpunkt)
        self.overrides: Dict[tuple[str, datetime], Any] = {}
        # Je Termin abgesichert: ein einzelner unlesbarer Wert (z. B. RECURRENCE-ID) darf
        # nicht den ganzen Kalender verhindern.
        for termin_nr, c in enumerate(vevents, start=1):
            try:
                rec_id_prop = c.get("recurrence-id")
                if rec_id_prop:
                    self.overrides[(_uid(c), to_local(rec_id_prop.dt, self.tz))] = c
                elif _uid(c) and ist_ausgeblendete_klasse(c):
                    self.ausgeblendete_uids.add(_uid(c))
            except Exception as e:
                self._fehler(termin_nr, e)

    def _fehler(self, termin_nr: int | str, e: Exception, zusatz: str = "") -> None:
        """Fehler melden: nur Nummer und Fehlertyp, nie Inhalte (öffentliche Logs)."""
        if isinstance(termin_nr, int):
            self.fehlerhafte.add(termin_nr)
        print(f"Fehler beim Verarbeiten von Termin Nr. {termin_nr} ({zusatz}{type(e).__name__})", file=sys.stderr)

    # ---- Einstieg ----

    def sammeln(self) -> Dict[date, List[Dict[str, Any]]]:
        for termin_nr, component in enumerate(self.vevents, start=1):
            try:
                self._verarbeite(component)
            except Exception as e:
                self._fehler(termin_nr, e)

        termin_nummern = {id(c): nr for nr, c in enumerate(self.vevents, start=1)}
        for override in self.overrides.values():
            try:
                self._verarbeite_override(override)
            except Exception as e:
                self._fehler(termin_nummern.get(id(override), "?"), e, "geänderter Einzeltermin, ")
        return self.week_events

    # ---- Einzelne Termine ----

    def _verarbeite(self, component) -> None:
        summary_str = html.escape(str(component.get("summary") or "Ohne Titel"))
        status = str(component.get("status") or "").strip().upper()

        if status == "CANCELLED":
            self._absage(component, summary_str)
            return
        if component.get("recurrence-id"):
            return  # wird in _verarbeite_override behandelt
        dtstart_prop = component.get("dtstart")
        if not dtstart_prop:
            return

        uid = _uid(component)
        dtstart_raw = dtstart_prop.dt
        start_local = to_local(dtstart_raw, self.tz)
        end_local = termin_ende(component, start_local, self.tz)
        duration = end_local - start_local

        rrule_prop = component.get("rrule")
        if rrule_prop:
            self._serie(component, rrule_prop, dtstart_raw, duration, summary_str)
        else:
            self._vorkommen(component, start_local, end_local, summary_str)

        # Zusätzliche Einzeltermine (RDATE)
        for r in _als_liste(component.get("rdate")):
            for d in r.dts:
                r_local = to_local(d.dt, self.tz)
                if (uid, r_local) in self.overrides:
                    continue
                self._vorkommen(component, r_local, r_local + duration, summary_str)

    def _serie(self, component, rrule_prop, dtstart_raw, duration: timedelta, summary_str: str) -> None:
        uid = _uid(component)
        ex_zeitpunkte, ex_tage = ausnahmen(component, self.tz)

        # leicht nach vorne ziehen, damit Events, die am Sonntag 24h laufen, montags erscheinen
        pad = duration if duration > timedelta(0) else timedelta(0)
        suche_start = self.woche_start - pad

        # In der Zeitzone des DTSTART expandieren, Vorkommen danach nach Wien umrechnen
        for rule in build_rrules(rrule_prop, serien_start(dtstart_raw, self.tz)):
            for occ_start in rule.between(suche_start, self.woche_ende, inc=True):
                occ_start_local = to_local(occ_start, self.tz)
                if occ_start_local in ex_zeitpunkte:
                    continue
                if occ_start_local.date() in ex_tage:
                    continue
                if (uid, occ_start_local) in self.overrides:
                    continue
                self._vorkommen(component, occ_start_local, occ_start_local + duration, summary_str)

    def _verarbeite_override(self, component) -> None:
        status = str(component.get("status") or "").strip().upper()
        if status == "CANCELLED":
            return
        dtstart_prop = component.get("dtstart")
        if not dtstart_prop:
            return
        summary_str = html.escape(str(component.get("summary") or "Ohne Titel"))
        start_local = to_local(dtstart_prop.dt, self.tz)
        self._vorkommen(component, start_local, termin_ende(component, start_local, self.tz), summary_str)

    def _absage(self, component, summary_str: str) -> None:
        """Abgesagter Termin (STATUS:CANCELLED): Vorkommen sperren und ggf. schon eingetragenes entfernen."""
        rec_id_prop = component.get("recurrence-id")
        dtstart_prop = component.get("dtstart")
        if rec_id_prop:
            start_local = to_local(rec_id_prop.dt, self.tz)
        elif dtstart_prop:
            start_local = to_local(dtstart_prop.dt, self.tz)
        else:
            return

        uid = _uid(component)
        location_str = str(component.get("location") or "").strip()
        key = (uid if uid else f"{summary_str}|{location_str}", start_local.isoformat())
        self.abgesagt.add(key)
        self.dedup_keys.discard(key)

        def ist_abgesagt(ev: Dict[str, Any]) -> bool:
            if ev.get("start_time") != start_local:
                return False
            if uid:
                return ev.get("uid") == uid
            return ev.get("summary") == summary_str and ev.get("location") == location_str

        for events in self.week_events.values():
            events[:] = [ev for ev in events if not ist_abgesagt(ev)]

    def _vorkommen(self, component, start_local: datetime, end_local: datetime, summary_str: str) -> None:
        """Ein Vorkommen eintragen, sofern nicht abgesagt, doppelt oder ausgefiltert."""
        uid = _uid(component)
        location_str = str(component.get("location") or "").strip()
        dedup_key = (uid or f"{summary_str}|{location_str}", start_local.isoformat())
        if dedup_key in self.abgesagt or dedup_key in self.dedup_keys:
            return
        if not soll_angezeigt_werden(component, self.ausgeblendete_uids):
            return
        self.dedup_keys.add(dedup_key)
        add_event_local(
            self.week_events,
            component,
            start_local,
            end_local,
            summary_str,
            location_str,
            self.wochentage,
            uid if uid else None,
        )


# ------------------------------------ Hauptlogik -------------------------------------

# Können mehr als dieser Anteil der Termine nicht verarbeitet werden, bricht das Skript ab.
# Der Workflow behält dann den zuletzt veröffentlichten Kalender, statt einen leeren oder
# lückenhaften zu veröffentlichen (z. B. nach einer Formatänderung beim Kalenderanbieter).
MAX_FEHLERANTEIL = 0.5


def pruefe_fehler(fehlerhafte: int, gesamt: int) -> None:
    """Meldet fehlerhafte Termine als Warnung im Workflow; bricht bei zu vielen ab."""
    if not fehlerhafte:
        return
    # Workflow-Befehl auf stdout: erscheint als Warnung in der Lauf-Übersicht
    print(f"::warning::Kalender: {fehlerhafte} von {gesamt} Terminen konnten nicht verarbeitet werden.")
    if fehlerhafte > gesamt * MAX_FEHLERANTEIL:
        print(
            f"Fehler: Zu viele Termine nicht verarbeitbar ({fehlerhafte} von {gesamt}) – Kalender wird nicht erstellt.",
            file=sys.stderr,
        )
        sys.exit(3)


def erstelle_kalender_html(jetzt: datetime | None = None) -> None:
    """jetzt: nur für Tests, sonst die aktuelle Zeit in Europe/Vienna."""
    ics_url = os.getenv("ICS_URL")
    if not ics_url:
        print("Fehler: Die Environment-Variable 'ICS_URL' ist nicht gesetzt!", file=sys.stderr)
        sys.exit(1)

    print("Lade Kalender von der bereitgestellten URL...")
    cal = parse_ics(lade_ics(ics_url))

    tz_vienna = ZoneInfo("Europe/Vienna")
    now_local = jetzt.astimezone(tz_vienna) if jetzt else datetime.now(tz_vienna)

    # Woche in lokaler Zeit, beginnend Montag 00:00
    woche_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now_local.weekday())
    monday_local = woche_start.date()
    friday_local = monday_local + timedelta(days=4)

    vevents = list(cal.walk("VEVENT"))
    sammler = WochenSammler(vevents, woche_start, tz_vienna)
    week_events = sammler.sammeln()
    pruefe_fehler(len(sammler.fehlerhafte), len(vevents))

    # HTML erzeugen & schreiben
    html_str = render_html(week_events, monday_local, friday_local, now_local)
    os.makedirs(os.path.dirname(OUTPUT_HTML_FILE), exist_ok=True)
    with open(OUTPUT_HTML_FILE, "w", encoding="utf-8") as f:
        f.write(html_str)

    print(f"Fertig! Wochenkalender wurde erfolgreich in '{OUTPUT_HTML_FILE}' erstellt.")


def main() -> None:
    """
    Einstieg für den Workflow. Unerwartete Fehler werden abgefangen und nur mit ihrem
    Typ gemeldet: ein Traceback enthielte den Fehlertext, und der kann die (geheime)
    ICS-URL oder Termininhalte enthalten (die Action-Logs sind öffentlich).
    """
    try:
        erstelle_kalender_html()
    except Exception as e:
        print(f"Fehler: Kalender konnte nicht erstellt werden ({type(e).__name__})", file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    main()
