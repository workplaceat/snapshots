# -*- coding: utf-8 -*-
"""
Filter: Welche Termine der ICS-Datei werden veröffentlicht (Entscheidung des Nutzers, siehe CLAUDE.md)?

Nur Küchendienste, also Termine mit einem der Begriffe aus ANZUZEIGENDE_BEGRIFFE im Titel; als privat oder
vertraulich markierte Termine nie, auch nicht deren geänderte Einzeltermine (sie erben die Klasse über die UID).
"""

from __future__ import annotations

import unicodedata

# Nur Termine mit diesen Begriffen im Titel werden angezeigt (Groß-/Kleinschreibung egal).
ANZUZEIGENDE_BEGRIFFE = ("Küchendienst",)

# Termine mit dieser Klassifizierung werden nie angezeigt.
AUSGEBLENDETE_KLASSEN = {"PRIVATE", "CONFIDENTIAL"}


def _normalisieren(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


_BEGRIFFE_NORMALISIERT = tuple(_normalisieren(b) for b in ANZUZEIGENDE_BEGRIFFE)


def ist_ausgeblendete_klasse(component) -> bool:
    klasse = str(component.get("class") or "").strip().upper()
    return klasse in AUSGEBLENDETE_KLASSEN


def soll_angezeigt_werden(component, ausgeblendete_uids: set[str] | frozenset[str] = frozenset()) -> bool:
    """
    Filter: nur gewünschte Titel, nie private/vertrauliche Termine.

    ausgeblendete_uids: UIDs von Serien mit CLASS:PRIVATE/CONFIDENTIAL. Geänderte
    Einzeltermine (RECURRENCE-ID) tragen oft kein eigenes CLASS und erben die Klasse
    der Serie über die UID.
    """
    if ist_ausgeblendete_klasse(component):
        return False
    uid = str(component.get("uid") or "").strip()
    if uid and uid in ausgeblendete_uids:
        return False
    titel = _normalisieren(str(component.get("summary") or ""))
    return any(begriff in titel for begriff in _BEGRIFFE_NORMALISIERT)
