"""
MET Norway Locationforecast 2.0 (https://api.met.no), Lizenz CC BY 4.0.

Liefert die Tage, die das GeoSphere-Modell nicht mehr abdeckt (bis etwa 9 Tage).
Verwendet werden die 6-Stunden-Blöcke ab 00/06/12/18 UTC mit Symbol, Höchst-/Tiefstwert
und Niederschlag (einlesen()).

Dazu stündliche Werte für die ersten rund 2,5 Tage (stunden_einlesen()): die zweite Reserve, wenn weder
die GeoSphere noch der Deutsche Wetterdienst antwortet (siehe auswahl.py). Außerhalb Nordeuropas stammen
sie vom globalen Modell des ECMWF (rund 9 km), Böen gibt es dort nicht.

Bedingungen: aussagekräftiger User-Agent (siehe abruf.py), höchstens
20 Anfragen/s; ein Lauf braucht eine.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from .. import modell, sonne
from ..modell import DatenFehler, Stand, Stunde, Tag
from ..ort import BREITE, HOEHE, LAENGE
from .abruf import hole_json

DATEI = "metno.json"
URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"

# MET-Symbol (ohne _day/_night) → GeoSphere-Symbolcode (wettercodes.py)
SYMBOLE = {
    "clearsky": 1, "fair": 2, "partlycloudy": 3, "cloudy": 5, "fog": 6,
    "lightrain": 8, "rain": 9, "heavyrain": 10,
    "lightsleet": 11, "sleet": 12, "heavysleet": 13,
    "lightsnow": 14, "snow": 15, "heavysnow": 16,
    "lightrainshowers": 17, "rainshowers": 18, "heavyrainshowers": 19,
    "lightsleetshowers": 20, "sleetshowers": 21, "heavysleetshowers": 22,
    "lightsnowshowers": 23, "snowshowers": 24, "heavysnowshowers": 25,
}


def lade() -> dict:
    return hole_json("MET-Norway-Vorhersage", URL, {
        "lat": str(BREITE), "lon": str(LAENGE), "altitude": str(HOEHE),
    })


def stand(antwort: dict, jetzt: datetime) -> Stand:
    return Stand(jetzt, stunden_einlesen(antwort), einlesen(antwort))


def symbolcode(symbol: str) -> int:
    """z. B. "lightsleetshowers_day" → 20, "heavyrainandthunder" → 28."""
    basis = str(symbol).split("_")[0]
    if "thunder" in basis:
        stark = basis.startswith("heavy")
        if "snow" in basis:
            return 32 if stark else 31
        if "sleet" in basis:
            return 30 if stark else 29
        return 28 if stark else 26
    if basis not in SYMBOLE:
        raise DatenFehler("Unbekanntes Symbol (metno.symbol_code)")
    return SYMBOLE[basis]


def _reihe(daten: dict) -> list:
    try:
        reihe = daten["properties"]["timeseries"]
    except (KeyError, TypeError):
        raise DatenFehler("Antwort unvollständig (metno.timeseries)") from None
    if not isinstance(reihe, list):
        raise DatenFehler("Antwort unvollständig (metno.timeseries)")
    return reihe


def stunden_einlesen(daten: dict) -> tuple[Stunde, ...]:
    """
    Die stündlichen Werte. MET nennt Symbol und Niederschlag für die Stunde ab `time`, die Seiten zeigen sie wie
    die GeoSphere für die Stunde bis zur genannten Uhrzeit: Beides kommt deshalb aus dem Eintrag davor. Die erste
    Stunde hat keinen; dort gilt das Symbol der Stunde danach, die Menge bleibt offen.
    """
    stunden = []
    davor: tuple[datetime, int, Optional[float]] | None = None  # (Ende der Stunde, Code, Menge)
    for eintrag in _reihe(daten):
        if not isinstance(eintrag, dict):
            continue
        d = eintrag.get("data") or {}
        eine = d.get("next_1_hours")
        if not isinstance(eine, dict):
            continue  # ab hier nur noch 6-Stunden-Blöcke
        zeit = modell.zeitpunkt(eintrag.get("time"), "metno.time")
        code = symbolcode((eine.get("summary") or {}).get("symbol_code", ""))
        menge = modell.zahl((eine.get("details") or {}).get("precipitation_amount"), "metno.precipitation_amount")
        werte = (d.get("instant") or {}).get("details") or {}
        code_bis, menge_bis = davor[1:] if davor and davor[0] == zeit else (code, None)
        stunden.append(Stunde(
            zeit=zeit,
            temperatur=modell.temperatur(werte.get("air_temperature"), "metno.air_temperature"),  # type: ignore[arg-type]
            code=code_bis,
            ist_tag=sonne.ist_tag(zeit),
            niederschlag=menge_bis,
            wind=modell.km_h(modell.zahl(werte.get("wind_speed"), "metno.wind_speed")),
            boeen=modell.km_h(modell.zahl(werte.get("wind_speed_of_gust"), "metno.wind_speed_of_gust")),
        ))
        davor = (zeit + timedelta(hours=1), code, menge)
    return tuple(stunden)


def einlesen(daten: dict) -> tuple[Tag, ...]:
    """Tage (Wiener Datum) aus den 6-Stunden-Blöcken; nur Tage mit mindestens drei Blöcken."""
    bloecke: dict[date, list[tuple[int, bool, float, float, float]]] = {}
    for eintrag in _reihe(daten):
        if not isinstance(eintrag, dict):
            continue
        beginn = modell.zeitpunkt(eintrag.get("time"), "metno.time")
        utc = beginn.astimezone(modell.ZoneInfo("UTC"))
        sechs = (eintrag.get("data") or {}).get("next_6_hours")
        if utc.hour % 6 or utc.minute or not isinstance(sechs, dict):
            continue
        d = sechs.get("details") or {}
        code = symbolcode((sechs.get("summary") or {}).get("symbol_code", ""))
        hoch = modell.temperatur(d.get("air_temperature_max"), "metno.air_temperature_max")
        tief = modell.temperatur(d.get("air_temperature_min"), "metno.air_temperature_min")
        menge = modell.zahl(d.get("precipitation_amount"), "metno.precipitation_amount") or 0.0
        mitte = beginn + timedelta(hours=3)  # Block zählt zum Tag seiner Mitte (Wiener Zeit)
        ist_tag = 7 <= mitte.hour <= 17
        bloecke.setdefault(mitte.date(), []).append((code, ist_tag, hoch, tief, menge))  # type: ignore[arg-type]

    tage = []
    for datum in sorted(bloecke):
        b = bloecke[datum]
        if len(b) < 3:
            continue
        tage.append(Tag(
            datum=datum,
            code=modell.tagescode((c, t) for c, t, *_ in b),  # type: ignore[arg-type]
            max=max(x[2] for x in b),
            min=min(x[3] for x in b),
            niederschlag=round(sum(x[4] for x in b), 1),
            quelle=modell.METNO,
        ))
    return tuple(tage)
