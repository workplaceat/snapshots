"""
Vergleich: Wie gut haben die Quellen getroffen? Archivierte Vorhersagen (archiv.py) gegen die Messwerte der Station.
„Angezeigt“ ist, was die Seiten nach dem Abgleich (abgleich.py) daraus gemacht haben.

Verglichen wird je Vorlaufzeit (Stunden zwischen Abruf und vorhergesagter Stunde): Eine Vorhersage für die nächste
Stunde ist immer besser als eine für übermorgen. Damit keine Quelle leichtere Stunden erwischt, zählen nur Stunden, für
die im selben Bereich alle verglichenen Quellen eine Vorhersage haben. Der Nowcast reicht nur drei Stunden und wird nur
dort verglichen. Über zwei Tage hinaus steht nur der Deutsche Wetterdienst im Archiv.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

from . import modell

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
        for i, wert in enumerate(eintrag[groesse]):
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
                 if archiv.get(n) and (n != modell.NOWCAST or bereich == NOWCAST_BEREICH)]
        je_quelle = {n: _abweichungen(archiv[n], messwerte, groesse, bereich) for n in namen}
        gemeinsam = set.intersection(*(set(a) for a in je_quelle.values())) if je_quelle else set()
        if gemeinsam:
            ergebnis[bereich] = {
                n: Treffer(len(gemeinsam), sum(abs(a[z]) for z in gemeinsam) / len(gemeinsam),
                           sum(a[z] for z in gemeinsam) / len(gemeinsam))
                for n, a in je_quelle.items()
            }
    return ergebnis
