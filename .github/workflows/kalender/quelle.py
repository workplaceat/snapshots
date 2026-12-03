# -*- coding: utf-8 -*-
"""
Quelle: die ICS-Datei laden und parsen.

Fehlermeldungen nennen nur den Fehlertyp bzw. HTTP-Status: Fehlertexte von requests enthalten die
geheime ICS-Adresse, die des Parsers Termininhalte, und die Action-Logs sind öffentlich.
"""

from __future__ import annotations

import sys
import time as time_mod

import requests
from icalendar import Calendar


def lade_ics(ics_url: str) -> bytes:
    """
    Lädt die ICS-Datei mit bis zu drei Versuchen; beendet das Skript, wenn es nicht gelingt.

    Fehlermeldungen bewusst ohne Exception-Text: dieser enthält bei requests die
    (geheime) URL, und die Action-Logs sind öffentlich.
    """
    for versuch in range(1, 4):
        try:
            response = requests.get(ics_url, timeout=(10, 30))
            response.raise_for_status()
            return response.content  # WICHTIG: Bytes, nicht .text
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            print(f"Versuch {versuch}: ICS-Download fehlgeschlagen (HTTP {status})", file=sys.stderr)
        except requests.RequestException as e:
            print(f"Versuch {versuch}: ICS-Download fehlgeschlagen ({type(e).__name__})", file=sys.stderr)
        if versuch < 3:
            time_mod.sleep(5 * versuch)

    print("Fehler: ICS-Datei konnte nicht geladen werden.", file=sys.stderr)
    sys.exit(2)


def parse_ics(content: bytes) -> Calendar:
    """Parst die ICS-Datei; beendet das Skript bei ungültigem Inhalt."""
    try:
        return Calendar.from_ical(content)
    except Exception as e:
        # Nur den Fehlertyp ausgeben: der Fehlertext kann Kalenderinhalte enthalten,
        # und die Action-Logs sind öffentlich.
        print(f"Fehler beim Parsen der ICS-Datei ({type(e).__name__})", file=sys.stderr)
        sys.exit(2)
