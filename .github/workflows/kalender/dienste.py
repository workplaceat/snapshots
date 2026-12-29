# -*- coding: utf-8 -*-
"""
Dienste: wer in der angezeigten Woche Küchendienst hat (für die Seite public/kuechendienst/).

Grundlage sind die Termine der Woche, wie sie der Sammler liefert (also schon gefiltert: nie privat oder
vertraulich, Serien, Absagen und Ausnahmen berücksichtigt). Hier zählen nur Termine, deren Titel mit „Küchendienst“
beginnt. Er hat im Kalender die Form „Küchendienst <Küche>- <Wer>“, z. B. „Küchendienst Küche Nord- Team A“:
Der Trenner ist ein Bindestrich mit Leerzeichen auf mindestens einer Seite, damit Namen wie „E-Commerce“
ganz bleiben. Fehlt der Trenner, steht alles nach „Küchendienst“ als „Wer“ da (ohne Küche).

Gleiche Einträge an mehreren Tagen werden zu einem zusammengefasst (mit ihren Tagen).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

BEGRIFF = "Küchendienst"

# Wie in filter.py: danach nur ein Leerzeichen, davor höchstens ein Satzzeichen, oder das Ende. „Küchendienst-Besprechung“
# ist ein anderer Termin.
_BEGRIFF_RE = re.compile(re.escape(BEGRIFF) + r"(?=[:;,–—-]?(?:\s|$))", re.IGNORECASE)
# Bindestrich oder Gedankenstrich mit Leerzeichen auf mindestens einer Seite
_TRENNER_RE = re.compile(r"\s*[-–—]\s+|\s+[-–—]\s*")
_RAND = " \t:;,-–—"

WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag")


@dataclass(frozen=True)
class Dienst:
    kueche: str              # leer, wenn der Titel keine Küche nennt
    wer: str                 # leer, wenn der Titel nur „Küchendienst“ lautet
    tage: Tuple[date, ...]   # aufsteigend, nur Mo–Fr der angezeigten Woche


def titel_zerlegen(titel: str) -> Optional[Tuple[str, str]]:
    """(Küche, Wer) aus einem Termintitel (Klartext); None, wenn es kein Küchendienst ist."""
    text = " ".join(unicodedata.normalize("NFC", titel).split())
    treffer = _BEGRIFF_RE.match(text)
    if not treffer:
        return None
    rest = text[treffer.end():].strip(_RAND)
    teile = _TRENNER_RE.split(rest, maxsplit=1)
    if len(teile) == 2 and teile[0].strip(_RAND) and teile[1].strip(_RAND):
        return teile[0].strip(_RAND), teile[1].strip(_RAND)
    return "", rest


def kuechendienste(week_events: Dict[date, List[Dict[str, Any]]]) -> List[Dienst]:
    """Alle Küchendienste der Woche, sortiert nach erstem Tag, Küche und Wer."""
    tage: Dict[Tuple[str, str], set] = {}
    for tag, events in week_events.items():
        for ev in events:
            zerlegt = titel_zerlegen(ev["summary"])
            if zerlegt is not None:
                tage.setdefault(zerlegt, set()).add(tag)
    dienste = [Dienst(kueche, wer, tuple(sorted(t))) for (kueche, wer), t in tage.items()]
    dienste.sort(key=lambda d: (d.tage[0], d.kueche.casefold(), d.wer.casefold()))
    return dienste


def tage_text(tage: Tuple[date, ...], montag: date) -> str:
    """„Montag bis Freitag“, „Dienstag bis Donnerstag“, „Montag, Mittwoch“ oder „Freitag“."""
    nummern = sorted({(t - montag).days for t in tage if 0 <= (t - montag).days < len(WOCHENTAGE)})
    if not nummern:
        return ""
    if len(nummern) >= 2 and nummern == list(range(nummern[0], nummern[-1] + 1)):
        return f"{WOCHENTAGE[nummern[0]]} bis {WOCHENTAGE[nummern[-1]]}"
    return ", ".join(WOCHENTAGE[n] for n in nummern)
