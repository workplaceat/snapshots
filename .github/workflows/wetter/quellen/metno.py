"""
MET Norway Locationforecast 2.0 (https://api.met.no), Lizenz CC BY 4.0.

Liefert die Tage, die das GeoSphere-Modell nicht mehr abdeckt (bis etwa 9 Tage).
Verwendet werden die 6-Stunden-Blöcke ab 00/06/12/18 UTC mit Symbol, Höchst-/Tiefstwert
und Niederschlag. Bedingungen: aussagekräftiger User-Agent (siehe abruf.py), höchstens
20 Anfragen/s; ein Lauf braucht eine.
"""

from __future__ import annotations

from datetime import date, timedelta

from .. import modell
from ..modell import DatenFehler, Tag
from .abruf import hole_json

URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
BREITE = 48.2085
LAENGE = 16.3721
HOEHE = 177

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


def einlesen(daten: dict) -> tuple[Tag, ...]:
    """Tage (Wiener Datum) aus den 6-Stunden-Blöcken; nur Tage mit mindestens drei Blöcken."""
    try:
        reihe = daten["properties"]["timeseries"]
    except (KeyError, TypeError):
        raise DatenFehler("Antwort unvollständig (metno.timeseries)") from None
    if not isinstance(reihe, list):
        raise DatenFehler("Antwort unvollständig (metno.timeseries)")

    bloecke: dict[date, list[tuple[int, bool, float, float, float]]] = {}
    for eintrag in reihe:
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
            quelle="MET Norway",
        ))
    return tuple(tage)
