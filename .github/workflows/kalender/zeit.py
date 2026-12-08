# -*- coding: utf-8 -*-
"""
Zeit: ICS-Zeitwerte nach Wiener Zeit umrechnen und Serienregeln (RRULE) bauen.

Serien werden in der Zeitzone ihres DTSTART expandiert (RFC 5545), erst die einzelnen Vorkommen
werden nach Europe/Vienna umgerechnet (siehe CLAUDE.md, „Technische Hinweise“).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr


def to_local(dt_raw: date | datetime, tz_local: ZoneInfo) -> datetime:
    """
    Normalisiert ICS-Zeitwerte nach lokaler Zeit.
    - DATE (Ganztag): 00:00 lokale Zeit
    - DATETIME mit/ohne tzinfo: in lokale Zeit umrechnen (naiv = lokal)
    """
    if isinstance(dt_raw, date) and not isinstance(dt_raw, datetime):
        return datetime.combine(dt_raw, time.min, tzinfo=tz_local)
    if isinstance(dt_raw, datetime):
        if dt_raw.tzinfo is None:
            return dt_raw.replace(tzinfo=tz_local).astimezone(tz_local)
        return dt_raw.astimezone(tz_local)
    # Kein Datum und keine Uhrzeit (z. B. ein Zeitraum): Fehler, damit der Termin übersprungen und als
    # fehlerhaft gezählt wird. Früher stand hier „jetzt“ – der Termin erschien dann still zur Laufzeit.
    raise TypeError("kein Datum und keine Uhrzeit")


def rdate_zeitraum(
    dt_raw: date | datetime | tuple, dauer: timedelta, tz_local: ZoneInfo
) -> tuple[datetime, datetime]:
    """
    Beginn und Ende (lokal) eines zusätzlichen Termins aus RDATE.

    RDATE ist ein Datum, eine Uhrzeit (Dauer wie der Serientermin) oder ein Zeitraum
    (VALUE=PERIOD: Beginn/Ende oder Beginn/Dauer, RFC 5545).
    """
    if isinstance(dt_raw, tuple):
        if len(dt_raw) != 2:
            raise TypeError("Zeitraum ohne Beginn und Ende")
        beginn, ende_oder_dauer = dt_raw
        start = to_local(beginn, tz_local)
        if isinstance(ende_oder_dauer, timedelta):
            return start, start + ende_oder_dauer
        return start, to_local(ende_oder_dauer, tz_local)
    start = to_local(dt_raw, tz_local)
    return start, start + dauer


def is_all_day_component(component) -> bool:
    """Erkennt All-Day-Events am dtstart-Typ."""
    dtstart = component.get("dtstart")
    if not dtstart:
        return False
    v = dtstart.dt
    return isinstance(v, date) and not isinstance(v, datetime)


def serien_start(dt_raw: date | datetime, tz_local: ZoneInfo) -> datetime:
    """
    DTSTART für die Expansion einer Serie, in der Zeitzone des DTSTART.

    Laut RFC 5545 wird eine Serie in der Zeitzone ihres DTSTART expandiert: Eine Serie
    in UTC bleibt über die Zeitumstellung hinweg auf derselben UTC-Zeit (in Wien also
    eine Stunde verschoben), eine Serie mit TZID behält ihre Ortszeit. Erst die
    einzelnen Vorkommen werden danach nach Europe/Vienna umgerechnet.
    - DATE (Ganztag) und "floating" Zeiten (ohne Zone) gelten als lokale Zeit.
    """
    if isinstance(dt_raw, datetime):
        if dt_raw.tzinfo is None:
            return dt_raw.replace(tzinfo=tz_local)
        return dt_raw
    return datetime.combine(dt_raw, time.min, tzinfo=tz_local)


def build_rrules(rrule_prop, start: datetime) -> list:
    """
    Baut dateutil-Regeln aus RRULE-Properties.

    start ist der Serienbeginn in der Zeitzone des DTSTART (siehe serien_start).

    dateutil verlangt bei zeitzonenbehaftetem DTSTART ein UNTIL in UTC. Laut RFC 5545
    ist UNTIL bei Ganztagsserien aber ein reines Datum, bei "floating" Terminen eine
    Zeit ohne Zone. UNTIL wird deshalb hier selbst nach UTC umgerechnet.
    """
    props = rrule_prop if isinstance(rrule_prop, list) else [rrule_prop]
    rules = []
    for prop in props:
        recur = prop.copy()
        until_raw = None
        for key in list(recur.keys()):
            if key.upper() == "UNTIL":
                values = recur.pop(key)
                until_raw = values[0] if isinstance(values, list) else values

        rule = rrulestr(recur.to_ical().decode(), dtstart=start)
        if until_raw is not None:
            if isinstance(until_raw, datetime):
                # UNTIL ohne Zone gilt in der Zeitzone des Serienbeginns
                until_aware = until_raw if until_raw.tzinfo else until_raw.replace(tzinfo=start.tzinfo)
            else:
                # Datum: UNTIL ist inklusive → bis Tagesende
                until_aware = datetime.combine(until_raw, time.max, tzinfo=start.tzinfo)
            rule = rule.replace(until=until_aware.astimezone(timezone.utc))
        rules.append(rule)
    return rules
