# -*- coding: utf-8 -*-
"""
Ablauf: von der ICS-Adresse bis zur fertigen Seite – und das Fehlerverhalten.

Quelle → Ablage → Anzeige: lade_ics() → parse_ics() → WochenSammler(...).sammeln() → kuechendienste() → packen(), dann
auspacken() → render_dienstseite(). Die Ablage ist der Plan dieser und der nächsten Wochen (plan.py). Die Seite entsteht immer
aus ihm, auch wenn die ICS-Quelle da ist: So prüft jeder Lauf den Weg mit, auf den es bei einem Ausfall ankommt (Wunsch
des Nutzers, 29.12.2026). Abgerufen wird nur zweimal täglich (takt.py), dazwischen gilt der zuletzt veröffentlichte Plan;
kalender_schritt.sh legt ihn vorher an seinen Platz (PLAN_DATEI). Scheitert mehr als die Hälfte der Termine (oder der
Küchendienste), oder steht im ganzen Plan kein einziger Dienst, endet das Skript mit Code 3: Dann gilt der bisherige Plan.

Weitere Aufrufe für den Fehlerfall (siehe kalender_schritt.sh):
  --aus-plan      die Seite aus dem zuletzt veröffentlichten Plan erstellen, auch wenn ein Abruf fällig wäre
  --platzhalter   nur einen Platzhalter schreiben, falls die Seite fehlt (erster Lauf)
"""

from __future__ import annotations

import os
import sys
import warnings
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import NoReturn

from .dienste import kuechendienste, titel_zerlegen
from .dienstseite import platzhalter, render_dienstseite
from .plan import WOCHEN, PlanFehler, auspacken, packen
from .quelle import lade_ics, parse_ics
from .sammler import WochenSammler
from .takt import WIEN, abruf_faellig

OUTPUT_HTML_FILE = "public/kuechendienst/index.html"
PLAN_DATEI = "public/kuechendienst/plan.json"

# Können mehr als dieser Anteil der Termine oder der Küchendienste nicht verarbeitet werden, bricht das Skript ab.
# Der Workflow nimmt dann den bisherigen Plan, statt eine leere oder lückenhafte Seite zu
# veröffentlichen (z. B. nach einer Formatänderung beim Kalenderanbieter).
MAX_FEHLERANTEIL = 0.5


def _keine_seite(grund: str) -> NoReturn:
    print(f"Fehler: {grund} – Küchendienst-Seite wird nicht erstellt.", file=sys.stderr)
    sys.exit(3)


def pruefe_fehler(vevents: list, fehlerhafte: set[int]) -> None:
    """
    Meldet fehlerhafte Termine (laufende Nummern ab 1) als Warnung im Workflow; bricht bei zu vielen ab. Die
    Küchendienste zählen noch einmal für sich: Unter vielen fremden Terminen fiele nicht auf, dass sie fehlen.
    """
    if not fehlerhafte:
        return
    # Workflow-Befehl auf stdout: erscheint als Warnung in der Lauf-Übersicht
    print(f"::warning::Kalender: {len(fehlerhafte)} von {len(vevents)} Terminen konnten nicht verarbeitet werden.")
    alle = set(range(1, len(vevents) + 1))
    dienste = {nr for nr in alle if titel_zerlegen(str(vevents[nr - 1].get("summary") or "")) is not None}
    for name, nummern in (("Termine", alle), ("Küchendienste", dienste)):
        gescheitert = len(fehlerhafte & nummern)
        if gescheitert > len(nummern) * MAX_FEHLERANTEIL:
            _keine_seite(f"Zu viele {name} nicht verarbeitbar ({gescheitert} von {len(nummern)})")


def _woche(jetzt: datetime | None) -> tuple[datetime, datetime]:
    """(jetzt in Wiener Zeit, Montag 00:00 der angezeigten Woche)"""
    now_local = jetzt.astimezone(WIEN) if jetzt else datetime.now(WIEN)
    return now_local, now_local.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=now_local.weekday())


def _gueltiger_plan(now_local: datetime, montag: date) -> str | None:
    """
    Der zuletzt veröffentlichte Plan, solange kein neuer Abruf fällig ist. None: abrufen, auch wenn der Plan fehlt, unbrauchbar
    ist oder jemand den Abruf beim Start des Laufs verlangt hat (Schalter „kalender_neu“ in snapshots.yml).
    """
    if os.getenv("KALENDER_NEU") == "true":
        return None
    try:
        plan = Path(PLAN_DATEI).read_text(encoding="utf-8")
        _, abgerufen = auspacken(plan, montag)
    except (OSError, ValueError, PlanFehler):
        return None
    if abruf_faellig(abgerufen, now_local):
        return None
    print(f"Kalender zuletzt am {abgerufen.astimezone(WIEN):%d.%m.%Y, %H:%M} Uhr abgerufen, neuer Abruf noch nicht fällig.")
    return plan


def _plan_aus_quelle(now_local: datetime, woche_start: datetime) -> str:
    """Quelle → Ablage: die ICS-Quelle abrufen; liefert den Inhalt der Plan-Datei."""
    ics_url = os.getenv("ICS_URL")
    if not ics_url:
        print("Fehler: Die Environment-Variable 'ICS_URL' ist nicht gesetzt!", file=sys.stderr)
        sys.exit(1)

    print("Lade Kalender von der bereitgestellten URL...")
    cal = parse_ics(lade_ics(ics_url))

    vevents = list(cal.walk("VEVENT"))
    sammler = WochenSammler(vevents, woche_start, WIEN, wochen=WOCHEN)
    termine = sammler.sammeln()
    pruefe_fehler(vevents, sammler.fehlerhafte)

    diese_woche = woche_start.date()
    plan = {montag: kuechendienste({tag: termine[tag] for tag in _werktage(montag)})
            for montag in (diese_woche + timedelta(weeks=i) for i in range(WOCHEN))}
    if not any(plan.values()):
        # Eine Woche ohne Dienst kommt vor, ein ganzes Jahr nicht: Die Quelle ist leer oder unlesbar (z. B. falsch kodiert)
        _keine_seite(f"In den nächsten {WOCHEN} Wochen steht kein einziger Küchendienst im Kalender")
    return packen(plan, now_local)


def _anzeigen(plan: str, montag: date) -> datetime:
    """
    Ablage → Anzeige: schreibt die Seite der Woche ab montag aus dem Inhalt der Plan-Datei. „Zuletzt aktualisiert“ nennt
    immer die Zeit des letzten Abrufs, nicht die des Laufs (Nutzer, 29.12.2026); sie wird auch zurückgegeben.
    """
    dienste, abgerufen = auspacken(plan, montag)
    abgerufen = abgerufen.astimezone(WIEN)
    _schreiben(OUTPUT_HTML_FILE, render_dienstseite(dienste, montag, abgerufen))
    return abgerufen


def erstelle_dienstseite(jetzt: datetime | None = None) -> None:
    """jetzt: nur für Tests, sonst die aktuelle Zeit in Europe/Vienna."""
    now_local, woche_start = _woche(jetzt)
    montag = woche_start.date()
    plan = _gueltiger_plan(now_local, montag) or _plan_aus_quelle(now_local, woche_start)
    _anzeigen(plan, montag)
    _schreiben(PLAN_DATEI, plan)
    print(f"Fertig! Küchendienst-Seite wurde in '{OUTPUT_HTML_FILE}' erstellt.")


def _werktage(montag: date) -> list[date]:
    return [montag + timedelta(days=i) for i in range(5)]


def seite_aus_plan(jetzt: datetime | None = None) -> None:
    """Die Quelle ist ausgefallen: die Seite dieser Woche aus dem zuletzt veröffentlichten Plan."""
    _, woche_start = _woche(jetzt)
    abgerufen = _anzeigen(Path(PLAN_DATEI).read_text(encoding="utf-8"), woche_start.date())
    print(f"Küchendienst-Seite aus dem Plan vom {abgerufen:%d.%m.%Y, %H:%M} Uhr erstellt.")


def _schreiben(pfad: str, inhalt: str) -> None:
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(inhalt)


def platzhalter_schreiben() -> None:
    """Schreibt den Platzhalter der Küchendienst-Seite, nur wenn sie fehlt."""
    if not os.path.exists(OUTPUT_HTML_FILE):
        _schreiben(OUTPUT_HTML_FILE, platzhalter())
        print("Küchendienst-Seite: Platzhalter erstellt (noch nie veröffentlicht).")


def main() -> None:
    """
    Einstieg für den Workflow. Unerwartete Fehler werden abgefangen und nur mit ihrem
    Typ gemeldet: ein Traceback enthielte den Fehlertext, und der kann die (geheime)
    ICS-URL oder Termininhalte enthalten (die Action-Logs sind öffentlich). Warnungen der
    Bibliotheken bleiben deshalb stumm: icalendar nennt darin Werte aus der ICS-Datei,
    z. B. den Namen einer Zeitzone.
    """
    try:
        with warnings.catch_warnings(action="ignore"):
            if sys.argv[1:] == ["--platzhalter"]:
                platzhalter_schreiben()
            elif sys.argv[1:] == ["--aus-plan"]:
                seite_aus_plan()
            else:
                erstelle_dienstseite()
    except Exception as e:
        print(f"Fehler: Küchendienst-Seite konnte nicht erstellt werden ({type(e).__name__})", file=sys.stderr)
        sys.exit(3)
