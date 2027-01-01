"""
Ablage → Anzeige: welcher Stand welcher Quelle auf die Seiten kommt. Die Stunden kommen von der ersten, die gerade
geantwortet hat:

1. GeoSphere (Modell mit 1 km Auflösung)
2. Deutscher Wetterdienst (Stationsvorhersage MOSMIX für Wien Innere Stadt)
3. MET Norway
4. hat keine geantwortet: von der zuletzt abgerufenen, solange sie weit genug reicht

Die Temperatur kommt immer vom Deutschen Wetterdienst (modell.TEMPERATUR), notfalls vom letzten Abruf: Er sagt für die
Station vorher, an der auch gemessen wird, und lag dort viel näher als die GeoSphere (docs/wetter-auswertungen.md).

Der Wind ist das Mittel von GeoSphere und Deutschem Wetterdienst (modell.GEMITTELT), notfalls von ihrem letzten Abruf. Nur
wenn beide fehlen, gilt der von MET Norway.

Der UV-Index entsteht aus dem von MET Norway für wolkenlosen Himmel und der Sonnenstrahlung, die an der Station gemessen und
von GeoSphere und Deutschem Wetterdienst vorhergesagt wird (uv.py). Fehlt eines davon, steht bei Tag keiner da.

Symbol und Niederschlag gehören zusammen, sonst stünde eine Sonne neben 2 mm Regen. Über beides stimmen alle drei
Wetterdienste ab, notfalls mit ihrem letzten Abruf. Das gilt auch, wenn die GeoSphere ausfällt: Selbst einen Tag alt
hilft ihre Vorhersage den anderen beiden noch.

Die Tage nach übermorgen kommen von MET Norway, gleich welche Quelle führt (modell.TAGE_AUS_STUNDEN), die aktuellen Werte
von der Messstation; beide notfalls vom letzten Abruf. Fehlt MET Norway ganz oder endet sein letzter Abruf zu früh, kommen
die übrigen Tage der Woche aus den Stunden des Deutschen Wetterdienstes. Das Symbol für „Jetzt“ und die Bewölkung der
nächsten Stunden richten sich nach dem, was gerade zu sehen ist (himmel.py). Weicht etwas vom Normalfall ab, gibt es eine
Warnung am Lauf.

Wie Messwert, Nowcast und Vorhersage ineinander übergehen, steht in abgleich.py. Welche Quelle in Wien je Größe am besten
trifft, zeigt vergleiche_wetter.py.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Mapping, Optional

from . import abgleich, himmel, modell, uv
from .ablage import Ablage
from .modell import Himmel, Messung, Stunde, Tag
from .zeitrechnung import ist_nach, vergangen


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
    name = max(brauchbar, key=lambda n: ablage.staende[n].abgerufen.timestamp())  # bei gleichem Alter die übliche Reihenfolge
    _warnen(f"keine Quelle verfügbar – letzte Vorhersage vom {ablage.staende[name].abgerufen:%d.%m., %H:%M} Uhr "
            f"verwendet ({name}).")
    return name


def _spaetere_tage(ablage: Ablage, ausfaelle: Mapping[str, Exception], jetzt: datetime, quelle: str, mit_dwd: bool
                   ) -> tuple[Tag, ...]:
    """Die Tage von MET Norway. mit_dwd: Gibt es Stunden des Deutschen Wetterdienstes, aus denen sie sonst kommen?"""
    stand = ablage.staende.get(modell.METNO)
    tage = tuple(t for t in stand.tage if t.datum >= jetzt.date()) if stand else ()
    if stand is None or not stand.aktuell(jetzt):
        _warnen(f"MET Norway nicht verfügbar ({type(ausfaelle[modell.METNO]).__name__}) – "
                + ("spätere Tage vom letzten Abruf." if tage else
                   "spätere Tage vom Deutschen Wetterdienst." if mit_dwd else f"Vorschau nur so weit wie {quelle}."))
    return tage


def _messung(ablage: Ablage, ausfaelle: Mapping[str, Exception], jetzt: datetime) -> Optional[Messung]:
    messung = ablage.messung
    if messung and vergangen(messung.zeit, jetzt) > modell.MAX_ALTER_MESSUNG:
        messung = None
        if modell.STATION not in ausfaelle:
            _warnen("Messwerte veraltet – Werte aus der Vorhersage.")
    if modell.STATION in ausfaelle:
        _warnen(f"Messwerte nicht verfügbar ({type(ausfaelle[modell.STATION]).__name__}) – "
                + (f"letzte Messung von {messung.zeit:%H:%M} Uhr verwendet." if messung else "Werte aus der Vorhersage."))
    return messung


def _gemeldet(ablage: Ablage, jetzt: datetime) -> Optional[Himmel]:
    """Fehlt die Meldung, gilt die Vorhersage; deshalb keine Warnung (sammeln.py nennt den Ausfall im Log)."""
    h = ablage.himmel
    return h if h and vergangen(h.zeit, jetzt) <= modell.MAX_ALTER_BEOBACHTUNG else None


def _ergaenzung(ablage: Ablage, name: str, jetzt: datetime) -> tuple[Stunde, ...]:
    """Die Stunden einer Quelle, die eine andere nur ergänzt; leer, wenn sie fehlt oder zu alt ist."""
    stand = ablage.staende.get(name)
    return stand.stunden if stand and vergangen(stand.abgerufen, jetzt) <= modell.MAX_ALTER_ERGAENZUNG[name] else ()


def zeigen(ablage: Ablage, ausfaelle: Mapping[str, Exception], jetzt: datetime) -> modell.Wetter:
    """Ist gar nichts zu gebrauchen, gilt der Fehler der GeoSphere."""
    quelle = _quelle(ablage, ausfaelle, jetzt)
    stand = ablage.staende[quelle]
    messung = _messung(ablage, ausfaelle, jetzt)
    stimmen = {name: _ergaenzung(ablage, name, jetzt) for name in modell.QUELLEN if name != quelle}
    reserve = stimmen.get(modell.DWD, ())  # leer, wenn er selbst führt
    stunden, tage = stand.stunden, _spaetere_tage(ablage, ausfaelle, jetzt, quelle, bool(reserve) or quelle == modell.DWD)
    # Führt der Deutsche Wetterdienst selbst, geht es nur noch um die Tage von MET Norway
    temperaturen = stunden if quelle == modell.TEMPERATUR else stimmen[modell.TEMPERATUR]
    temperatur_von = None
    if ersetzt := abgleich.mit_temperatur(stunden, tage, temperaturen, jetzt):
        stunden, tage = ersetzt
        temperatur_von = modell.TEMPERATUR
    else:
        grund = type(ausfaelle[modell.TEMPERATUR]).__name__ if modell.TEMPERATUR in ausfaelle else "Lücken"
        _warnen(f"{modell.TEMPERATUR} nicht verfügbar ({grund}) – Temperatur von {quelle}.")
    stunden = abgleich.mit_mittel(
        stunden, [a for name, a in ((quelle, stand.stunden), *stimmen.items()) if name in modell.GEMITTELT])
    for name, andere in stimmen.items():
        # Auch, wenn nur die stündlichen Werte fehlen. Den Ausfall der GeoSphere meldet schon _quelle()
        if name != modell.GEOSPHERE and sum(ist_nach(s.zeit, jetzt) for s in andere) < modell.MIN_STUNDEN:
            _warnen(f"{name} ohne Stundenwerte – Regen und Bewölkung ohne diese Quelle.")
    # Fehlt der Nowcast, gilt der Niederschlag der Vorhersage; deshalb keine Warnung (sammeln.py nennt den Ausfall im Log)
    nowcast = _ergaenzung(ablage, modell.NOWCAST, jetzt)
    stunden = abgleich.abstimmen(abgleich.nach_mehrheit(stunden, stimmen.values()), nowcast, messung)
    if reserve:  # so, wie sie aussähen, wenn der Deutsche Wetterdienst führte
        andere = (stand.stunden, *(a for name, a in stimmen.items() if name != modell.DWD))
        reserve = abgleich.abstimmen(abgleich.nach_mehrheit(reserve, andere), nowcast, messung)

    wolkenlos = stand.stunden if quelle == modell.METNO else stimmen[modell.METNO]
    stunden = uv.mit_uv(stunden, wolkenlos, messung)

    gemeldet = _gemeldet(ablage, jetzt)
    zu_sehen = himmel.beobachtet(messung, gemeldet, stunden)
    wetter = modell.zusammenfuehren(
        messung, himmel.fortsetzen(stunden, zu_sehen), tage, jetzt,
        vorhersage_von=stand.abgerufen if quelle in ausfaelle else None, quelle=quelle,
        symbol=himmel.symbol(stunden, messung, zu_sehen) if messung else None, reserve=reserve,
        uv=uv.jetzt(wolkenlos, messung))

    genutzt = {quelle, *(name for name, andere in stimmen.items() if andere)}  # samt der, von der die Temperatur kommt
    genutzt |= {modell.GEOSPHERE} if messung or nowcast else set()
    genutzt |= {modell.DWD} if gemeldet else set()
    genutzt |= {modell.METNO} if tage else set()
    return replace(wetter, temperatur_von=temperatur_von, quellen=tuple(q for q in modell.QUELLEN if q in genutzt))
