"""
Ablage → Anzeige: welcher Stand welcher Quelle auf die Seiten kommt. Die Stunden kommen von der ersten, die gerade
geantwortet hat:

1. GeoSphere (Modell mit 1 km Auflösung)
2. Deutscher Wetterdienst (Stationsvorhersage MOSMIX für Wien Innere Stadt)
3. MET Norway
4. hat keine geantwortet: von der zuletzt abgerufenen, solange sie weit genug reicht

Die Temperatur kommt immer vom Deutschen Wetterdienst (modell.TEMPERATUR), notfalls vom letzten Abruf: Er sagt für die
Station vorher, an der auch gemessen wird, und lag dort viel näher als die GeoSphere (CLAUDE.md, „Wetterseiten“). Symbol und
Niederschlag gehören zusammen, sonst stünde eine Sonne neben 2 mm Regen. Über beides stimmen die drei Wetterdienste ab
(modell.STIMMEN), die anderen beiden notfalls mit dem letzten Abruf. Ein Ersatz für die GeoSphere gilt dagegen allein: Der
Deutsche Wetterdienst rechnet das Modell hinter MET Norway schon mit ein, gemeinsam trafen sie nicht besser.

Die späteren Tage kommen von MET Norway, die aktuellen Werte von der Messstation; beide notfalls vom letzten Abruf. Weicht
etwas vom Normalfall ab, gibt es eine Warnung am Lauf.

Wie Messwert, Nowcast und Vorhersage ineinander übergehen, steht in abgleich.py. Welche Quelle in Wien je Größe am besten
trifft, zeigt vergleiche_wetter.py.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Mapping, Optional

from . import abgleich, modell
from .ablage import Ablage
from .modell import Messung, Stunde, Tag


def _warnen(text: str) -> None:
    print(f"::warning::Wetter: {text}")


def _quelle(ablage: Ablage, ausfaelle: Mapping[str, Exception], jetzt: datetime) -> str:
    for name in modell.QUELLEN:
        if name not in ausfaelle:
            if name != modell.GEOSPHERE:
                _warnen(f"GeoSphere-Vorhersage nicht verfügbar ({type(ausfaelle[modell.GEOSPHERE]).__name__}) – "
                        f"Ersatz: {name}.")
            return name
    brauchbar = [n for n in modell.QUELLEN if n in ablage.staende and ablage.staende[n].reicht(jetzt)]
    if not brauchbar:
        raise ausfaelle[modell.GEOSPHERE]
    name = max(brauchbar, key=lambda n: ablage.staende[n].abgerufen)  # bei gleichem Alter die übliche Reihenfolge
    _warnen(f"keine Quelle verfügbar – letzte Vorhersage vom {ablage.staende[name].abgerufen:%d.%m., %H:%M} Uhr "
            f"verwendet ({name}).")
    return name


def _spaetere_tage(ablage: Ablage, ausfaelle: Mapping[str, Exception], jetzt: datetime, quelle: str) -> tuple[Tag, ...]:
    stand = ablage.staende.get(modell.METNO)
    tage = tuple(t for t in stand.tage if t.datum >= jetzt.date()) if stand else ()
    if stand is None or not stand.aktuell(jetzt):
        _warnen(f"MET Norway nicht verfügbar ({type(ausfaelle[modell.METNO]).__name__}) – "
                + ("spätere Tage vom letzten Abruf." if tage else f"Vorschau nur so weit wie {quelle}."))
    return tage


def _messung(ablage: Ablage, ausfaelle: Mapping[str, Exception], jetzt: datetime) -> Optional[Messung]:
    messung = ablage.messung
    if messung and jetzt - messung.zeit > modell.MAX_ALTER_MESSUNG:
        messung = None
        if modell.STATION not in ausfaelle:
            _warnen("Messwerte veraltet – Werte aus der Vorhersage.")
    if modell.STATION in ausfaelle:
        _warnen(f"Messwerte nicht verfügbar ({type(ausfaelle[modell.STATION]).__name__}) – "
                + (f"letzte Messung von {messung.zeit:%H:%M} Uhr verwendet." if messung else "Werte aus der Vorhersage."))
    return messung


def _ergaenzung(ablage: Ablage, name: str, jetzt: datetime) -> tuple[Stunde, ...]:
    """Die Stunden einer Quelle, die eine andere nur ergänzt; leer, wenn sie fehlt oder zu alt ist."""
    stand = ablage.staende.get(name)
    return stand.stunden if stand and jetzt - stand.abgerufen <= modell.MAX_ALTER_ERGAENZUNG[name] else ()


def zeigen(ablage: Ablage, ausfaelle: Mapping[str, Exception], jetzt: datetime) -> modell.Wetter:
    """Ist gar nichts zu gebrauchen, gilt der Fehler der GeoSphere."""
    quelle = _quelle(ablage, ausfaelle, jetzt)
    stand = ablage.staende[quelle]
    messung = _messung(ablage, ausfaelle, jetzt)
    stunden, tage = stand.stunden, _spaetere_tage(ablage, ausfaelle, jetzt, quelle)
    temperatur_von = None
    if quelle != modell.TEMPERATUR:
        if ersetzt := abgleich.mit_temperatur(stunden, tage, _ergaenzung(ablage, modell.TEMPERATUR, jetzt), jetzt):
            (stunden, tage), temperatur_von = ersetzt, modell.TEMPERATUR
        else:
            grund = type(ausfaelle[modell.TEMPERATUR]).__name__ if modell.TEMPERATUR in ausfaelle else "Lücken"
            _warnen(f"{modell.TEMPERATUR} nicht verfügbar ({grund}) – Temperatur von {quelle}.")
    if quelle == modell.GEOSPHERE:
        stimmen = {name: _ergaenzung(ablage, name, jetzt) for name in modell.STIMMEN}
        for name, andere in stimmen.items():
            if sum(s.zeit > jetzt for s in andere) < modell.MIN_STUNDEN:  # auch, wenn nur die stündlichen Werte fehlen
                _warnen(f"{name} ohne Stundenwerte – Regen und Bewölkung ohne diese Quelle.")
        stunden = abgleich.nach_mehrheit(stunden, stimmen.values())
    # Fehlt der Nowcast, gilt der Niederschlag der Vorhersage; deshalb keine Warnung (sammeln.py nennt den Ausfall im Log)
    nowcast = _ergaenzung(ablage, modell.NOWCAST, jetzt)
    return replace(modell.zusammenfuehren(
        messung, abgleich.abstimmen(stunden, nowcast, messung), tage, jetzt,
        vorhersage_von=stand.abgerufen if quelle in ausfaelle else None, quelle=quelle), temperatur_von=temperatur_von)
