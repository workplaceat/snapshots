# -*- coding: utf-8 -*-
"""
Filter: Welche Termine der ICS-Datei werden veröffentlicht (Entscheidung des Nutzers, siehe CLAUDE.md)?

Nur Küchendienste, also Termine, deren Titel mit einem der Begriffe aus ANZUZEIGENDE_BEGRIFFE beginnt; als privat,
persönlich oder vertraulich markierte Termine nie, auch nicht deren geänderte Einzeltermine (sie erben die Klasse über die UID).
"""

from __future__ import annotations

import re
import unicodedata

# Nur Termine, deren Titel mit einem dieser Wörter beginnt, werden angezeigt (Groß-/Kleinschreibung egal).
# „Besprechung Küchendienst“, „Küchendienstplan“ oder „Küchendienst-Besprechung“ sind andere Termine: Nach dem Wort darf
# nur ein Leerzeichen folgen, davor höchstens ein Satzzeichen („Küchendienst: …“, „Küchendienst- …“), oder nichts mehr.
ANZUZEIGENDE_BEGRIFFE = ("Küchendienst",)

# Angezeigt wird nur, was keine Klassifizierung (CLASS) trägt oder diese. Eine unbekannte zählt laut RFC 5545 wie PRIVATE;
# Outlook schreibt für „Persönlich“ zum Beispiel X-PERSONAL.
OEFFENTLICHE_KLASSE = "PUBLIC"


def _normalisieren(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


_TITELANFANG_RE = re.compile("|".join(rf"{re.escape(_normalisieren(b))}(?=[:;,–—-]?(?:\s|$))" for b in ANZUZEIGENDE_BEGRIFFE))


def ist_ausgeblendete_klasse(component) -> bool:
    """Trägt der Termin eine andere Klasse als PUBLIC? Bei mehreren Angaben genügt eine."""
    angaben = component.get("class")
    klassen = {str(k).strip().upper() for k in (angaben if isinstance(angaben, list) else [angaben or ""])}
    return not klassen <= {"", OEFFENTLICHE_KLASSE}


def soll_angezeigt_werden(component, ausgeblendete_uids: set[str] | frozenset[str] = frozenset()) -> bool:
    """
    Filter: nur gewünschte Titel, nie private/vertrauliche Termine.

    ausgeblendete_uids: UIDs von Serien mit einer nicht öffentlichen Klasse. Geänderte
    Einzeltermine (RECURRENCE-ID) tragen oft kein eigenes CLASS und erben die Klasse
    der Serie über die UID.
    """
    if ist_ausgeblendete_klasse(component):
        return False
    uid = str(component.get("uid") or "").strip()
    if uid and uid in ausgeblendete_uids:
        return False
    titel = _normalisieren(str(component.get("summary") or "")).strip()
    return _TITELANFANG_RE.match(titel) is not None
