#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erstellt eine statische Wochenübersicht (Mo–Fr) als HTML aus einer ICS-Quelle.

- Zielauflösung: 1920×1080 (Full-HD TV), reines HTML + CSS, kein JavaScript
- Angezeigt werden nur Termine, deren Titel einen der Begriffe aus
  kalender/filter.py (ANZUZEIGENDE_BEGRIFFE) enthält; als privat/vertraulich markierte Termine nie.

Voraussetzung: Environment-Variable ICS_URL mit der ICS-Datei (geheim, nie ins Log).
Ausgabe: public/calendar/index.html

Diese Datei ist nur der Einstieg. Die Arbeit steckt im Paket kalender/ daneben: ein Modul je Aufgabe,
Übersicht in kalender/__init__.py.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests  # noqa: E402,F401 – die Tests ersetzen requests.get über dieses Modul

from kalender.ablauf import OUTPUT_HTML_FILE, erstelle_kalender_html, main  # noqa: E402,F401

if __name__ == "__main__":
    main()
