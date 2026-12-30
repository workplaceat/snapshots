#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sichert das Archiv der Wettervorhersagen dauerhaft, je Tag eine Datei (wetter/tagesarchiv.py).

Aufruf (in wetterarchiv_schritt.sh): sichere_wetterarchiv.py ARCHIV ORDNER
  ARCHIV   das veröffentlichte wetter/archiv.json
  ORDNER   der Branch wetter-archiv, ausgecheckt

Exit-Codes: 0 ok (auch, wenn es nichts Neues gibt), 3 Archiv unbrauchbar. Gemeldet wird nur der Fehlertyp.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from wetter import tagesarchiv


def main(argv: list[str]) -> int:
    quelle, ordner = map(Path, argv)
    try:
        neu = tagesarchiv.sichern(json.loads(quelle.read_bytes()), ordner, datetime.now(ZoneInfo("Europe/Vienna")).date())
    except (OSError, ValueError, AttributeError, TypeError) as e:
        print(f"::error::Wetter-Archiv: veröffentlichtes Archiv unbrauchbar ({type(e).__name__}).")
        return 3
    print(f"Wetter-Archiv: {', '.join(f'{t:%d.%m.%Y}' for t in neu) or 'nichts Neues'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
