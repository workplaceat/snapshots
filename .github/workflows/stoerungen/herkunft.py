# -*- coding: utf-8 -*-
"""
Herkunft: die Quellenangabe, die unter jeder Meldung steht.

Die Meldungstexte gehören ihren Quellen (siehe NOTICE.md in Origamihase/wien-oepnv): Wiener Linien und Stadt Wien
unter CC BY 4.0 – verlangt sind Quelle, Lizenz mit Link und der Hinweis auf die Bearbeitung –, die ÖBB ohne offene
Lizenz. Für die Verspätungen der S-Bahn-Stammstrecke verlangt der Vertrag mit der VAO den genannten Satz.
Der Link zur Lizenz steht im Kopf jeder Seite (<link rel="license">, unsichtbar) und auf der Übersicht.
"""

from __future__ import annotations

CC_BY = "https://creativecommons.org/licenses/by/4.0/"
HINWEISE = "https://github.com/Origamihase/wien-oepnv/blob/main/NOTICE.md"

_BEARBEITET = "gekürzt und bearbeitet, ohne Gewähr"

_OFFEN = {   # CC BY 4.0
    "Wiener Linien": f"Quelle: Wiener Linien – data.wien.gv.at (CC BY 4.0), {_BEARBEITET}",
    "Stadt Wien": f"Quelle: Stadt Wien – data.wien.gv.at (CC BY 4.0), {_BEARBEITET}",
}
_ANDERE = {
    "ÖBB": f"Quelle: © ÖBB, {_BEARBEITET}",
    "VOR/VAO": "Grundlage: VAO-„Start“-Zugang der Verkehrsauskunft Österreich VAO GmbH, ohne Gewähr",
}


def angabe(quelle: str) -> str:
    """Text der Quellenangabe; eine unbekannte Quelle wird nur genannt, ohne Quelle gibt es keine Angabe."""
    bekannt = _OFFEN.get(quelle) or _ANDERE.get(quelle)
    return bekannt or (f"Quelle: {quelle}, {_BEARBEITET}" if quelle else "")


def lizenz_link(quelle: str) -> str:
    """Adresse der Lizenz, falls die Quelle unter einer offenen Lizenz steht, sonst leer."""
    return CC_BY if quelle in _OFFEN else ""
