"""
Ablage: der letzte gute Stand jeder Quelle, mitveröffentlicht als wetter/vorhersage.json.

Quellen → Ablage → Anzeige: Jeder Lauf holt alle Quellen und legt ab, was er bekommen hat; von einer ausgefallenen bleibt
der vorige Stand, ebenso von einer, deren Vorhersage noch gültig ist (sammeln.py). Die Seiten entstehen nur aus der Ablage
(auswahl.py). Die Datei muss in jedem Deploy dabei sein, sonst ist sie weg.

Was die Quellen früher vorhergesagt haben, steht getrennt davon im Archiv (archiv.py).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

from . import modell, sonne
from .modell import Block, DatenFehler, Himmel, Messung, Stand, Stunde, Tag
from .quellen.abruf import AbrufFehler, hole_veroeffentlicht

DATEI = "vorhersage.json"


@dataclass(frozen=True)
class Ablage:
    staende: dict[str, Stand] = field(default_factory=dict)  # je Quelle (modell.GEOSPHERE usw.)
    messung: Optional[Messung] = None
    himmel: Optional[Himmel] = None  # zuletzt gemeldete Bewölkung


def lade(basis: str) -> dict:
    """basis: Adresse der veröffentlichten Seiten (BASE_URL)."""
    return hole_veroeffentlicht("Abgelegte Vorhersagen", basis, DATEI)


def _rund(wert: Optional[float]) -> Optional[float]:
    return None if wert is None else round(wert, 2)


def packen(ablage: Ablage) -> dict:
    m, h = ablage.messung, ablage.himmel
    return {
        "quellen": {
            name: {
                "abgerufen": s.abgerufen.isoformat(timespec="seconds"),
                "stunden": [[x.zeit.isoformat(timespec="minutes"), _rund(x.temperatur), x.code, _rund(x.niederschlag),
                             _rund(x.wind), _rund(x.boeen), _rund(x.sonne), _rund(x.waermer), _rund(x.kaelter),
                             _rund(x.strahlung), _rund(x.uv_klar), _rund(x.feuchte)]
                            for x in s.stunden],
                "tage": [[t.datum.isoformat(), t.code, t.max, t.min, t.niederschlag,
                          [[b.beginn.isoformat(timespec="minutes"), b.code] for b in t.bloecke]] for t in s.tage],
                **({"gueltig_bis": s.gueltig_bis.isoformat(timespec="seconds")} if s.gueltig_bis else {}),
            } for name, s in ablage.staende.items()
        },
        "messung": None if m is None else [m.zeit.isoformat(timespec="minutes"), _rund(m.temperatur), _rund(m.feuchte),
                                           _rund(m.wind), _rund(m.boeen), _rund(m.niederschlag), _rund(m.regenzeit),
                                           _rund(m.sonne), _rund(m.strahlung)],
        "himmel": None if h is None else [h.zeit.isoformat(timespec="minutes"), h.code],
    }


def _stunde(werte: list, quelle: str) -> Stunde:
    # Sonnenschein, Abstand zum Höchst- und zum Tiefstwert gibt es erst seit Ende Dezember 2026, Strahlung, UV und Feuchte seit
    # Jänner 2027
    zeit, temperatur, code, menge, wind, boeen, sonnenschein, waermer, kaelter, strahlung, uv_klar, feuchte = (
        *werte, *[None] * 6)[:12]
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
        sonne=modell.zahl(sonnenschein, "ablage.sonne"),
        waermer=modell.zahl(waermer, "ablage.waermer") or 0.0,
        kaelter=modell.zahl(kaelter, "ablage.kaelter") or 0.0,
        strahlung=modell.zahl(strahlung, "ablage.strahlung"),
        uv_klar=modell.zahl(uv_klar, "ablage.uv_klar"),
        feuchte=modell.zahl(feuchte, "ablage.feuchte"),
    )


def _tag(werte: list, quelle: str) -> Tag:
    datum, code, hoch, tief, menge, *rest = werte  # Blöcke gibt es erst seit 30.12.2026
    return Tag(
        datum=date.fromisoformat(datum),
        code=int(modell.zahl(code, "ablage.code", pflicht=True)),  # type: ignore[arg-type]
        max=modell.temperatur(hoch, "ablage.max"),  # type: ignore[arg-type]
        min=modell.temperatur(tief, "ablage.min"),  # type: ignore[arg-type]
        niederschlag=modell.zahl(menge, "ablage.niederschlag"),
        quelle=quelle,
        bloecke=tuple(Block(modell.zeitpunkt(beginn, "ablage.block"), int(modell.zahl(c, "ablage.code", pflicht=True)))
                      for beginn, c in (rest[0] if rest else ())),  # type: ignore[arg-type]
    )


def _messung(werte: Optional[list]) -> Optional[Messung]:
    if werte is None:
        return None
    # Niederschlag und Sonne gibt es erst seit 30.12.2026, die Strahlung seit Jänner 2027
    zeit, temperatur, feuchte, wind, boeen, *sichtbar = werte
    if len(sichtbar) in (0, 3):
        sichtbar += [None] * (4 - len(sichtbar))
    niederschlag, regenzeit, sonnenschein, strahlung = sichtbar
    return Messung(
        zeit=modell.zeitpunkt(zeit, "ablage.zeit"),
        temperatur=modell.temperatur(temperatur, "ablage.temperatur"),  # type: ignore[arg-type]
        feuchte=modell.zahl(feuchte, "ablage.feuchte"),
        wind=modell.zahl(wind, "ablage.wind"),
        boeen=modell.zahl(boeen, "ablage.boeen"),
        niederschlag=modell.zahl(niederschlag, "ablage.niederschlag"),
        regenzeit=modell.zahl(regenzeit, "ablage.regenzeit"),
        sonne=modell.zahl(sonnenschein, "ablage.sonne"),
        strahlung=modell.zahl(strahlung, "ablage.strahlung"),
    )


def _himmel(werte: Optional[list]) -> Optional[Himmel]:
    if werte is None:
        return None
    zeit, code = werte
    stufe = modell.zahl(code, "ablage.himmel", pflicht=True)
    return Himmel(modell.zeitpunkt(zeit, "ablage.himmel"), int(stufe))  # type: ignore[arg-type]


def auspacken(daten: dict) -> Ablage:
    try:
        staende = {
            name: Stand(
                abgerufen=modell.zeitpunkt(s["abgerufen"], "ablage.abgerufen"),
                stunden=tuple(_stunde(w, name) for w in s["stunden"]),
                tage=tuple(_tag(w, name) for w in s["tage"]),
                gueltig_bis=modell.zeitpunkt(s["gueltig_bis"], "ablage.gueltig_bis") if s.get("gueltig_bis") else None,
            ) for name, s in daten["quellen"].items() if name in modell.ABGELEGT
        }
        messung, himmel = _messung(daten.get("messung")), _himmel(daten.get("himmel"))
    except (KeyError, TypeError, ValueError, AttributeError):
        raise DatenFehler("Ablage unvollständig") from None
    return Ablage(staende, messung, himmel)


def vorige(rohdaten: Callable[[], dict]) -> Ablage:
    """Die Ablage des letzten Laufs; leer, wenn es keine brauchbare gibt."""
    try:
        return auspacken(rohdaten())
    except (AbrufFehler, DatenFehler) as e:
        print(f"Wetter: keine abgelegten Vorhersagen verwendbar ({type(e).__name__}).", file=sys.stderr)
        return Ablage()
