"""
Messwerte der GeoSphere Austria: Stationsnetz TAWES, 10-Minuten-Werte von Wien Innere Stadt (11034), Ersatz Hohe Warte
(11035), falls dort Werte fehlen.

Die Messreihe ist dieselbe Station rückwirkend, nur für den Vergleich der Quellen (vergleiche_wetter.py). Sie kommt aus dem
Klimadatensatz: Er reicht bis 1994 zurück (TAWES nur drei Monate), und falsche Regenmengen sind dort schon ausgebessert.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from .. import modell
from ..modell import DatenFehler, Messung
from . import datahub
from .datahub import werte, zeitreihen

# Am Hauptbahnhof gibt es keine Station; Innere Stadt ist die nächste (etwa 1,6 km)
STATIONEN = ("11034", "11035")  # Wien Innere Stadt, Wien Hohe Warte

DATEI = "messung.json"

WERTE = ("TL", "RF", "FF", "FFX")  # Temperatur, Feuchte, Wind, Böen
# Was gerade zu sehen ist (himmel.py), je zehn Minuten: Niederschlag (mm), Regenmelder (Minuten), Sonnenschein (Sekunden), und
# wie viel Sonnenstrahlung ankommt (W/m², uv.py)
SICHTBAR = ("RR", "RRM", "SO", "GLOW")

KLIMASTATION = "5925"  # Wien Innere Stadt
REIHE = ("tl", "rr", "ff", "cglo", "rf")  # Temperatur, Niederschlag, Wind, Sonnenstrahlung, Feuchte
JE_ANFRAGE = timedelta(days=365)  # die API gibt höchstens eine Million Werte auf einmal her


def lade() -> dict:
    return datahub.lade("GeoSphere-Messwerte", "station/current/tawes-v1-10min", WERTE + SICHTBAR,
                        {"station_ids": ",".join(STATIONEN)})


def _sichtbar(feature: dict, parameter: str, anzahl: int, pruefen=modell.zahl) -> Optional[float]:
    """Fehlt so ein Wert, gilt für das Symbol die Vorhersage: kein Grund, auf die übrigen Messwerte zu verzichten."""
    try:
        return pruefen(werte(feature, parameter, anzahl, "messung")[-1], f"messung.{parameter}")
    except DatenFehler:
        return None


def einlesen(daten: dict) -> Optional[Messung]:
    """Erste Station mit gültiger Temperatur, in der Reihenfolge von STATIONEN; sonst None."""
    zeiten, features = zeitreihen(daten, "messung")
    zeit = modell.zeitpunkt(zeiten[-1], "messung.timestamps")
    nach_station = {str(f.get("properties", {}).get("station")): f for f in features if isinstance(f, dict)}
    for station in STATIONEN:
        f = nach_station.get(station)
        if f is None:
            continue
        temp = modell.temperatur(werte(f, "TL", len(zeiten), "messung")[-1], "messung.TL", pflicht=False)
        if temp is None:
            continue
        return Messung(
            zeit=zeit,
            temperatur=temp,
            feuchte=modell.zahl(werte(f, "RF", len(zeiten), "messung")[-1], "messung.RF"),
            wind=modell.wind(werte(f, "FF", len(zeiten), "messung")[-1], "messung.FF"),
            boeen=modell.wind(werte(f, "FFX", len(zeiten), "messung")[-1], "messung.FFX"),
            niederschlag=_sichtbar(f, "RR", len(zeiten), modell.menge),
            regenzeit=_sichtbar(f, "RRM", len(zeiten)),
            sonne=None if (s := _sichtbar(f, "SO", len(zeiten))) is None else s / 600,
            strahlung=_sichtbar(f, "GLOW", len(zeiten), modell.strahlung),
        )
    return None


def lade_reihe(von: datetime, bis: datetime) -> list[dict]:
    """Die Antworten der API, je angefangenem Jahr eine."""
    von, bis = von.astimezone(timezone.utc), bis.astimezone(timezone.utc)
    antworten = []
    while von <= bis:
        ende = min(von + JE_ANFRAGE, bis)
        antworten.append(datahub.lade("GeoSphere-Messreihe", "station/historical/klima-v2-10min", REIHE, {
            "station_ids": KLIMASTATION, "start": f"{von:%Y-%m-%dT%H:%M}", "end": f"{ende:%Y-%m-%dT%H:%M}"}))
        von = ende + timedelta(minutes=1)
    return antworten


def reihe_einlesen(antworten: list[dict]) -> dict[str, dict[datetime, float]]:
    """
    Gemessene Werte zur vollen Stunde je Größe (wie in archiv.py); Niederschlag: Summe der Stunde davor, Strahlung: ihr Mittel,
    nur bei Tag.
    """
    nach_zeit = {}
    for daten in antworten:
        zeiten, features = zeitreihen(daten, "messreihe")
        spalten = [werte(features[0], p, len(zeiten), "messreihe") for p in REIHE]
        for z, *gemessen in zip(zeiten, *spalten):
            nach_zeit[modell.zeitpunkt(z, "messreihe.timestamps").timestamp()] = gemessen
    reihen: dict[str, dict[datetime, float]] = {g: {} for g in ("temperatur", "niederschlag", "wind", "strahlung", "feuchte")}
    for z, (t, _, w, _, feuchte) in nach_zeit.items():
        if z % 3600:
            continue
        stunde = datetime.fromtimestamp(z, timezone.utc)
        if t is not None:
            reihen["temperatur"][stunde] = t
        if w is not None:
            reihen["wind"][stunde] = w * 3.6
        if feuchte is not None:
            reihen["feuchte"][stunde] = feuchte
        davor = [nach_zeit.get(z - 600 * i, (None,) * len(REIHE)) for i in range(6)]
        mengen, strahlung = [x[1] for x in davor], [x[3] for x in davor]
        if None not in mengen:
            reihen["niederschlag"][stunde] = round(sum(mengen), 1)
        if None not in strahlung and any(strahlung):
            reihen["strahlung"][stunde] = sum(strahlung) / 6
    return reihen
