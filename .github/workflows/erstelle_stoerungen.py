#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erstellt die Störungsseiten für den öffentlichen Verkehr in Wien (für die TVs, 1920×1080, kein JavaScript): je
Meldung des RSS-Feeds https://origamihase.github.io/wien-oepnv/feed.xml eine Seite.

Ausgabe:
  public/stoerungen/<Nummer>/index.html   Meldung 1 bis 10
  public/stoerungen/index.html            Linkliste
  public/stoerungen/geplant.json          Ablage: alle Meldungen, daraus entstehen die Seiten

Aufrufe:
  erstelle_stoerungen.py                  Feed laden, ablegen, alle Seiten daraus schreiben (nur Geplantes, wenn er stillsteht)
  erstelle_stoerungen.py --datei XML      Feed aus einer Datei (Tests, Vorschau); --ziel VERZ dazu
  erstelle_stoerungen.py --aus-ablage     nur Geplantes aus geplant.json zeigen (der Feed ist ausgefallen)
  erstelle_stoerungen.py --platzhalter    nur fehlende Seiten durch einen Platzhalter ersetzen
  erstelle_stoerungen.py --liste          Nummern der Seiten ausgeben (eine pro Zeile)

Diese Datei ist nur der Einstieg. Die Arbeit steckt im Paket stoerungen/ daneben: ein Modul je Aufgabe,
Übersicht in stoerungen/__init__.py.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stoerungen.ablauf import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
