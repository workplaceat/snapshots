# -*- coding: utf-8 -*-
"""
Linien: Verkehrsmittel und Farben einer Linie, damit man die eigene auf einen Blick erkennt.

Die Kennzeichnung folgt den Wiener Liniennummern: „U6“ U-Bahn, „S80“ S-Bahn, „REX41“/„R40“/„CJX9“ Regionalzug,
„N31“ Nachtbus, „13A“/„58B“ Autobus, „71“/„D“/„O“ Straßenbahn. Ein „R“ am Ende steht für den Rufbus.
Farben: Linienfarben der U-Bahn, sonst die in Wien üblichen Farben des Verkehrsmittels (Quelle: Vorlage „ÖPNV Wien“
und Artikel „U-Bahn Wien“ der deutschen Wikipedia, abgerufen am 22.12.2026). Alles andere (etwa Ersatzlinien) ist
neutral grau. Meldungen der Bahn nennen oft nur die Strecke; statt einer Linie steht dort „Bahn“.
"""

from __future__ import annotations

import re
from typing import NamedTuple

WEISS = "#FFFFFF"


class Farben(NamedTuple):
    flaeche: str
    schrift: str


NEUTRAL = Farben("#4A4A4A", WEISS)

U_BAHN = {
    "U1": Farben("#E3000F", WEISS),
    "U2": Farben("#A862A4", WEISS),
    "U3": Farben("#EF7C00", WEISS),
    "U4": Farben("#00963F", WEISS),
    "U5": Farben("#008F95", WEISS),
    "U6": Farben("#9D6830", WEISS),
}

# Der erste Treffer zählt (die ganze Linie muss passen)
_VERKEHRSMITTEL = (
    (re.compile(r"S\d+"), Farben("#009DDD", WEISS)),                # S-Bahn
    (re.compile(r"(?:R|REX|CJX)\d*"), Farben("#696969", WEISS)),    # Regionalzug
    (re.compile(r"N\d+R?"), Farben("#122A5E", "#F5E700")),          # Nachtbus (gelb auf blau)
    (re.compile(r"\d+[AB]R?"), Farben("#122A5E", WEISS)),           # Autobus
    (re.compile(r"\d+|D|O"), Farben("#B80000", WEISS)),             # Straßenbahn
)


# Kennzeichen für Meldungen ohne Linie, je Quelle
_OHNE_LINIE = {"ÖBB": ("Bahn",), "VOR/VAO": ("Bahn",)}


def kennzeichen(linien: tuple[str, ...], quelle: str) -> tuple[str, ...]:
    """Was links auf den Kacheln steht: die Linien, bei der Bahn sonst „Bahn“, sonst nichts."""
    return linien or _OHNE_LINIE.get(quelle, ())


def farben(linie: str) -> Farben:
    if linie in U_BAHN:
        return U_BAHN[linie]
    return next((f for muster, f in _VERKEHRSMITTEL if muster.fullmatch(linie)), NEUTRAL)
