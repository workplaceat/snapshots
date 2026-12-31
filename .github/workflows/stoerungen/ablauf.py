# -*- coding: utf-8 -*-
"""
Ablauf: vom Feed bis zu den fertigen Seiten – und das Fehlerverhalten.

Quelle → Ablage → Anzeige: neuester_feed() → ablage.packen() → anzeigen() → je Seite meldungsseite(). Die Anzeige liest
immer aus der Ablage (ablage.py). Fällt der Feed aus, ist es die zuletzt veröffentlichte, und die Seiten zeigen daraus nur
noch Geplantes (geplant.py; Aufruf mit --aus-ablage, siehe stoerungen_schritt.sh). Ebenso nur Geplantes zeigen sie, wenn der
Feed zwar da ist, aber seit Stunden nicht mehr erneuert wurde (FEED_ALT_AB).

Es entstehen immer gleich viele Seiten (SEITEN), denn in der Playlist von
EasySignage stehen feste Adressen. Hat der Feed einmal weniger Meldungen, zeigen die übrigen Seiten sie noch einmal von
vorn; so bleibt keine Seite leer.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ablage, geplant, seite
from .meldung import Feed
from .quelle import FEED_URL, AbrufFehler, DatenFehler, feed_einlesen, neuester_feed

AUSGABE = Path("public/stoerungen")

# So viele Meldungen enthält der Feed (dort MAX_ITEMS)
SEITEN = 10

# Der Feed wird alle 30 Minuten neu erstellt. Ist er deutlich älter, steht er still: Was er an aktuellen Störungen nennt, ist
# wahrscheinlich vorbei, und am nächsten Tag stimmte sein „Heute“ nicht mehr.
FEED_ALT_AB = timedelta(hours=3)


def _schreiben(pfad: Path, inhalt: str) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")


def seiten(feed: Feed, nur_geplant: bool = False) -> dict[int, str]:
    """Nummer der Seite → HTML. nur_geplant: Der Feed ist ausgefallen oder steht still, aktuelle Störungen fehlen."""
    gezeigt = feed.meldungen[:SEITEN]
    if not gezeigt:
        # Ohne einen aktuellen Feed ist nicht bekannt, ob es Störungen gibt: Dann heißt es nicht „keine gemeldet“
        leer = seite.platzhalter() if nur_geplant else seite.leerseite(feed.stand)
        return {nummer: leer for nummer in range(1, SEITEN + 1)}
    fertig = {}
    for nummer in range(1, SEITEN + 1):
        platz = (nummer - 1) % len(gezeigt)
        fertig[nummer] = seite.meldungsseite(gezeigt[platz], platz + 1, len(gezeigt), feed.stand, nur_geplant)
    return fertig


def anzeigen(abgelegt: str, ziel: Path = AUSGABE, ausfall: datetime | None = None) -> Feed:
    """
    Schreibt alle Seiten aus dem Inhalt der Ablage und gibt zurück, was sie zeigen. ausfall: Der Feed ist ausgefallen oder
    steht still, es zählt nur Geplantes, das zu dieser Zeit noch gilt.
    """
    feed = ablage.auspacken(abgelegt)
    if ausfall is not None:
        feed = geplant.nur_geplantes(feed, ausfall)
    # Erst alle Seiten erzeugen, dann schreiben: Scheitert eine, bleibt nichts halb fertig zurück
    for nummer, inhalt in seiten(feed, nur_geplant=ausfall is not None).items():
        _schreiben(ziel / str(nummer) / "index.html", inhalt)
    _schreiben(ziel / "index.html", seite.uebersicht(SEITEN, FEED_URL))
    return feed


def platzhalter_schreiben(ziel: Path = AUSGABE) -> list[int]:
    """Schreibt nur Seiten, die noch fehlen, und die Linkliste; gibt die Nummern der Platzhalter zurück."""
    neu = [n for n in range(1, SEITEN + 1) if not (ziel / str(n) / "index.html").exists()]
    for nummer in neu:
        _schreiben(ziel / str(nummer) / "index.html", seite.platzhalter())
    _schreiben(ziel / "index.html", seite.uebersicht(SEITEN, FEED_URL))
    return neu


def main(argv: list[str] | None = None, jetzt: datetime | None = None) -> int:
    """
    Exit-Codes: 0 ok, 2 Feed an keiner Adresse verwendbar, 3 Datei unbrauchbar oder unerwarteter Fehler. Meldungen
    enthalten nur den Fehlertyp, nie Inhalte oder einen Traceback (öffentliche Logs). jetzt: Zeitpunkt des Laufs (für Tests).
    """
    args = argparse.ArgumentParser(description="Erstellt die Störungsseiten aus dem RSS-Feed.")
    args.add_argument("--datei", type=Path, metavar="XML", help="Feed aus einer Datei statt aus dem Netz (Tests, Vorschau)")
    args.add_argument("--aus-ablage", action="store_true", help=f"nur Geplantes aus {ablage.DATEI} im Zielordner, ohne den Feed")
    args.add_argument("--platzhalter", action="store_true", help="nur fehlende Seiten durch Platzhalter ersetzen")
    args.add_argument("--liste", action="store_true", help="Nummern der Seiten ausgeben (für stoerungen_schritt.sh)")
    args.add_argument("--ziel", type=Path, default=AUSGABE)
    a = args.parse_args(argv)
    jetzt = jetzt or datetime.now(timezone.utc)

    if a.liste:
        print("\n".join(str(n) for n in range(1, SEITEN + 1)))
        return 0
    try:
        if a.platzhalter:
            neu = platzhalter_schreiben(a.ziel)
            if neu:
                print(f"::warning::Störungen: noch keine Seite veröffentlicht – Platzhalter für {len(neu)} Seiten.")
            return 0
        if a.aus_ablage:
            abgelegt = (a.ziel / ablage.DATEI).read_text(encoding="utf-8")
            feed = anzeigen(abgelegt, a.ziel, ausfall=jetzt)
            print(f"Störungsseiten aus {len(feed.meldungen)} geplanten Meldungen erstellt "
                  f"(Stand des Feeds {feed.stand:%d.%m.%Y %H:%M}).")
            return 0
        feed = feed_einlesen(a.datei.read_bytes()) if a.datei else neuester_feed(jetzt)
        # Das Alter einer Datei ist ohne Belang: Sie dient nur zum Ansehen
        steht_still = not a.datei and jetzt - feed.stand >= FEED_ALT_AB
        abgelegt = ablage.packen(feed)
        gezeigt = anzeigen(abgelegt, a.ziel, ausfall=jetzt if steht_still else None)
        # Erst jetzt: Scheitert die Anzeige, bleibt nichts halb fertig zurück
        _schreiben(a.ziel / ablage.DATEI, abgelegt)
        if steht_still:
            print(f"::warning::Störungen: Der Feed ist seit {(jetzt - feed.stand) // timedelta(hours=1)} Stunden nicht mehr "
                  "aktualisiert worden – Seiten zeigen nur geplante Meldungen.")
    except AbrufFehler as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    except DatenFehler as e:
        print(f"Fehler: Störungs-Feed fehlerhaft ({e})", file=sys.stderr)
        return 3
    except Exception as e:  # noqa: BLE001 – nur den Typ melden, kein Traceback im öffentlichen Log
        print(f"Fehler: Störungsseiten konnten nicht erstellt werden ({type(e).__name__})", file=sys.stderr)
        return 3
    print(f"Fertig! {SEITEN} Störungsseiten aus {len(gezeigt.meldungen)} {'geplanten ' if steht_still else ''}Meldungen erstellt "
          f"(Stand des Feeds {feed.stand:%d.%m.%Y %H:%M}).")
    return 0
