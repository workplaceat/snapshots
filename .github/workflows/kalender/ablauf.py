# -*- coding: utf-8 -*-
"""
Ablauf: von der ICS-Adresse bis zur fertigen Seite – und das Fehlerverhalten.

lade_ics() → parse_ics() → WochenSammler(...).sammeln() → render_html(). Scheitert mehr als die Hälfte
der Termine, endet das Skript mit Code 3, damit der Workflow den veröffentlichten Kalender behält.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .quelle import lade_ics, parse_ics
from .sammler import WochenSammler
from .seite import render_html

OUTPUT_HTML_FILE = "public/calendar/index.html"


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
