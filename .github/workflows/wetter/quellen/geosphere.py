"""
Vorhersage der GeoSphere Austria: Modell nwp-v2-1h-1km (C-LAEF, 1 km, stündlich, etwa 61 h ab Modelllauf) mit eigenem
Wettersymbol `sy` (Codes 1–32, siehe wettercodes.py).
"""

from __future__ import annotations

from datetime import datetime

from .. import modell, sonne
from ..modell import Stand, Stunde
from ..ort import BREITE, LAENGE
from . import datahub
from .datahub import werte, zeitreihen

DATEI = "vorhersage.json"
WERTE = ("2t", "sy", "tp", "10u", "10v", "10fg")


def lade() -> dict:
    return datahub.lade("GeoSphere-Vorhersage", "timeseries/forecast/nwp-v2-1h-1km", WERTE,
                        {"lat_lon": f"{BREITE},{LAENGE}"})


def stand(antwort: dict, jetzt: datetime) -> Stand:
    return Stand(jetzt, einlesen(antwort))


def einlesen(daten: dict) -> tuple[Stunde, ...]:
    zeiten, features = zeitreihen(daten, "vorhersage")
    n = len(zeiten)
    f = features[0]
    reihen = {p: werte(f, p, n, "vorhersage") for p in WERTE}
    stunden = []
    for i in range(n):
        temp = modell.temperatur(reihen["2t"][i], "vorhersage.2t", pflicht=False)
        code = modell.zahl(reihen["sy"][i], "vorhersage.sy")
        if temp is None or code is None:
            continue  # einzelne Lücken überspringen
        u = modell.zahl(reihen["10u"][i], "vorhersage.10u")
        v = modell.zahl(reihen["10v"][i], "vorhersage.10v")
        wind = modell.km_h((u * u + v * v) ** 0.5) if u is not None and v is not None else None
        menge = modell.zahl(reihen["tp"][i], "vorhersage.tp")  # kg/m² = mm
        zeit = modell.zeitpunkt(zeiten[i], "vorhersage.timestamps")
        stunden.append(Stunde(
            zeit=zeit,
            temperatur=temp,
            code=int(code),
            ist_tag=sonne.ist_tag(zeit),  # Sonnenstand zur vollen Stunde
            niederschlag=None if menge is None else max(menge, 0.0),
            wind=wind,
            boeen=modell.km_h(modell.zahl(reihen["10fg"][i], "vorhersage.10fg")),
        ))
    return tuple(stunden)
