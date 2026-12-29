"""
Ablage: die letzte gute GeoSphere-Vorhersage, mitveröffentlicht als wetter/vorhersage.json.

Antwortet die GeoSphere nicht, entstehen die Seiten daraus: Die Vorhersage reicht mehr als zwei Tage voraus, Messwert,
Uhrzeiten und Tage bleiben so aktuell. Ohne sie bliebe die ganze Seite stehen (am 28./29.12.2026 bis zu zwölf Stunden).

Die Datei enthält die unveränderte Antwort der GeoSphere und die Zeit des Abrufs. Sie muss in jedem Deploy dabei sein,
sonst ist sie weg: Auch eine wiederverwendete Vorhersage wird deshalb wieder abgelegt, mit ihrer alten Abrufzeit.
"""

from __future__ import annotations

from datetime import datetime

from .. import modell
from ..modell import DatenFehler
from .abruf import AbrufFehler, hole_json

DATEI = "vorhersage.json"


def lade(basis: str) -> dict:
    """basis: Adresse der veröffentlichten Seiten (BASE_URL)."""
    if not basis:
        raise AbrufFehler("Adresse der veröffentlichten Seiten fehlt.")
    return hole_json("Abgelegte Vorhersage", f"{basis}/wetter/{DATEI}", {}, versuche=2, pause=2.0)


def packen(vorhersage: dict, abgerufen: datetime) -> dict:
    return {"abgerufen": abgerufen.isoformat(timespec="seconds"), "vorhersage": vorhersage}


def auspacken(ablage: dict) -> tuple[dict, datetime]:
    """(Antwort der GeoSphere, Zeit ihres Abrufs)"""
    vorhersage = ablage.get("vorhersage")
    if not isinstance(vorhersage, dict):
        raise DatenFehler("Ablage ohne Vorhersage")
    return vorhersage, modell.zeitpunkt(ablage.get("abgerufen"), "ablage.abgerufen")
