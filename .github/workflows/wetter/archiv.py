"""
Archiv: was jede Quelle im letzten Monat vorhergesagt hat und was die Seiten daraus gemacht haben, mitveröffentlicht als
wetter/archiv.json (Wunsch des Nutzers, 29.12.2026: „merke dir einen Monat, damit wir später nachbessern können“).

Nachträglich gibt es alte Vorhersagen nirgends: Die GeoSphere liefert nur die letzten sechs Läufe. Die Messwerte dagegen
lassen sich jederzeit nachholen, sie stehen deshalb nicht hier; vergleich.py stellt beides gegenüber.

Aufbau: {Name: {Zeit des Abrufs: {"ab": erste Stunde, "temperatur": […], "niederschlag": […], "code": […], "wind": […]}}}.
Name ist eine Quelle oder „Angezeigt“; dort stehen auch die Quellen von Vorhersage und Temperatur und die Messung, von
der die Seiten ausgingen. Höchstens alle drei Stunden ein Eintrag, dann für alle zugleich, damit sich nachrechnen lässt,
was andere Zahlen im Abgleich (abgleich.py) gebracht hätten. Stündliche Werte für die nächsten zwei Tage (Nowcast: drei
Stunden), für den ganzen Monat etwa 1 MB.

Die Datei muss in jedem Deploy dabei sein, sonst ist sie weg. Lässt sie sich einmal nicht holen, beginnt sie neu; was davor
war, steht einen Monat lang im Artefakt „wetter-archiv“ jedes Laufs (snapshots.yml).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable, Mapping, Optional

from . import modell
from .modell import DatenFehler, Stand, Wetter
from .quellen.abruf import AbrufFehler, hole_veroeffentlicht

DATEI = "archiv.json"
STUNDEN = 48
ABSTAND = timedelta(hours=3)
AUFHEBEN = timedelta(days=31)


def lade(basis: str) -> dict:
    """basis: Adresse der veröffentlichten Seiten (BASE_URL)."""
    return hole_veroeffentlicht("Archiv der Vorhersagen", basis, DATEI, versuche=4, pause=3.0)


def voriges(rohdaten: Callable[[], dict]) -> dict:
    """Das Archiv des letzten Laufs; leer, wenn es sich nicht holen lässt."""
    try:
        return rohdaten()
    except AbrufFehler as e:
        print(f"::notice::Wetter: Archiv der Vorhersagen nicht verfügbar ({type(e).__name__}) – es beginnt neu.")
        return {}


def _zeit(schluessel: str) -> datetime:
    return modell.zeitpunkt(schluessel, "archiv.abgerufen")


def _schluessel(zeit: datetime) -> str:
    return zeit.isoformat(timespec="minutes")


def _eintrag(stand: Stand, jetzt: datetime) -> Optional[dict]:
    """Höchstens die nächsten STUNDEN, lückenlos; None, wenn nichts davon da ist."""
    nach_zeit = {s.zeit.timestamp(): s for s in stand.stunden if s.zeit > jetzt}
    if not nach_zeit:
        return None
    ab = min(nach_zeit)
    anzahl = min(STUNDEN, int(max(nach_zeit) - ab) // 3600 + 1)
    reihe = [nach_zeit.get(ab + 3600 * i) for i in range(anzahl)]

    def werte(name: str) -> list:
        return [None if s is None or getattr(s, name) is None else round(getattr(s, name), 1) for s in reihe]

    return {
        "ab": _schluessel(datetime.fromtimestamp(ab, modell.WIEN)),
        "temperatur": werte("temperatur"), "niederschlag": werte("niederschlag"),
        "code": werte("code"), "wind": werte("wind"),
    }


def _ausgangslage(wetter: Wetter) -> dict:
    """Woraus die gezeigten Stunden entstanden sind."""
    a = wetter.aktuell
    return {"vorhersage": wetter.quelle, "temperatur_von": wetter.temperatur_von or wetter.quelle,
            "messung": [_schluessel(a.zeit), a.temperatur] if a.gemessen else None}


def _noch_aufzuheben(eintraege: object, jetzt: datetime) -> dict:
    """Ohne die zu alten Einträge; Unlesbares fällt weg."""
    behalten = {}
    for schluessel, eintrag in (eintraege.items() if isinstance(eintraege, dict) else ()):
        try:
            if jetzt - _zeit(schluessel) <= AUFHEBEN:
                behalten[schluessel] = eintrag
        except DatenFehler:
            continue
    return behalten


def ergaenzen(archiv: dict, staende: Mapping[str, Stand], gezeigt: Wetter, jetzt: datetime) -> dict:
    """Neues Archiv mit dem, was dieser Lauf (jetzt) geholt und gezeigt hat."""
    neu = {name: _noch_aufzuheben(archiv.get(name), jetzt) for name in modell.ARCHIVIERT}
    if any(jetzt - _zeit(s) < ABSTAND for eintraege in neu.values() for s in eintraege):
        return neu
    for name, stand in {**staende, modell.ANGEZEIGT: Stand(jetzt, gezeigt.stunden)}.items():
        # MET Norway kann eine halbe Stunde älter sein als der Schlüssel (gueltig_bis)
        eintrag = _eintrag(stand, jetzt) if stand.aktuell(jetzt) else None  # sonst ausgefallen und nur noch abgelegt
        if eintrag is not None:
            neu[name][_schluessel(jetzt)] = eintrag
    if eintrag := neu[modell.ANGEZEIGT].get(_schluessel(jetzt)):
        eintrag.update(_ausgangslage(gezeigt))
    return neu
