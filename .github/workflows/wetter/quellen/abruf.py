"""Gemeinsamer HTTP-Abruf mit Wiederholungen; Meldungen ohne Exception-Texte (öffentliche Logs)."""

from __future__ import annotations

import sys
import time

import requests

# MET Norway verlangt eine Kennung mit Kontaktmöglichkeit (Nutzungsbedingungen).
# Bewusst nur das öffentliche Repo, keine Personen- oder Firmendaten.
USER_AGENT = "workplaceat-snapshots-wetter/1.0 (+https://github.com/workplaceat/snapshots)"


class AbrufFehler(Exception):
    """Daten konnten nicht geladen werden."""


def hole_json(name: str, url: str, params: dict[str, str], versuche: int = 3, pause: float = 5.0) -> dict:
    for versuch in range(1, versuche + 1):
        try:
            antwort = requests.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=(10, 30))
            antwort.raise_for_status()
            daten = antwort.json()
            if not isinstance(daten, dict):
                raise ValueError("kein JSON-Objekt")
            return daten
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            print(f"Versuch {versuch}: {name} nicht abrufbar (HTTP {status})", file=sys.stderr)
        except (requests.RequestException, ValueError) as e:
            print(f"Versuch {versuch}: {name} nicht abrufbar ({type(e).__name__})", file=sys.stderr)
        if versuch < versuche:
            time.sleep(pause * versuch)
    raise AbrufFehler(f"{name} konnte nicht geladen werden.")
