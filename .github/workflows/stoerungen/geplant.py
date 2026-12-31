# -*- coding: utf-8 -*-
"""
Geplant: was von den abgelegten Meldungen noch gilt, wenn der Feed an keiner Adresse zu haben ist oder seit Stunden nicht mehr
erneuert wurde (Baustellen, verlegte Haltestellen, Veranstaltungen …).

Dann zeigen die Seiten nur Geplantes (Wunsch des Nutzers, 29.12.2026): Es gilt noch Tage oder Monate, eine
Fahrtbehinderung von vorhin dagegen ist wahrscheinlich längst vorbei.

Der Feed kennzeichnet Geplantes nicht. Erkennbar ist es an den Zeiten; geprüft mit allen 3801 Fassungen des Feeds vom
14.10. bis 29.12.2026: Von rund 1200 Einsätzen, Unfällen und Schäden dieser Zeit wären vier als geplant durchgegangen
(meist zusammen mit einer Baustelle in einer Meldung). Im Zweifel fehlt lieber eine Baustelle.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, time, timedelta

from .meldung import Feed, Meldung

# „Seit 09:32“: So kennzeichnet der Feed, was heute überraschend begonnen hat
_UHRZEIT = re.compile(r"\d:\d\d")

# So lange im Voraus steht das Ende nur bei Geplantem fest
LANG = timedelta(days=14)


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


def nur_geplantes(feed: Feed, jetzt: datetime) -> Feed:
    """Der Feed nur mit den geplanten Meldungen, die jetzt noch gelten; er kann leer sein."""
    geplante = (_ohne_heute(m, feed.stand) for m in feed.meldungen if ist_geplant(m))
    return replace(feed, meldungen=tuple(m for m in geplante if m.ende is None or m.ende > jetzt))
