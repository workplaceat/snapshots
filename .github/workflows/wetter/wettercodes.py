"""
Wettercodes → deutscher Text und Symbol-Art.

Grundlage sind die Symbolcodes der GeoSphere Austria (Parameter `sy`, Codes 1–32, aus
„Hilfestellung_DE_nwp-ensemble-v2-1h-1km.pdf“ auf data.hub.geosphere.at). MET Norway
wird in quellen/metno.py auf dieselben Codes abgebildet.
"""

from __future__ import annotations

from typing import NamedTuple

# Die fünf Stufen der Bewölkung; danach kommen Nebel und Hochnebel
SONNIG, HEITER, TEILWEISE_BEWOELKT, STARK_BEWOELKT, BEDECKT = range(1, 6)


class Wetterlage(NamedTuple):
    text_tag: str
    text_nacht: str
    symbol: str  # Schlüssel für symbole.svg()


def _l(text: str, symbol: str, nacht: str | None = None) -> Wetterlage:
    return Wetterlage(text, nacht or text, symbol)


CODES: dict[int, Wetterlage] = {
    1: _l("Sonnig", "sonnig", "Klar"),
    2: _l("Überwiegend sonnig", "heiter", "Überwiegend klar"),
    3: _l("Teilweise bewölkt", "teilweise_bewoelkt"),
    4: _l("Stark bewölkt", "bedeckt"),
    5: _l("Bedeckt", "bedeckt"),
    6: _l("Nebel", "nebel"),
    7: _l("Hochnebel", "bedeckt"),
    8: _l("Leichter Regen", "niesel"),
    9: _l("Regen", "regen"),
    10: _l("Starker Regen", "starkregen"),
    11: _l("Schneeregen", "schneeregen"),
    12: _l("Schneeregen", "schneeregen"),
    13: _l("Schneeregen", "schneeregen"),
    14: _l("Leichter Schneefall", "schnee_leicht"),
    15: _l("Schneefall", "schnee"),
    16: _l("Starker Schneefall", "schnee_stark"),
    17: _l("Regenschauer", "schauer"),
    18: _l("Regenschauer", "schauer"),
    19: _l("Starke Regenschauer", "starkregen"),
    20: _l("Schneeregenschauer", "schneeregen"),
    21: _l("Schneeregenschauer", "schneeregen"),
    22: _l("Schneeregenschauer", "schneeregen"),
    23: _l("Schneeschauer", "schneeschauer"),
    24: _l("Schneeschauer", "schneeschauer"),
    25: _l("Starke Schneeschauer", "schnee_stark"),
    26: _l("Gewitter", "gewitter"),
    27: _l("Gewitter", "gewitter"),
    28: _l("Schweres Gewitter", "gewitter"),
    29: _l("Gewitter mit Schneeregen", "gewitter_schneeregen"),
    30: _l("Schweres Gewitter mit Schneeregen", "gewitter_schneeregen"),
    31: _l("Gewitter mit Schnee", "gewitter_schnee"),
    32: _l("Schweres Gewitter mit Schnee", "gewitter_schnee"),
}

UNBEKANNT = Wetterlage("–", "–", "bedeckt")

# Nachts wird die Sonne durch den Mond ersetzt
_NACHT_SYMBOL = {
    "sonnig": "nacht", "heiter": "nacht_wolke", "teilweise_bewoelkt": "nacht_wolke",
    "schauer": "schauer_nacht", "schneeschauer": "schneeschauer_nacht",
}


# Stärke eines Niederschlags- oder Gewittercodes: 1 leicht, 2 normal, 3 stark (0: kein Niederschlag).
# Die Codes selbst sind nicht nach Stärke geordnet (17 „Regenschauer“ > 10 „Starker Regen“),
# deshalb diese eigene Tabelle (für modell.tagescode()).
_STAERKE: dict[int, int] = {
    8: 1, 9: 2, 10: 3,      # Regen
    11: 1, 12: 2, 13: 3,    # Schneeregen
    14: 1, 15: 2, 16: 3,    # Schnee
    17: 1, 18: 2, 19: 3,    # Regenschauer
    20: 1, 21: 2, 22: 3,    # Schneeregenschauer
    23: 1, 24: 2, 25: 3,    # Schneeschauer
    26: 2, 27: 2, 28: 3,    # Gewitter
    29: 2, 30: 3, 31: 2, 32: 3,  # Gewitter mit Schneeregen/Schnee
}
GEWITTER = frozenset(range(26, 33))
SCHAUER = frozenset(range(17, 26))


def staerke(code: int) -> int:
    """1 leicht, 2 normal, 3 stark; 0 für Codes ohne Niederschlag."""
    return _STAERKE.get(code, 0)


# Ab diesen Mengen je Stunde (mm) zeigt auch die GeoSphere Niederschlag statt Wolken, normalen und starken
NASS_AB = 0.1
NORMAL_AB = 1.0
STARK_AB = 5.0
# Temperatur (°C), unter der es eher schneit und ab der es eher regnet; dazwischen Schneeregen
SCHNEE_BIS = 0.5
REGEN_AB = 1.5

# Je Art leicht, normal, stark
_REGEN = (8, 9, 10)
_SCHNEEREGEN = (11, 12, 13)
_SCHNEE = (14, 15, 16)
_ARTEN = (_REGEN, _SCHNEEREGEN, _SCHNEE, (17, 18, 19), (20, 21, 22), (23, 24, 25))  # zuletzt die Schauer


# Ab diesem Anteil mit Sonnenschein gilt eine Stufe; bis 10 % ist es bedeckt. Dieselben Grenzen hat die GeoSphere bei der
# Bewölkung (sonnig bis 10 %, heiter bis 30, teilweise bewölkt bis 60, bedeckt ab 90)
_STUFEN = ((0.9, SONNIG), (0.7, HEITER), (0.4, TEILWEISE_BEWOELKT))
_BEDECKT_BIS = 0.1


def nach_sonne(anteil: float) -> int:
    """Stufe der Bewölkung, die zum Anteil der Zeit passt, in der die Sonne scheint (0 bis 1)."""
    return next((code for ab, code in _STUFEN if anteil >= ab), STARK_BEWOELKT if anteil > _BEDECKT_BIS else BEDECKT)


def ist_nass(menge: float) -> bool:
    return menge >= NASS_AB


def ohne_niederschlag(code: int) -> int:
    return STARK_BEWOELKT if staerke(code) else code


def zur_menge(code: int, menge: float, temperatur: float) -> int:
    """
    Der Code, der zur Menge einer anderen Quelle passt: Wolken, wenn es trocken bleibt, sonst leichter bis starker
    Niederschlag. Dessen Art bleibt; war keiner vorhergesagt, entscheidet die Temperatur über Regen, Schneeregen oder
    Schnee. Ein Gewitter bleibt, wie es ist.
    """
    if not ist_nass(menge):
        return ohne_niederschlag(code)
    if code in GEWITTER:
        return code
    nach_temperatur = _SCHNEE if temperatur < SCHNEE_BIS else _SCHNEEREGEN if temperatur < REGEN_AB else _REGEN
    art = next((a for a in _ARTEN if code in a), nach_temperatur)
    return art[(menge >= NORMAL_AB) + (menge >= STARK_AB)]


def mittlere_bewoelkung(codes: list[int]) -> int:
    """
    Die mittlere von mehreren Meinungen, bei zweien die trübere. Wer Niederschlag sieht, zählt als „Stark bewölkt“; Nebel
    gilt nur, wenn ihn mindestens zwei sehen.
    """
    wolken = sorted(ohne_niederschlag(c) for c in codes)
    mitte = wolken[len(wolken) // 2]
    return mitte if mitte <= BEDECKT or wolken[-2] > BEDECKT else STARK_BEWOELKT


# Ab dieser Temperatur (°C) fällt kein Schnee mehr, der am Boden ankommt
KEIN_SCHNEE_AB = 3.0
_ALS_REGEN = {
    11: 8, 12: 9, 13: 10, 14: 8, 15: 9, 16: 10,            # Schneeregen, Schnee
    20: 17, 21: 18, 22: 19, 23: 17, 24: 18, 25: 19,        # Schauer davon
    29: 27, 30: 28, 31: 27, 32: 28,                        # Gewitter damit
}


def zur_temperatur(code: int, temperatur: float) -> int:
    """Der Code, der zur gezeigten Temperatur passt: Ist es für Schnee zu warm, gleich starker Regen."""
    return _ALS_REGEN.get(code, code) if temperatur >= KEIN_SCHNEE_AB else code


def lage(code: int) -> Wetterlage:
    return CODES.get(code, UNBEKANNT)


def text(code: int, ist_tag: bool = True) -> str:
    l = lage(code)
    return l.text_tag if ist_tag else l.text_nacht


def symbol(code: int, ist_tag: bool = True) -> str:
    """Symbol-Art für symbole.svg(). Tageswerte (Vorhersage pro Tag) immer mit ist_tag=True."""
    s = lage(code).symbol
    return s if ist_tag else _NACHT_SYMBOL.get(s, s)
