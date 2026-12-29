"""
Verlauf: seit welchem Lauf und in wie vielen Läufen hintereinander eine Seite keine frischen Daten bekam.

Jeder Lauf veröffentlicht den Verlauf als ausfaelle.json, der nächste liest ihn dort wieder. Lässt er sich einmal nicht
holen, beginnt die Zählung neu: Eine Meldung kommt dann später, nie zu früh.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from .bereiche import MIN_LAEUFE

DATEI = "ausfaelle.json"


@dataclass(frozen=True)
class Ausfall:
    seit: datetime  # Zeit des ersten Laufs ohne frische Daten
    laeufe: int     # so viele Läufe hintereinander, dieser mitgezählt

    def zu_melden(self, ab: timedelta, jetzt: datetime) -> bool:
        return self.laeufe >= MIN_LAEUFE and jetzt - self.seit >= ab


Verlauf = dict[str, Ausfall]


def fortschreiben(bisher: Verlauf, nicht_frisch: Iterable[str], jetzt: datetime) -> Verlauf:
    """Ein einziger Lauf mit frischen Daten beendet den Ausfall."""
    return {k: Ausfall(bisher[k].seit, bisher[k].laeufe + 1) if k in bisher else Ausfall(jetzt, 1)
            for k in sorted(nicht_frisch)}


def packen(verlauf: Verlauf) -> str:
    """Eine Zeile (sie wird auch als Ausgabe des Schritts weitergegeben)."""
    return json.dumps({k: {"seit": a.seit.isoformat(timespec="seconds"), "laeufe": a.laeufe} for k, a in verlauf.items()})


def auspacken(inhalt: str) -> Verlauf:
    """ValueError, wenn der Inhalt unbrauchbar ist."""
    try:
        verlauf = {k: Ausfall(datetime.fromisoformat(a["seit"]), int(a["laeufe"])) for k, a in json.loads(inhalt).items()}
    except (KeyError, TypeError, AttributeError):
        raise ValueError("Verlauf unbrauchbar") from None
    if any(a.seit.tzinfo is None for a in verlauf.values()):
        raise ValueError("Zeit ohne Zeitzone")
    return verlauf


def lade(basis: str) -> Verlauf:
    """basis: Adresse der veröffentlichten Seiten (BASE_URL)."""
    try:
        with urllib.request.urlopen(f"{basis}/{DATEI}", timeout=20) as antwort:
            return auspacken(antwort.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        grund = f"HTTP {e.code}"
    except (OSError, ValueError) as e:
        grund = type(e).__name__
    print(f"Ausfälle: kein früherer Verlauf ({grund}) – Zählung beginnt neu.")
    return {}
