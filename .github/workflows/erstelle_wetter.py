#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erstellt die Wetterseiten für Wien als statisches HTML (für die TVs, kein JavaScript).

Ausgabe:
  public/wetter/<seite>/index.html   je Seite (jetzt, stunden, woche, uebersicht)
  public/wetter/index.html           Linkliste
  public/wetter/vorhersage.json      letzte Vorhersagen aller Quellen für den nächsten Ausfall (wetter/ablage.py)
  public/wetter/archiv.json          Vorhersagen des letzten Monats für den Vergleich mit den Messwerten (wetter/archiv.py)

Datenquellen (frei, CC BY 4.0, auch kommerziell nutzbar):
  GeoSphere Austria – Messstation Wien Innere Stadt (aktuell) und Modell mit 1 km
  Auflösung (Stunden, die nächsten etwa 2,5 Tage)
  Deutscher Wetterdienst – die Temperatur, dazu die gemeldete Bewölkung in Wien
  MET Norway – die weiteren Tage der 7-Tage-Vorschau
  Über Regen und Bewölkung der nächsten Tage stimmen alle drei ab.
Fallen Messstation oder MET Norway aus, entstehen die Seiten trotzdem (mit Warnung): die aktuellen Werte dann aus der
Vorhersage, die weiteren Tage vom letzten Abruf oder vom Deutschen Wetterdienst.
Ohne GeoSphere-Vorhersage springt der Deutsche Wetterdienst ein, dann MET Norway, zuletzt die abgelegte Vorhersage
(BASE_URL/wetter/vorhersage.json; Reihenfolge in wetter/auswahl.py). Bis zu einem Tag lang zählt auch der letzte Stand der
GeoSphere noch mit. Ist nichts davon zu gebrauchen, scheitert der Lauf (veröffentlichter Stand bleibt).

Aufrufe:
  erstelle_wetter.py                  Daten laden, alle Seiten schreiben
  erstelle_wetter.py --daten VERZ     Rohdaten aus messung.json, himmel.csv, vorhersage.json, dwd.kml, metno.json,
                                      nowcast.json, ablage.json, archiv.json statt aus dem Netz (Tests, Vorschau);
                                      --jetzt ZEIT dazu
  erstelle_wetter.py --platzhalter    nur fehlende Seiten durch einen Platzhalter ersetzen
                                      (erster Lauf ohne Daten, siehe wetter_schritt.sh)
  erstelle_wetter.py --liste          Namen der Seiten ausgeben (eine pro Zeile, für wetter_schritt.sh)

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

from wetter import ablage, archiv, auswahl, layout, modell, sammeln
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


def seiten_schreiben(wetter: modell.Wetter, abzulegen: ablage.Ablage, archiviert: dict, ziel: Path = AUSGABE) -> None:
    # Erst alle Seiten erzeugen, dann schreiben: Scheitert eine, bleibt nichts halb fertig zurück
    fertig = {name: modul.html(wetter) for name, modul in SEITEN.items()}
    for name, inhalt in fertig.items():
        _schreiben(ziel / name / "index.html", inhalt)
    _schreiben(ziel / "index.html", index_html())
    for datei, daten in ((ablage.DATEI, ablage.packen(abzulegen)), (archiv.DATEI, archiviert)):
        _schreiben(ziel / datei, json.dumps(daten, ensure_ascii=False, separators=(",", ":")))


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


def _datei(verzeichnis: str, name: str):
    """Rohdaten aus einem Verzeichnis statt aus dem Netz (Tests, Vorschau)."""
    pfad = Path(verzeichnis) / name
    if not pfad.exists():
        raise AbrufFehler(f"{name} fehlt.")
    return json.loads(pfad.read_bytes()) if pfad.suffix == ".json" else pfad.read_bytes()


def wetter_laden(verzeichnis: str | None = None, jetzt: datetime | None = None
                 ) -> tuple[modell.Wetter, ablage.Ablage, dict]:
    """Quellen → Ablage → Anzeige: was die Seiten zeigen, dazu die neue Ablage und das neue Archiv."""
    jetzt = jetzt or datetime.now(modell.WIEN)
    if verzeichnis:
        alt = ablage.vorige(lambda: _datei(verzeichnis, "ablage.json"))
        frueher = archiv.voriges(lambda: _datei(verzeichnis, "archiv.json"))
        neu, ausfaelle = sammeln.sammeln(lambda quelle: _datei(verzeichnis, quelle.DATEI), alt, jetzt)
    else:
        basis = os.environ.get("BASE_URL", "")
        alt = ablage.vorige(lambda: ablage.lade(basis))
        frueher = archiv.voriges(lambda: archiv.lade(basis))
        neu, ausfaelle = sammeln.sammeln(lambda quelle: quelle.lade(), alt, jetzt)
    wetter = auswahl.zeigen(neu, ausfaelle, jetzt)
    return wetter, neu, archiv.ergaenzen(frueher, neu.staende, wetter, jetzt)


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
        wetter, abzulegen, archiviert = wetter_laden(a.daten, jetzt)
        seiten_schreiben(wetter, abzulegen, archiviert, ziel)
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
