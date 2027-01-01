"""
UV-Index für „Jetzt“ und die nächsten Stunden (Wunsch des Nutzers, 1.1.2027).

MET Norway nennt ihn nur für wolkenlosen Himmel. Wie viel die Wolken davon durchlassen, sagt die Sonnenstrahlung am Boden: für
„Jetzt“ die gemessene, für die Stunden das Mittel von GeoSphere und Deutschem Wetterdienst (modell.GEMITTELT). Wie bei Temperatur
und Wind beginnt der Verlauf bei der Messung, und der Unterschied zur Vorhersage klingt ab.

UV-Strahlung halten die Wolken weniger zurück als das übrige Sonnenlicht. Wie viel weniger, steht in Staiger u. a. 2008
(https://acp.copernicus.org/articles/8/2493/2008/, Gleichungen 2 und 4); danach rechnet auch der Deutsche Wetterdienst seinen
UV-Index. Ihn selbst gibt es dort offen nur als Höchstwert des Tages und als Raster. Woher die übrigen Zahlen kommen, steht in
docs/wetter-auswertungen.md.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Optional

from . import modell, sonne
from .modell import Messung, Stunde
from .zeitrechnung import ist_nach, plus, vergangen

ABKLINGEN = 0.5  # so viel vom Unterschied zwischen gemessener und vorhergesagter Durchlässigkeit gilt eine Stunde später noch

# Sonnenstrahlung bei wolkenlosem Himmel, an der Station Innere Stadt bestimmt: KLAR (W/m²) * Sinus der Sonnenhöhe ** STEILHEIT
KLAR = 1054.0
STEILHEIT = 1.04
# Darunter (W/m²) steht die Sonne so tief, dass das Verhältnis von Strahlung zu klarem Himmel nichts mehr sagt
MIN_KLAR = 15.0
# Zwischen hellen Wolken kommt mehr Strahlung an als bei klarem Himmel, aber nie viel mehr
MAX_ANTEIL = 1.2
# Mit weniger steht „0“ auf der Seite, gleich wie bewölkt es ist
KAUM = 0.5

_STUNDE = timedelta(hours=1)
_ZEHN_MINUTEN = timedelta(minutes=10)


def _sinus(zeit: datetime) -> float:
    return max(0.0, math.sin(math.radians(sonne.hoehe(zeit))))


def klare_strahlung(zeit: datetime) -> float:
    """Sonnenstrahlung (W/m²) auf ebenem Boden, wenn keine Wolke am Himmel ist. Anfang Jänner ist die Sonne am nächsten."""
    abstand = 1 + 0.033 * math.cos(2 * math.pi * zeit.timetuple().tm_yday / 365.25)
    return KLAR * abstand * _sinus(zeit) ** STEILHEIT


def _anteil(strahlung: Optional[float], bis: datetime, dauer: timedelta) -> Optional[float]:
    """Mittlere Strahlung der Zeit bis `bis` im Verhältnis zu klarem Himmel. None: unbekannt, oder die Sonne steht zu tief."""
    if strahlung is None:
        return None
    klar = sum(klare_strahlung(plus(bis, -dauer * (i + 0.5) / 6)) for i in range(6)) / 6
    return min(strahlung / klar, MAX_ANTEIL) if klar >= MIN_KLAR else None


def durchlass(anteil: float, zeit: datetime) -> float:
    """Anteil der UV-Strahlung, der durch die Wolken kommt. anteil: derselbe für die gesamte Sonnenstrahlung."""
    hoch = _sinus(zeit)
    kruemmung = 7.02199 - 12.73738 * hoch + 5.72619 * hoch * hoch
    return (1 - (1 + kruemmung * anteil) ** -0.27) / (1 - (1 + kruemmung) ** -0.27)


def _vorhersage(s: Stunde, danach: Optional[Stunde], klar: Optional[float]) -> Optional[float]:
    """Der UV-Index gilt zur vollen Stunde, die Strahlung ist das Mittel der Stunde davor: Die danach zählt also genauso."""
    if sonne.hoehe(s.zeit) <= 0:
        return 0.0
    if klar is None or klar < KAUM:
        return klar
    anteile = [a for x in (s, danach) if x and (a := _anteil(x.strahlung, x.zeit, _STUNDE)) is not None]
    return klar * durchlass(sum(anteile) / len(anteile), s.zeit) if anteile else None


def _gemessener_durchlass(messung: Optional[Messung]) -> Optional[float]:
    if messung is None or not sonne.steht_hoch(messung.zeit):
        return None
    anteil = _anteil(messung.strahlung, messung.zeit, _ZEHN_MINUTEN)
    return None if anteil is None else durchlass(anteil, messung.zeit)


def mit_uv(stunden: tuple[Stunde, ...], wolkenlos: tuple[Stunde, ...], messung: Optional[Messung]) -> tuple[Stunde, ...]:
    """
    Die Stunden mit UV-Index; None, wo sich bei Tag nichts sagen lässt. Die Strahlung steckt danach darin.
    wolkenlos: die Stunden von MET Norway (uv_klar).
    """
    klar = {s.zeit.timestamp(): s.uv_klar for s in wolkenlos}
    nach_zeit = {s.zeit.timestamp(): s for s in stunden}
    neue = tuple(replace(s, uv=_vorhersage(s, nach_zeit.get(s.zeit.timestamp() + 3600), klar.get(s.zeit.timestamp())),
                         strahlung=None) for s in stunden)

    gemessen = _gemessener_durchlass(messung)
    if messung is None or gemessen is None:
        return neue
    klar_jetzt, erwartet = (modell.wert_um(w, messung.zeit, g) for w, g in ((wolkenlos, "uv_klar"), (neue, "uv")))
    if not klar_jetzt or erwartet is None:
        return neue
    unterschied = gemessen - erwartet / klar_jetzt

    def ab_messung(s: Stunde) -> Stunde:
        k = klar.get(s.zeit.timestamp())
        if s.uv is None or k is None or not ist_nach(s.zeit, messung.zeit):
            return s
        uebrig = unterschied * ABKLINGEN ** (vergangen(messung.zeit, s.zeit) / _STUNDE)
        return replace(s, uv=min(max(0.0, s.uv + k * uebrig), k * MAX_ANTEIL))

    return tuple(ab_messung(s) for s in neue)


def jetzt(wolkenlos: tuple[Stunde, ...], messung: Optional[Messung]) -> Optional[float]:
    """Der UV-Index zur Messung. None: Dafür fehlt etwas, dann gilt der vorhergesagte."""
    if messung is None:
        return None
    if sonne.hoehe(messung.zeit) <= 0:
        return 0.0
    klar, gemessen = modell.wert_um(wolkenlos, messung.zeit, "uv_klar"), _gemessener_durchlass(messung)
    if klar is None or klar < KAUM:
        return klar
    return None if gemessen is None else klar * gemessen
