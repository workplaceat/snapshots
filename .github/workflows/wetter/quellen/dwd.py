"""
Deutscher Wetterdienst, Open Data (https://opendata.dwd.de), Lizenz CC BY 4.0: die Temperatur, eine der drei Stimmen bei
Regen und Bewölkung und die erste Reserve, wenn die GeoSphere-Vorhersage ausfällt (siehe auswahl.py).

Verwendet wird MOSMIX_L, die Stationsvorhersage des DWD: stündlich, zehn Tage voraus, alle sechs Stunden neu. Sie
verbindet die Modelle ICON (DWD) und IFS (ECMWF) und ist an den Messwerten der Station geeicht. Unsere
Messstation Wien Innere Stadt (11034) ist dabei. Ein Lauf braucht einen Abruf (etwa 17 KB, gezippte KML-Datei).

Neben der Temperatur zu jeder vollen Stunde nennt sie um 6 und um 18 Uhr UTC den Höchst- und den Tiefstwert der zwölf Stunden
davor. Am wärmsten ist es meist zwischen zwei vollen Stunden: Ohne diese Angabe stünde der Höchstwert eines Tages im Mittel
0,8 °C zu tief auf den Seiten, im Juli 1,2 (_abstand()).

Den Regen je Stunde (RR1c) nennt sie nur für die nächsten Tage brauchbar: Weiter voraus steht dort meist 0, auch wenn sie für
den ganzen Tag Regen ansagt (RRdc). Die Tage nach übermorgen kommen deshalb nie von hier (modell.TAGE_AUS_STUNDEN), außer
MET Norway fehlt.

Bewusst nicht ICON-D2, das feinste Modell des DWD: Es liegt nur als Raster für das ganze Gebiet vor (GRIB2, je Größe und
Stunde eine Datei), und im Winter brächte es kaum etwas (docs/wetter-auswertungen.md).
"""

from __future__ import annotations

import io
import math
import zipfile
import zlib
from datetime import datetime
from typing import Optional
from xml.etree import ElementTree

import requests

from .. import modell, sonne
from ..modell import DatenFehler, Stand, Stunde
from .abruf import hole

DATEI = "dwd.kml"
STATION = "11034"  # Wien Innere Stadt, wie die Messwerte (station.STATIONEN)
URL = ("https://opendata.dwd.de/weather/local_forecasts/mos/MOSMIX_L/single_stations/"
       f"{STATION}/kml/MOSMIX_L_LATEST_{STATION}.kmz")

# Entpackt sind es etwa 350 KB; mehr als das hier wird nicht gelesen
MAX_BYTES = 5_000_000

_DWD = "{https://opendata.dwd.de/weather/lib/pointforecast_dwd_extension_V1_0.xsd}"
_NULLPUNKT = 273.15  # Temperaturen kommen in Kelvin
_ZEITRAUM = 12  # Stunden, für die Höchst- und Tiefstwert gelten
_MAX_ABSTAND = 8.0  # °C: Weiter liegen sie nie neben den vollen Stunden (Ende Dezember 2026 an 140 Orten höchstens 5)

# Wetterschlüssel `ww` (WMO-Tabelle 4677, der DWD verwendet nur diese) → GeoSphere-Symbolcode (wettercodes.py).
# 0 bis 3 ist beim DWD die Bewölkung in vier Stufen; Stufe 3 teilt wettercode() noch in „stark bewölkt“ und „bedeckt“.
# Für gefrierenden Regen (56, 57, 66, 67) hat die GeoSphere keinen eigenen Code: Er erscheint als Regen.
WETTER = {
    0: 1, 1: 2, 2: 3,
    45: 6, 49: 6,                          # Nebel, Nebel mit Reif
    51: 8, 53: 8, 55: 9, 56: 8, 57: 9,     # Sprühregen, gefrierender Sprühregen
    61: 8, 63: 9, 65: 10, 66: 8, 67: 9,    # Regen, gefrierender Regen
    68: 11, 69: 12,                        # Schneeregen
    71: 14, 73: 15, 75: 16,                # Schnee
    80: 17, 81: 18, 82: 19,                # Regenschauer
    83: 20, 84: 21,                        # Schneeregenschauer
    85: 23, 86: 24,                        # Schneeschauer
    95: 26,                                # Gewitter
}
BEWOELKT = 3
BEDECKT_AB = 93.75  # % Gesamtbewölkung, gerundet acht Achtel


def entpacken(kmz: bytes) -> bytes:
    """Die eine KML-Datei aus der KMZ-Datei (ein Zip-Archiv)."""
    try:
        with zipfile.ZipFile(io.BytesIO(kmz)) as archiv:
            dateien = [i for i in archiv.infolist() if i.filename.lower().endswith(".kml")]
            if len(dateien) != 1 or dateien[0].file_size > MAX_BYTES:
                raise ValueError("unerwarteter Inhalt")
            return archiv.read(dateien[0])
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError, OSError):  # auch beschädigt
        raise ValueError("kein lesbares Archiv") from None


def _aus_antwort(antwort: requests.Response) -> bytes:
    return entpacken(antwort.content)


def lade() -> bytes:
    return hole("DWD-Vorhersage", URL, {}, _aus_antwort, versuche=2)


def stand(antwort: bytes, jetzt: datetime) -> Stand:
    return Stand(jetzt, einlesen(antwort, jetzt))


def wettercode(ww: float, bewoelkung: Optional[float]) -> int:
    if ww == BEWOELKT:
        return 5 if bewoelkung is None or bewoelkung >= BEDECKT_AB else 4
    if ww not in WETTER:
        raise DatenFehler("Unbekannter Wetterschlüssel (dwd.ww)")
    return WETTER[ww]  # type: ignore[index]


def _werte(wurzel: ElementTree.Element, element: str, anzahl: int) -> list[Optional[float]]:
    """Die Zeitreihe eines Elements; „-“ steht für einen fehlenden Wert."""
    for reihe in wurzel.iter(f"{_DWD}Forecast"):
        if reihe.get(f"{_DWD}elementName") == element:
            teile = (reihe.findtext(f"{_DWD}value") or "").split()
            if len(teile) != anzahl:
                raise DatenFehler(f"Zeitreihe unvollständig (dwd.{element})")
            try:
                return [None if t == "-" else modell.zahl(float(t), f"dwd.{element}") for t in teile]
            except ValueError:
                raise DatenFehler(f"Kein Zahlenwert (dwd.{element})") from None
    raise DatenFehler(f"Element fehlt (dwd.{element})")


def _werte_oder_nichts(wurzel: ElementTree.Element, element: str, anzahl: int) -> list[Optional[float]]:
    """Für alles, was die Seiten auch ohne den DWD zeigen können: Fehlt es, ist das kein Grund, auf ihn zu verzichten."""
    try:
        return _werte(wurzel, element, anzahl)
    except DatenFehler:
        return [None] * anzahl


def _feuchte(kelvin: float, taupunkt: Optional[float]) -> Optional[float]:
    """Relative Luftfeuchtigkeit (%): Der DWD nennt nur den Taupunkt. Magnus-Formel über Wasser, Konstanten von Alduchov."""
    if taupunkt is None or taupunkt - _NULLPUNKT < modell.MIN_TEMP:
        return None
    t, td = kelvin - _NULLPUNKT, taupunkt - _NULLPUNKT
    return modell.feuchte(100 * math.exp(17.625 * (td / (243.04 + td) - t / (243.04 + t))), "dwd.Td")


def _abstand(temperatur: list[Optional[float]], extreme: list[Optional[float]], richtung: int) -> list[float]:
    """
    Je Stunde, um wie viel es in ihrer Nähe noch wärmer (richtung 1) oder kälter (-1) wird. extreme: der Höchst- oder
    Tiefstwert der letzten zwölf Stunden; er gehört zur wärmsten oder kältesten davon, bei mehreren zur letzten.

    War es eine Stunde vorher noch extremer, lag der Wert davor und nicht hier. Das gilt auch für die erste Stunde der
    Vorhersage: Am Abend steht darin noch der Höchstwert des Nachmittags.
    """
    aus = [0.0] * len(temperatur)
    for i, extrem in enumerate(extreme):
        bekannt = [k for k in range(max(0, i - _ZEITRAUM + 1), i + 1) if temperatur[k] is not None]
        if extrem is None or not bekannt:
            continue
        k = max(bekannt, key=lambda k: (richtung * temperatur[k], k))  # type: ignore[operator]
        davor, abstand = temperatur[k - 1] if k else None, richtung * (extrem - temperatur[k])  # type: ignore[operator]
        if davor is not None and richtung * (davor - temperatur[k]) <= 0 < abstand <= _MAX_ABSTAND:  # type: ignore[operator]
            aus[k] = abstand
    return aus


def einlesen(kml: bytes, jetzt: datetime) -> tuple[Stunde, ...]:
    try:
        wurzel = ElementTree.fromstring(kml)
    except ElementTree.ParseError:
        raise DatenFehler("Antwort nicht lesbar (dwd)") from None
    modell.nicht_veraltet(wurzel.findtext(f".//{_DWD}IssueTime"), jetzt, "dwd.IssueTime", pflicht=True)
    zeiten = [modell.zeitpunkt(z.text, "dwd.TimeStep") for z in wurzel.iter(f"{_DWD}TimeStep")]
    if not zeiten:
        raise DatenFehler("Antwort unvollständig (dwd.TimeStep)")

    temperatur, ww, bewoelkung, menge, wind, boeen = (
        _werte(wurzel, element, len(zeiten)) for element in ("TTT", "ww", "N", "RR1c", "FF", "FX1"))
    sonnenschein, hoechst, tiefst, regenchance, strahlung, taupunkt = (
        _werte_oder_nichts(wurzel, element, len(zeiten)) for element in ("SunD1", "TX", "TN", "R101", "Rad1h", "Td"))
    waermer, kaelter = _abstand(temperatur, hoechst, 1), _abstand(temperatur, tiefst, -1)
    stunden = []
    for i, zeit in enumerate(zeiten):
        kelvin, wetter, sonne_s, prozent = temperatur[i], ww[i], sonnenschein[i], regenchance[i]
        if kelvin is None or wetter is None:
            continue  # einzelne Lücken überspringen (in der letzten Stunde fehlt ww immer)
        stunden.append(Stunde(
            zeit=zeit,
            temperatur=modell.temperatur(round(kelvin - _NULLPUNKT, 2), "dwd.TTT"),  # type: ignore[arg-type]
            code=wettercode(wetter, bewoelkung[i]),
            ist_tag=sonne.ist_tag(zeit),
            niederschlag=modell.menge(menge[i], "dwd.RR1c"),
            wind=modell.wind(wind[i], "dwd.FF"),
            boeen=modell.wind(boeen[i], "dwd.FX1"),
            sonne=None if sonne_s is None else sonne_s / 3600,
            waermer=round(waermer[i], 2),
            kaelter=round(kaelter[i], 2),
            regenchance=None if prozent is None else prozent / 100,
            # kJ/m² in der Stunde davor
            strahlung=None if (kj := strahlung[i]) is None else modell.strahlung(kj / 3.6, "dwd.Rad1h"),
            feuchte=_feuchte(kelvin, taupunkt[i]),
        ))
    return tuple(stunden)
