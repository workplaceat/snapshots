"""Abruf der Wetterdaten für Wien bei Open-Meteo."""

from __future__ import annotations

import sys
import time

import requests

# Wien, Stephansplatz
BREITE = 48.2085
LAENGE = 16.3721
ZEITZONE = "Europe/Vienna"

# GeoSphere Austria (C-LAEF, 1 km) für die ersten Tage, danach ECMWF IFS.
# Für Wien genauer als ein weltweites Standardmodell.
MODELL = "geosphere_seamless"

VORHERSAGE_TAGE = 8

AKTUELL = (
    "temperature_2m",
    "apparent_temperature",
    "weather_code",
    "is_day",
    "wind_speed_10m",
    "wind_gusts_10m",
    "relative_humidity_2m",
    "precipitation",
)
STUENDLICH = (
    "temperature_2m",
    "weather_code",
    "precipitation_probability",
    "precipitation",
    "is_day",
)
TAEGLICH = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "sunrise",
    "sunset",
    "wind_speed_10m_max",
)

FREIE_API = "https://api.open-meteo.com/v1/forecast"
# Mit Abo (API-Key) gibt es einen eigenen Endpunkt
KUNDEN_API = "https://customer-api.open-meteo.com/v1/forecast"


class AbrufFehler(Exception):
    """Daten konnten nicht geladen werden (Meldung enthält nie den API-Key)."""


def parameter(api_key: str | None = None) -> dict[str, str]:
    p = {
        "latitude": str(BREITE),
        "longitude": str(LAENGE),
        "timezone": ZEITZONE,
        "models": MODELL,
        "forecast_days": str(VORHERSAGE_TAGE),
        "current": ",".join(AKTUELL),
        "hourly": ",".join(STUENDLICH),
        "daily": ",".join(TAEGLICH),
    }
    if api_key:
        p["apikey"] = api_key
    return p


def lade(api_key: str | None = None, versuche: int = 3, pause: float = 5.0) -> dict:
    """
    Lädt die Vorhersage als JSON. Bei Fehlern wird bis zu `versuche`-mal wiederholt.

    Meldungen enthalten bewusst keinen Exception-Text: der enthielte die volle URL
    samt API-Key, und die Action-Logs sind öffentlich.
    """
    url = KUNDEN_API if api_key else FREIE_API
    for versuch in range(1, versuche + 1):
        try:
            antwort = requests.get(url, params=parameter(api_key), timeout=(10, 30))
            antwort.raise_for_status()
            return antwort.json()
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            print(f"Versuch {versuch}: Wetterdaten nicht abrufbar (HTTP {status})", file=sys.stderr)
        except (requests.RequestException, ValueError) as e:
            print(f"Versuch {versuch}: Wetterdaten nicht abrufbar ({type(e).__name__})", file=sys.stderr)
        if versuch < versuche:
            time.sleep(pause * versuch)
    raise AbrufFehler("Wetterdaten konnten nicht geladen werden.")
