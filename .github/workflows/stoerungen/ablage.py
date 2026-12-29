# -*- coding: utf-8 -*-
"""
Ablage: alle Meldungen des Feeds und sein Stand, mitveröffentlicht als stoerungen/geplant.json.

Quelle → Ablage → Anzeige: Die Seiten entstehen immer aus der Ablage, auch wenn der Feed da ist. So prüft jeder Lauf
den Weg mit, auf den es bei einem Ausfall ankommt (Wunsch des Nutzers, 29.12.2026). Hier steht deshalb alles so, wie der
Feed es nennt, samt den Zeitpunkten. Was davon nach einem Ausfall noch gezeigt wird, entscheidet erst geplant.py.

Der Dateiname stammt aus der Zeit, als nur Geplantes darin stand. Er und das Feld „stand“ bleiben, weil auch andere
sie lesen.

Die Datei muss in jedem Deploy dabei sein, sonst ist sie weg (siehe stoerungen_schritt.sh).
"""

from __future__ import annotations

import json
from datetime import datetime

from . import herkunft
from .meldung import WIEN, Feed, Meldung

DATEI = "geplant.json"

_TEXTE = ("titel", "text", "zeit", "quelle")
_ZEITPUNKTE = ("gemeldet", "beginn", "ende")


class AblageFehler(Exception):
    """Die abgelegten Meldungen sind unbrauchbar. Der Text nennt nur den Fehlertyp, keine Inhalte."""


def packen(feed: Feed) -> str:
    meldungen = [
        {"linien": m.linien, **{name: getattr(m, name) for name in _TEXTE},
         **{name: zeit.isoformat() if (zeit := getattr(m, name)) else None for name in _ZEITPUNKTE}}
        for m in feed.meldungen
    ]
    return json.dumps({"stand": feed.stand.isoformat(), "hinweise": herkunft.HINWEISE, "meldungen": meldungen},
                      ensure_ascii=False, indent=1) + "\n"


def _zeitpunkt(wert: str) -> datetime:
    zeitpunkt = datetime.fromisoformat(wert)
    if zeitpunkt.tzinfo is None:
        raise ValueError("Zeitpunkt ohne Zeitzone")
    return zeitpunkt.astimezone(WIEN)


def _meldung(eintrag: dict) -> Meldung:
    texte = {name: eintrag[name] for name in _TEXTE}
    linien = tuple(eintrag["linien"])
    if not all(isinstance(wert, str) for wert in (*texte.values(), *linien)):
        raise ValueError("kein Text")
    zeitpunkte = {name: _zeitpunkt(eintrag[name]) if eintrag[name] else None for name in _ZEITPUNKTE}
    return Meldung(linien=linien, **texte, **zeitpunkte)


def auspacken(inhalt: str) -> Feed:
    """Der Feed, wie er abgelegt wurde."""
    try:
        daten = json.loads(inhalt)
        return Feed(stand=_zeitpunkt(daten["stand"]), meldungen=tuple(_meldung(e) for e in daten["meldungen"]))
    except (ValueError, KeyError, TypeError) as e:
        raise AblageFehler(type(e).__name__) from None
