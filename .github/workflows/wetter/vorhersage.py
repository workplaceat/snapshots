"""
Welche Vorhersage gilt? Jeder Lauf holt alle Quellen; gezeigt wird die erste brauchbare:

1. GeoSphere (Modell mit 1 km Auflösung, quellen/geosphere.py)
2. Deutscher Wetterdienst (Stationsvorhersage MOSMIX für Wien Innere Stadt, quellen/dwd.py)
3. MET Norway (quellen/metno.py)
4. antwortet niemand: die zuletzt abgelegte, gleich von wem (quellen/ablage.py)

Eine Quelle gilt auch dann als ausgefallen, wenn ihre Daten fehlerhaft sind oder nicht weit genug reichen. Was die Quellen
liefern, kommt in die Ablage und ins Archiv (archiv.py), auch wenn es gerade nicht gezeigt wird.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from . import archiv, modell
from .modell import DatenFehler, Stunde, Tag
from .quellen import dwd, geosphere, metno
from .quellen.ablage import Ablage, Stand, auspacken
from .quellen.abruf import AbrufFehler

FEHLER = (AbrufFehler, DatenFehler)


@dataclass(frozen=True)
class Quellen:
    """Woher die Rohdaten kommen (Netz oder Dateien): je Quelle eine Funktion, die sie lädt."""
    geosphere: Callable[[], dict]
    dwd: Callable[[], bytes]
    metno: Callable[[], dict]
    ablage: Callable[[], dict]


@dataclass(frozen=True)
class Vorhersage:
    stunden: tuple[Stunde, ...]
    quelle: str
    weitere_tage: tuple[Tag, ...]  # von MET Norway, für die Tage nach den Stunden
    abzulegen: Ablage
    von: Optional[datetime] = None  # nur bei einer abgelegten: Zeit ihres Abrufs


def _reicht(stand: Stand, jetzt: datetime) -> bool:
    return sum(s.zeit > jetzt for s in stand.stunden) >= modell.MIN_STUNDEN


def _einlesen(quellen: Quellen, name: str, jetzt: datetime) -> Stand:
    if name == modell.GEOSPHERE:
        return Stand(jetzt, geosphere.vorhersage_einlesen(quellen.geosphere()))
    if name == modell.DWD:
        return Stand(jetzt, dwd.einlesen(quellen.dwd(), jetzt))
    antwort = quellen.metno()
    return Stand(jetzt, metno.stunden_einlesen(antwort), metno.einlesen(antwort))


def _alle_holen(quellen: Quellen, jetzt: datetime) -> tuple[dict[str, Stand], dict[str, Exception]]:
    """
    (was gerade zu bekommen war, warum eine Vorhersage nicht zu gebrauchen ist), je Quelle. MET Norway kann in beiden
    stehen: Fehlen nur die stündlichen Werte, gelten seine Tage trotzdem.
    """
    frisch: dict[str, Stand] = {}
    ausfaelle: dict[str, Exception] = {}
    for name in modell.QUELLEN:
        try:
            stand = _einlesen(quellen, name, jetzt)
            if stand.tage or _reicht(stand, jetzt):
                frisch[name] = stand
            if not _reicht(stand, jetzt):
                raise DatenFehler("Zu wenige Vorhersagestunden")
        except FEHLER as e:
            ausfaelle[name] = e
            print(f"Wetter: {name} nicht verwendbar ({type(e).__name__}).", file=sys.stderr)
    return frisch, ausfaelle


def _alte_ablage(quellen: Quellen) -> Ablage:
    try:
        return auspacken(quellen.ablage())
    except FEHLER as e:
        print(f"Wetter: keine abgelegten Vorhersagen verwendbar ({type(e).__name__}).", file=sys.stderr)
        return Ablage()


def _spaetere_tage(frisch: dict[str, Stand], alt: Ablage, ausfaelle: dict[str, Exception], jetzt: datetime,
                   quelle: str) -> tuple[Tag, ...]:
    """Die Tage nach den Stunden kommen von MET Norway, notfalls vom letzten Abruf."""
    if modell.METNO in frisch:
        return frisch[modell.METNO].tage
    abgelegt = alt.staende.get(modell.METNO)
    tage = tuple(t for t in abgelegt.tage if t.datum >= jetzt.date()) if abgelegt else ()
    print(f"::warning::Wetter: MET Norway nicht verfügbar ({type(ausfaelle[modell.METNO]).__name__}) – "
          + ("spätere Tage vom letzten Abruf." if tage else f"Vorschau nur so weit wie {quelle}."))
    return tage


def waehlen(quellen: Quellen, jetzt: datetime) -> Vorhersage:
    """Ist gar nichts zu gebrauchen, gilt der Fehler der GeoSphere."""
    frisch, ausfaelle = _alle_holen(quellen, jetzt)
    alt = _alte_ablage(quellen)
    abzulegen = Ablage({**alt.staende, **frisch}, archiv.ergaenzen(alt.archiv, frisch, jetzt))

    for name in modell.QUELLEN:
        if name not in ausfaelle:
            stunden, von = frisch[name].stunden, None
            if name != modell.GEOSPHERE:
                print(f"::warning::Wetter: GeoSphere-Vorhersage nicht verfügbar "
                      f"({type(ausfaelle[modell.GEOSPHERE]).__name__}) – Ersatz: {name}.")
            break
    else:
        abgelegt = {n: s for n, s in alt.staende.items() if _reicht(s, jetzt)}
        if not abgelegt:
            raise ausfaelle[modell.GEOSPHERE]
        # Die neueste; bei gleichem Alter in der üblichen Reihenfolge
        name = max(abgelegt, key=lambda n: (abgelegt[n].abgerufen, -modell.QUELLEN.index(n)))
        stunden, von = abgelegt[name].stunden, abgelegt[name].abgerufen
        print(f"::warning::Wetter: keine Quelle verfügbar – letzte Vorhersage vom {von:%d.%m., %H:%M} Uhr "
              f"verwendet ({name}).")
    return Vorhersage(stunden, name, _spaetere_tage(frisch, alt, ausfaelle, jetzt, name), abzulegen, von)
