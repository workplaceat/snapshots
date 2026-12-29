"""
Archiv: was jede Quelle in den letzten zwei Wochen vorhergesagt hat, für den Vergleich mit den Messwerten (vergleich.py).

Nachträglich gibt es alte Vorhersagen nirgends: Die GeoSphere liefert auch von früheren Läufen nur die Stunden ab jetzt.
Die Messwerte dagegen lassen sich jederzeit nachholen, sie stehen deshalb nicht hier.

Aufbau: {Quelle: {Zeit des Abrufs: {"ab": erste Stunde, "temperatur": […], "niederschlag": […], "code": […],
"wind": […]}}}, je Quelle höchstens ein Eintrag in drei Stunden, stündliche Werte für die nächsten zwei Tage (beim
Nowcast der GeoSphere für drei Stunden). Das sind etwa 250 KB. Jede Größe steht für sich, weil je Größe eine andere Quelle
besser sein kann (Idee des Nutzers).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from . import modell
from .modell import DatenFehler, Stand

STUNDEN = 48
ABSTAND = timedelta(hours=3)
AUFHEBEN = timedelta(days=14)


def _zeit(schluessel: str) -> datetime:
    return modell.zeitpunkt(schluessel, "archiv.abgerufen")


def _eintrag(stand: Stand) -> dict | None:
    """Höchstens die nächsten STUNDEN ab dem Abruf, lückenlos; None, wenn nichts davon da ist."""
    nach_zeit = {s.zeit.timestamp(): s for s in stand.stunden if s.zeit > stand.abgerufen}
    if not nach_zeit:
        return None
    ab = min(nach_zeit)
    anzahl = min(STUNDEN, int(max(nach_zeit) - ab) // 3600 + 1)
    reihe = [nach_zeit.get(ab + 3600 * i) for i in range(anzahl)]

    def werte(name: str) -> list:
        return [None if s is None or getattr(s, name) is None else round(getattr(s, name), 1) for s in reihe]

    return {
        "ab": datetime.fromtimestamp(ab, modell.WIEN).isoformat(timespec="minutes"),
        "temperatur": werte("temperatur"), "niederschlag": werte("niederschlag"),
        "code": werte("code"), "wind": werte("wind"),
    }


def ergaenzen(archiv: dict, frisch: dict[str, Stand], jetzt: datetime) -> dict:
    """Neues Archiv mit den gerade geholten Vorhersagen, ohne die zu alten. Unlesbares fällt weg."""
    neu: dict[str, dict] = {}
    for name in modell.ABGELEGT:
        alt = archiv.get(name)
        eintraege = {}
        for schluessel, eintrag in (alt.items() if isinstance(alt, dict) else ()):
            try:
                if jetzt - _zeit(schluessel) <= AUFHEBEN:
                    eintraege[schluessel] = eintrag
            except DatenFehler:
                continue
        stand = frisch.get(name)
        if stand is not None and all(stand.abgerufen - _zeit(s) >= ABSTAND for s in eintraege):
            eintrag = _eintrag(stand)
            if eintrag is not None:
                eintraege[stand.abgerufen.isoformat(timespec="minutes")] = eintrag
        neu[name] = eintraege
    return neu
