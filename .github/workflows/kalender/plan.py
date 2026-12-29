# -*- coding: utf-8 -*-
"""
Plan: die Küchendienste dieser und der nächsten Wochen, mitveröffentlicht als kuechendienst/plan.json.

Er ist die Ablage zwischen Quelle und Anzeige: Die Seite entsteht immer daraus. Lässt sich die ICS-Quelle nicht abrufen, ist
es der zuletzt veröffentlichte (Wunsch des Nutzers, 29.12.2026): Die Dienste sind
lange im Voraus geplant, also stimmt sie auch nach einem Wochenwechsel. Ohne den Plan bliebe das Team der Vorwoche stehen.

Die Datei ist öffentlich. Sie enthält deshalb nur, was auch auf der Seite steht (Küche, Wer, Tage), nie einen anderen
Termin und nie die ICS-Datei selbst. Sie muss in jedem Deploy dabei sein, sonst ist sie weg (siehe kalender_schritt.sh).
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Dict, List, Tuple

from .dienste import Dienst

# Diese Woche und die 52 danach. „Der Küchendienst ist so vorhersehbar, dass man im Prinzip bis zu einem Jahr vorpuffern
# kann“ (Nutzer, 29.12.2026); bis dahin waren es fünf Wochen.
WOCHEN = 53


class PlanFehler(Exception):
    """Der abgelegte Plan ist unbrauchbar oder reicht nicht bis zu dieser Woche."""


def packen(plan: Dict[date, List[Dienst]], abgerufen: datetime) -> str:
    """plan: Montag → Dienste der Woche; abgerufen: Zeit des Abrufs der ICS-Quelle."""
    wochen = {
        montag.isoformat(): [
            {"kueche": d.kueche, "wer": d.wer, "tage": [tag.isoformat() for tag in d.tage]} for d in dienste
        ]
        for montag, dienste in plan.items()
    }
    return json.dumps({"abgerufen": abgerufen.isoformat(timespec="seconds"), "wochen": wochen},
                      ensure_ascii=False, indent=1) + "\n"


def _dienst(eintrag: dict, montag: date) -> Dienst:
    kueche, wer = eintrag["kueche"], eintrag["wer"]
    tage = tuple(sorted(date.fromisoformat(tag) for tag in eintrag["tage"]))
    if not isinstance(kueche, str) or not isinstance(wer, str):
        raise ValueError("Küche oder Wer ist kein Text")
    if not tage or tage[0] < montag or tage[-1] > montag + timedelta(days=4):
        raise ValueError("Tage außerhalb der Woche")
    return Dienst(kueche, wer, tage)


def auspacken(inhalt: str, montag: date) -> Tuple[List[Dienst], datetime]:
    """(Dienste der Woche ab montag, Zeit des Abrufs)"""
    try:
        daten = json.loads(inhalt)
        abgerufen = datetime.fromisoformat(daten["abgerufen"])
        if abgerufen.tzinfo is None:
            raise ValueError("Abrufzeit ohne Zeitzone")
        # Eine Woche ohne Dienst steht als leere Liste im Plan; fehlt sie ganz, reicht er nicht so weit
        return [_dienst(eintrag, montag) for eintrag in daten["wochen"][montag.isoformat()]], abgerufen
    except (ValueError, KeyError, TypeError) as e:
        raise PlanFehler(type(e).__name__) from None
