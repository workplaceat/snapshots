"""
WMO-Wettercodes (wie von Open-Meteo geliefert) → deutscher Text und Symbol-Art.

Quelle der Codes: https://open-meteo.com/en/docs (Abschnitt „WMO Weather interpretation codes“).
"""

from __future__ import annotations

from typing import NamedTuple


class Wetterlage(NamedTuple):
    text_tag: str
    text_nacht: str
    symbol: str  # Schlüssel für symbole.svg()


def _l(text: str, symbol: str, nacht: str | None = None) -> Wetterlage:
    return Wetterlage(text, nacht or text, symbol)


CODES: dict[int, Wetterlage] = {
    0: _l("Sonnig", "sonnig", "Klar"),
    1: _l("Überwiegend sonnig", "heiter", "Überwiegend klar"),
    2: _l("Teilweise bewölkt", "teilweise_bewoelkt"),
    3: _l("Bedeckt", "bedeckt"),
    45: _l("Nebel", "nebel"),
    48: _l("Nebel mit Reif", "nebel"),
    51: _l("Leichter Nieselregen", "niesel"),
    53: _l("Nieselregen", "niesel"),
    55: _l("Starker Nieselregen", "niesel"),
    56: _l("Gefrierender Nieselregen", "eisregen"),
    57: _l("Starker gefrierender Nieselregen", "eisregen"),
    61: _l("Leichter Regen", "regen"),
    63: _l("Regen", "regen"),
    65: _l("Starker Regen", "starkregen"),
    66: _l("Gefrierender Regen", "eisregen"),
    67: _l("Starker gefrierender Regen", "eisregen"),
    71: _l("Leichter Schneefall", "schnee"),
    73: _l("Schneefall", "schnee"),
    75: _l("Starker Schneefall", "schnee"),
    77: _l("Schneegriesel", "schnee"),
    80: _l("Leichte Regenschauer", "schauer"),
    81: _l("Regenschauer", "schauer"),
    82: _l("Heftige Regenschauer", "starkregen"),
    85: _l("Leichte Schneeschauer", "schnee"),
    86: _l("Schneeschauer", "schnee"),
    95: _l("Gewitter", "gewitter"),
    96: _l("Gewitter mit Hagel", "gewitter"),
    99: _l("Schweres Gewitter mit Hagel", "gewitter"),
}

UNBEKANNT = Wetterlage("–", "–", "bedeckt")

# Nachts wird die Sonne durch den Mond ersetzt
_NACHT_SYMBOL = {"sonnig": "nacht", "heiter": "nacht_wolke", "teilweise_bewoelkt": "nacht_wolke"}


def lage(code: int) -> Wetterlage:
    return CODES.get(code, UNBEKANNT)


def text(code: int, ist_tag: bool = True) -> str:
    l = lage(code)
    return l.text_tag if ist_tag else l.text_nacht


def symbol(code: int, ist_tag: bool = True) -> str:
    """Symbol-Art für symbole.svg(). Tageswerte (Vorhersage pro Tag) immer mit ist_tag=True."""
    s = lage(code).symbol
    return s if ist_tag else _NACHT_SYMBOL.get(s, s)
