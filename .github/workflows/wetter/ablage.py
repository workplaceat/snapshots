"""
Ablage: der letzte gute Stand jeder Quelle, mitveröffentlicht als wetter/vorhersage.json.

Quellen → Ablage → Anzeige: Jeder Lauf holt alle Quellen und legt ab, was er bekommen hat; von einer ausgefallenen bleibt
der vorige Stand (sammeln.py). Die Seiten entstehen nur aus der Ablage (auswahl.py). Die Datei muss in jedem Deploy dabei
sein, sonst ist sie weg.

Darin steht auch das Archiv für den Vergleich der Quellen (archiv.py).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

from . import modell, sonne
from .modell import DatenFehler, Messung, Stand, Stunde, Tag
from .quellen.abruf import AbrufFehler, hole_json

DATEI = "vorhersage.json"


@dataclass(frozen=True)
class Ablage:
    staende: dict[str, Stand] = field(default_factory=dict)  # je Quelle (modell.GEOSPHERE usw.)
    archiv: dict = field(default_factory=dict)
    messung: Optional[Messung] = None


def lade(basis: str) -> dict:
    """basis: Adresse der veröffentlichten Seiten (BASE_URL)."""
    if not basis:
        raise AbrufFehler("Adresse der veröffentlichten Seiten fehlt.")
    return hole_json("Abgelegte Vorhersagen", f"{basis}/wetter/{DATEI}", {}, versuche=3, pause=2.0)


def _rund(wert: Optional[float]) -> Optional[float]:
    return None if wert is None else round(wert, 2)


def packen(ablage: Ablage) -> dict:
    m = ablage.messung
    return {
        "quellen": {
            name: {
                "abgerufen": s.abgerufen.isoformat(timespec="seconds"),
                "stunden": [[x.zeit.isoformat(timespec="minutes"), _rund(x.temperatur), x.code, _rund(x.niederschlag),
                             _rund(x.wind), _rund(x.boeen)] for x in s.stunden],
                "tage": [[t.datum.isoformat(), t.code, t.max, t.min, t.niederschlag] for t in s.tage],
            } for name, s in ablage.staende.items()
        },
        "messung": None if m is None else [m.zeit.isoformat(timespec="minutes"), _rund(m.temperatur), _rund(m.feuchte),
                                           _rund(m.wind), _rund(m.boeen)],
        "archiv": ablage.archiv,
    }


def _stunde(werte: list, quelle: str) -> Stunde:
    zeit, temperatur, code, menge, wind, boeen = werte
    beginn = modell.zeitpunkt(zeit, "ablage.zeit")
    symbol = modell.zahl(code, "ablage.code", pflicht=quelle != modell.NOWCAST)
    return Stunde(
        zeit=beginn,
        temperatur=modell.temperatur(temperatur, "ablage.temperatur"),  # type: ignore[arg-type]
        code=None if symbol is None else int(symbol),
        ist_tag=sonne.ist_tag(beginn),
        niederschlag=modell.zahl(menge, "ablage.niederschlag"),
        wind=modell.zahl(wind, "ablage.wind"),
        boeen=modell.zahl(boeen, "ablage.boeen"),
    )


def _tag(werte: list, quelle: str) -> Tag:
    datum, code, hoch, tief, menge = werte
    return Tag(
        datum=date.fromisoformat(datum),
        code=int(modell.zahl(code, "ablage.code", pflicht=True)),  # type: ignore[arg-type]
        max=modell.temperatur(hoch, "ablage.max"),  # type: ignore[arg-type]
        min=modell.temperatur(tief, "ablage.min"),  # type: ignore[arg-type]
        niederschlag=modell.zahl(menge, "ablage.niederschlag"),
        quelle=quelle,
    )


def _messung(werte: Optional[list]) -> Optional[Messung]:
    if werte is None:
        return None
    zeit, temperatur, feuchte, wind, boeen = werte
    return Messung(
        zeit=modell.zeitpunkt(zeit, "ablage.zeit"),
        temperatur=modell.temperatur(temperatur, "ablage.temperatur"),  # type: ignore[arg-type]
        feuchte=modell.zahl(feuchte, "ablage.feuchte"),
        wind=modell.zahl(wind, "ablage.wind"),
        boeen=modell.zahl(boeen, "ablage.boeen"),
    )


def auspacken(daten: dict) -> Ablage:
    try:
        staende = {
            name: Stand(
                abgerufen=modell.zeitpunkt(s["abgerufen"], "ablage.abgerufen"),
                stunden=tuple(_stunde(w, name) for w in s["stunden"]),
                tage=tuple(_tag(w, name) for w in s["tage"]),
            ) for name, s in daten["quellen"].items() if name in modell.ABGELEGT
        }
        messung = _messung(daten.get("messung"))
        archiv = daten["archiv"]
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DatenFehler("Ablage unvollständig") from None
    if not isinstance(archiv, dict):
        raise DatenFehler("Ablage unvollständig")
    return Ablage(staende, archiv, messung)


def vorige(rohdaten: Callable[[], dict]) -> Ablage:
    """Die Ablage des letzten Laufs; leer, wenn es keine brauchbare gibt."""
    try:
        return auspacken(rohdaten())
    except (AbrufFehler, DatenFehler) as e:
        print(f"Wetter: keine abgelegten Vorhersagen verwendbar ({type(e).__name__}).", file=sys.stderr)
        return Ablage()
