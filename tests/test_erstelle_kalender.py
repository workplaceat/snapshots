#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Regressionstests für .github/workflows/erstelle_kalender.py.

Jeder Test baut eine präparierte ICS-Datei, lässt das Skript daraus die
Küchendienst-Seite für eine feste Woche erzeugen und liest mit, welche Termine
der Sammler je Tag an die Seite übergibt (die Seite selbst prüft test_kuechendienst.py).

Ausführen (aus dem Repo-Wurzelverzeichnis, mit den Paketversionen aus dem Workflow):
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import itertools
import os
import re
import socket
import sys
import tempfile
import unittest
import warnings
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

SKRIPT = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "erstelle_kalender.py"

_spec = importlib.util.spec_from_file_location("erstelle_kalender", SKRIPT)
kalender = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kalender)

WIEN = ZoneInfo("Europe/Vienna")

# Die Zeilen, die ins öffentliche Log dürfen: dieselbe Liste, mit der kalender_schritt.sh die Ausgabe siebt
MELDUNGEN = SKRIPT.parent / "kalender" / "meldungen.txt"
FESTE_MELDUNG = re.compile("|".join(
    f"(?:{z})" for z in MELDUNGEN.read_text(encoding="utf-8").splitlines() if not z.startswith("#")))

# Mittwoch, 02.12.2026 (Winterzeit) → angezeigte Woche Mo 30.11. – Fr 04.12.2026
JETZT = datetime(2026, 12, 2, 12, 0, tzinfo=WIEN)
TAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]

KEIN_DIENST = "Fehler: In den nächsten 53 Wochen steht kein einziger Küchendienst im Kalender"


def ics(*vevents: str) -> bytes:
    zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//snapshots//test//DE"]
    for ev in vevents:
        zeilen.append("BEGIN:VEVENT")
        zeilen.extend(z.strip() for z in ev.strip().splitlines() if z.strip())
        zeilen.append("END:VEVENT")
    zeilen.append("END:VCALENDAR")
    return ("\r\n".join(zeilen) + "\r\n").encode("utf-8")


class _Antwort:
    def __init__(self, content: bytes):
        self.content = content
        self.status_code = 200

    def raise_for_status(self) -> None:
        pass


def fuehre_aus(content: bytes, jetzt: datetime = JETZT, get=None, einstieg=None,
               adresse: str = "https://example.invalid/kalender.ics") -> tuple[str | None, int, str, str]:
    """
    Führt das Skript in einem leeren Verzeichnis aus.

    Liefert (erzeugte Seite oder None, Exit-Code, stdout, stderr). get ersetzt requests.get
    (Standard: liefert content), einstieg die aufgerufene Funktion (Standard:
    erstelle_dienstseite mit festem jetzt), adresse die ICS-Adresse.
    Jede Zeile der Ausgabe muss eine der festen Meldungen sein (siehe FESTE_MELDUNG): Eine Adresse oder ein
    Termin im Log fällt so in jedem Test auf, nicht nur in denen, die danach suchen.
    """
    stdout, stderr = io.StringIO(), io.StringIO()
    if get is None:
        get = mock.Mock(return_value=_Antwort(content))
    if einstieg is None:
        einstieg = lambda: kalender.erstelle_dienstseite(jetzt=jetzt)  # noqa: E731
    code = 0
    with tempfile.TemporaryDirectory() as tmp:
        alt = os.getcwd()
        os.chdir(tmp)
        try:
            with mock.patch.dict(os.environ, {"ICS_URL": adresse}), \
                 mock.patch.object(kalender.requests, "get", get), \
                 contextlib.redirect_stderr(stderr), \
                 contextlib.redirect_stdout(stdout):
                try:
                    einstieg()
                except SystemExit as e:
                    code = e.code if isinstance(e.code, int) else 1
            datei = Path(kalender.OUTPUT_HTML_FILE)
            seite = datei.read_text(encoding="utf-8") if datei.exists() else None
        finally:
            os.chdir(alt)
    fremd = [z for z in (stdout.getvalue() + stderr.getvalue()).splitlines() if not FESTE_MELDUNG.fullmatch(z)]
    if fremd:
        raise AssertionError(f"{len(fremd)} Zeile(n) der Ausgabe stehen nicht in meldungen.txt, z. B.: {fremd[0][:120]!r}")
    return seite, code, stdout.getvalue(), stderr.getvalue()


def kalender_zeit():
    """Das Modul kalender.zeit (über den Einstieg geladen, der den Pfad setzt)."""
    import kalender.zeit as zeit  # noqa: PLC0415 – erst nach dem Laden des Einstiegs auffindbar
    return zeit


def erzeuge(content: bytes, jetzt: datetime = JETZT) -> tuple[dict[str, list[tuple[str, str]]], str]:
    """
    Führt das Skript aus; liefert Termine je Wochentag als (Beginn, Titel) und die Fehlerausgabe.

    Gelesen wird, was der Sammler an die Küchendienst-Seite übergibt, nicht die Seite selbst: Sie zeigt keine
    Uhrzeiten und fasst gleiche Einträge zusammen. Ein doppelter oder um eine Stunde verschobener Termin fiele
    dort nicht auf.
    """
    ablauf = sys.modules["kalender.ablauf"]   # hat der Einstieg geladen
    with mock.patch.object(ablauf, "kuechendienste", wraps=ablauf.kuechendienste) as uebergabe:
        seite, code, _, log = fuehre_aus(content, jetzt)
    # Bleibt vom Kalender kein einziger Küchendienst übrig, gibt es keine Seite; was der Sammler lieferte, steht trotzdem fest
    if (code != 0 or seite is None) and KEIN_DIENST not in log:
        raise AssertionError(f"Skript endete mit Code {code}: {log}")
    (woche,), _ = uebergabe.call_args_list[0]   # danach folgen die Wochen für den Plan (test_kuechendienst.py)
    return {TAGE[tag.weekday()]: [(f"{t['start_time']:%H:%M}", t["summary"]) for t in termine]
            for tag, termine in woche.items()}, log


class KalenderTestBasis(unittest.TestCase):
    def assertWoche(self, tage: dict, erwartet: dict) -> None:
        """erwartet: Wochentag → Liste (Beginn, Titel); nicht genannte Tage müssen leer sein."""
        for tag in TAGE:
            self.assertEqual(sorted(tage.get(tag, [])), sorted(erwartet.get(tag, [])), msg=tag)


# ------------------------------------------------------------------------------------
# Neu: Serien in der Zeitzone des DTSTART expandieren
# ------------------------------------------------------------------------------------

class SerieInDtstartZone(KalenderTestBasis):
    UTC_SERIE = """
        UID:utc-serie@test
        DTSTART:20260601T080000Z
        DTEND:20260601T090000Z
        RRULE:FREQ=WEEKLY;BYDAY=MO,TU
        SUMMARY:Küchendienst UTC
    """

    def test_utc_serie_bleibt_auf_utc_zeit(self):
        # Sommer 08:00 UTC = 10:00 Wien; im Winter 08:00 UTC = 09:00 Wien
        tage, _ = erzeuge(ics(self.UTC_SERIE))
        self.assertWoche(tage, {
            "Montag": [("09:00", "Küchendienst UTC")],
            "Dienstag": [("09:00", "Küchendienst UTC")],
        })

    def test_utc_serie_override_ueber_zeitumstellung_ohne_doppelte(self):
        override = """
            UID:utc-serie@test
            RECURRENCE-ID:20261201T080000Z
            DTSTART:20261201T120000Z
            DTEND:20261201T130000Z
            SUMMARY:Küchendienst UTC verschoben
        """
        tage, _ = erzeuge(ics(self.UTC_SERIE, override))
        self.assertWoche(tage, {
            "Montag": [("09:00", "Küchendienst UTC")],
            "Dienstag": [("13:00", "Küchendienst UTC verschoben")],
        })

    def test_utc_serie_override_vor_serie_in_datei(self):
        override = """
            UID:utc-serie@test
            RECURRENCE-ID:20261201T080000Z
            DTSTART:20261201T120000Z
            DTEND:20261201T130000Z
            SUMMARY:Küchendienst UTC verschoben
        """
        tage, _ = erzeuge(ics(override, self.UTC_SERIE))
        self.assertEqual(tage["Dienstag"], [("13:00", "Küchendienst UTC verschoben")])

    def test_utc_serie_abgesagtes_vorkommen(self):
        absage = """
            UID:utc-serie@test
            RECURRENCE-ID:20261201T080000Z
            DTSTART:20261201T080000Z
            DTEND:20261201T090000Z
            STATUS:CANCELLED
            SUMMARY:Küchendienst UTC
        """
        tage, _ = erzeuge(ics(self.UTC_SERIE, absage))
        self.assertWoche(tage, {"Montag": [("09:00", "Küchendienst UTC")]})

    def test_utc_serie_exdate_in_utc(self):
        serie = self.UTC_SERIE.replace("SUMMARY:", "EXDATE:20261130T080000Z\nSUMMARY:")
        tage, _ = erzeuge(ics(serie))
        self.assertWoche(tage, {"Dienstag": [("09:00", "Küchendienst UTC")]})

    def test_utc_serie_mit_until(self):
        serie = self.UTC_SERIE.replace("BYDAY=MO,TU", "BYDAY=MO,TU;UNTIL=20261130T080000Z")
        tage, _ = erzeuge(ics(serie))
        self.assertWoche(tage, {"Montag": [("09:00", "Küchendienst UTC")]})

    def test_tzid_serie_behaelt_ortszeit(self):
        serie = """
            UID:wien-serie@test
            DTSTART;TZID=Europe/Vienna:20260601T100000
            DTEND;TZID=Europe/Vienna:20260601T110000
            RRULE:FREQ=WEEKLY;BYDAY=MO
            SUMMARY:Küchendienst Wien
        """
        tage, _ = erzeuge(ics(serie))
        self.assertWoche(tage, {"Montag": [("10:00", "Küchendienst Wien")]})

    def test_tzid_serie_override_ueber_zeitumstellung(self):
        serie = """
            UID:wien-serie@test
            DTSTART;TZID=Europe/Vienna:20260601T100000
            DTEND;TZID=Europe/Vienna:20260601T110000
            RRULE:FREQ=WEEKLY;BYDAY=MO
            SUMMARY:Küchendienst Wien
        """
        override = """
            UID:wien-serie@test
            RECURRENCE-ID:20261130T090000Z
            DTSTART;TZID=Europe/Vienna:20261130T150000
            DTEND;TZID=Europe/Vienna:20261130T160000
            SUMMARY:Küchendienst Wien verschoben
        """
        tage, _ = erzeuge(ics(serie, override))
        self.assertWoche(tage, {"Montag": [("15:00", "Küchendienst Wien verschoben")]})

    def test_andere_zeitzone_behaelt_dortige_ortszeit(self):
        # New York stellt am 01.11.2026 um, Wien am 25.10.2026; im Dezember 09:00 EST = 15:00 Wien
        serie = """
            UID:ny-serie@test
            DTSTART;TZID=America/New_York:20260601T090000
            DTEND;TZID=America/New_York:20260601T100000
            RRULE:FREQ=WEEKLY;BYDAY=TH
            SUMMARY:Küchendienst New York
        """
        tage, _ = erzeuge(ics(serie))
        self.assertWoche(tage, {"Donnerstag": [("15:00", "Küchendienst New York")]})


# ------------------------------------------------------------------------------------
# Neu: EXDATE mit VALUE=DATE
# ------------------------------------------------------------------------------------

class ExdateAlsDatum(KalenderTestBasis):
    def test_exdate_datum_schliesst_tag_aus(self):
        serie = """
            UID:taeglich@test
            DTSTART;TZID=Europe/Vienna:20261102T100000
            DTEND;TZID=Europe/Vienna:20261102T110000
            RRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR
            EXDATE;VALUE=DATE:20261202
            SUMMARY:Küchendienst
        """
        tage, _ = erzeuge(ics(serie))
        eintrag = [("10:00", "Küchendienst")]
        self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag, "Donnerstag": eintrag, "Freitag": eintrag})

    def test_exdate_datum_schliesst_alle_vorkommen_des_tages_aus(self):
        serie = """
            UID:zweimal-taeglich@test
            DTSTART;TZID=Europe/Vienna:20261102T100000
            DTEND;TZID=Europe/Vienna:20261102T110000
            RRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=10,14
            EXDATE;VALUE=DATE:20261201,20261203
            SUMMARY:Küchendienst
        """
        tage, _ = erzeuge(ics(serie))
        zwei = [("10:00", "Küchendienst"), ("14:00", "Küchendienst")]
        self.assertWoche(tage, {"Montag": zwei, "Mittwoch": zwei, "Freitag": zwei})

    def test_exdate_datum_bei_utc_serie(self):
        serie = """
            UID:utc-taeglich@test
            DTSTART:20260601T080000Z
            DTEND:20260601T090000Z
            RRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR
            EXDATE;VALUE=DATE:20261204
            SUMMARY:Küchendienst
        """
        tage, _ = erzeuge(ics(serie))
        eintrag = [("09:00", "Küchendienst")]
        self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag, "Mittwoch": eintrag, "Donnerstag": eintrag})

    def test_exdate_zeitpunkt_weiterhin_exakt(self):
        serie = """
            UID:zweimal-taeglich@test
            DTSTART;TZID=Europe/Vienna:20261102T100000
            DTEND;TZID=Europe/Vienna:20261102T110000
            RRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=10,14
            EXDATE;TZID=Europe/Vienna:20261202T140000
            SUMMARY:Küchendienst
        """
        tage, _ = erzeuge(ics(serie))
        zwei = [("10:00", "Küchendienst"), ("14:00", "Küchendienst")]
        self.assertWoche(tage, {
            "Montag": zwei, "Dienstag": zwei, "Mittwoch": [("10:00", "Küchendienst")],
            "Donnerstag": zwei, "Freitag": zwei,
        })


# ------------------------------------------------------------------------------------
# Neu: Overrides erben CLASS der Serie
# ------------------------------------------------------------------------------------

class OverrideErbtKlasse(KalenderTestBasis):
    def _serie(self, klasse: str) -> str:
        zeile = f"CLASS:{klasse}" if klasse else ""
        return f"""
            UID:klasse@test
            DTSTART;TZID=Europe/Vienna:20261105T140000
            DTEND;TZID=Europe/Vienna:20261105T150000
            RRULE:FREQ=WEEKLY;BYDAY=TH
            {zeile}
            SUMMARY:Küchendienst Serie
        """

    OVERRIDE = """
        UID:klasse@test
        RECURRENCE-ID;TZID=Europe/Vienna:20261203T140000
        DTSTART;TZID=Europe/Vienna:20261203T150000
        DTEND;TZID=Europe/Vienna:20261203T160000
        SUMMARY:Küchendienst Serie geändert
    """

    def test_override_ohne_class_einer_privaten_serie_wird_nie_angezeigt(self):
        for klasse in ("PRIVATE", "CONFIDENTIAL", "private", "X-PERSONAL"):
            for reihenfolge in ("serie_zuerst", "override_zuerst"):
                with self.subTest(klasse=klasse, reihenfolge=reihenfolge):
                    teile = [self._serie(klasse), self.OVERRIDE]
                    if reihenfolge == "override_zuerst":
                        teile.reverse()
                    tage, _ = erzeuge(ics(*teile))
                    self.assertWoche(tage, {})

    def test_override_einer_oeffentlichen_serie_wird_angezeigt(self):
        for klasse in ("", "PUBLIC"):
            with self.subTest(klasse=klasse):
                tage, _ = erzeuge(ics(self._serie(klasse), self.OVERRIDE))
                self.assertWoche(tage, {"Donnerstag": [("15:00", "Küchendienst Serie geändert")]})

    def test_nur_oeffentliches_oder_ohne_klasse_wird_angezeigt(self):
        # RFC 5545: Eine unbekannte Klasse zählt wie PRIVATE. Outlook schreibt für „Persönlich“ X-PERSONAL.
        gezeigt = {"Donnerstag": [("14:00", "Küchendienst Serie")]}
        for klassen, erwartet in (
            ((), gezeigt), (("PUBLIC",), gezeigt), (("public",), gezeigt), (("",), gezeigt), (("PUBLIC", "PUBLIC"), gezeigt),
            (("PRIVATE",), {}), (("CONFIDENTIAL",), {}), (("X-PERSONAL",), {}), (("INTERN",), {}),
            # Mehrere Angaben sind nicht erlaubt; steht doch mehr als eine da, genügt eine nicht öffentliche
            (("PUBLIC", "PRIVATE"), {}), (("PRIVATE", "PUBLIC"), {}), (("PUBLIC", "X-PERSONAL"), {}),
        ):
            with self.subTest(klassen=klassen):
                termin = self._serie("").replace("SUMMARY:", "".join(f"CLASS:{k}\n" for k in klassen) + "SUMMARY:")
                self.assertWoche(erzeuge(ics(termin))[0], erwartet)

    def test_override_mit_eigenem_private_wird_nicht_angezeigt(self):
        override = self.OVERRIDE.replace("SUMMARY:", "CLASS:PRIVATE\nSUMMARY:")
        tage, _ = erzeuge(ics(self._serie(""), override))
        self.assertWoche(tage, {})


# ------------------------------------------------------------------------------------
# Neu: keine Termininhalte und keine Adresse in Fehlermeldungen (Logs sind öffentlich)
# ------------------------------------------------------------------------------------

class KeineInhalteImLog(unittest.TestCase):
    GEHEIM = "Küchendienst GEHEIMER-TITEL"

    def _termine(self) -> bytes:
        return ics(
            f"""
            UID:eins@test
            DTSTART;TZID=Europe/Vienna:20261201T100000
            DTEND;TZID=Europe/Vienna:20261201T110000
            SUMMARY:{self.GEHEIM}
            LOCATION:GEHEIMER-ORT
            """,
            f"""
            UID:zwei@test
            DTSTART;TZID=Europe/Vienna:20261102T100000
            DTEND;TZID=Europe/Vienna:20261102T110000
            RRULE:FREQ=WEEKLY;BYDAY=MO,TU
            SUMMARY:{self.GEHEIM}
            """,
            f"""
            UID:zwei@test
            RECURRENCE-ID;TZID=Europe/Vienna:20261130T100000
            DTSTART;TZID=Europe/Vienna:20261130T120000
            DTEND;TZID=Europe/Vienna:20261130T130000
            SUMMARY:{self.GEHEIM}
            """,
        )

    def test_fehler_bei_terminen_nennen_nur_nummern(self):
        fehler = ValueError(f"{self.GEHEIM} GEHEIMER-ORT")
        # Das Paket kalender/ hat der Einstieg geladen; eingetragen wird in kalender/sammler.py
        with mock.patch.object(sys.modules["kalender.sammler"], "add_event_local", side_effect=fehler):
            _, code, out, log = fuehre_aus(self._termine())
        self.assertNotEqual(code, 0)  # alle Termine fehlerhaft → Abbruch (siehe FehlerBeiTerminen)
        self.assertNotIn("GEHEIM", out)
        self.assertIn("Termin Nr. 1", log)
        self.assertIn("Termin Nr. 2", log)
        self.assertIn("Termin Nr. 3 (geänderter Einzeltermin", log)
        self.assertNotIn("GEHEIM", log)

    def test_parserfehler_nennt_keinen_inhalt(self):
        stderr = io.StringIO()
        with mock.patch.dict(os.environ, {"ICS_URL": "https://example.invalid/kalender.ics"}), \
             mock.patch.object(kalender.requests, "get", return_value=_Antwort(b"GEHEIMER-INHALT ohne ICS")), \
             contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                kalender.erstelle_dienstseite(jetzt=JETZT)
        self.assertIn("Fehler beim Parsen", stderr.getvalue())
        self.assertNotIn("GEHEIM", stderr.getvalue())

    def test_warnungen_der_bibliotheken_bleiben_stumm(self):
        # Bei einer Zeitzone mit Herstellerpfad warnt icalendar und nennt ihren Namen aus der ICS-Datei
        termin = ics("""
            UID:zone@test
            DTSTART;TZID=/GEHEIM.example/Europe/Vienna:20261201T100000
            DTEND;TZID=/GEHEIM.example/Europe/Vienna:20261201T110000
            RRULE:FREQ=WEEKLY
            SUMMARY:Küchendienst
        """)
        with warnings.catch_warnings(action="always"):
            seite, code, out, log = fuehre_aus(termin, einstieg=kalender.main)
        self.assertEqual(code, 0, log)
        self.assertIsNotNone(seite)
        self.assertNotIn("GEHEIM", out + log)

    def test_gescheiterter_abruf_nennt_die_adresse_nicht(self):
        # Die Fehlertexte von requests nennen Rechner und Pfad. GitHub maskiert nur die ganze Adresse, nicht ihre
        # Teile: Ins Log darf deshalb nur der Typ des Fehlers oder der Status.
        with socket.socket() as frei:
            frei.bind(("127.0.0.1", 0))
            geschlossen = f"127.0.0.1:{frei.getsockname()[1]}"
        nicht_gefunden = kalender.requests.Response()
        nicht_gefunden.status_code, nicht_gefunden.reason = 404, "Not Found"
        nicht_gefunden.url = "https://geheim.invalid/GEHEIM/kalender.ics"
        faelle = {
            "ConnectionError": (f"http://{geschlossen}/GEHEIM/kalender.ics", None),
            "InvalidSchema": ("webcal://geheim.invalid/GEHEIM/kalender.ics", None),   # so kopieren manche den Link
            "MissingSchema": ("geheim.invalid/GEHEIM/kalender.ics", None),
            "HTTP 404": (nicht_gefunden.url, mock.Mock(return_value=nicht_gefunden)),
        }
        for grund, (adresse, get) in faelle.items():
            get = get or kalender.requests.get   # ohne Ersatz: der echte Abruf, er scheitert sofort
            with self.subTest(grund=grund), \
                 mock.patch.dict(os.environ, {"NO_PROXY": "*", "no_proxy": "*"}), \
                 mock.patch.object(sys.modules["kalender.quelle"].time_mod, "sleep"):
                with self.assertRaises(kalender.requests.RequestException) as fehler:
                    get(adresse, timeout=5).raise_for_status()
                self.assertIn("GEHEIM", str(fehler.exception))   # sonst prüfte der Test nichts
                seite, code, out, log = fuehre_aus(b"", get=get, adresse=adresse)
                self.assertEqual(code, 2)
                self.assertIsNone(seite)
                self.assertIn(f"Versuch 3: ICS-Download fehlgeschlagen ({grund})", log)
                self.assertNotIn("geheim", (out + log).lower())
                self.assertNotIn(geschlossen, out + log)


# ------------------------------------------------------------------------------------
# Neu: fehlerhafte Termine melden, bei zu vielen die Seite nicht erstellen
# ------------------------------------------------------------------------------------

class FehlerBeiTerminen(KalenderTestBasis):
    GUT = """
        UID:gut@test
        DTSTART;TZID=Europe/Vienna:20261201T090000
        DTEND;TZID=Europe/Vienna:20261201T100000
        SUMMARY:Küchendienst
    """
    SERIE = """
        UID:serie@test
        DTSTART;TZID=Europe/Vienna:20261102T100000
        DTEND;TZID=Europe/Vienna:20261102T110000
        RRULE:FREQ=WEEKLY;BYDAY=MO
        SUMMARY:Küchendienst
    """
    KAPUTTER_OVERRIDE = """
        UID:serie@test
        RECURRENCE-ID:2026-11-30 GEHEIM-KAPUTT
        DTSTART;TZID=Europe/Vienna:20261130T140000
        DTEND;TZID=Europe/Vienna:20261130T150000
        SUMMARY:Küchendienst GEHEIMER-TITEL
    """
    KAPUTTE_SERIE = """
        UID:kaputt@test
        DTSTART:20261201T090000Z
        DTEND:20261201T100000Z
        RRULE:FREQ=GEHEIM-KAPUTT
        SUMMARY:Küchendienst GEHEIMER-TITEL
    """

    def test_kaputte_recurrence_id_verhindert_die_seite_nicht(self):
        # Früher: Ausnahme im Konstruktor → ganzer Kalender fehlte, Rohwert im Traceback
        seite, code, out, log = fuehre_aus(ics(self.GUT, self.SERIE, self.KAPUTTER_OVERRIDE, self.SERIE.replace("serie@test", "serie2@test")))
        self.assertEqual(code, 0, log)
        self.assertIsNotNone(seite)
        self.assertIn("Termin Nr. 3", log)
        self.assertIn("::warning::Kalender: 1 von 4 Terminen", out)
        self.assertNotIn("GEHEIM", log + out)

    def test_einzelner_fehler_wird_als_warnung_gemeldet(self):
        tage, _ = erzeuge(ics(self.GUT, self.SERIE, self.KAPUTTE_SERIE))
        self.assertWoche(tage, {
            "Montag": [("10:00", "Küchendienst")],
            "Dienstag": [("09:00", "Küchendienst")],
        })
        _, code, out, log = fuehre_aus(ics(self.GUT, self.SERIE, self.KAPUTTE_SERIE))
        self.assertEqual(code, 0)
        self.assertIn("::warning::Kalender: 1 von 3 Terminen konnten nicht verarbeitet werden.", out)
        self.assertNotIn("GEHEIM", log + out)

    def test_zu_viele_fehler_keine_seite(self):
        # Früher: leerer Kalender veröffentlicht, Lauf grün
        seite, code, out, log = fuehre_aus(ics(self.GUT, self.KAPUTTE_SERIE, self.KAPUTTE_SERIE.replace("kaputt@test", "kaputt2@test")))
        self.assertNotEqual(code, 0)
        self.assertIsNone(seite)
        self.assertIn("2 von 3", out + log)
        self.assertNotIn("GEHEIM", log + out)

    def test_zu_viele_unlesbare_kuechendienste_zwischen_lauter_guten_terminen(self):
        # Gemessen an allen Terminen fiele es nicht auf: Nur einer von drei Küchendiensten ist lesbar
        fremde = [self.GUT.replace("gut@", f"fremd{n}@").replace("Küchendienst", "Besprechung") for n in range(20)]
        kaputte = [self.KAPUTTE_SERIE.replace("kaputt@", f"kaputt{n}@") for n in range(2)]
        seite, code, out, log = fuehre_aus(ics(self.GUT, *fremde, *kaputte))
        self.assertEqual(code, 3)
        self.assertIsNone(seite)
        self.assertIn("::warning::Kalender: 2 von 23 Terminen konnten nicht verarbeitet werden.", out)
        self.assertIn("Fehler: Zu viele Küchendienste nicht verarbeitbar (2 von 3) – Küchendienst-Seite wird nicht erstellt.", log)
        self.assertNotIn("GEHEIM", log + out)
        # Gegenproben: die Hälfte ist noch erlaubt, und unlesbare fremde Termine zählen hier nicht
        fremd_kaputt = [k.replace("Küchendienst", "Besprechung") for k in kaputte]
        for termine in ((self.GUT, *fremde, kaputte[0]), (self.GUT, *fremde, *fremd_kaputt)):
            seite, code, _, log = fuehre_aus(ics(*termine))
            self.assertEqual(code, 0, log)
            self.assertIsNotNone(seite)

    def test_zu_viele_unlesbare_fremde_termine(self):
        # Auch wenn die Küchendienste selbst lesbar sind: Einer solchen Datei ist als Ganzes nicht zu trauen
        fremd = [self.KAPUTTE_SERIE.replace("kaputt@", f"kaputt{n}@").replace("Küchendienst", "Besprechung") for n in range(2)]
        seite, code, _, log = fuehre_aus(ics(self.GUT, *fremd))
        self.assertEqual(code, 3)
        self.assertIsNone(seite)
        self.assertIn("Fehler: Zu viele Termine nicht verarbeitbar (2 von 3)", log)

    def test_alle_termine_fehlerhaft_keine_leere_seite(self):
        seite, code, _, _ = fuehre_aus(ics(self.KAPUTTE_SERIE))
        self.assertNotEqual(code, 0)
        self.assertIsNone(seite)

    def test_kalender_ohne_kuechendienst_keine_seite(self):
        # So sieht eine kaputte Quelle aus, nicht ein Jahr ohne Dienst: Der bisherige Plan gilt weiter
        for name, content in {
            "leer": ics(),
            "nur belegte Zeiten": ics(self.GUT.replace("Küchendienst", "Gebucht"), self.SERIE.replace("Küchendienst", "Gebucht")),
            "falsche Kodierung": ics(self.GUT, self.SERIE).decode("utf-8").encode("latin-1"),
            "erst nach dem Plan": ics(self.GUT.replace("20261201", "20271207")),
        }.items():
            with self.subTest(name):
                seite, code, _, log = fuehre_aus(content)
                self.assertEqual(code, 3)
                self.assertIsNone(seite)
                self.assertEqual(log, f"{KEIN_DIENST} – Küchendienst-Seite wird nicht erstellt.\n")

    def test_woche_ohne_kuechendienst_bleibt_erlaubt(self):
        # Ein Dienst irgendwann im Plan genügt, auch erst in dessen letzter Woche
        for tag in ("20261207", "20271203"):
            with self.subTest(tag=tag):
                seite, code, out, log = fuehre_aus(ics(self.GUT.replace("20261201", tag)))
                self.assertEqual((code, log), (0, ""))
                self.assertIn("Diese Woche ist kein Küchendienst eingetragen.", seite)
                self.assertNotIn("::warning::", out)

    def test_unerwarteter_fehler_ohne_traceback_und_ohne_inhalt(self):
        # z. B. eine Ausnahme beim Download, die keine RequestException ist
        get = mock.Mock(side_effect=ValueError("https://GEHEIME-URL/kalender.ics GEHEIMER-TITEL"))
        seite, code, out, log = fuehre_aus(b"", get=get, einstieg=kalender.main)
        self.assertNotEqual(code, 0)
        self.assertIsNone(seite)
        self.assertIn("Küchendienst-Seite konnte nicht erstellt werden (ValueError)", log)
        self.assertNotIn("GEHEIM", log + out)
        self.assertNotIn("Traceback", log)


# ------------------------------------------------------------------------------------
# Geänderte Einzeltermine, Ausnahmen und Absagen in Reihen (RFC 5545, 3.8.4.4 und 3.8.5)
# ------------------------------------------------------------------------------------

class EinzelneVorkommenEinerReihe(KalenderTestBasis):
    TAEGLICH = """
        UID:reihe@test
        DTSTART;TZID=Europe/Vienna:20261102T100000
        DTEND;TZID=Europe/Vienna:20261102T110000
        RRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR
        SUMMARY:Küchendienst
    """
    # Montag aus DTSTART, Mittwoch und Freitag aus RDATE; keine RRULE
    AUFGEZAEHLT = """
        UID:reihe@test
        DTSTART;TZID=Europe/Vienna:20261130T100000
        DTEND;TZID=Europe/Vienna:20261130T110000
        RDATE;TZID=Europe/Vienna:20261202T100000,20261204T100000
        SUMMARY:Küchendienst
    """
    UEBLICH = [("10:00", "Küchendienst")]

    @staticmethod
    def geaendert(statt: str, neu: str, *zeilen: str, titel: str = "Küchendienst geändert") -> str:
        """Das Vorkommen, das sonst am Tag statt um 10 Uhr begänne; neu: Beginn als Datum und Uhrzeit."""
        return "\n".join(("UID:reihe@test", f"RECURRENCE-ID;TZID=Europe/Vienna:{statt}T100000",
                          f"DTSTART;TZID=Europe/Vienna:{neu}", "DURATION:PT1H", *zeilen, f"SUMMARY:{titel}"))

    def assertReihe(self, erwartet: dict, *termine: str) -> None:
        """In jeder Reihenfolge der Termine in der Datei dasselbe Ergebnis."""
        for reihenfolge in itertools.permutations(termine):
            with self.subTest(reihenfolge=[termine.index(t) for t in reihenfolge]):
                self.assertWoche(erzeuge(ics(*reihenfolge))[0], erwartet)

    def test_verschoben_auf_die_zeit_eines_anderen_vorkommens(self):
        # Dienstag auf Donnerstag verschoben: Dort stehen dann beide
        self.assertReihe({"Montag": self.UEBLICH, "Mittwoch": self.UEBLICH, "Freitag": self.UEBLICH,
                          "Donnerstag": [*self.UEBLICH, ("10:00", "Küchendienst geändert")]},
                         self.TAEGLICH, self.geaendert("20261201", "20261203T100000"))

    def test_verschoben_auf_die_zeit_eines_abgesagten_vorkommens(self):
        self.assertReihe({"Montag": self.UEBLICH, "Mittwoch": self.UEBLICH, "Freitag": self.UEBLICH,
                          "Donnerstag": [("10:00", "Küchendienst geändert")]},
                         self.TAEGLICH, self.geaendert("20261201", "20261203T100000"),
                         self.geaendert("20261203", "20261203T100000", "STATUS:CANCELLED"))

    def test_zwei_vorkommen_tauschen_die_zeit(self):
        self.assertReihe({"Montag": self.UEBLICH, "Mittwoch": self.UEBLICH, "Freitag": self.UEBLICH,
                          "Dienstag": [("10:00", "Küchendienst vom Donnerstag")],
                          "Donnerstag": [("10:00", "Küchendienst vom Dienstag")]},
                         self.TAEGLICH, self.geaendert("20261201", "20261203T100000", titel="Küchendienst vom Dienstag"),
                         self.geaendert("20261203", "20261201T100000", titel="Küchendienst vom Donnerstag"))

    def test_exdate_gilt_fuer_rdate_und_den_starttermin(self):
        for ausnahme, erwartet in (
            ("EXDATE;TZID=Europe/Vienna:20261202T100000", ("Montag", "Freitag")),
            ("EXDATE;VALUE=DATE:20261202", ("Montag", "Freitag")),
            ("EXDATE:20261130T090000Z", ("Mittwoch", "Freitag")),
            ("EXDATE;VALUE=DATE:20261130,20261204", ("Mittwoch",)),
            ("EXDATE;TZID=Europe/Vienna:20261202T110000", ("Montag", "Mittwoch", "Freitag")),   # andere Uhrzeit
        ):
            with self.subTest(ausnahme=ausnahme):
                tage, _ = erzeuge(ics(self.AUFGEZAEHLT.replace("SUMMARY:", f"{ausnahme}\nSUMMARY:")))
                self.assertWoche(tage, {tag: self.UEBLICH for tag in erwartet})

    def test_geaenderter_einzeltermin_ersetzt_rdate_und_starttermin(self):
        for statt, wochentage in (("20261202", ("Montag", "Freitag")), ("20261130", ("Mittwoch", "Freitag"))):
            with self.subTest(statt=statt):
                self.assertReihe({**{tag: self.UEBLICH for tag in wochentage}, "Dienstag": [("14:00", "Küchendienst geändert")]},
                                 self.AUFGEZAEHLT, self.geaendert(statt, "20261201T140000"))
                self.assertReihe({tag: self.UEBLICH for tag in wochentage},
                                 self.AUFGEZAEHLT, self.geaendert(statt, f"{statt}T100000", "STATUS:CANCELLED"))

    def test_absage_einer_reihe_ohne_rrule_gilt_auch_fuer_geaenderte_einzeltermine(self):
        self.assertReihe({}, self.AUFGEZAEHLT.replace("SUMMARY:", "STATUS:CANCELLED\nSUMMARY:"),
                         self.geaendert("20261202", "20261201T140000"))


# ------------------------------------------------------------------------------------
# Regression: bisheriges Verhalten
# ------------------------------------------------------------------------------------

class Regression(KalenderTestBasis):
    def test_filter_nur_kuechendienste(self):
        # Vorgabe des Nutzers (22.12.2026): Aus der ICS-Datei wird nur noch der Küchendienst veröffentlicht.
        # Alles andere darf der Sammler gar nicht erst weitergeben, auch nicht die frühere Materialausgabe.
        tage, _ = erzeuge(ics(
            """
            UID:a@test
            DTSTART;TZID=Europe/Vienna:20261130T080000
            DTEND;TZID=Europe/Vienna:20261130T090000
            SUMMARY:KÜCHENDIENST Team A
            """,
            """
            UID:b@test
            DTSTART;TZID=Europe/Vienna:20261130T100000
            DTEND;TZID=Europe/Vienna:20261130T110000
            SUMMARY:Teammeeting
            """,
            """
            UID:c@test
            DTSTART;VALUE=DATE:20261201
            DTEND;VALUE=DATE:20261202
            SUMMARY:Materialausgabe Lager
            """,
            # Es zählt nur der Titel
            """
            UID:d@test
            DTSTART;VALUE=DATE:20261202
            DTEND;VALUE=DATE:20261203
            SUMMARY:Urlaub
            DESCRIPTION:Küchendienst übernimmt Team B
            LOCATION:Küchendienst
            """,
            # … und dort nur das erste Wort
            """
            UID:e@test
            DTSTART;VALUE=DATE:20261203
            DTEND;VALUE=DATE:20261204
            SUMMARY:Besprechung Küchendienst
            """,
            """
            UID:f@test
            DTSTART;VALUE=DATE:20261204
            DTEND;VALUE=DATE:20261205
            SUMMARY:Küchendienstplan
            """,
            # Mit Bindestrich angehängt ist es ein anderes Wort
            """
            UID:g@test
            DTSTART;VALUE=DATE:20261204
            DTEND;VALUE=DATE:20261205
            SUMMARY:Küchendienst-Besprechung
            """,
        ))
        self.assertWoche(tage, {"Montag": [("08:00", "KÜCHENDIENST Team A")]})

    def test_leerzeichen_vor_dem_titel_stoert_nicht(self):
        tage, _ = erzeuge(ics(
            """
            UID:a@test
            DTSTART;TZID=Europe/Vienna:20261130T080000
            DTEND;TZID=Europe/Vienna:20261130T090000
            SUMMARY:  Küchendienst Team A
            """,
        ))
        self.assertEqual([[titel.strip() for _, titel in termine] for termine in tage.values() if termine],
                         [["Küchendienst Team A"]])

    def test_privater_einzeltermin_wird_nicht_angezeigt(self):
        tage, _ = erzeuge(ics(
            """
            UID:p@test
            DTSTART;TZID=Europe/Vienna:20261130T080000
            DTEND;TZID=Europe/Vienna:20261130T090000
            CLASS:PRIVATE
            SUMMARY:Küchendienst privat
            """,
            """
            UID:v@test
            DTSTART;TZID=Europe/Vienna:20261201T080000
            DTEND;TZID=Europe/Vienna:20261201T090000
            CLASS:CONFIDENTIAL
            SUMMARY:Küchendienst vertraulich
            """,
        ))
        self.assertWoche(tage, {})

    def test_ganztagsserie_mit_until_als_datum(self):
        tage, _ = erzeuge(ics(
            """
            UID:ganztag@test
            DTSTART;VALUE=DATE:20261102
            DTEND;VALUE=DATE:20261103
            RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;UNTIL=20261202
            SUMMARY:Küchendienst ganztägig
            """,
        ))
        eintrag = [("00:00", "Küchendienst ganztägig")]
        self.assertWoche(tage, {"Montag": eintrag, "Mittwoch": eintrag})

    def test_floating_serie_mit_until_ohne_zone(self):
        tage, _ = erzeuge(ics(
            """
            UID:floating@test
            DTSTART:20261102T070000
            DTEND:20261102T073000
            RRULE:FREQ=DAILY;UNTIL=20261201T070000
            SUMMARY:Küchendienst früh
            """,
        ))
        eintrag = [("07:00", "Küchendienst früh")]
        self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag})

    def test_serie_mit_until_in_utc(self):
        tage, _ = erzeuge(ics(
            """
            UID:until-utc@test
            DTSTART;TZID=Europe/Vienna:20261102T100000
            DTEND;TZID=Europe/Vienna:20261102T110000
            RRULE:FREQ=DAILY;UNTIL=20261202T090000Z
            SUMMARY:Küchendienst
            """,
        ))
        eintrag = [("10:00", "Küchendienst")]
        self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag, "Mittwoch": eintrag})

    def test_serie_mit_count(self):
        tage, _ = erzeuge(ics(
            """
            UID:count@test
            DTSTART;TZID=Europe/Vienna:20261127T100000
            DTEND;TZID=Europe/Vienna:20261127T110000
            RRULE:FREQ=DAILY;COUNT=5
            SUMMARY:Küchendienst
            """,
        ))
        eintrag = [("10:00", "Küchendienst")]
        self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag})

    def test_abgesagter_einzeltermin(self):
        tage, _ = erzeuge(ics(
            """
            UID:abgesagt@test
            DTSTART;TZID=Europe/Vienna:20261130T100000
            DTEND;TZID=Europe/Vienna:20261130T110000
            STATUS:CANCELLED
            SUMMARY:Küchendienst
            """,
        ))
        self.assertWoche(tage, {})

    def test_abgesagtes_vorkommen_einer_serie(self):
        for reihenfolge in ("serie_zuerst", "absage_zuerst"):
            with self.subTest(reihenfolge=reihenfolge):
                teile = [
                    """
                    UID:serie@test
                    DTSTART;TZID=Europe/Vienna:20261102T100000
                    DTEND;TZID=Europe/Vienna:20261102T110000
                    RRULE:FREQ=WEEKLY;BYDAY=MO,TU
                    SUMMARY:Küchendienst
                    """,
                    """
                    UID:serie@test
                    RECURRENCE-ID;TZID=Europe/Vienna:20261201T100000
                    DTSTART;TZID=Europe/Vienna:20261201T100000
                    DTEND;TZID=Europe/Vienna:20261201T110000
                    STATUS:CANCELLED
                    SUMMARY:Küchendienst
                    """,
                ]
                if reihenfolge == "absage_zuerst":
                    teile.reverse()
                tage, _ = erzeuge(ics(*teile))
                self.assertWoche(tage, {"Montag": [("10:00", "Küchendienst")]})

    def test_abgesagte_serie_zeigt_auch_ihre_geaenderten_einzeltermine_nicht(self):
        # Früher: Serie richtig ausgelassen, ihr geänderter Einzeltermin aber weiter angezeigt
        for reihenfolge in ("serie_zuerst", "override_zuerst"):
            with self.subTest(reihenfolge=reihenfolge):
                teile = [
                    """
                    UID:abgesagt@test
                    DTSTART;TZID=Europe/Vienna:20261102T100000
                    DTEND;TZID=Europe/Vienna:20261102T110000
                    RRULE:FREQ=WEEKLY;BYDAY=MO
                    STATUS:CANCELLED
                    SUMMARY:Küchendienst
                    """,
                    """
                    UID:abgesagt@test
                    RECURRENCE-ID;TZID=Europe/Vienna:20261130T100000
                    DTSTART;TZID=Europe/Vienna:20261202T130000
                    DTEND;TZID=Europe/Vienna:20261202T140000
                    SUMMARY:Küchendienst verschoben
                    """,
                    """
                    UID:andere@test
                    DTSTART;TZID=Europe/Vienna:20261203T090000
                    DTEND;TZID=Europe/Vienna:20261203T100000
                    SUMMARY:Küchendienst
                    """,
                ]
                if reihenfolge == "override_zuerst":
                    teile.reverse()
                tage, _ = erzeuge(ics(*teile))
                self.assertWoche(tage, {"Donnerstag": [("09:00", "Küchendienst")]})

    def test_rdate_als_zeitraum_am_richtigen_tag(self):
        # Früher: Ein RDATE mit VALUE=PERIOD erschien heute zur Uhrzeit des Laufs
        for zeitraum, wochentage in (
            ("20261202T090000Z/20261203T110000Z", ["Mittwoch", "Donnerstag"]),   # Beginn/Ende in UTC
            ("20261202T090000Z/P2D", ["Mittwoch", "Donnerstag", "Freitag"]),     # Beginn/Dauer
        ):
            with self.subTest(zeitraum=zeitraum):
                tage, log = erzeuge(ics(
                    f"""
                    UID:zeitraum@test
                    DTSTART;TZID=Europe/Vienna:20261020T090000
                    DTEND;TZID=Europe/Vienna:20261020T100000
                    RDATE;VALUE=PERIOD:{zeitraum}
                    SUMMARY:Küchendienst
                    """,
                ))
                self.assertWoche(tage, {tag: [("10:00", "Küchendienst")] for tag in wochentage})
                self.assertNotIn("Fehler", log)

    def test_rdate_als_uhrzeit_mit_dauer_des_termins(self):
        tage, _ = erzeuge(ics(
            """
            UID:rdate@test
            DTSTART;TZID=Europe/Vienna:20261020T090000
            DTEND;TZID=Europe/Vienna:20261021T100000
            RDATE;TZID=Europe/Vienna:20261201T140000
            SUMMARY:Küchendienst
            """,
        ))
        eintrag = [("14:00", "Küchendienst")]
        self.assertWoche(tage, {"Dienstag": eintrag, "Mittwoch": eintrag})

    def test_unbekannter_zeitwert_wird_als_fehler_gezaehlt(self):
        # Kein Datum und keine Uhrzeit: nie „jetzt“, sondern ein fehlerhafter Termin (nur Nummer im Log)
        zeit = kalender_zeit()
        with self.assertRaises(TypeError):
            zeit.to_local(("kaputt",), WIEN)
        with self.assertRaises(TypeError):
            zeit.rdate_zeitraum((JETZT,), __import__("datetime").timedelta(hours=1), WIEN)

    def test_verschobenes_vorkommen_einer_serie(self):
        tage, _ = erzeuge(ics(
            """
            UID:serie@test
            DTSTART;TZID=Europe/Vienna:20261102T100000
            DTEND;TZID=Europe/Vienna:20261102T110000
            RRULE:FREQ=WEEKLY;BYDAY=MO
            SUMMARY:Küchendienst
            """,
            """
            UID:serie@test
            RECURRENCE-ID;TZID=Europe/Vienna:20261130T100000
            DTSTART;TZID=Europe/Vienna:20261202T130000
            DTEND;TZID=Europe/Vienna:20261202T140000
            SUMMARY:Küchendienst verschoben
            """,
        ))
        self.assertWoche(tage, {"Mittwoch": [("13:00", "Küchendienst verschoben")]})

    def test_vorkommen_aus_vorwoche_in_diese_woche_verschoben(self):
        tage, _ = erzeuge(ics(
            """
            UID:serie@test
            DTSTART;TZID=Europe/Vienna:20261102T100000
            DTEND;TZID=Europe/Vienna:20261102T110000
            RRULE:FREQ=WEEKLY;BYDAY=MO
            SUMMARY:Küchendienst
            """,
            """
            UID:serie@test
            RECURRENCE-ID;TZID=Europe/Vienna:20261123T100000
            DTSTART;TZID=Europe/Vienna:20261203T100000
            DTEND;TZID=Europe/Vienna:20261203T110000
            SUMMARY:Küchendienst nachgeholt
            """,
        ))
        self.assertWoche(tage, {
            "Montag": [("10:00", "Küchendienst")],
            "Donnerstag": [("10:00", "Küchendienst nachgeholt")],
        })

    def test_zerlegte_umlaute_im_titel(self):
        # „u“ mit zwei Punkten als eigenem Zeichen (NFD), wie aus manchen Kalendern
        titel = "Ku\u0308chendienst Team A"
        tage, _ = erzeuge(ics(
            f"""
            UID:nfd@test
            DTSTART;TZID=Europe/Vienna:20261130T080000
            DTEND;TZID=Europe/Vienna:20261130T090000
            SUMMARY:{titel}
            """,
        ))
        self.assertWoche(tage, {"Montag": [("08:00", titel)]})

    def test_absage_entfernt_einen_schon_eingetragenen_termin(self):
        # Derselbe Termin steht zweimal in der Datei, einmal davon abgesagt. Ohne UID zählen Titel, Ort und Beginn.
        for uid in ("UID:doppelt@test", ""):
            termin, absage, anderer = (f"""
                {zeile}
                DTSTART;TZID=Europe/Vienna:20261130T{beginn}0000
                DTEND;TZID=Europe/Vienna:20261130T150000
                {status}
                LOCATION:Küche Nord
                SUMMARY:Küchendienst
            """ for zeile, beginn, status in ((uid, "10", ""), (uid, "10", "STATUS:CANCELLED"), (uid, "14", "")))
            for reihenfolge in ((termin, anderer, absage), (absage, termin, anderer)):
                with self.subTest(uid=uid, absage_zuerst=reihenfolge[0] is absage):
                    self.assertWoche(erzeuge(ics(*reihenfolge))[0], {"Montag": [("14:00", "Küchendienst")]})

    def test_dienst_beginnt_vor_dem_montag(self):
        # Einmal als einzelner Termin, einmal als Vorkommen einer Serie, das am Samstag davor beginnt
        for regel, beginn in (("", "20261128"), ("RRULE:FREQ=WEEKLY", "20261107")):
            with self.subTest(regel=regel):
                tage, _ = erzeuge(ics(
                    f"""
                    UID:davor@test
                    DTSTART;VALUE=DATE:{beginn}
                    DURATION:P4D
                    {regel}
                    SUMMARY:Küchendienst
                    """,
                ))
                eintrag = [("00:00", "Küchendienst")]
                self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag})

    def test_dauer_statt_ende(self):
        for beginn, dauer, wochentage in (("DTSTART;VALUE=DATE:20261130", "P5D", TAGE),
                                          ("DTSTART;TZID=Europe/Vienna:20261201T000000", "PT49H", TAGE[1:4])):
            with self.subTest(dauer=dauer):
                tage, _ = erzeuge(ics(
                    f"""
                    UID:dauer@test
                    {beginn}
                    DURATION:{dauer}
                    SUMMARY:Küchendienst
                    """,
                ))
                self.assertWoche(tage, {tag: [("00:00", "Küchendienst")] for tag in wochentage})

    def test_until_als_datum_bei_einer_serie_mit_uhrzeit(self):
        # Das Datum zählt noch mit, auch wenn der Dienst erst am Abend beginnt
        tage, _ = erzeuge(ics(
            """
            UID:until-datum@test
            DTSTART;TZID=Europe/Vienna:20261102T180000
            DTEND;TZID=Europe/Vienna:20261102T190000
            RRULE:FREQ=DAILY;UNTIL=20261202
            SUMMARY:Küchendienst
            """,
        ))
        eintrag = [("18:00", "Küchendienst")]
        self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag, "Mittwoch": eintrag})

    def test_mehrtaegiger_termin_endet_um_mitternacht(self):
        tage, _ = erzeuge(ics(
            """
            UID:mehrtaegig@test
            DTSTART;TZID=Europe/Vienna:20261130T180000
            DTEND;TZID=Europe/Vienna:20261202T000000
            SUMMARY:Küchendienst Inventur
            """,
        ))
        eintrag = [("18:00", "Küchendienst Inventur")]   # an jedem Tag mit dem Beginn des Termins
        self.assertWoche(tage, {"Montag": eintrag, "Dienstag": eintrag})


if __name__ == "__main__":
    unittest.main()


# ------------------------------------------------------------------------------------
# Aufbau des Pakets kalender/ (modular, kein Monolith)
# ------------------------------------------------------------------------------------

class Aufbau(unittest.TestCase):
    """Ein Modul je Aufgabe; Abhängigkeiten nur in eine Richtung (ablauf → quelle/sammler/plan/takt/dienstseite → dienste/filter/zeit)."""

    PAKET = SKRIPT.parent / "kalender"

    # Modul -> Module des Pakets, die es benutzen darf
    ERLAUBT = {
        "filter": set(),
        "zeit": set(),
        "quelle": set(),
        "dienste": set(),
        "plan": {"dienste"},
        "takt": set(),
        "dienstseite": {"dienste"},
        "sammler": {"filter", "zeit"},
        "ablauf": {"quelle", "sammler", "dienste", "plan", "takt", "dienstseite"},
    }

    def test_jedes_modul_ist_erfasst(self):
        vorhanden = {p.stem for p in self.PAKET.glob("*.py")} - {"__init__"}
        self.assertEqual(vorhanden, set(self.ERLAUBT))

    def test_abhaengigkeiten_laufen_nur_in_eine_richtung(self):
        import ast
        for name, erlaubt in self.ERLAUBT.items():
            baum = ast.parse((self.PAKET / f"{name}.py").read_text(encoding="utf-8"))
            benutzt = set()
            for knoten in ast.walk(baum):
                if isinstance(knoten, ast.ImportFrom) and knoten.level == 1:
                    if knoten.module is None:
                        benutzt.update(alias.name for alias in knoten.names)
                    else:
                        benutzt.add(knoten.module)
            self.assertLessEqual(benutzt, erlaubt, f"{name}.py benutzt {sorted(benutzt - erlaubt)}")

    def test_einstieg_ist_nur_einstieg(self):
        # Die Logik gehört ins Paket, nicht zurück in erstelle_kalender.py
        self.assertLess(len(SKRIPT.read_text(encoding="utf-8").splitlines()), 40)
