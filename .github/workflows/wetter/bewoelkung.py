"""
Wie bewölkt eine trockene Stunde aussieht: die Stufe für ihr Symbol (wettercodes.SONNIG bis BEDECKT).

Bei Tag entscheidet, wie lange die Sonne nach der Vorhersage scheint, nicht die Gesamtbewölkung: Bei der zählen auch dünne
hohe Wolken voll, durch die sie scheint, und dann stand „Bedeckt“ an einem sonnigen Tag. Nachts und bei tiefer Sonne gilt
die Bewölkung. Woher die Zahlen kommen, steht in docs/wetter-auswertungen.md.
"""

from __future__ import annotations

from datetime import timedelta

from . import sonne, wettercodes
from .modell import Stunde
from .wettercodes import BEDECKT, STARK_BEWOELKT
from .zeitrechnung import plus

_STUNDE = timedelta(hours=1)


def stufe(s: Stunde) -> int:
    """Sieht die Quelle Niederschlag, zählt allein ihr Sonnenschein. Nebel bleibt, wenn die Sonne kaum durchkommt."""
    nach_wolken = wettercodes.ohne_niederschlag(s.code)  # type: ignore[arg-type]
    if s.sonne is None or not (sonne.steht_hoch(plus(s.zeit, -_STUNDE)) and sonne.steht_hoch(s.zeit)):
        return nach_wolken
    nach_sonne = wettercodes.nach_sonne(s.sonne)
    return nach_wolken if nach_wolken > BEDECKT and nach_sonne >= STARK_BEWOELKT else nach_sonne
