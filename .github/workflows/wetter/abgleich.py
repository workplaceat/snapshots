"""
Ablage → Anzeige: stimmt Messwert, Nowcast und Vorhersage aufeinander ab, damit sie ohne Sprung ineinander übergehen
(Wunsch des Nutzers, 29.12.2026). Die Ablage und das Archiv behalten die Werte, wie sie von den Quellen kamen.

Temperatur: Was gerade eben bekannt war, zählt am Anfang viel und klingt mit der Zeit ab (rest()).
1. Der Nowcast verschiebt die Vorhersage um einen Teil des Unterschieds, nach seinem Ende um immer weniger.
2. Liegt die Messung neben diesem Verlauf, gilt auch dieser Unterschied weiter und klingt ab. So beginnt der Verlauf beim
   gemessenen Wert, gleich von welcher Quelle die Vorhersage kommt, und endet nach einem halben Tag bei ihr.

Niederschlag: die Menge vom Nowcast, soweit er reicht. Er hat kein Wettersymbol; widerspricht ihm das der Vorhersage, wird
es angepasst (wettercodes.zur_menge()). Nur ein Gewitter bleibt samt Menge stehen: Neue sieht der Nowcast nicht kommen.

Woher die Zahlen kommen, steht in CLAUDE.md, Abschnitt „Wetterseiten“.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Mapping, Optional

from . import wettercodes
from .modell import Messung, Stunde

ABKLINGEN = 0.75       # so viel von einem Unterschied zur Vorhersage ist eine Stunde später noch übrig
NOWCAST_ANTEIL = 0.25  # so viel zählt der Nowcast gegenüber der Vorhersage, bevor das Abklingen beginnt

_STUNDE = timedelta(hours=1)

Nowcast = Mapping[float, Stunde]  # Zeitpunkt (Sekunden) → Stunde; so bleiben bei der Zeitumstellung beide Stunden getrennt


def rest(seit: datetime, zeit: datetime) -> float:
    """Der Anteil, der von einem Unterschied noch übrig ist."""
    return ABKLINGEN ** max((zeit - seit) / _STUNDE, 0.0)


def _temperatur_mit_nowcast(stunden: tuple[Stunde, ...], nowcast: Nowcast, jetzt: datetime) -> tuple[Stunde, ...]:
    unterschied = 0.0
    ergebnis = []
    for s in sorted(stunden, key=lambda s: s.zeit):
        n = nowcast.get(s.zeit.timestamp())
        if n is not None:
            unterschied = n.temperatur - s.temperatur
        ergebnis.append(replace(s, temperatur=s.temperatur + NOWCAST_ANTEIL * rest(jetzt, s.zeit) * unterschied))
    return tuple(ergebnis)


def _temperatur_um(stunden: tuple[Stunde, ...], zeit: datetime) -> Optional[float]:
    """Der Verlauf zwischen den Stunden davor und danach; beginnt er erst danach, dessen erste Stunde."""
    davor = max((s for s in stunden if s.zeit <= zeit), key=lambda s: s.zeit, default=None)
    danach = min((s for s in stunden if zeit < s.zeit <= zeit + _STUNDE), key=lambda s: s.zeit, default=None)
    if davor is None or danach is None:
        eine = davor or danach
        return eine.temperatur if eine else None
    anteil = (zeit - davor.zeit) / (danach.zeit - davor.zeit)
    return davor.temperatur + anteil * (danach.temperatur - davor.temperatur)


def _temperatur_ab_messwert(stunden: tuple[Stunde, ...], messung: Messung) -> tuple[Stunde, ...]:
    erwartet = _temperatur_um(stunden, messung.zeit)
    if erwartet is None:
        return stunden
    unterschied = messung.temperatur - erwartet
    return tuple(replace(s, temperatur=s.temperatur + rest(messung.zeit, s.zeit) * unterschied)
                 if s.zeit > messung.zeit else s for s in stunden)


def _niederschlag(s: Stunde, nowcast: Optional[Stunde]) -> Stunde:
    menge = nowcast.niederschlag if nowcast else None
    if menge is None or (s.code in wettercodes.GEWITTER and not wettercodes.ist_nass(menge)):
        return s
    return replace(s, niederschlag=menge, code=wettercodes.zur_menge(s.code, menge, s.temperatur))


def abstimmen(stunden: tuple[Stunde, ...], nowcast: tuple[Stunde, ...], messung: Optional[Messung],
              jetzt: datetime) -> tuple[Stunde, ...]:
    """Die Stunden für die Seiten. Nowcast und Messung dürfen fehlen; ohne beide bleibt die Vorhersage, wie sie ist."""
    bald = {n.zeit.timestamp(): n for n in nowcast}
    stunden = _temperatur_mit_nowcast(stunden, bald, jetzt)
    if messung:
        stunden = _temperatur_ab_messwert(stunden, messung)
    return tuple(_niederschlag(s, bald.get(s.zeit.timestamp())) for s in stunden)
