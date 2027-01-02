"""
Archiv: was jede Quelle im letzten Monat vorhergesagt hat und was die Seiten daraus gemacht haben, mitveröffentlicht als
wetter/archiv.json (Wunsch des Nutzers, 29.12.2026: „merke dir einen Monat, damit wir später nachbessern können“). Für immer
aufgehoben wird es im Ordner wetter-archiv des Repos (tagesarchiv.py).

Die Messwerte lassen sich jederzeit nachholen, sie stehen deshalb nicht hier; vergleich.py stellt beides gegenüber. Alte
Läufe der GeoSphere und des Modells hinter MET Norway gibt es auch anderswo (docs/wetter-auswertungen.md), vom Deutschen
Wetterdienst dagegen nur die ersten 24 Stunden eines Laufs am Tag: Von ihm steht deshalb die ganze Woche hier.

Aufbau: {Name: {Zeit des Abrufs: {"ab": erste Stunde, "temperatur": […], "niederschlag": […], "code": […], "wind": […],
"sonne": […], "regenchance": […], "strahlung": […], "uv_klar": […], "uv": […], "feuchte": […]}}}. Name ist eine Quelle
oder „Angezeigt“.

- „sonne“ (Anteil der Stunde mit Sonnenschein) haben nur die drei Wetterdienste, „regenchance“ nur der Deutsche.
- Der UV-Index („uv“) steht nur bei „Angezeigt“. Woraus er entsteht (uv.py), steht bei den Quellen: „strahlung“ (W/m²) bei
  GeoSphere und Deutschem Wetterdienst, „uv_klar“ (bei wolkenlosem Himmel) bei MET Norway.
- Die Luftfeuchte („feuchte“, %) haben alle vier Quellen, „Angezeigt“ nicht: Die Seiten zeigen nur die gemessene. So lässt sich
  nachrechnen, wer sie am besten trifft, bevor eine Seite sie vorhersagt (Wunsch des Nutzers, 02.01.2027).
- Bei „Angezeigt“ stehen auch die Quellen von Vorhersage und Temperatur, die Messung, von der die Seiten ausgingen („messung“:
  [Zeit, Temperatur, Wind, UV-Index, Luftfeuchte]), und die Woche, wie sie zu sehen war („tage“: [Datum, Code, Höchstwert,
  Tiefstwert, Niederschlag]).
- „sonne“, „tage“ und „regenchance“ gibt es seit Ende Dezember 2026, den gemessenen Wind und alles zu UV-Index und
  Luftfeuchte seit Jänner 2027.

Höchstens alle drei Stunden ein Eintrag, dann für alle zugleich, damit sich nachrechnen lässt, was andere Zahlen im Abgleich
(abgleich.py) gebracht hätten. Stündliche Werte für die nächsten zwei Tage (Nowcast: drei Stunden, Deutscher Wetterdienst:
sieben Tage), für den ganzen Monat etwa 2 MB.

Die Datei muss in jedem Deploy dabei sein, sonst ist sie weg. Lässt sie sich einmal nicht holen, beginnt sie neu; was davor
war, steht im Ordner wetter-archiv, der laufende Tag nur im Artefakt „wetter-archiv“ jedes Laufs (snapshots.yml).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Callable, Mapping, Optional

from . import modell
from .modell import DatenFehler, Stand, Wetter
from .quellen.abruf import AbrufFehler, hole_veroeffentlicht
from .zeitrechnung import ist_nach, vergangen

DATEI = "archiv.json"
STUNDEN = 48
TAGE = 7
STUNDEN_LANG = {modell.DWD: TAGE * 24}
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


def _eintrag(stand: Stand, jetzt: datetime, stunden: int) -> Optional[dict]:
    """Höchstens die nächsten stunden, lückenlos; None, wenn nichts davon da ist."""
    nach_zeit = {s.zeit.timestamp(): s for s in stand.stunden if ist_nach(s.zeit, jetzt)}
    if not nach_zeit:
        return None
    ab = min(nach_zeit)
    anzahl = min(stunden, int(max(nach_zeit) - ab) // 3600 + 1)
    reihe = [nach_zeit.get(ab + 3600 * i) for i in range(anzahl)]

    def werte(name: str, stellen: Optional[int] = 1) -> list:
        return [None if s is None or getattr(s, name) is None else round(getattr(s, name), stellen) for s in reihe]

    nicht_von_allen = {name: werte(name, stellen) for name, stellen in (
        ("sonne", 2), ("regenchance", 2), ("strahlung", None), ("uv_klar", 1), ("uv", 1), ("feuchte", None))}
    return {
        "ab": _schluessel(datetime.fromtimestamp(ab, modell.WIEN)),
        "temperatur": werte("temperatur"), "niederschlag": werte("niederschlag"),
        "code": werte("code"), "wind": werte("wind"),
        **{name: w for name, w in nicht_von_allen.items() if any(x is not None for x in w)},
    }


def _ausgangslage(wetter: Wetter) -> dict:
    """Woraus die gezeigten Stunden entstanden sind, dazu die gezeigten Tage."""
    a = wetter.aktuell
    return {"vorhersage": wetter.quelle, "temperatur_von": wetter.temperatur_von or wetter.quelle,
            "messung": [_schluessel(a.zeit), a.temperatur,
                        *(None if w is None else round(w, 1) for w in (a.wind, a.uv, a.feuchte))] if a.gemessen else None,
            "tage": [[t.datum.isoformat(), t.code, round(t.max, 1), round(t.min, 1),
                      None if t.niederschlag is None else round(t.niederschlag, 1)] for t in wetter.tage_ab_heute(TAGE)]}


def _noch_aufzuheben(eintraege: object, jetzt: datetime) -> dict:
    """Ohne die zu alten Einträge; Unlesbares fällt weg."""
    behalten = {}
    for schluessel, eintrag in (eintraege.items() if isinstance(eintraege, dict) else ()):
        try:
            if vergangen(_zeit(schluessel), jetzt) <= AUFHEBEN:
                behalten[schluessel] = eintrag
        except DatenFehler:
            continue
    return behalten


def ergaenzen(archiv: dict, staende: Mapping[str, Stand], gezeigt: Wetter, jetzt: datetime) -> dict:
    """Neues Archiv mit dem, was dieser Lauf (jetzt) geholt und gezeigt hat."""
    neu = {name: _noch_aufzuheben(archiv.get(name), jetzt) for name in modell.ARCHIVIERT}
    if any(vergangen(_zeit(s), jetzt) < ABSTAND for eintraege in neu.values() for s in eintraege):
        return neu
    # Die Luftfeuchte steht dort noch von der Quelle, die führt: Gezeigt wird sie nicht
    ohne_feuchte = tuple(replace(s, feuchte=None) for s in gezeigt.stunden)
    for name, stand in {**staende, modell.ANGEZEIGT: Stand(jetzt, ohne_feuchte)}.items():
        # MET Norway kann eine halbe Stunde älter sein als der Schlüssel (gueltig_bis)
        # Nicht aktuell: ausgefallen und nur noch abgelegt
        eintrag = _eintrag(stand, jetzt, STUNDEN_LANG.get(name, STUNDEN)) if stand.aktuell(jetzt) else None
        if eintrag is not None:
            neu[name][_schluessel(jetzt)] = eintrag
    if eintrag := neu[modell.ANGEZEIGT].get(_schluessel(jetzt)):
        eintrag.update(_ausgangslage(gezeigt))
    return neu
