"""
Ablage: die letzte gute Vorhersage jeder Quelle, mitveröffentlicht als wetter/vorhersage.json.

Jeder Lauf holt alle Quellen und legt ab, was er bekommen hat; von einer ausgefallenen bleibt der vorige Stand. Fällt
alles aus, entstehen die Seiten daraus (siehe vorhersage.py), und fehlt nur MET Norway, bleiben die späteren Tage der
Woche erhalten. Die Datei muss in jedem Deploy dabei sein, sonst ist sie weg.

Darin steht auch das Archiv für den Vergleich der Quellen (siehe archiv.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from .. import modell, sonne
from ..modell import DatenFehler, Stunde, Tag
from .abruf import AbrufFehler, hole_json

DATEI = "vorhersage.json"


@dataclass(frozen=True)
class Stand:
    """Was eine Quelle bei einem Abruf vorhergesagt hat."""
    abgerufen: datetime
    stunden: tuple[Stunde, ...]
    tage: tuple[Tag, ...] = ()  # nur MET Norway


@dataclass(frozen=True)
class Ablage:
    staende: dict[str, Stand] = field(default_factory=dict)  # je Quelle (modell.GEOSPHERE usw.)
    archiv: dict = field(default_factory=dict)


def lade(basis: str) -> dict:
    """basis: Adresse der veröffentlichten Seiten (BASE_URL)."""
    if not basis:
        raise AbrufFehler("Adresse der veröffentlichten Seiten fehlt.")
    return hole_json("Abgelegte Vorhersagen", f"{basis}/wetter/{DATEI}", {}, versuche=3, pause=2.0)


def _rund(wert: Optional[float]) -> Optional[float]:
    return None if wert is None else round(wert, 2)


def packen(ablage: Ablage) -> dict:
    return {
        "quellen": {
            name: {
                "abgerufen": s.abgerufen.isoformat(timespec="seconds"),
                "stunden": [[x.zeit.isoformat(timespec="minutes"), _rund(x.temperatur), x.code, _rund(x.niederschlag),
                             _rund(x.wind), _rund(x.boeen)] for x in s.stunden],
                "tage": [[t.datum.isoformat(), t.code, t.max, t.min, t.niederschlag] for t in s.tage],
            } for name, s in ablage.staende.items()
        },
        "archiv": ablage.archiv,
    }


def _stunde(werte: list) -> Stunde:
    zeit, temperatur, code, menge, wind, boeen = werte
    beginn = modell.zeitpunkt(zeit, "ablage.zeit")
    return Stunde(
        zeit=beginn,
        temperatur=modell.temperatur(temperatur, "ablage.temperatur"),  # type: ignore[arg-type]
        code=int(modell.zahl(code, "ablage.code", pflicht=True)),  # type: ignore[arg-type]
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


def auspacken(daten: dict) -> Ablage:
    try:
        staende = {
            name: Stand(
                abgerufen=modell.zeitpunkt(s["abgerufen"], "ablage.abgerufen"),
                stunden=tuple(_stunde(w) for w in s["stunden"]),
                tage=tuple(_tag(w, name) for w in s["tage"]),
            ) for name, s in daten["quellen"].items() if name in modell.QUELLEN
        }
        archiv = daten["archiv"]
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DatenFehler("Ablage unvollständig") from None
    if not isinstance(archiv, dict):
        raise DatenFehler("Ablage unvollständig")
    return Ablage(staende, archiv)
