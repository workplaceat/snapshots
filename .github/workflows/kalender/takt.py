# -*- coding: utf-8 -*-
"""
Takt: wann der Kalender wieder abgerufen wird.

Zweimal täglich genügt („und das ist schon sehr viel“, Nutzer, 29.12.2026): Der Küchendienst steht lange im Voraus fest.
Die Läufe dazwischen erstellen die Seite aus dem abgelegten Plan. Scheitert ein Abruf, bleibt er fällig, und der nächste
Lauf versucht es wieder.

Auch die Ausfallmeldung fragt hier nach (ausfall/frische.py). Nur Standardbibliothek.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

WIEN = ZoneInfo("Europe/Vienna")

# Der erste Lauf ab diesen Zeiten (Wien) ruft ab: morgens, bevor die TVs gebraucht werden, und zu Mittag. An Werktagen ist
# das 7:15 und 13:15 Uhr (siehe CLAUDE.md, „Bekanntes Problem“).
ABRUF_AB = (time(7), time(13))


def abruf_faellig(abgerufen: datetime, jetzt: datetime) -> bool:
    """Begann seit dem letzten Abruf eine der Zeiten in ABRUF_AB?"""
    jetzt = jetzt.astimezone(WIEN)
    zeiten = [datetime.combine(tag, zeit, WIEN) for tag in (jetzt.date() - timedelta(days=1), jetzt.date()) for zeit in ABRUF_AB]
    return abgerufen < max(zeit for zeit in zeiten if zeit <= jetzt)
