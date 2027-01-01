"""Formatierung von Zahlen, Uhrzeiten und Datum (Deutsch, Wiener Ortszeit)."""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Optional

WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
WOCHENTAGE_KURZ = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
MONATE = ("Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember")

MINUS = "−"  # echtes Minuszeichen, gleich breit wie das Plus, besser lesbar auf dem TV
STRICH = "–"      # für fehlende Werte


# Mengen darunter werden als „0 mm“ angezeigt
KEIN_NIEDERSCHLAG = 0.05


def runden(wert: float) -> int:
    """Kaufmännisch runden (0,5 von null weg), ohne „−0“."""
    r = int(math.floor(abs(wert) + 0.5))
    return -r if wert < 0 and r else r


def ganzzahl(wert: Optional[float]) -> str:
    if wert is None:
        return STRICH
    r = runden(wert)
    return f"{MINUS}{-r}" if r < 0 else str(r)


def grad(wert: Optional[float]) -> str:
    """−2°"""
    return STRICH if wert is None else f"{ganzzahl(wert)}°"


def prozent(wert: Optional[float]) -> str:
    return STRICH if wert is None else f"{runden(wert)} %"


def km_h(wert: Optional[float]) -> str:
    return STRICH if wert is None else f"{runden(wert)} km/h"


def uv_index(wert: Optional[float]) -> str:
    return STRICH if wert is None else str(runden(wert))


def uv_stufe(wert: float) -> str:
    """Die Stufen der WHO, wie das österreichische UV-Messnetz sie nennt. Es zählt der Wert, der dasteht, also der gerundete."""
    return next(name for ab, name in ((11, "extrem"), (8, "sehr hoch"), (6, "hoch"), (3, "mäßig"), (0, "niedrig"))
                if runden(wert) >= ab)


def millimeter(wert: Optional[float]) -> str:
    """0,4 mm / 12 mm (unter 10 mm eine Nachkommastelle)"""
    if wert is None:
        return STRICH
    if wert < KEIN_NIEDERSCHLAG:
        return "0 mm"
    zehntel = runden(round(wert * 10, 6))  # innen nur das Rauschen der Gleitkommarechnung: 2,9499999… mm sind 2,95
    return f"{zehntel // 10},{zehntel % 10} mm" if zehntel < 100 else f"{runden(wert)} mm"


def uhrzeit(zeit: Optional[datetime]) -> str:
    return STRICH if zeit is None else zeit.strftime("%H:%M")


def stunde(zeit: datetime) -> str:
    """14 Uhr"""
    return f"{zeit.hour} Uhr"


def datum_lang(tag: date) -> str:
    """Donnerstag, 3. Dezember 2026"""
    return f"{WOCHENTAGE[tag.weekday()]}, {tag.day}. {MONATE[tag.month - 1]} {tag.year}"


def datum_kurz(tag: date) -> str:
    """3.12."""
    return f"{tag.day}.{tag.month}."


def tagesname(tag: date, heute: date, kurz: bool = False) -> str:
    """„Heute“, „Morgen“ oder der Wochentag."""
    abstand = (tag - heute).days
    if abstand == 0:
        return "Heute"
    if abstand == 1 and not kurz:
        return "Morgen"
    return (WOCHENTAGE_KURZ if kurz else WOCHENTAGE)[tag.weekday()]
