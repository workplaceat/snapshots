"""
Ablage → Anzeige: stimmt Messwert, Nowcast und Vorhersage aufeinander ab, damit sie ohne Sprung ineinander übergehen
(Wunsch des Nutzers, 29.12.2026). Die Ablage und das Archiv behalten die Werte, wie sie von den Quellen kamen.

Temperatur: Liegt die Messung neben der Vorhersage, gilt der Unterschied weiter und klingt mit der Zeit ab. So beginnt der
Verlauf beim gemessenen Wert, gleich von welcher Quelle die Vorhersage kommt, und endet nach einem Tag bei ihr. Der Nowcast
zählt hier nicht: Am 29.12.2026 nachgemessen, machte er jede Vorhersage schlechter.

Niederschlag: die Menge vom Nowcast, soweit er reicht. Er hat kein Wettersymbol; widerspricht ihm das der Vorhersage, wird
es angepasst (wettercodes.zur_menge()). Nur ein Gewitter bleibt samt Menge stehen: Neue sieht der Nowcast nicht kommen.

Woher die Zahlen kommen, steht in CLAUDE.md, Abschnitt „Wetterseiten“.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Optional

from . import wettercodes
from .modell import Messung, Stunde

ABKLINGEN = 0.85  # so viel von einem Unterschied zur Vorhersage ist eine Stunde später noch übrig

_STUNDE = timedelta(hours=1)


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
    return tuple(replace(s, temperatur=s.temperatur + unterschied * ABKLINGEN ** ((s.zeit - messung.zeit) / _STUNDE))
                 if s.zeit > messung.zeit else s for s in stunden)


def _niederschlag(s: Stunde, nowcast: Optional[Stunde]) -> Stunde:
    menge = nowcast.niederschlag if nowcast else None
    if menge is None or (s.code in wettercodes.GEWITTER and not wettercodes.ist_nass(menge)):
        return s
    return replace(s, niederschlag=menge, code=wettercodes.zur_menge(s.code, menge, s.temperatur))


def abstimmen(stunden: tuple[Stunde, ...], nowcast: tuple[Stunde, ...],
              messung: Optional[Messung]) -> tuple[Stunde, ...]:
    """Die Stunden für die Seiten. Nowcast und Messung dürfen fehlen; ohne beide bleibt die Vorhersage, wie sie ist."""
    bald = {n.zeit.timestamp(): n for n in nowcast}  # Sekunden: So bleiben bei der Zeitumstellung beide Stunden getrennt
    if messung:
        stunden = _temperatur_ab_messwert(stunden, messung)
    return tuple(_niederschlag(s, bald.get(s.zeit.timestamp())) for s in stunden)
