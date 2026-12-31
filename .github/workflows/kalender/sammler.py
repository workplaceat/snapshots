# -*- coding: utf-8 -*-
"""
Sammler: die Termine einer oder mehrerer Wochen (Mo–Fr, Wiener Zeit) aus den VEVENTs einer ICS-Datei.

Einzeltermine, Serien (RRULE, RDATE, EXDATE), Absagen (STATUS:CANCELLED) und geänderte Einzeltermine
(RECURRENCE-ID). Ein fehlerhafter Termin wird übersprungen und nur über seine laufende Nummer gemeldet,
nie mit Titel oder anderen Inhalten (öffentliche Logs).

Grenze: RANGE=THISANDFUTURE an der RECURRENCE-ID („dieser und alle folgenden“) wird nicht ausgewertet, geändert wird dann
nur das eine Vorkommen. Exchange schreibt diese Angabe nicht.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta
from typing import Any, Dict, Iterator, List, Tuple
from zoneinfo import ZoneInfo

from .filter import ist_ausgeblendete_klasse, soll_angezeigt_werden
from .zeit import build_rrules, is_all_day_component, rdate_zeitraum, serien_start, to_local


def add_event_local(
    week_events: Dict[date, List[Dict[str, Any]]],
    component,
    start_local: datetime,
    end_local: datetime,
    summary: str,
    location: str,
    week_days_local: set[date],
    event_uid: str | None,
) -> None:
    """Fügt ein (ggf. mehrtägiges) Ereignis allen betroffenen lokalen Tagen hinzu."""
    # DTEND ist exklusiv: wenn 00:00 und Dauer > 0, gilt der Vortag als letzter voller Tag
    loop_end_date = end_local.date()
    if (is_all_day_component(component) or end_local.time() == time.min) and end_local > start_local:
        loop_end_date -= timedelta(days=1)

    current = start_local.date()
    while current <= loop_end_date:
        if current in week_days_local:
            # Veröffentlicht wird davon nur der Titel; Ort, Beginn und UID braucht nur _absage()
            event_data = {
                "summary": summary,
                "location": location,
                "start_time": start_local,
            }
            if event_uid:
                event_data["uid"] = event_uid
            week_events[current].append(event_data)
        current += timedelta(days=1)


def _uid(component) -> str:
    return str(component.get("uid") or "").strip()


def _als_liste(prop) -> list:
    return prop if isinstance(prop, list) else ([prop] if prop else [])


def termin_ende(component, start_local: datetime, tz_local: ZoneInfo) -> datetime:
    """Ende eines Termins (lokal): DTEND, sonst DTSTART + DURATION, sonst DTSTART."""
    dtend_prop = component.get("dtend")
    duration_prop = component.get("duration")
    if not dtend_prop and duration_prop:
        return start_local + duration_prop.dt
    dtend_raw = dtend_prop.dt if dtend_prop else component.get("dtstart").dt
    return to_local(dtend_raw, tz_local)


def ausnahmen(component, tz_local: ZoneInfo) -> tuple[set[datetime], set[date]]:
    """
    EXDATE eines Termins: Zeitpunkte (exakt) und reine Datumswerte (VALUE=DATE). Ein Datum
    schließt alle Vorkommen an diesem Kalendertag (Wiener Zeit) aus.
    """
    zeitpunkte: set[datetime] = set()
    tage: set[date] = set()
    for ex in _als_liste(component.get("exdate")):
        for d in ex.dts:
            if isinstance(d.dt, datetime):
                zeitpunkte.add(to_local(d.dt, tz_local))
            else:
                tage.add(d.dt)
    return zeitpunkte, tage


class WochenSammler:
    """
    Sammelt die Termine von `wochen` Wochen ab woche_start (je Mo–Fr, lokale Zeit) aus den VEVENTs einer ICS-Datei.

    Reihenfolge: zuerst Einzeltermine, Serien und Absagen, danach die geänderten
    Einzeltermine (RECURRENCE-ID). Fehlermeldungen nennen nur die laufende Nummer des
    Termins in der ICS-Datei, nie Titel oder andere Inhalte (die Action-Logs sind öffentlich).
    Ein fehlerhafter Termin wird übersprungen; die Nummern stehen danach in self.fehlerhafte.
    """

    def __init__(self, vevents: list, woche_start: datetime, tz_local: ZoneInfo, wochen: int = 1):
        self.vevents = vevents
        self.tz = tz_local
        self.woche_start = woche_start
        # Mo 00:00 – Fr 23:59:59 (der letzten Woche)
        self.woche_ende = woche_start + timedelta(weeks=wochen - 1, days=4, hours=23, minutes=59, seconds=59)
        self.wochentage = {woche_start.date() + timedelta(weeks=w, days=i) for w in range(wochen) for i in range(5)}
        self.week_events: Dict[date, List[Dict[str, Any]]] = {d: [] for d in self.wochentage}

        # De-Duping über (UID oder summary|location, Startzeit lokal; bei geänderten Einzelterminen die der RECURRENCE-ID)
        self.dedup_keys: set[tuple[str, str]] = set()
        self.abgesagt: set[tuple[str, str]] = set()

        # Laufende Nummern (ab 1) der Termine, die nicht verarbeitet werden konnten
        self.fehlerhafte: set[int] = set()

        # UIDs privater/vertraulicher Serien: deren Overrides erben die Klasse
        self.ausgeblendete_uids: set[str] = set()
        # UIDs abgesagter Reihen (STATUS:CANCELLED am Termin mit RRULE oder RDATE): auch deren Overrides entfallen
        self.abgesagte_uids: set[str] = set()
        # Overrides (RECURRENCE-ID), zugeordnet über (UID, Zeitpunkt)
        self.overrides: Dict[tuple[str, datetime], Any] = {}
        # Je Termin abgesichert: ein einzelner unlesbarer Wert (z. B. RECURRENCE-ID) darf
        # nicht den ganzen Kalender verhindern.
        for termin_nr, c in enumerate(vevents, start=1):
            try:
                rec_id_prop = c.get("recurrence-id")
                if rec_id_prop:
                    self.overrides[(_uid(c), to_local(rec_id_prop.dt, self.tz))] = c
                elif _uid(c):
                    if ist_ausgeblendete_klasse(c):
                        self.ausgeblendete_uids.add(_uid(c))
                    if (c.get("rrule") or c.get("rdate")) and str(c.get("status") or "").strip().upper() == "CANCELLED":
                        self.abgesagte_uids.add(_uid(c))
            except Exception as e:
                self._fehler(termin_nr, e)

    def _fehler(self, termin_nr: int | str, e: Exception, zusatz: str = "") -> None:
        """Fehler melden: nur Nummer und Fehlertyp, nie Inhalte (öffentliche Logs)."""
        if isinstance(termin_nr, int):
            self.fehlerhafte.add(termin_nr)
        print(f"Fehler beim Verarbeiten von Termin Nr. {termin_nr} ({zusatz}{type(e).__name__})", file=sys.stderr)

    # ---- Einstieg ----

    def sammeln(self) -> Dict[date, List[Dict[str, Any]]]:
        for termin_nr, component in enumerate(self.vevents, start=1):
            try:
                self._verarbeite(component)
            except Exception as e:
                self._fehler(termin_nr, e)

        termin_nummern = {id(c): nr for nr, c in enumerate(self.vevents, start=1)}
        for (_, statt), override in self.overrides.items():
            try:
                self._verarbeite_override(override, statt)
            except Exception as e:
                self._fehler(termin_nummern.get(id(override), "?"), e, "geänderter Einzeltermin, ")
        return self.week_events

    # ---- Einzelne Termine ----

    def _verarbeite(self, component) -> None:
        summary_str = str(component.get("summary") or "Ohne Titel")
        status = str(component.get("status") or "").strip().upper()

        if status == "CANCELLED":
            self._absage(component, summary_str)
            return
        if component.get("recurrence-id"):
            return  # wird in _verarbeite_override behandelt
        dtstart_prop = component.get("dtstart")
        if not dtstart_prop:
            return

        start_local = to_local(dtstart_prop.dt, self.tz)
        dauer = termin_ende(component, start_local, self.tz) - start_local

        uid = _uid(component)
        ex_zeitpunkte, ex_tage = ausnahmen(component, self.tz)
        for beginn, ende in self._alle_vorkommen(component, start_local, dauer):
            if beginn in ex_zeitpunkte or beginn.date() in ex_tage:
                continue
            if (uid, beginn) in self.overrides:
                continue  # stattdessen gilt der geänderte Einzeltermin
            self._vorkommen(component, beginn, ende, summary_str)

    def _alle_vorkommen(self, component, start_local: datetime, dauer: timedelta) -> Iterator[Tuple[datetime, datetime]]:
        """Beginn und Ende (lokal): aus der RRULE, sonst der Termin selbst, dazu die zusätzlichen aus RDATE."""
        rrule_prop = component.get("rrule")
        if rrule_prop:
            yield from self._aus_rrule(rrule_prop, component.get("dtstart").dt, dauer)
        else:
            yield start_local, start_local + dauer
        for r in _als_liste(component.get("rdate")):
            for d in r.dts:
                yield rdate_zeitraum(d.dt, dauer, self.tz)

    def _aus_rrule(self, rrule_prop, dtstart_raw, dauer: timedelta) -> Iterator[Tuple[datetime, datetime]]:
        # leicht nach vorne ziehen, damit Events, die am Sonntag 24h laufen, montags erscheinen
        suche_start = self.woche_start - max(dauer, timedelta(0))
        # In der Zeitzone des DTSTART expandieren, Vorkommen danach nach Wien umrechnen
        for rule in build_rrules(rrule_prop, serien_start(dtstart_raw, self.tz)):
            for occ_start in rule.between(suche_start, self.woche_ende, inc=True):
                beginn = to_local(occ_start, self.tz)
                yield beginn, beginn + dauer

    def _verarbeite_override(self, component, statt: datetime) -> None:
        """statt: der Beginn des Vorkommens, das er ersetzt (RECURRENCE-ID, lokal)."""
        status = str(component.get("status") or "").strip().upper()
        if status == "CANCELLED" or _uid(component) in self.abgesagte_uids:
            return
        dtstart_prop = component.get("dtstart")
        if not dtstart_prop:
            return
        summary_str = str(component.get("summary") or "Ohne Titel")
        start_local = to_local(dtstart_prop.dt, self.tz)
        self._vorkommen(component, start_local, termin_ende(component, start_local, self.tz), summary_str, statt)

    def _absage(self, component, summary_str: str) -> None:
        """Abgesagter Termin (STATUS:CANCELLED): Vorkommen sperren und ggf. schon eingetragenes entfernen."""
        rec_id_prop = component.get("recurrence-id")
        dtstart_prop = component.get("dtstart")
        if rec_id_prop:
            start_local = to_local(rec_id_prop.dt, self.tz)
        elif dtstart_prop:
            start_local = to_local(dtstart_prop.dt, self.tz)
        else:
            return

        uid = _uid(component)
        location_str = str(component.get("location") or "").strip()
        key = (uid if uid else f"{summary_str}|{location_str}", start_local.isoformat())
        self.abgesagt.add(key)
        self.dedup_keys.discard(key)

        def ist_abgesagt(ev: Dict[str, Any]) -> bool:
            if ev.get("start_time") != start_local:
                return False
            if uid:
                return ev.get("uid") == uid
            return ev.get("summary") == summary_str and ev.get("location") == location_str

        for events in self.week_events.values():
            events[:] = [ev for ev in events if not ist_abgesagt(ev)]

    def _vorkommen(self, component, start_local: datetime, end_local: datetime, summary_str: str,
                   statt: datetime | None = None) -> None:
        """
        Ein Vorkommen eintragen, sofern nicht abgesagt, doppelt oder ausgefiltert. Ein geänderter Einzeltermin zählt
        dabei unter der Zeit, die er ersetzt (statt): Zu seiner neuen Zeit kann ein anderes Vorkommen derselben Reihe
        liegen oder abgesagt sein.
        """
        uid = _uid(component)
        location_str = str(component.get("location") or "").strip()
        dedup_key = (uid or f"{summary_str}|{location_str}", (statt or start_local).isoformat())
        if dedup_key in self.abgesagt or dedup_key in self.dedup_keys:
            return
        if not soll_angezeigt_werden(component, self.ausgeblendete_uids):
            return
        self.dedup_keys.add(dedup_key)
        add_event_local(
            self.week_events,
            component,
            start_local,
            end_local,
            summary_str,
            location_str,
            self.wochentage,
            uid if uid else None,
        )
