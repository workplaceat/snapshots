#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Vergleicht die archivierten Vorhersagen der Wetterseiten mit den Messwerten der Station Wien Innere Stadt.

Läuft nicht im Workflow, sondern von Hand, wenn zu entscheiden ist, welche Quelle in Wien besser trifft:

  vergleiche_wetter.py [--basis ADRESSE]     Archiv von den veröffentlichten Seiten, Messwerte von der GeoSphere

Ausgabe je Größe und Vorlaufzeit: verglichene Stunden, mittlerer Fehler und Verzerrung (positiv: zu hoch) je Quelle.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta

from wetter import modell, vergleich
from wetter.quellen import ablage, geosphere
from wetter.quellen.abruf import AbrufFehler

BASIS = "https://workplaceat.github.io/snapshots"
GROESSEN = {"temperatur": "Temperatur (°C)", "niederschlag": "Niederschlag (mm je Stunde)", "wind": "Wind (km/h)"}


def bericht(archiv: dict, messreihen: dict[str, dict[datetime, float]]) -> str:
    zeilen = []
    for groesse, titel in GROESSEN.items():
        zeilen.append(titel)
        for (von, bis), quellen in vergleich.vergleichen(archiv, messreihen[groesse], groesse).items():
            for name, t in quellen.items():
                zeilen.append(f"  {von:2}–{bis:2} h voraus  {name:22} {t.anzahl:4} Stunden  "
                              f"Fehler {t.fehler:5.2f}  Verzerrung {t.verzerrung:+6.2f}")
    return "\n".join(zeilen)


def main(argv: list[str] | None = None) -> int:
    args = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    args.add_argument("--basis", default=BASIS)
    a = args.parse_args(argv)
    try:
        archiv = ablage.auspacken(ablage.lade(a.basis)).archiv
        jetzt = datetime.now(modell.WIEN)
        messreihen = geosphere.messreihe_einlesen(geosphere.lade_messreihe(jetzt - timedelta(days=15), jetzt))
        print(bericht(archiv, messreihen))
    except (AbrufFehler, modell.DatenFehler) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
