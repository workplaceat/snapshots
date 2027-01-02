"""
Nowcast der GeoSphere Austria: nowcast-v1-15min-1km (INCA, 1 km), die nächsten drei Stunden in Schritten von 15 Minuten,
alle 15 Minuten neu aus Messwerten und Modell.

Die aktuellste Quelle, aber ohne Wettersymbol und zu kurz für die Seiten: kein Ersatz für eine Vorhersage, sondern eine
Ergänzung für die nächsten Stunden. Angezeigt wird davon nur der Niederschlag (abgleich.py), abgelegt alles.
"""

from __future__ import annotations

from datetime import datetime

from .. import modell, sonne
from ..modell import Stand, Stunde
from ..ort import BREITE, LAENGE
from . import datahub
from .datahub import werte, werte_oder_nichts, zeitreihen

DATEI = "nowcast.json"
WERTE = ("t2m", "rr", "ff", "fx")
FEUCHTE = "rh2m"  # %; ohne sie taugt er trotzdem


def lade() -> dict:
    # Weniger Versuche als sonst: Die Seiten gibt es auch ohne ihn, der nächste Lauf holt ihn neu
    return datahub.lade("GeoSphere-Nowcast", "timeseries/forecast/nowcast-v1-15min-1km", (*WERTE, FEUCHTE),
                        {"lat_lon": f"{BREITE},{LAENGE}"}, versuche=2, pause=2.0)


def stand(antwort: dict, jetzt: datetime) -> Stand:
    return Stand(jetzt, einlesen(antwort))


def einlesen(daten: dict) -> tuple[Stunde, ...]:
    """
    Die vollen Stunden des Nowcasts. Niederschlag: Summe der vier Viertelstunden bis dahin; für die laufende Stunde
    fehlen die schon vergangenen, dann None.
    """
    zeiten, features = zeitreihen(daten, "nowcast")
    n = len(zeiten)
    reihen = {p: werte(features[0], p, n, "nowcast") for p in WERTE}
    feuchte = werte_oder_nichts(features[0], FEUCHTE, n, "nowcast", modell.feuchte)
    beginn = [modell.zeitpunkt(z, "nowcast.timestamps") for z in zeiten]
    mengen = {z.timestamp(): modell.menge(m, "nowcast.rr") for z, m in zip(beginn, reihen["rr"])}  # kg/m² = mm
    stunden = []
    for i, zeit in enumerate(beginn):
        temp = modell.temperatur(reihen["t2m"][i], "nowcast.t2m", pflicht=False)
        if zeit.minute or temp is None:
            continue
        viertel = [mengen.get(zeit.timestamp() - 900 * k) for k in range(4)]
        stunden.append(Stunde(
            zeit=zeit,
            temperatur=temp,
            code=None,
            ist_tag=sonne.ist_tag(zeit),
            niederschlag=None if None in viertel else sum(viertel),  # type: ignore[arg-type]
            wind=modell.wind(reihen["ff"][i], "nowcast.ff"),
            boeen=modell.wind(reihen["fx"][i], "nowcast.fx"),
            feuchte=feuchte[i],
        ))
    return tuple(stunden)
