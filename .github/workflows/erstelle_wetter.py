#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erstellt die Wetterseiten für Wien als statisches HTML (für die TVs, kein JavaScript).

Ausgabe:
  public/wetter/<seite>/index.html   je Seite (jetzt, stunden, woche, uebersicht)
  public/wetter/index.html           Linkliste
  public/wetter/vorhersage.json      Vorhersage der GeoSphere, für den nächsten Ausfall (quellen/ablage.py)

Datenquellen (frei, CC BY 4.0, auch kommerziell nutzbar):
  GeoSphere Austria – Messstation Wien Innere Stadt (aktuell) und Modell mit 1 km
  Auflösung (Stunden, die nächsten etwa 2,5 Tage)
  MET Norway – die weiteren Tage der 7-Tage-Vorschau
Fallen Messstation oder MET Norway aus, entstehen die Seiten trotzdem (mit Warnung).
Ohne GeoSphere-Vorhersage gilt die zuletzt abgelegte (BASE_URL/wetter/vorhersage.json); reicht auch die nicht mehr
weit genug voraus, scheitert der Lauf (veröffentlichter Stand bleibt).

Aufrufe:
  erstelle_wetter.py                  Daten laden, alle Seiten schreiben
  erstelle_wetter.py --daten VERZ     Rohdaten aus messung.json, vorhersage.json, metno.json, ablage.json
                                      statt aus dem Netz (Tests, Vorschau); --jetzt ZEIT dazu
  erstelle_wetter.py --platzhalter    nur fehlende Seiten durch einen Platzhalter ersetzen
                                      (erster Lauf ohne Daten, siehe snapshots.yml)
  erstelle_wetter.py --liste          Namen der Seiten ausgeben (eine pro Zeile, für snapshots.yml)

Exit-Codes: 0 ok, 2 Daten nicht abrufbar, 3 Daten fehlerhaft oder unerwarteter Fehler.
Meldungen enthalten nur den Fehlertyp, nie Antworttexte oder einen Traceback (öffentliche Logs).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from datetime import datetime

from wetter import layout, modell
from wetter.quellen import ablage, geosphere, metno
from wetter.quellen.abruf import AbrufFehler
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


def seiten_schreiben(wetter: modell.Wetter, abzulegen: dict, ziel: Path = AUSGABE) -> None:
    # Erst alle Seiten erzeugen, dann schreiben: Scheitert eine, bleibt nichts halb fertig zurück
    fertig = {name: modul.html(wetter) for name, modul in SEITEN.items()}
    for name, inhalt in fertig.items():
        _schreiben(ziel / name / "index.html", inhalt)
    _schreiben(ziel / "index.html", index_html())
    _schreiben(ziel / ablage.DATEI, json.dumps(abzulegen))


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


class _Datei:
    """Rohdaten aus einem Verzeichnis statt aus dem Netz (Tests, Vorschau)."""

    def __init__(self, verzeichnis: str):
        self.verzeichnis = Path(verzeichnis)

    def __call__(self, name: str):
        def laden() -> dict:
            pfad = self.verzeichnis / f"{name}.json"
            if not pfad.exists():
                raise AbrufFehler(f"{name}.json fehlt.")
            return json.loads(pfad.read_text(encoding="utf-8"))
        return laden


def vorhersage_laden(
    lade_vorhersage, lade_ablage, jetzt: datetime | None = None
) -> tuple[tuple[modell.Stunde, ...], dict, datetime | None]:
    """
    Die GeoSphere-Vorhersage, bei einem Ausfall die zuletzt abgelegte (siehe quellen/ablage.py).
    Ergebnis: (Stunden, was abzulegen ist, Zeit des Abrufs – nur bei der abgelegten, sonst None).
    Ist beides nicht zu gebrauchen, gilt der Fehler der GeoSphere.
    """
    try:
        antwort = lade_vorhersage()
        return geosphere.vorhersage_einlesen(antwort), ablage.packen(antwort, jetzt or datetime.now(modell.WIEN)), None
    except (AbrufFehler, modell.DatenFehler) as fehler:
        try:
            abgelegt = lade_ablage()
            antwort, von = ablage.auspacken(abgelegt)
            stunden = geosphere.vorhersage_einlesen(antwort)
        except (AbrufFehler, modell.DatenFehler) as e:
            print(f"Wetter: auch keine abgelegte Vorhersage verwendbar ({type(e).__name__}).", file=sys.stderr)
            raise fehler from None
        print(f"::warning::Wetter: GeoSphere-Vorhersage nicht verfügbar ({type(fehler).__name__}) – "
              f"letzte Vorhersage vom {von:%d.%m., %H:%M} Uhr verwendet.")
        return stunden, abgelegt, von


def wetter_laden(verzeichnis: str | None = None, jetzt: datetime | None = None) -> tuple[modell.Wetter, dict]:
    """
    Lädt alle Quellen und führt sie zusammen; dazu die Vorhersage für die Ablage. Nur die GeoSphere-Vorhersage
    ist Pflicht (notfalls die abgelegte); fallen Messstation oder MET Norway aus, gibt es eine Warnung im Workflow.
    """
    quelle = _Datei(verzeichnis) if verzeichnis else None
    lade_vorhersage = quelle("vorhersage") if quelle else geosphere.lade_vorhersage
    lade_ablage = quelle("ablage") if quelle else lambda: ablage.lade(os.environ.get("BASE_URL", ""))
    lade_messung = quelle("messung") if quelle else geosphere.lade_messung
    lade_metno = quelle("metno") if quelle else metno.lade

    stunden, abzulegen, von = vorhersage_laden(lade_vorhersage, lade_ablage, jetzt)

    messung = None
    try:
        messung = geosphere.messung_einlesen(lade_messung())
        if messung is None:
            print("::warning::Wetter: keine gültigen Messwerte der Station – Werte aus der Vorhersage.")
    except (AbrufFehler, modell.DatenFehler) as e:
        print(f"::warning::Wetter: Messwerte nicht verfügbar ({type(e).__name__}) – Werte aus der Vorhersage.")

    weitere: tuple[modell.Tag, ...] = ()
    try:
        weitere = metno.einlesen(lade_metno())
    except (AbrufFehler, modell.DatenFehler) as e:
        print(f"::warning::Wetter: MET Norway nicht verfügbar ({type(e).__name__}) – Vorschau nur so weit wie GeoSphere.")

    return modell.zusammenfuehren(messung, stunden, weitere, jetzt, von), abzulegen


def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    args.add_argument("--daten", metavar="VERZ")
    args.add_argument("--jetzt", metavar="ZEIT", help="ISO-Zeit mit Zone, nur mit --daten")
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
        jetzt = modell.zeitpunkt(a.jetzt, "--jetzt") if a.jetzt else None
        wetter, abzulegen = wetter_laden(a.daten, jetzt)
        seiten_schreiben(wetter, abzulegen, ziel)
    except AbrufFehler as e:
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
