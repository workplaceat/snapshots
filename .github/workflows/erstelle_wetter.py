#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erstellt die Wetterseiten für Wien als statisches HTML (für die TVs, kein JavaScript).

Ausgabe:
  public/wetter/<seite>/index.html   je Seite (jetzt, stunden, woche, uebersicht)
  public/wetter/index.html           Linkliste

Datenquelle: Open-Meteo (Modell GeoSphere Austria). Mit Environment-Variable
OPEN_METEO_API_KEY wird der Endpunkt für Abo-Kunden verwendet.

Aufrufe:
  erstelle_wetter.py                  Daten laden, alle Seiten schreiben
  erstelle_wetter.py --json DATEI     Daten aus einer Datei statt aus dem Netz (Tests, Vorschau)
  erstelle_wetter.py --platzhalter    nur fehlende Seiten durch einen Platzhalter ersetzen
                                      (erster Lauf ohne Daten, siehe snapshots.yml)
  erstelle_wetter.py --liste          Namen der Seiten ausgeben (eine pro Zeile, für snapshots.yml)

Exit-Codes: 0 ok, 2 Daten nicht abrufbar, 3 Daten fehlerhaft oder unerwarteter Fehler.
Meldungen enthalten nie den API-Key oder einen Traceback (öffentliche Logs).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from wetter import layout, modell, quelle
from wetter.seiten import SEITEN

AUSGABE = Path("public/wetter")


def _schreiben(pfad: Path, inhalt: str) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(inhalt, encoding="utf-8")


def index_html() -> str:
    links = "\n".join(
        f'  <li><a href="./{name}/">{modul.TITEL}</a></li>' for name, modul in SEITEN.items()
    )
    return (
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
        "<title>Wetter Wien</title>\n"
        "<style>body{font-family:Arial,Helvetica,sans-serif;padding:24px;background:#111;color:#eee} "
        "a{color:#7bd} ul{line-height:1.8}</style>\n"
        f"<h1>Wetter Wien</h1>\n<ul>\n{links}\n</ul>\n"
    )


def seiten_schreiben(wetter: modell.Wetter, ziel: Path = AUSGABE) -> None:
    # Erst alle Seiten erzeugen, dann schreiben: Scheitert eine, bleibt nichts halb fertig zurück
    fertig = {name: modul.html(wetter) for name, modul in SEITEN.items()}
    for name, inhalt in fertig.items():
        _schreiben(ziel / name / "index.html", inhalt)
    _schreiben(ziel / "index.html", index_html())


def platzhalter_schreiben(ziel: Path = AUSGABE) -> list[str]:
    """Schreibt nur Seiten, die noch fehlen; gibt deren Namen zurück."""
    neu = []
    for name, modul in SEITEN.items():
        pfad = ziel / name / "index.html"
        if not pfad.exists():
            _schreiben(pfad, layout.platzhalter(modul.TITEL))
            neu.append(name)
    _schreiben(ziel / "index.html", index_html())
    return neu


def daten_laden(json_datei: str | None) -> dict:
    if json_datei:
        return json.loads(Path(json_datei).read_text(encoding="utf-8"))
    return quelle.lade(os.getenv("OPEN_METEO_API_KEY") or None)


def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    args.add_argument("--json", metavar="DATEI")
    args.add_argument("--platzhalter", action="store_true")
    args.add_argument("--liste", action="store_true")
    args.add_argument("--ziel", default=str(AUSGABE))
    a = args.parse_args(argv)
    ziel = Path(a.ziel)

    if a.liste:
        print("\n".join(SEITEN))
        return 0

    try:
        if a.platzhalter:
            neu = platzhalter_schreiben(ziel)
            if neu:
                print(f"::warning::Wetter: noch keine Seite veröffentlicht – Platzhalter für {', '.join(neu)}.")
            return 0
        wetter = modell.einlesen(daten_laden(a.json))
        seiten_schreiben(wetter, ziel)
    except quelle.AbrufFehler as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    except modell.DatenFehler as e:
        # Meldung nennt nur das Feld, keine Werte
        print(f"Fehler: Wetterdaten fehlerhaft ({e})", file=sys.stderr)
        return 3
    except Exception as e:  # noqa: BLE001 – nur den Typ melden, kein Traceback im öffentlichen Log
        print(f"Fehler: Wetterseiten konnten nicht erstellt werden ({type(e).__name__})", file=sys.stderr)
        return 3

    print(f"Fertig! Wetterseiten in '{ziel}' erstellt (Stand {wetter.stand:%d.%m.%Y %H:%M}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
