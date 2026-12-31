"""
Vergleichen und Rechnen mit Zeitpunkten, auch in der Nacht der Zeitumstellung.

Python rechnet innerhalb einer Zeitzone mit der Wanduhr: Ende Oktober gibt es die Stunde ab 2 Uhr zweimal, und beide wären
gleich; Ende März fehlt sie, und zwischen 1 und 3 Uhr lägen zwei Stunden statt einer. Alle Zeiten hier sind in Wiener Ortszeit
(modell.py). Wer sie vergleicht oder voneinander abzieht, tut das deshalb über dieses Modul oder über timestamp().
"""

from __future__ import annotations

from datetime import datetime, timedelta


def vergangen(von: datetime, bis: datetime) -> timedelta:
    """So viel Zeit liegt wirklich dazwischen; negativ, wenn `bis` davor liegt."""
    return timedelta(seconds=bis.timestamp() - von.timestamp())


def ist_nach(zeit: datetime, andere: datetime) -> bool:
    return zeit.timestamp() > andere.timestamp()


def plus(zeit: datetime, dauer: timedelta) -> datetime:
    """So viel später, in derselben Zeitzone (mit negativer Dauer: früher)."""
    return datetime.fromtimestamp(zeit.timestamp() + dauer.total_seconds(), zeit.tzinfo)
