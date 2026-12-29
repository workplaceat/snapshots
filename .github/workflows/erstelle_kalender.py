#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erstellt aus dem Kalender (ICS-Quelle) die Küchendienst-Seite: wer diese Woche (Mo–Fr) Küchendienst hat.

- Zielauflösung: 1920×1080 (Full-HD TV), reines HTML + CSS, kein JavaScript
- Veröffentlicht werden nur Küchendienste (kalender/filter.py, ANZUZEIGENDE_BEGRIFFE); alle anderen Termine
  und als privat/vertraulich markierte nie.

Voraussetzung: Environment-Variable ICS_URL mit der ICS-Datei (geheim, nie ins Log).
Ausgabe: public/kuechendienst/index.html und plan.json (Ablage: die Dienste der nächsten Wochen; daraus entsteht die Seite)

Diese Datei ist nur der Einstieg. Die Arbeit steckt im Paket kalender/ daneben: ein Modul je Aufgabe,
Übersicht in kalender/__init__.py.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests  # noqa: E402,F401 – die Tests ersetzen requests.get über dieses Modul

from kalender.ablauf import OUTPUT_HTML_FILE, erstelle_dienstseite, main  # noqa: E402,F401

if __name__ == "__main__":
    main()
