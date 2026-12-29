"""
GeoSphere Austria Data Hub (https://data.hub.geosphere.at), Lizenz CC BY 4.0.

- Messung: Stationsnetz TAWES, aktuelle 10-Minuten-Werte. Wien Innere Stadt (11034),
  Ersatz Hohe Warte (11035), falls dort Werte fehlen.
- Vorhersage: Modell nwp-v2-1h-1km (C-LAEF, 1 km, stündlich, etwa 61 h ab Modelllauf)
  mit eigenem Wettersymbol `sy` (Codes 1–32, siehe wettercodes.py).

- Messreihe: dieselbe Station rückwirkend, nur für den Vergleich der Quellen (vergleiche_wetter.py)

Grenze der API: 5 Anfragen/s, 240/h. Ein Lauf braucht zwei.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from .. import modell, sonne
from ..modell import DatenFehler, Messung, Stunde
from .abruf import hole_json
from .ort import BREITE, LAENGE

BASIS = "https://dataset.api.hub.geosphere.at/v1"
MESSUNG_URL = f"{BASIS}/station/current/tawes-v1-10min"
MESSREIHE_URL = f"{BASIS}/station/historical/tawes-v1-10min"
VORHERSAGE_URL = f"{BASIS}/timeseries/forecast/nwp-v2-1h-1km"

# Am Hauptbahnhof gibt es keine Station; Innere Stadt ist die nächste (etwa 1,6 km)
STATIONEN = ("11034", "11035")  # Wien Innere Stadt, Wien Hohe Warte

MESSWERTE = ("TL", "RF", "FF", "FFX")
VORHERSAGEWERTE = ("2t", "sy", "tp", "10u", "10v", "10fg")


def lade_messung() -> dict:
    return hole_json("GeoSphere-Messwerte", MESSUNG_URL, {
        "station_ids": ",".join(STATIONEN),
        "parameters": ",".join(MESSWERTE),
        "output_format": "geojson",
    })


def lade_messreihe(von: datetime, bis: datetime) -> dict:
    return hole_json("GeoSphere-Messreihe", MESSREIHE_URL, {
        "station_ids": STATIONEN[0],
        "parameters": "TL,RR,FF",
        "start": f"{von.astimezone(timezone.utc):%Y-%m-%dT%H:%M}",
        "end": f"{bis.astimezone(timezone.utc):%Y-%m-%dT%H:%M}",
        "output_format": "geojson",
    })


def lade_vorhersage() -> dict:
    return hole_json("GeoSphere-Vorhersage", VORHERSAGE_URL, {
        "lat_lon": f"{BREITE},{LAENGE}",
        "parameters": ",".join(VORHERSAGEWERTE),
        "output_format": "geojson",
    })


def _reihen(daten: dict, name: str) -> tuple[list, list[dict]]:
    zeiten = daten.get("timestamps")
    features = daten.get("features")
    if not isinstance(zeiten, list) or not zeiten or not isinstance(features, list) or not features:
        raise DatenFehler(f"Antwort unvollständig ({name})")
    return zeiten, features


def _werte(feature: dict, parameter: str, anzahl: int, name: str) -> list:
    try:
        werte = feature["properties"]["parameters"][parameter]["data"]
    except (KeyError, TypeError):
        raise DatenFehler(f"Parameter fehlt ({name}.{parameter})") from None
    if not isinstance(werte, list) or len(werte) != anzahl:
        raise DatenFehler(f"Zeitreihe unvollständig ({name}.{parameter})")
    return werte


def messung_einlesen(daten: dict) -> Optional[Messung]:
    """Erste Station mit gültiger Temperatur, in der Reihenfolge von STATIONEN; sonst None."""
    zeiten, features = _reihen(daten, "messung")
    zeit = modell.zeitpunkt(zeiten[-1], "messung.timestamps")
    nach_station = {str(f.get("properties", {}).get("station")): f for f in features if isinstance(f, dict)}
    for station in STATIONEN:
        f = nach_station.get(station)
        if f is None:
            continue
        temp = modell.temperatur(_werte(f, "TL", len(zeiten), "messung")[-1], "messung.TL", pflicht=False)
        if temp is None:
            continue
        return Messung(
            zeit=zeit,
            temperatur=temp,
            feuchte=modell.zahl(_werte(f, "RF", len(zeiten), "messung")[-1], "messung.RF"),
            wind=modell.km_h(modell.zahl(_werte(f, "FF", len(zeiten), "messung")[-1], "messung.FF")),
            boeen=modell.km_h(modell.zahl(_werte(f, "FFX", len(zeiten), "messung")[-1], "messung.FFX")),
        )
    return None


def messreihe_einlesen(daten: dict) -> dict[str, dict[datetime, float]]:
    """Gemessene Werte zur vollen Stunde je Größe (wie in archiv.py); Niederschlag: Summe der Stunde davor."""
    zeiten, features = _reihen(daten, "messreihe")
    n = len(zeiten)
    nach_zeit = {}
    temperatur, regen, wind = (_werte(features[0], p, n, "messreihe") for p in ("TL", "RR", "FF"))
    for i, z in enumerate(zeiten):
        nach_zeit[modell.zeitpunkt(z, "messreihe.timestamps").timestamp()] = (temperatur[i], regen[i], wind[i])
    reihen: dict[str, dict[datetime, float]] = {"temperatur": {}, "niederschlag": {}, "wind": {}}
    for z, (t, _, w) in nach_zeit.items():
        if z % 3600:
            continue
        stunde = datetime.fromtimestamp(z, modell.WIEN)
        if t is not None:
            reihen["temperatur"][stunde] = t
        if w is not None:
            reihen["wind"][stunde] = w * 3.6
        mengen = [nach_zeit.get(z - 600 * i, (None, None, None))[1] for i in range(6)]
        if None not in mengen:
            reihen["niederschlag"][stunde] = round(sum(mengen), 1)
    return reihen


def vorhersage_einlesen(daten: dict) -> tuple[Stunde, ...]:
    zeiten, features = _reihen(daten, "vorhersage")
    n = len(zeiten)
    f = features[0]
    reihen = {p: _werte(f, p, n, "vorhersage") for p in VORHERSAGEWERTE}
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
