"""Gemeinsamer HTTP-Abruf mit Wiederholungen; Meldungen ohne Exception-Texte (öffentliche Logs)."""

from __future__ import annotations

import sys
import time
from typing import Callable, TypeVar

import requests

# MET Norway verlangt eine Kennung mit Kontaktmöglichkeit (Nutzungsbedingungen).
# Bewusst nur das öffentliche Repo, keine Personen- oder Firmendaten.
USER_AGENT = "workplaceat-snapshots-wetter/1.0 (+https://github.com/workplaceat/snapshots)"


T = TypeVar("T")


class AbrufFehler(Exception):
    """Daten konnten nicht geladen werden."""


def hole(name: str, url: str, params: dict[str, str], auswerten: Callable[[requests.Response], T],
         versuche: int = 3, pause: float = 5.0, nochmal_bei_404: bool = True) -> T:
    """auswerten: macht aus der Antwort das Ergebnis; ein ValueError darin zählt als gescheiterter Versuch."""
    for versuch in range(1, versuche + 1):
        try:
            antwort = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=(10, 30))
            antwort.raise_for_status()
            return auswerten(antwort)
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            print(f"Versuch {versuch}: {name} nicht abrufbar (HTTP {status})", file=sys.stderr)
            if status == 404 and not nochmal_bei_404:
                break
        except (requests.RequestException, ValueError) as e:
            print(f"Versuch {versuch}: {name} nicht abrufbar ({type(e).__name__})", file=sys.stderr)
        if versuch < versuche:
            time.sleep(pause * versuch)
    raise AbrufFehler(f"{name} konnte nicht geladen werden.")


def _json_objekt(antwort: requests.Response) -> dict:
    daten = antwort.json()
    if not isinstance(daten, dict):
        raise ValueError("kein JSON-Objekt")
    return daten


def hole_json(name: str, url: str, params: dict[str, str], versuche: int = 3, pause: float = 5.0) -> dict:
    return hole(name, url, params, _json_objekt, versuche, pause)


def hole_veroeffentlicht(name: str, basis: str, datei: str, versuche: int = 3, pause: float = 2.0) -> dict:
    """
    Eine Datei, die ein früherer Lauf neben den Seiten veröffentlicht hat. basis: deren Adresse (BASE_URL).
    404 heißt, dass es sie noch nicht gibt (erster Lauf): Das ändert sich beim nächsten Versuch nicht.
    """
    if not basis:
        raise AbrufFehler("Adresse der veröffentlichten Seiten fehlt.")
    return hole(name, f"{basis}/wetter/{datei}", {}, _json_objekt, versuche, pause, nochmal_bei_404=False)
