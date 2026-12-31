"""
Quellen → Ablage: holt alle Quellen gleichzeitig und legt ab, was brauchbar ist. Von den übrigen bleibt der vorige Stand.

Eine Quelle gilt auch dann als ausgefallen, wenn ihre Daten fehlerhaft sind oder nicht weit genug reichen, ebenso bei jeder
anderen Ausnahme beim Einlesen: Baut ein Wetterdienst seine Antwort um, hält das nur ihn auf, nicht die Seiten. Was ein
Ausfall für sie heißt, entscheidet auswahl.py.

Nennt eine Quelle eine Ablaufzeit (MET Norway), wird sie bis dahin nicht wieder gefragt: Der abgelegte Stand gilt weiter,
ein Ausfall ist das nicht.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import ModuleType
from typing import Any, Callable, Optional

from . import modell
from .ablage import Ablage
from .modell import DatenFehler, Stand
from .quellen import VORHERSAGEN, beobachter, station

Rohdaten = Callable[[ModuleType], Any]  # Quelle → ihre Antwort (aus dem Netz oder aus einer Datei)
Ausfaelle = dict[str, Exception]  # je Quelle, die gerade nichts Brauchbares geliefert hat: warum


def _vorhersage(name: str, rohdaten: Rohdaten, jetzt: datetime) -> tuple[Optional[Stand], Optional[Exception]]:
    """(Stand, Fehler). MET Norway kann beides liefern: Fehlen nur die stündlichen Werte, gelten die Tage trotzdem."""
    quelle = VORHERSAGEN[name]
    try:
        stand = quelle.stand(rohdaten(quelle), jetzt)
    except Exception as e:  # noqa: BLE001 – gemeldet wird nur der Typ
        return None, e
    if name == modell.METNO and not stand.ganze_woche(jetzt):
        return None, DatenFehler("Zu wenige Vorhersagetage")
    if stand.reicht(jetzt, 1 if name == modell.NOWCAST else modell.MIN_STUNDEN):
        return stand, None
    return (stand if stand.tage else None), DatenFehler("Zu wenige Vorhersagestunden")


def _von_eben(quelle: ModuleType, rohdaten: Rohdaten) -> tuple[Any, Optional[Exception]]:
    """(Wert, Fehler) von Messstation und Beobachter."""
    try:
        wert = quelle.einlesen(rohdaten(quelle))
    except Exception as e:  # noqa: BLE001 – gemeldet wird nur der Typ
        return None, e
    return wert, None if wert else DatenFehler("Keine gültigen Werte")


def _noch_gueltig(name: str, stand: Optional[Stand], jetzt: datetime) -> bool:
    if not (stand and stand.gueltig_bis and stand.aktuell(jetzt) and stand.reicht(jetzt)):
        return False
    print(f"Wetter: {name} vom {stand.abgerufen:%d.%m., %H:%M} Uhr gilt noch bis {stand.gueltig_bis:%H:%M} Uhr.")
    return True


def sammeln(rohdaten: Rohdaten, alt: Ablage, jetzt: datetime) -> tuple[Ablage, Ausfaelle]:
    """Gleichzeitig, damit eine hängende Quelle die anderen nicht aufhält."""
    faellig = [name for name in VORHERSAGEN if not _noch_gueltig(name, alt.staende.get(name), jetzt)]
    with ThreadPoolExecutor(len(VORHERSAGEN) + 2) as pool:
        messen, beobachten = (pool.submit(_von_eben, quelle, rohdaten) for quelle in (station, beobachter))
        holen = {name: pool.submit(_vorhersage, name, rohdaten, jetzt) for name in faellig}
    ergebnisse = {name: h.result() for name, h in holen.items()}
    (messung, messfehler), (himmel, sichtfehler) = messen.result(), beobachten.result()

    frisch = {name: stand for name, (stand, _) in ergebnisse.items() if stand}
    ausfaelle = {name: fehler for name, fehler in
                 [*((n, f) for n, (_, f) in ergebnisse.items()), (modell.STATION, messfehler),
                  (modell.BEOBACHTER, sichtfehler)] if fehler}
    for name, fehler in ausfaelle.items():
        print(f"Wetter: {name} nicht verwendbar ({type(fehler).__name__}).", file=sys.stderr)
    return Ablage({**alt.staende, **frisch}, messung or alt.messung, himmel or alt.himmel), ausfaelle
