"""
Vergleich: Wie gut haben die Quellen getroffen? Archivierte Vorhersagen (archiv.py) gegen die Messwerte der Station.
„Angezeigt“ ist, was die Seiten nach dem Abgleich (abgleich.py) daraus gemacht haben.

Verglichen wird je Vorlaufzeit (Stunden zwischen Abruf und vorhergesagter Stunde): Eine Vorhersage für die nächste
Stunde ist immer besser als eine für übermorgen. Damit keine Quelle leichtere Stunden erwischt, zählen nur Stunden, für
die im selben Bereich alle verglichenen Quellen eine Vorhersage haben. Der Nowcast reicht nur drei Stunden und wird nur
dort verglichen. Über zwei Tage hinaus steht nur der Deutsche Wetterdienst im Archiv. Was eine Quelle gar nicht nennt (etwa MET
Norway die Sonnenstrahlung), wird ohne sie verglichen.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

from . import modell, uv
from .modell import Stunde

# Vorlaufzeit in Stunden: (von, bis), beide eingeschlossen
NOWCAST_BEREICH = (1, 3)
BEREICHE = (NOWCAST_BEREICH, (4, 6), (7, 12), (13, 24), (25, 48))


@dataclass(frozen=True)
class Treffer:
    anzahl: int  # verglichene Stunden
    fehler: float  # mittlerer Betrag der Abweichung
    verzerrung: float  # mittlere Abweichung (positiv: zu hoch vorhergesagt)


def _abweichungen(eintraege: dict, messwerte: dict[datetime, float], groesse: str, bereich: tuple[int, int]
                  ) -> dict[datetime, float]:
    """Mittlere Abweichung je gemessener Stunde (mehrere Abrufe können dieselbe Stunde vorhersagen)."""
    je_stunde: dict[datetime, list[float]] = defaultdict(list)
    for schluessel, eintrag in eintraege.items():
        abruf = modell.zeitpunkt(schluessel, "archiv.abgerufen")
        ab = modell.zeitpunkt(eintrag["ab"], "archiv.ab")
        for i, wert in enumerate(eintrag.get(groesse, ())):
            # In UTC rechnen, nicht mit Wiener Uhrzeiten: Bei der Zeitumstellung fehlte sonst eine Stunde
            zeit = datetime.fromtimestamp(ab.timestamp() + 3600 * i, timezone.utc)
            vorlauf = (zeit.timestamp() - abruf.timestamp()) / 3600
            if wert is not None and zeit in messwerte and bereich[0] - 1 < vorlauf <= bereich[1]:
                je_stunde[zeit].append(wert - messwerte[zeit])
    return {zeit: sum(w) / len(w) for zeit, w in je_stunde.items()}


def vergleichen(archiv: dict, messwerte: dict[datetime, float], groesse: str = "temperatur"
                ) -> dict[tuple[int, int], dict[str, Treffer]]:
    """messwerte: gemessener Wert je voller Stunde. Ergebnis: je Vorlaufbereich und Quelle."""
    ergebnis = {}
    for bereich in BEREICHE:
        namen = [n for n in modell.ARCHIVIERT
                 if any(groesse in e for e in archiv.get(n, {}).values())
                 and (n != modell.NOWCAST or bereich == NOWCAST_BEREICH)]
        je_quelle = {n: _abweichungen(archiv[n], messwerte, groesse, bereich) for n in namen}
        gemeinsam = set.intersection(*(set(a) for a in je_quelle.values())) if je_quelle else set()
        if gemeinsam:
            ergebnis[bereich] = {
                n: Treffer(len(gemeinsam), sum(abs(a[z]) for z in gemeinsam) / len(gemeinsam),
                           sum(a[z] for z in gemeinsam) / len(gemeinsam))
                for n, a in je_quelle.items()
            }
    return ergebnis


def gemessener_uv(archiv: dict, strahlung: dict[datetime, float]) -> dict[datetime, float]:
    """
    Der UV-Index je voller Stunde bei Tag, wie er sich aus der gemessenen Sonnenstrahlung ergibt: Offene Messwerte für Wien gibt
    es nicht. Der bei klarem Himmel kommt aus dem Archiv, je Stunde aus der jüngsten Vorhersage von MET Norway.
    """
    klar: dict[float, float] = {}
    for eintrag in (e for _, e in sorted(archiv.get(modell.METNO, {}).items(), key=lambda z: modell.zeitpunkt(z[0], "archiv"))):
        ab = modell.zeitpunkt(eintrag["ab"], "archiv.ab").timestamp()
        klar |= {ab + 3600 * i: w for i, w in enumerate(eintrag.get("uv_klar", ())) if w}

    def stunde(z: float, **werte) -> Stunde:
        return Stunde(datetime.fromtimestamp(z, timezone.utc), 0.0, None, True, None, **werte)

    gemessen = tuple(stunde(z.timestamp(), strahlung=w) for z, w in strahlung.items())
    return {s.zeit: s.uv for s in uv.mit_uv(gemessen, tuple(stunde(z, uv_klar=w) for z, w in klar.items()), None) if s.uv}
