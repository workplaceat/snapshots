# -*- coding: utf-8 -*-
"""
Geplant: die geplanten Meldungen (Baustellen, verlegte Haltestellen, Veranstaltungen …), mitveröffentlicht als
stoerungen/geplant.json.

Ist der Feed an keiner Adresse zu haben, entstehen die Seiten daraus (Wunsch des Nutzers, 29.12.2026): Geplantes gilt
noch Tage oder Monate, eine Fahrtbehinderung von vorhin dagegen ist dann wahrscheinlich längst vorbei. Aktuelle Meldungen
kommen deshalb gar nicht erst in die Datei.

Der Feed kennzeichnet Geplantes nicht. Erkennbar ist es an den Zeiten; geprüft mit allen 3801 Fassungen des Feeds vom
14.10. bis 29.12.2026: Von rund 1200 Einsätzen, Unfällen und Schäden dieser Zeit wären vier als geplant durchgegangen
(meist zusammen mit einer Baustelle in einer Meldung). Im Zweifel fehlt lieber eine Baustelle.

Die Datei muss in jedem Deploy dabei sein, sonst ist sie weg (siehe stoerungen_schritt.sh).
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import datetime, time, timedelta

from . import herkunft
from .meldung import Feed, Meldung

# „Seit 09:32“: So kennzeichnet der Feed, was heute überraschend begonnen hat
_UHRZEIT = re.compile(r"\d:\d\d")

# So lange im Voraus steht das Ende nur bei Geplantem fest
LANG = timedelta(days=14)


class AblageFehler(Exception):
    """Die abgelegten Meldungen sind unbrauchbar. Der Text nennt nur den Fehlertyp, keine Inhalte."""


def ist_geplant(m: Meldung) -> bool:
    if not m.zeit or _UHRZEIT.search(m.zeit) or m.beginn is None:
        return False
    if m.gemeldet is not None and m.gemeldet.date() < m.beginn.date():
        return True   # schon am Tag davor angekündigt
    if m.ende is not None and m.ende - m.beginn >= LANG:
        return True
    # Beginn um Mitternacht heißt: Es ist nur der Tag bekannt, also geplant; eine Störung beginnt mit einer Uhrzeit.
    # Die ÖBB nennt auch bei Störungen nur den Tag.
    return m.quelle not in ("", "ÖBB") and m.beginn.time() == time.min


def _ohne_heute(m: Meldung, stand: datetime) -> Meldung:
    """Morgen wäre „heute“ falsch: aus „Seit heute“ wird das Datum (wie im Feed am nächsten Tag), „Heute“ endet um Mitternacht."""
    if m.zeit.casefold() == "seit\u00a0heute":
        return replace(m, zeit=f"Seit\u00a0{m.beginn:%d.%m.}")
    if "heute" in m.zeit.casefold():
        mitternacht = datetime.combine(stand.date() + timedelta(days=1), time.min, stand.tzinfo)
        return replace(m, ende=min(m.ende or mitternacht, mitternacht))
    return m


def packen(feed: Feed) -> str:
    """Die geplanten Meldungen des Feeds und sein Stand."""
    meldungen = [
        {"linien": m.linien, "titel": m.titel, "text": m.text, "zeit": m.zeit, "quelle": m.quelle,
         "ende": m.ende.isoformat() if m.ende else None}
        for m in (_ohne_heute(m, feed.stand) for m in feed.meldungen if ist_geplant(m))
    ]
    return json.dumps({"stand": feed.stand.isoformat(), "hinweise": herkunft.HINWEISE, "meldungen": meldungen},
                      ensure_ascii=False, indent=1) + "\n"


def _zeitpunkt(wert: str) -> datetime:
    zeitpunkt = datetime.fromisoformat(wert)
    if zeitpunkt.tzinfo is None:
        raise ValueError("Zeitpunkt ohne Zeitzone")
    return zeitpunkt


def _meldung(eintrag: dict) -> Meldung:
    texte = {name: eintrag[name] for name in ("titel", "text", "zeit", "quelle")}
    linien = tuple(eintrag["linien"])
    if not all(isinstance(wert, str) for wert in (*texte.values(), *linien)):
        raise ValueError("kein Text")
    return Meldung(linien=linien, ende=_zeitpunkt(eintrag["ende"]) if eintrag["ende"] else None, **texte)


def auspacken(inhalt: str, jetzt: datetime) -> Feed:
    """Ein Feed nur aus den abgelegten Meldungen, die jetzt noch gelten; er kann leer sein."""
    try:
        daten = json.loads(inhalt)
        alle = [_meldung(eintrag) for eintrag in daten["meldungen"]]
        return Feed(stand=_zeitpunkt(daten["stand"]), meldungen=tuple(m for m in alle if m.ende is None or m.ende > jetzt))
    except (ValueError, KeyError, TypeError) as e:
        raise AblageFehler(type(e).__name__) from None
