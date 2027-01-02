"""
GeoSphere Austria Data Hub (https://data.hub.geosphere.at), Lizenz CC BY 4.0: was geosphere, nowcast und station gemeinsam
haben.

Grenze der API: 5 Anfragen/s, 240/h. Ein Lauf braucht drei.
"""

from __future__ import annotations

from typing import Optional

from .. import modell
from ..modell import DatenFehler
from .abruf import hole_json

BASIS = "https://dataset.api.hub.geosphere.at/v1"


def lade(name: str, datensatz: str, parameter: tuple[str, ...], ort: dict[str, str], **versuche) -> dict:
    """ort: Punkt oder Station; versuche: wie bei abruf.hole()."""
    return hole_json(name, f"{BASIS}/{datensatz}",
                     {**ort, "parameters": ",".join(parameter), "output_format": "geojson"}, **versuche)


def zeitreihen(daten: dict, name: str) -> tuple[list, list[dict]]:
    zeiten = daten.get("timestamps")
    features = daten.get("features")
    if not isinstance(zeiten, list) or not zeiten or not isinstance(features, list) or not features:
        raise DatenFehler(f"Antwort unvollständig ({name})")
    return zeiten, features


def werte(feature: dict, parameter: str, anzahl: int, name: str) -> list:
    try:
        werte = feature["properties"]["parameters"][parameter]["data"]
    except (KeyError, TypeError):
        raise DatenFehler(f"Parameter fehlt ({name}.{parameter})") from None
    if not isinstance(werte, list) or len(werte) != anzahl:
        raise DatenFehler(f"Zeitreihe unvollständig ({name}.{parameter})")
    return werte


def werte_oder_nichts(feature: dict, parameter: str, anzahl: int, name: str, pruefen=modell.zahl) -> list[Optional[float]]:
    """Für alles, was die Seiten auch ohne diese Quelle zeigen können: Fehlt es, ist das kein Grund, auf sie zu verzichten."""
    try:
        return [pruefen(w, f"{name}.{parameter}") for w in werte(feature, parameter, anzahl, name)]
    except DatenFehler:
        return [None] * anzahl
