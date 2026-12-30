"""
Ablage → Anzeige: stimmt Messwert, Nowcast und Vorhersage aufeinander ab, damit sie ohne Sprung ineinander übergehen
(Wunsch des Nutzers, 29.12.2026). Die Ablage und das Archiv behalten die Werte, wie sie von den Quellen kamen.

Temperatur: Liegt die Messung neben der Vorhersage, gilt der Unterschied weiter und klingt mit der Zeit ab. So beginnt der
Verlauf beim gemessenen Wert, gleich von welcher Quelle die Vorhersage kommt, und endet nach einem Tag bei ihr. Der Nowcast
zählt hier nicht: Am 29.12.2026 nachgemessen, machte er jede Vorhersage schlechter.

Kommt die Temperatur von einer anderen Quelle als die übrige Vorhersage (auswahl.py), ersetzt mit_temperatur() sie vorher.
Erst wenn sie feststeht, entscheidet abstimmen(), ob es für Schnee zu warm ist (wettercodes.zur_temperatur()).

Niederschlag: die Menge vom Nowcast, soweit er reicht. Er hat kein Wettersymbol; widerspricht ihm das der Vorhersage, wird
es angepasst (wettercodes.zur_menge()). Nur ein Gewitter bleibt samt Menge stehen: Neue sieht der Nowcast nicht kommen.

Woher die Zahlen kommen, steht in CLAUDE.md, Abschnitt „Wetterseiten“.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Optional

from . import wettercodes
from .modell import Messung, Stunde, Tag

ABKLINGEN = 0.85  # so viel von einem Unterschied zur Vorhersage ist eine Stunde später noch übrig

_STUNDE = timedelta(hours=1)
_GANZER_TAG = 23  # Stunden; so viele hat der kürzeste Tag (Beginn der Sommerzeit)


def mit_temperatur(stunden: tuple[Stunde, ...], tage: tuple[Tag, ...], andere: tuple[Stunde, ...], jetzt: datetime
                   ) -> Optional[tuple[tuple[Stunde, ...], tuple[Tag, ...]]]:
    """
    Stunden und Tage mit der Temperatur einer anderen Quelle. Fehlt ihr eine der kommenden Stunden, None: Mitten im
    Verlauf die Quelle zu wechseln, gäbe einen Sprung. Tage, die sie nicht ganz abdeckt, bleiben, wie sie sind.
    """
    werte = {s.zeit.timestamp(): s.temperatur for s in andere}
    if any(s.zeit > jetzt and s.zeit.timestamp() not in werte for s in stunden):
        return None
    neue = tuple(replace(s, temperatur=t) for s in stunden if (t := werte.get(s.zeit.timestamp())) is not None)
    je_tag: dict[date, list[float]] = {}
    for s in andere:
        je_tag.setdefault(s.zeit.date(), []).append(s.temperatur)
    return neue, tuple(
        replace(t, max=max(w), min=min(w), code=wettercodes.zur_temperatur(t.code, min(w)))
        if len(w := je_tag.get(t.datum, [])) >= _GANZER_TAG else t for t in tage)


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
    """Bis zur Messung gilt der Unterschied ganz (die Stunde davor liefert das Symbol zum Messwert), danach klingt er ab."""
    erwartet = _temperatur_um(stunden, messung.zeit)
    if erwartet is None:
        return stunden
    unterschied = messung.temperatur - erwartet
    return tuple(replace(s, temperatur=s.temperatur
                         + unterschied * ABKLINGEN ** max(0.0, (s.zeit - messung.zeit) / _STUNDE)) for s in stunden)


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
    stunden = tuple(_niederschlag(s, bald.get(s.zeit.timestamp())) for s in stunden)
    return tuple(replace(s, code=wettercodes.zur_temperatur(s.code, s.temperatur)) for s in stunden)
