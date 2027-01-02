#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vergleicht die archivierten Vorhersagen der Wetterseiten mit den Messwerten der Station Wien Innere Stadt.

Läuft nicht im Workflow, sondern von Hand, wenn zu entscheiden ist, welche Quelle in Wien besser trifft:

  vergleiche_wetter.py [--basis ADRESSE]     Archiv von den veröffentlichten Seiten, Messwerte von der GeoSphere
  vergleiche_wetter.py --datei A.json …      Archiv aus Dateien, mehrere werden zusammengelegt: die Tage im Repo
                                             (wetter-archiv/2027-01/*.json, seit 30.12.2026) oder die Artefakte
                                             „wetter-archiv“ der Läufe

„Angezeigt“ steht für das, was die Seiten nach dem Abgleich (wetter/abgleich.py) gezeigt haben. Ausgabe je Größe und
Vorlaufzeit: verglichene Stunden, mittlerer Fehler und Verzerrung (positiv: zu hoch) je Quelle.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from wetter import archiv, modell, vergleich
from wetter.quellen import station
from wetter.quellen.abruf import AbrufFehler

BASIS = "https://workplaceat.github.io/snapshots"
GROESSEN = {"temperatur": "Temperatur (°C)", "niederschlag": "Niederschlag (mm je Stunde)", "wind": "Wind (km/h)",
            "strahlung": "Sonnenstrahlung (W/m², nur bei Tag)", "uv": "UV-Index (nur bei Tag)",
            "feuchte": "Luftfeuchte (%)"}


def zusammenlegen(archive: list[dict]) -> dict:
    """Mehrere Archive zu einem; Einträge desselben Laufs sind gleich."""
    return {name: {z: e for a in archive for z, e in a.get(name, {}).items()} for name in modell.ARCHIVIERT}


def bericht(archiviert: dict, messreihen: dict[str, dict[datetime, float]]) -> str:
    messreihen = messreihen | {"uv": vergleich.gemessener_uv(archiviert, messreihen["strahlung"])}
    zeilen = []
    for groesse, titel in GROESSEN.items():
        zeilen.append(titel)
        for (von, bis), quellen in vergleich.vergleichen(archiviert, messreihen[groesse], groesse).items():
            for name, t in quellen.items():
                zeilen.append(f"  {von:2}–{bis:2} h voraus  {name:22} {t.anzahl:4} Stunden  "
                              f"Fehler {t.fehler:5.2f}  Verzerrung {t.verzerrung:+6.2f}")
    return "\n".join(zeilen)


def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    args.add_argument("--basis", default=BASIS)
    args.add_argument("--datei", nargs="+", type=Path)
    a = args.parse_args(argv)
    try:
        archive = [json.loads(d.read_bytes()) for d in a.datei] if a.datei else [archiv.lade(a.basis)]
        archiviert = zusammenlegen(archive)
        zeiten = [modell.zeitpunkt(z, "archiv.abgerufen") for eintraege in archiviert.values() for z in eintraege]
        if not zeiten:
            print("Das Archiv ist noch leer.")
            return 0
        jetzt = datetime.now(modell.WIEN)
        bis = min(jetzt, max(zeiten) + timedelta(hours=archiv.STUNDEN + 1))
        messreihen = station.reihe_einlesen(station.lade_reihe(min(zeiten), bis))
        print(bericht(archiviert, messreihen))
    except (AbrufFehler, modell.DatenFehler) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
