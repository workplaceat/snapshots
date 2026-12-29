"""
Welche Vorhersage gilt? Die GeoSphere, und wenn sie ausfällt, der Reihe nach:

1. Deutscher Wetterdienst (Stationsvorhersage MOSMIX für Wien Innere Stadt, quellen/dwd.py)
2. MET Norway (quellen/metno.py)
3. die zuletzt abgelegte Vorhersage der GeoSphere (quellen/ablage.py)

Eine frische Vorhersage eines anderen Dienstes geht der abgelegten vor: Die kann schon zwei Tage alt sein.
Ausgefallen ist eine Quelle auch dann, wenn ihre Daten fehlerhaft sind oder nicht weit genug reichen.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from . import modell
from .modell import DatenFehler, Stunde
from .quellen import ablage, dwd, geosphere, metno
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
    abzulegen: Optional[dict]  # für wetter/vorhersage.json; None: nichts vorhanden
    von: Optional[datetime] = None  # nur bei der abgelegten: Zeit ihres Abrufs


def _reicht(stunden: tuple[Stunde, ...], jetzt: datetime) -> tuple[Stunde, ...]:
    if sum(s.zeit > jetzt for s in stunden) < modell.MIN_STUNDEN:
        raise DatenFehler("Zu wenige Vorhersagestunden")
    return stunden


def _ersatz(quellen: Quellen, jetzt: datetime) -> Optional[tuple[tuple[Stunde, ...], str]]:
    """Der erste andere Wetterdienst mit brauchbarer Vorhersage."""
    for name, lesen in (
        (modell.DWD, lambda: dwd.einlesen(quellen.dwd(), jetzt)),
        (modell.METNO, lambda: metno.stunden_einlesen(quellen.metno())),
    ):
        try:
            return _reicht(lesen(), jetzt), name
        except FEHLER as e:
            print(f"Wetter: auch {name} nicht verwendbar ({type(e).__name__}).", file=sys.stderr)
    return None


def waehlen(quellen: Quellen, jetzt: datetime) -> Vorhersage:
    """Ist gar nichts zu gebrauchen, gilt der Fehler der GeoSphere."""
    try:
        antwort = quellen.geosphere()
        stunden = _reicht(geosphere.vorhersage_einlesen(antwort), jetzt)
        return Vorhersage(stunden, modell.GEOSPHERE, ablage.packen(antwort, jetzt))
    except FEHLER as e:
        fehler = e

    warnung = f"::warning::Wetter: GeoSphere-Vorhersage nicht verfügbar ({type(fehler).__name__}) –"
    ersatz = _ersatz(quellen, jetzt)

    # Die Ablage auch dann holen, wenn sie gerade nicht gebraucht wird: Fehlt sie in diesem Deploy, ist sie weg
    abgelegt, alte_stunden, von = None, (), None
    try:
        abgelegt = quellen.ablage()
        antwort, von = ablage.auspacken(abgelegt)
        alte_stunden = geosphere.vorhersage_einlesen(antwort)
    except FEHLER as e:
        abgelegt = None
        if ersatz is None:
            print(f"Wetter: auch keine abgelegte Vorhersage verwendbar ({type(e).__name__}).", file=sys.stderr)
            raise fehler from None

    if ersatz is not None:
        print(f"{warnung} Ersatz: {ersatz[1]}.")
        return Vorhersage(*ersatz, abgelegt)
    print(f"{warnung} letzte Vorhersage vom {von:%d.%m., %H:%M} Uhr verwendet.")
    return Vorhersage(alte_stunden, modell.GEOSPHERE, abgelegt, von)
