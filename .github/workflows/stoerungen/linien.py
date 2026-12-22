# -*- coding: utf-8 -*-
"""
Linien: was links auf den Kacheln steht und in welchen Farben, damit man die eigene Linie auf einen Blick erkennt.

Die Kennzeichnung folgt den Wiener Liniennummern: „U6“ U-Bahn, „S80“ S-Bahn, „REX41“/„R40“/„CJX9“ Regionalzug,
„RJ“/„IC“/„NJ“ Fernzug, „LB“ Badner Bahn, „N31“ Nachtbus, „13A“/„58B“ und dreistellige Nummern Autobus, „71“/„D“/„O“
Straßenbahn. Ein „R“ am Ende steht für den Rufbus. Ersatzlinien fahren als Bus, wenn das „E“ am Ende steht oder „SEV“ am
Anfang („Ersatzbus 26E“, „Schienenersatzverkehr U6E“, „SEV U1“), mit dem „E“ am Anfang als Straßenbahn
(„Ersatzstraßenbahnlinie E3“).

Nennt eine Meldung keine Linie, sagt die Kachel, worum es geht: „Bahn“ (die ÖBB nennen oft nur die Strecke), „S-Bahn“
(Verspätungen auf der Stammstrecke), „Baustelle“ (Stadt Wien, dort ist der Titel nur der Name der Straße).

Farben: für die Bahn wie im Netzplan „Nahverkehr Ostregion“ von ÖBB und VOR (gültig ab September 2026): S-Bahn blau, S45
gelbgrün, REX dunkelgrau, R hellgrau, CJX rot. Fernzüge kommen dort nicht vor, sie sind grau wie REX. Sonst die in Wien
üblichen Farben (Quelle: Vorlage „ÖPNV Wien“ und Artikel „U-Bahn Wien“ der deutschen Wikipedia, abgerufen am 22.12.2026),
Badner Bahn weiß auf blau wie ihre Stationsschilder, Baustelle schwarz auf gelb wie Baustellenschilder, alles andere
neutral grau. Auf hellen Kacheln ist die Schrift dunkel, auch wo der Netzplan weiß nimmt: Weiß wäre dort am TV kaum zu lesen.
"""

from __future__ import annotations

import re
from typing import NamedTuple

WEISS, DUNKEL = "#FFFFFF", "#282828"


class Farben(NamedTuple):
    flaeche: str
    schrift: str


NEUTRAL = Farben("#4A4A4A", WEISS)
BAUSTELLE = Farben("#FFC800", DUNKEL)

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
    (re.compile(r"S45"), Farben("#C8D300", DUNKEL)),
    (re.compile(r"S\d+|S-Bahn"), Farben("#009DDD", WEISS)),
    (re.compile(r"CJX\d*"), Farben("#E84931", WEISS)),
    (re.compile(r"R\d*"), Farben("#B4BABD", DUNKEL)),
    (re.compile(r"(?:REX|RJX?|ICE?|ECE?|EN|IR|NJ|WB|CAT)\d*|D\d+"), Farben("#696969", WEISS)),   # REX und Fernzüge
    (re.compile(r"W?LB"), Farben("#0060A8", WEISS)),                              # Badner Bahn (bis Mitte 2026 „WLB“)
    (re.compile(r"N\d+R?"), Farben("#122A5E", "#F5E700")),                        # Nachtbus (gelb auf blau)
    (re.compile(r"\d+[A-Z]R?|\d{3,}|U\dE|SEV.*"), Farben("#122A5E", WEISS)),      # Autobus, auch als Ersatz
    (re.compile(r"\d+|D|O|E\d"), Farben("#B80000", WEISS)),                       # Straßenbahn
    (re.compile(r"Baustelle"), BAUSTELLE),
)

# Kennzeichen für Meldungen ohne Linie, je Quelle
_OHNE_LINIE = {"ÖBB": "Bahn", "VOR/VAO": "Bahn", "Stadt Wien": "Baustelle"}


def kennzeichen(linien: tuple[str, ...], titel: str, quelle: str) -> tuple[str, ...]:
    """Was links auf den Kacheln steht: die Linien, sonst das Verkehrsmittel oder „Baustelle“, sonst nichts."""
    if linien:
        # Der Feed schreibt „SEVU1“ (er entfernt Leerzeichen in Linien), die Wiener Linien schreiben „SEV U1“
        return tuple(re.sub(r"^SEV(?=\w)", "SEV ", linie) for linie in linien)
    if titel.startswith("S-Bahn"):
        return ("S-Bahn",)
    return (_OHNE_LINIE[quelle],) if quelle in _OHNE_LINIE else ()


def farben(linie: str) -> Farben:
    if linie in U_BAHN:
        return U_BAHN[linie]
    return next((f for muster, f in _VERKEHRSMITTEL if muster.fullmatch(linie)), NEUTRAL)
