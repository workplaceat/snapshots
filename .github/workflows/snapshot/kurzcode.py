# -*- coding: utf-8 -*-
"""
Kurzcodes: Was über einen Fehler gesagt werden darf.

Fehlertexte von Playwright und Chrome enthalten meist die Adresse der Seite. Ins Log kommt deshalb nie
ein Fehlertext, sondern nur ein fester Kurzcode (Liste in CLAUDE.md), der Typ einer Ausnahme oder der
Fehlercode von Chrome in festem Format.
"""

from __future__ import annotations

import re


class Fehlschlag(Exception):
    """Die Seite konnte nicht übernommen werden. grund ist ein fester Kurzcode ohne Adresse."""

    def __init__(self, grund: str, wiederholen: bool = True):
        super().__init__(grund)
        self.grund = grund
        self.wiederholen = wiederholen


def typname(exc: BaseException) -> str:
    """Nur der Typ – der Text einer Ausnahme kann die Adresse enthalten."""
    return re.sub(r"[^A-Za-z0-9_]", "", type(exc).__name__) or "Fehler"


# Der Code steht am Anfang der Meldung, bei Playwright hinter dem Namen des Aufrufs („Page.goto: “).
_NETZCODE = re.compile(r"(?:[A-Za-z_.]+: )?net::(ERR_[A-Z0-9_]{3,40})")


def netzcode(text: object) -> str | None:
    """
    Der Fehlercode von Chrome aus einem Fehlertext (z. B. ERR_CONNECTION_REFUSED) – nur dieses eine Wort
    in festem Format, nie der übrige Text. None, wenn die Meldung nicht mit einem Code beginnt.

    Gelesen wird nur der Anfang der Meldung: Weiter hinten nennt sie die Adresse der Seite, und ein Stück
    davon, das wie ein Code aussieht, darf nie als Kurzcode ins Log.
    """
    treffer = _NETZCODE.match(text if isinstance(text, str) else "")
    return treffer.group(1) if treffer else None
