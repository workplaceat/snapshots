# -*- coding: utf-8 -*-
"""
Ablauf: vom Feed bis zu den fertigen Seiten – und das Fehlerverhalten.

neuester_feed() → je Seite meldungsseite(). Es entstehen immer gleich viele Seiten (SEITEN), denn in der Playlist von
EasySignage stehen feste Adressen. Hat der Feed einmal weniger Meldungen, zeigen die übrigen Seiten sie noch einmal von
vorn; so bleibt keine Seite leer.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import seite
from .meldung import Feed
from .quelle import FEED_URL, AbrufFehler, DatenFehler, feed_einlesen, neuester_feed

AUSGABE = Path("public/stoerungen")

# So viele Meldungen enthält der Feed (dort MAX_ITEMS)
SEITEN = 10

# Der Feed wird alle 30 Minuten neu erstellt. Ist er deutlich älter, steht er still: Das fällt sonst nur auf, wenn
# jemand am TV auf den Stand achtet.
FEED_ALT_AB = timedelta(hours=3)


def _schreiben(pfad: Path, inhalt: str) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")


def seiten(feed: Feed) -> dict[int, str]:
    """Nummer der Seite → HTML."""
    gezeigt = feed.meldungen[:SEITEN]
    if not gezeigt:
        return {nummer: seite.leerseite(feed.stand) for nummer in range(1, SEITEN + 1)}
    fertig = {}
    for nummer in range(1, SEITEN + 1):
        platz = (nummer - 1) % len(gezeigt)
        fertig[nummer] = seite.meldungsseite(gezeigt[platz], platz + 1, len(gezeigt), feed.stand)
    return fertig


def seiten_schreiben(feed: Feed, ziel: Path = AUSGABE) -> None:
    # Erst alle Seiten erzeugen, dann schreiben: Scheitert eine, bleibt nichts halb fertig zurück
    for nummer, inhalt in seiten(feed).items():
        _schreiben(ziel / str(nummer) / "index.html", inhalt)
    _schreiben(ziel / "index.html", seite.uebersicht(SEITEN, FEED_URL))


def platzhalter_schreiben(ziel: Path = AUSGABE) -> list[int]:
    """Schreibt nur Seiten, die noch fehlen, und die Linkliste; gibt die Nummern der Platzhalter zurück."""
    neu = [n for n in range(1, SEITEN + 1) if not (ziel / str(n) / "index.html").exists()]
    for nummer in neu:
        _schreiben(ziel / str(nummer) / "index.html", seite.platzhalter())
    _schreiben(ziel / "index.html", seite.uebersicht(SEITEN, FEED_URL))
    return neu


def alter_pruefen(feed: Feed, jetzt: datetime) -> None:
    """Warnt im Workflow, wenn der Feed selbst nicht mehr aktualisiert wird. Die Seiten zeigen dann seinen Stand."""
    alter = jetzt - feed.stand
    if alter >= FEED_ALT_AB:
        print(f"::warning::Störungen: Der Feed ist seit {int(alter.total_seconds() // 3600)} Stunden nicht mehr aktualisiert worden.")


def main(argv: list[str] | None = None) -> int:
    """
    Exit-Codes: 0 ok, 2 Feed an keiner Adresse verwendbar, 3 Datei unbrauchbar oder unerwarteter Fehler. Meldungen
    enthalten nur den Fehlertyp, nie Inhalte oder einen Traceback (öffentliche Logs).
    """
    args = argparse.ArgumentParser(description="Erstellt die Störungsseiten aus dem RSS-Feed.")
    args.add_argument("--datei", type=Path, metavar="XML", help="Feed aus einer Datei statt aus dem Netz (Tests, Vorschau)")
    args.add_argument("--platzhalter", action="store_true", help="nur fehlende Seiten durch Platzhalter ersetzen")
    args.add_argument("--liste", action="store_true", help="Nummern der Seiten ausgeben (für stoerungen_schritt.sh)")
    args.add_argument("--ziel", type=Path, default=AUSGABE)
    a = args.parse_args(argv)

    if a.liste:
        print("\n".join(str(n) for n in range(1, SEITEN + 1)))
        return 0
    try:
        if a.platzhalter:
            neu = platzhalter_schreiben(a.ziel)
            if neu:
                print(f"::warning::Störungen: noch keine Seite veröffentlicht – Platzhalter für {len(neu)} Seiten.")
            return 0
        feed = feed_einlesen(a.datei.read_bytes()) if a.datei else neuester_feed()
        seiten_schreiben(feed, a.ziel)
        alter_pruefen(feed, datetime.now(timezone.utc))
    except AbrufFehler as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    except DatenFehler as e:
        print(f"Fehler: Störungs-Feed fehlerhaft ({e})", file=sys.stderr)
        return 3
    except Exception as e:  # noqa: BLE001 – nur den Typ melden, kein Traceback im öffentlichen Log
        print(f"Fehler: Störungsseiten konnten nicht erstellt werden ({type(e).__name__})", file=sys.stderr)
        return 3
    print(f"Fertig! {SEITEN} Störungsseiten aus {len(feed.meldungen)} Meldungen erstellt "
          f"(Stand des Feeds {feed.stand:%d.%m.%Y %H:%M}).")
    return 0
