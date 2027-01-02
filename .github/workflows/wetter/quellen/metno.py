"""
MET Norway Locationforecast 2.0 (https://api.met.no), Lizenz CC BY 4.0.

Liefert die Tage, die das GeoSphere-Modell nicht mehr abdeckt (bis etwa 9 Tage).
Verwendet werden die 6-Stunden-Blöcke ab 00/06/12/18 UTC mit Symbol, Höchst-/Tiefstwert
und Niederschlag (einlesen()). Bleibt es bei Tag trocken, zählt statt des Symbols, wie viel Sonne die Wolken durchlassen
(_sonnenschein()).

Dazu stündliche Werte für die ersten rund 2,5 Tage (stunden_einlesen()): eine der drei Stimmen bei Regen und Bewölkung und
die zweite Reserve, wenn weder die GeoSphere noch der Deutsche Wetterdienst antwortet (siehe auswahl.py). Außerhalb
Nordeuropas stammen sie vom globalen Modell des ECMWF (rund 9 km), Böen gibt es dort nicht. Nur von hier kommt der UV-Index, und
zwar der bei wolkenlosem Himmel (uv.py). Am 1.1.2027 an 18 Orten der Welt verglichen, ist es der von Copernicus (CAMS).

Bedingungen (https://api.met.no/doc/TermsOfService): aussagekräftiger User-Agent (siehe abruf.py), höchstens
20 Anfragen/s (ein Lauf braucht eine), und dieselbe Vorhersage erst wieder abrufen, wenn die Zeit in der Kopfzeile
`Expires` vorbei ist. Das sind bis zu gut 30 Minuten, manchmal also mehr als zwischen zwei Läufen: Der Stand trägt die
Zeit deshalb als `gueltig_bis` mit, und so lange fragt sammeln.py nicht.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Optional

import requests

from .. import modell, sonne
from ..modell import Block, DatenFehler, Stand, Stunde, Tag
from ..ort import BREITE, HOEHE, LAENGE
from ..wettercodes import BEDECKT, nach_sonne, staerke
from ..zeitrechnung import ist_nach, plus
from .abruf import hole, json_objekt

DATEI = "metno.json"
URL = "https://api.met.no/weatherapi/locationforecast/2.0/complete"

ABLAUF = "expires"  # unter diesem Namen steht die Kopfzeile `Expires` in den Rohdaten
# Länger gilt keine Vorhersage: Eine falsche Angabe hielte sonst die Tage der Woche an
MAX_GUELTIG = timedelta(hours=3)

# So viel von der Sonne verdecken hohe Wolken, wenn sie senkrecht darüber steht. Je tiefer sie steht, desto länger ist der
# Weg durch die Wolken; ab etwa 12° abwärts verdecken sie die Sonne ganz.
HOHE_WOLKEN = 0.2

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


def _aus_antwort(antwort: requests.Response) -> dict:
    return {**json_objekt(antwort), ABLAUF: antwort.headers.get("Expires")}


def lade() -> dict:
    return hole("MET-Norway-Vorhersage", URL, {
        "lat": str(BREITE), "lon": str(LAENGE), "altitude": str(HOEHE),
    }, _aus_antwort)


def _gueltig_bis(ablauf: Optional[str], jetzt: datetime) -> Optional[datetime]:
    """Ohne brauchbare Angabe None: Dann ruft der nächste Lauf wieder ab."""
    try:
        zeit = parsedate_to_datetime(ablauf).astimezone(modell.WIEN)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None
    return min(zeit, plus(jetzt, MAX_GUELTIG), key=datetime.timestamp) if ist_nach(zeit, jetzt) else None


def stand(antwort: dict, jetzt: datetime) -> Stand:
    neu = Stand(jetzt, stunden_einlesen(antwort), einlesen(antwort), _gueltig_bis(antwort.get(ABLAUF), jetzt))
    modell.nicht_veraltet((antwort["properties"].get("meta") or {}).get("updated_at"), jetzt, "metno.updated_at")
    return neu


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


def _wolken(eintrag: dict) -> dict:
    return ((eintrag.get("data") or {}).get("instant") or {}).get("details") or {}


def _sonnenschein(wolken: dict, zeit: datetime) -> Optional[float]:
    """
    Der Anteil der Zeit, in dem die Sonne scheint (0 bis 1), geschätzt aus tiefen, mittelhohen und hohen Wolken: Einen
    Sonnenschein nennt MET Norway nicht. zeit: für welchen Sonnenstand. None: Die Angaben fehlen oder sind unbrauchbar.
    """
    try:
        tief, mittel, hoch = (modell.zahl(wolken.get(f"cloud_area_fraction_{s}"), "metno.cloud_area_fraction")
                              for s in ("low", "medium", "high"))
    except DatenFehler:
        return None
    if tief is None or mittel is None or hoch is None:
        return None
    verdeckt = HOHE_WOLKEN / max(HOHE_WOLKEN, math.sin(math.radians(sonne.hoehe(zeit))))
    return (1 - tief / 100) * (1 - mittel / 100) * (1 - verdeckt * hoch / 100)


def _nach_sonnenschein(block: Block, wolken: dict[float, dict]) -> Block:
    """Trockene Blöcke bei Tag: Stufe der Bewölkung nach dem Sonnenschein am Anfang und am Ende. wolken: je Zeitpunkt."""
    if not block.ist_tag or block.code > BEDECKT:
        return block
    beginn = block.beginn.timestamp()
    anteile = [s for z in (beginn, beginn + 6 * 3600)
               if (s := _sonnenschein(wolken.get(z, {}), block.mitte)) is not None]
    return replace(block, code=nach_sonne(sum(anteile) / len(anteile))) if anteile else block


def stunden_einlesen(daten: dict) -> tuple[Stunde, ...]:
    """
    Die stündlichen Werte. MET nennt Symbol und Niederschlag für die Stunde ab `time`, die Seiten zeigen sie wie
    die GeoSphere für die Stunde bis zur genannten Uhrzeit: Beides kommt deshalb aus dem Eintrag davor. Die erste
    Stunde hat keinen; dort gilt das Symbol der Stunde danach, die Menge bleibt offen.
    """
    stunden = []
    davor: tuple[float, int, Optional[float]] | None = None  # (Ende der Stunde als timestamp, Code, Menge)
    for eintrag in _reihe(daten):
        if not isinstance(eintrag, dict):
            continue
        d = eintrag.get("data") or {}
        eine = d.get("next_1_hours")
        if not isinstance(eine, dict):
            continue  # ab hier nur noch 6-Stunden-Blöcke
        zeit = modell.zeitpunkt(eintrag.get("time"), "metno.time")
        code = symbolcode((eine.get("summary") or {}).get("symbol_code", ""))
        menge = modell.menge((eine.get("details") or {}).get("precipitation_amount"), "metno.precipitation_amount")
        werte = _wolken(eintrag)
        code_bis, menge_bis = davor[1:] if davor and davor[0] == zeit.timestamp() else (code, None)
        stunden.append(Stunde(
            zeit=zeit,
            temperatur=modell.temperatur(werte.get("air_temperature"), "metno.air_temperature"),  # type: ignore[arg-type]
            code=code_bis,
            ist_tag=sonne.ist_tag(zeit),
            niederschlag=menge_bis,
            wind=modell.wind(werte.get("wind_speed"), "metno.wind_speed"),
            boeen=modell.wind(werte.get("wind_speed_of_gust"), "metno.wind_speed_of_gust"),
            sonne=_sonnenschein(werte, plus(zeit, -timedelta(minutes=30))) if sonne.ist_tag(zeit) else None,
            uv_klar=modell.uv_index(werte.get("ultraviolet_index_clear_sky"), "metno.ultraviolet_index_clear_sky"),
            feuchte=modell.feuchte(werte.get("relative_humidity"), "metno.relative_humidity"),
        ))
        davor = (zeit.timestamp() + 3600, code, menge)
    return tuple(stunden)


def einlesen(daten: dict) -> tuple[Tag, ...]:
    """
    Tage (Wiener Datum) aus den 6-Stunden-Blöcken; nur Tage mit mindestens drei Blöcken.

    Ein Regensymbol gibt es erst ab etwa 0,5 mm in sechs Stunden. Was ein Block ohne nennt, zählt nicht: Neben den Wolken
    stünde sonst eine Menge.
    """
    bloecke: dict[date, list[tuple[Block, float, float, float]]] = {}
    eintraege = [(modell.zeitpunkt(e.get("time"), "metno.time"), e) for e in _reihe(daten) if isinstance(e, dict)]
    wolken = {zeit.timestamp(): _wolken(e) for zeit, e in eintraege}
    for beginn, eintrag in eintraege:
        utc = beginn.astimezone(modell.ZoneInfo("UTC"))
        sechs = (eintrag.get("data") or {}).get("next_6_hours")
        if utc.hour % 6 or utc.minute or not isinstance(sechs, dict):
            continue
        d = sechs.get("details") or {}
        code = symbolcode((sechs.get("summary") or {}).get("symbol_code", ""))
        hoch = modell.temperatur(d.get("air_temperature_max"), "metno.air_temperature_max")
        tief = modell.temperatur(d.get("air_temperature_min"), "metno.air_temperature_min")
        menge = modell.menge(d.get("precipitation_amount"), "metno.precipitation_amount") or 0.0
        block = _nach_sonnenschein(Block(beginn, code), wolken)  # zählt zum Tag seiner Mitte (Wiener Zeit)
        bloecke.setdefault(block.mitte.date(), []).append(
            (block, hoch, tief, menge if staerke(code) else 0.0))  # type: ignore[arg-type]

    tage = []
    for datum in sorted(bloecke):
        b = bloecke[datum]
        if len(b) < 3:
            continue
        tage.append(Tag(
            datum=datum,
            code=modell.code_aus_bloecken(x[0] for x in b),  # type: ignore[arg-type]
            max=max(x[1] for x in b),
            min=min(x[2] for x in b),
            niederschlag=round(sum(x[3] for x in b), 1),
            quelle=modell.METNO,
            bloecke=tuple(x[0] for x in b),
        ))
    return tuple(tage)
