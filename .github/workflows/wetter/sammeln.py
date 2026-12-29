"""
Quellen → Ablage: holt alle Quellen gleichzeitig und legt ab, was brauchbar ist. Von den übrigen bleibt der vorige Stand.

Eine Quelle gilt auch dann als ausgefallen, wenn ihre Daten fehlerhaft sind oder nicht weit genug reichen. Was das für die
Seiten heißt, entscheidet auswahl.py.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import ModuleType
from typing import Any, Callable, Optional

from . import archiv, modell
from .ablage import Ablage
from .modell import DatenFehler, Messung, Stand
from .quellen import VORHERSAGEN, station
from .quellen.abruf import AbrufFehler

FEHLER = (AbrufFehler, DatenFehler)

Rohdaten = Callable[[ModuleType], Any]  # Quelle → ihre Antwort (aus dem Netz oder aus einer Datei)
Ausfaelle = dict[str, Exception]  # je Quelle, die gerade nichts Brauchbares geliefert hat: warum


def _vorhersage(name: str, rohdaten: Rohdaten, jetzt: datetime) -> tuple[Optional[Stand], Optional[Exception]]:
    """(Stand, Fehler). MET Norway kann beides liefern: Fehlen nur die stündlichen Werte, gelten die Tage trotzdem."""
    quelle = VORHERSAGEN[name]
    try:
        stand = quelle.stand(rohdaten(quelle), jetzt)
    except FEHLER as e:
        return None, e
    if stand.reicht(jetzt, 1 if name == modell.NOWCAST else modell.MIN_STUNDEN):
        return stand, None
    return (stand if stand.tage else None), DatenFehler("Zu wenige Vorhersagestunden")


def _messung(rohdaten: Rohdaten) -> tuple[Optional[Messung], Optional[Exception]]:
    try:
        messung = station.einlesen(rohdaten(station))
    except FEHLER as e:
        return None, e
    return messung, None if messung else DatenFehler("Keine gültigen Messwerte")


def sammeln(rohdaten: Rohdaten, alt: Ablage, jetzt: datetime) -> tuple[Ablage, Ausfaelle]:
    """Gleichzeitig, damit eine hängende Quelle die anderen nicht aufhält."""
    with ThreadPoolExecutor() as pool:
        messen = pool.submit(_messung, rohdaten)
        holen = {name: pool.submit(_vorhersage, name, rohdaten, jetzt) for name in VORHERSAGEN}
    ergebnisse = {name: h.result() for name, h in holen.items()}
    messung, messfehler = messen.result()

    frisch = {name: stand for name, (stand, _) in ergebnisse.items() if stand}
    ausfaelle = {name: fehler for name, fehler in
                 [*((n, f) for n, (_, f) in ergebnisse.items()), (modell.STATION, messfehler)] if fehler}
    for name, fehler in ausfaelle.items():
        print(f"Wetter: {name} nicht verwendbar ({type(fehler).__name__}).", file=sys.stderr)
    return Ablage({**alt.staende, **frisch}, archiv.ergaenzen(alt.archiv, frisch, jetzt), messung or alt.messung), ausfaelle
