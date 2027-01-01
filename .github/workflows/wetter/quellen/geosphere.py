"""
Vorhersage der GeoSphere Austria: Modell nwp-v2-1h-1km (C-LAEF, 1 km, stündlich, etwa 61 h ab Modelllauf) mit eigenem
Wettersymbol `sy` (Codes 1–32, siehe wettercodes.py).
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from .. import modell, sonne
from ..modell import DatenFehler, Stand, Stunde
from ..ort import BREITE, LAENGE
from . import datahub
from .datahub import werte, zeitreihen

DATEI = "vorhersage.json"
WERTE = ("2t", "sy", "tp", "10u", "10v", "10fg")
# Ohne sie taugt die Vorhersage trotzdem (_nebenbei())
SONNENSCHEIN = "sund"  # Sekunden in der Stunde davor
STRAHLUNG = "ssrd"  # W/m², Mittel der Stunde davor


def lade() -> dict:
    return datahub.lade("GeoSphere-Vorhersage", "timeseries/forecast/nwp-v2-1h-1km", (*WERTE, SONNENSCHEIN, STRAHLUNG),
                        {"lat_lon": f"{BREITE},{LAENGE}"})


def stand(antwort: dict, jetzt: datetime) -> Stand:
    modell.nicht_veraltet(antwort.get("reference_time"), jetzt, "vorhersage.reference_time")  # Beginn des Modelllaufs
    return Stand(jetzt, einlesen(antwort))


def _nebenbei(feature: dict, parameter: str, anzahl: int, pruefen=modell.zahl) -> list[Optional[float]]:
    """
    Fehlt der Sonnenschein, zählt die Bewölkung (bewoelkung.py), fehlt die Strahlung, die des Deutschen Wetterdienstes (uv.py):
    kein Grund, auf die Vorhersage zu verzichten.
    """
    try:
        return [pruefen(w, f"vorhersage.{parameter}") for w in werte(feature, parameter, anzahl, "vorhersage")]
    except DatenFehler:
        return [None] * anzahl


def einlesen(daten: dict) -> tuple[Stunde, ...]:
    zeiten, features = zeitreihen(daten, "vorhersage")
    n = len(zeiten)
    f = features[0]
    reihen = {p: werte(f, p, n, "vorhersage") for p in WERTE}
    sonnenschein, strahlung = _nebenbei(f, SONNENSCHEIN, n), _nebenbei(f, STRAHLUNG, n, modell.strahlung)
    stunden = []
    for i in range(n):
        temp = modell.temperatur(reihen["2t"][i], "vorhersage.2t", pflicht=False)
        code = modell.zahl(reihen["sy"][i], "vorhersage.sy")
        if temp is None or code is None:
            continue  # einzelne Lücken überspringen
        u = modell.zahl(reihen["10u"][i], "vorhersage.10u")
        v = modell.zahl(reihen["10v"][i], "vorhersage.10v")
        wind = modell.wind((u * u + v * v) ** 0.5, "vorhersage.10u") if u is not None and v is not None else None
        zeit = modell.zeitpunkt(zeiten[i], "vorhersage.timestamps")
        stunden.append(Stunde(
            zeit=zeit,
            temperatur=temp,
            code=int(code),
            ist_tag=sonne.ist_tag(zeit),  # Sonnenstand zur vollen Stunde
            niederschlag=modell.menge(reihen["tp"][i], "vorhersage.tp"),  # kg/m² = mm
            wind=wind,
            boeen=modell.wind(reihen["10fg"][i], "vorhersage.10fg"),
            sonne=None if sonnenschein[i] is None else sonnenschein[i] / 3600,  # type: ignore[operator]
            strahlung=strahlung[i],
        ))
    return tuple(stunden)
