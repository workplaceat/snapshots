# -*- coding: utf-8 -*-
"""
Eine Meldung des Feeds, zerlegt in das, was auf der Seite an verschiedenen Stellen steht.

Der Feed (Origamihase/wien-oepnv) liefert je Meldung zwei Texte in fester Form:

    Titel         „U6: Neue Donau Bahnsteigsanierung“, „1A/2A/3A: Weihnachtseinkaufstage“,
                  bei der Bahn oft ohne Linie: „Wien Meidling ↔ Mödling“
    Beschreibung  „Wegen Sanierung … hält die Linie … [Bis 15.03.2027]“; die Zeitangabe in eckigen Klammern steht
                  immer am Ende, vor ihr kann der Text auch fehlen

Passt ein Text nicht zu dieser Form, geht nichts verloren: Er steht dann unzerlegt da.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

WIEN = ZoneInfo("Europe/Vienna")

# Eine Linie: U6, S80, REX41, 13A, N91R, 26E, 71 … oder nur Großbuchstaben (D, O, LB)
_LINIE = r"(?:[A-ZÄÖÜ]{0,4}\d{1,3}[A-Z]{0,2}|[A-ZÄÖÜ]{1,4})"
_TITEL = re.compile(rf"({_LINIE}(?:\s*/\s*{_LINIE})*):\s+(\S.*)", re.DOTALL)
_TEXT = re.compile(r"(.*?)\s*\[([^\[\]]+)\]\s*", re.DOTALL)
# Zeilenumbrüche und mehrfache Leerzeichen; das geschützte Leerzeichen (U+00A0) der Zeitangabe bleibt
_LEERRAUM = re.compile(r"[ \t\r\n]+")
# „22:30 Uhr“, „10 Minuten“: Zahl und Einheit bleiben in derselben Zeile
_VOR_EINHEIT = re.compile(r"(?<=\d) (?=(?:Uhr|min|Minuten|Meter)\b)")


@dataclass(frozen=True)
class Meldung:
    linien: tuple[str, ...]   # leer, wenn der Titel keine Linie nennt
    titel: str
    text: str                 # kann leer sein
    zeit: str                 # „Bis 15.03.2027“, „Heute“, „Seit 09:32“ (ohne Klammern), kann leer sein
    quelle: str               # „Wiener Linien“, „ÖBB“ …, leer, wenn der Feed keine nennt
    # Zeitpunkte in Wiener Zeit, None, wenn der Feed keinen nennt; nicht angezeigt, nur für geplant.py
    gemeldet: datetime | None = None
    beginn: datetime | None = None
    ende: datetime | None = None


@dataclass(frozen=True)
class Feed:
    stand: datetime           # wann der Feed zuletzt erstellt wurde (lastBuildDate)
    meldungen: tuple[Meldung, ...]


def glaetten(text: str | None) -> str:
    return _VOR_EINHEIT.sub("\u00a0", _LEERRAUM.sub(" ", text or "").strip())


def titel_zerlegen(titel: str) -> tuple[tuple[str, ...], str]:
    """„1/71/D: Rathausplatz“ → (("1", "71", "D"), "Rathausplatz"); ohne Linie: ((), Titel)."""
    treffer = _TITEL.fullmatch(titel)
    if not treffer:
        return (), titel
    linien = (linie.strip() for linie in treffer.group(1).split("/"))
    return tuple(dict.fromkeys(linien)), treffer.group(2)


def text_zerlegen(beschreibung: str) -> tuple[str, str]:
    """„Wegen … ein. [Bis 15.03.2027]“ → („Wegen … ein.“, „Bis 15.03.2027“); ohne Zeitangabe: (Text, "")."""
    treffer = _TEXT.fullmatch(beschreibung)
    if not treffer:
        return beschreibung, ""
    return treffer.group(1), treffer.group(2).strip()


def meldung(titel: str | None, beschreibung: str | None, quelle: str | None, **zeitpunkte: datetime | None) -> Meldung:
    linien, ueberschrift = titel_zerlegen(glaetten(titel))
    text, zeit = text_zerlegen(glaetten(beschreibung))
    return Meldung(linien=linien, titel=ueberschrift, text=text, zeit=zeit, quelle=glaetten(quelle), **zeitpunkte)
