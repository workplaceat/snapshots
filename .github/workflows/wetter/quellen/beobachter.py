"""
Bewölkung, wie sie die Wetterwarte Wien Hohe Warte (11035) stündlich meldet, nachts mit Lücken. Die automatischen Messwerte
(station.py) nennen sie nicht, tagsüber lässt sie sich dort nur am Sonnenschein ablesen.

Die Meldung steht in den Wetterbeobachtungen des Deutschen Wetterdienstes, etwa 45 Minuten nach der vollen Stunde; bei der
GeoSphere selbst erst am Tag danach. Die Datei hat 7 KB: drei Kopfzeilen, dann die letzten 25 Stunden.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from typing import Optional

from ..modell import WIEN, DatenFehler, Himmel
from ..wettercodes import BEDECKT, HEITER, SONNIG, STARK_BEWOELKT, TEILWEISE_BEWOELKT
from .abruf import hole

DATEI = "himmel.csv"
URL = "https://opendata.dwd.de/weather/weather_reports/poi/11035-BEOB.csv"

_KOPFZEILEN = 3
_BEWOELKUNG = "cloud_cover_total"
_FEHLT = "---"

# Bis zu so viel Prozent, wie bei den Symbolen der GeoSphere. Nur 90 % zählen hier noch als „Stark bewölkt“: Gemeldet wird
# in Achteln, und 90 % heißt „fast bedeckt, aber mit Lücken“
_STUFEN = ((10, SONNIG), (30, HEITER), (60, TEILWEISE_BEWOELKT), (90, STARK_BEWOELKT))


def lade() -> bytes:
    # Weniger Versuche als sonst: Die Seiten gibt es auch ohne sie, der nächste Lauf holt sie neu
    return hole("Wolkenbeobachtung", URL, {}, lambda antwort: antwort.content, versuche=2, pause=2.0)


def _stufe(prozent: float) -> int:
    return next((code for grenze, code in _STUFEN if prozent <= grenze), BEDECKT)


def einlesen(inhalt: bytes) -> Optional[Himmel]:
    """Die jüngste Meldung; None, wenn in keiner der letzten Stunden eine Bewölkung steht."""
    zeilen = list(csv.reader(inhalt.decode("utf-8", "replace").splitlines(), delimiter=";"))
    if not zeilen or _BEWOELKUNG not in zeilen[0]:
        raise DatenFehler(f"Spalte fehlt (himmel.{_BEWOELKUNG})")
    spalte = zeilen[0].index(_BEWOELKUNG)
    gemeldet = []
    for z in zeilen[_KOPFZEILEN:]:
        if len(z) <= spalte or z[spalte] == _FEHLT:
            continue
        try:
            zeit = datetime.strptime(f"{z[0]} {z[1]}", "%d.%m.%y %H:%M").replace(tzinfo=timezone.utc)
            prozent = float(z[spalte].replace(",", "."))
        except ValueError:
            raise DatenFehler("Meldung nicht lesbar (himmel)") from None
        if prozent >= 0:
            gemeldet.append(Himmel(zeit.astimezone(WIEN), _stufe(prozent)))
    return max(gemeldet, key=lambda h: h.zeit.timestamp(), default=None)
