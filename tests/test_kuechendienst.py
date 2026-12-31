#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die Küchendienst-Seite (public/kuechendienst/index.html, Module kalender/dienste.py und
kalender/dienstseite.py).

Wie in test_erstelle_kalender.py: präparierte ICS, feste Woche 30.11.–04.12.2026, Aufruf über
erstelle_dienstseite(). Geprüft wird, was aus der ICS-Datei veröffentlicht wird (nur Küchendienste, nie
privat/vertraulich, Absagen beachtet), wie Titel zerlegt und gleiche Einträge zusammengefasst werden, und dass
die Seite ohne JavaScript und ohne CSS, das Chromium 56 nicht kann, auskommt.
"""

from __future__ import annotations

import base64
import html
import itertools
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hilfen import fenster_oeffnen, mit_breiterer_schrift  # noqa: E402
from test_erstelle_kalender import JETZT, _Antwort, ics, kalender  # noqa: E402

import kalender.dienste as dienste  # noqa: E402 – über den Einstieg auffindbar
import kalender.dienstseite as dienstseite  # noqa: E402
import kalender.plan as plan  # noqa: E402
import kalender.takt as takt  # noqa: E402

MONTAG = date(2026, 11, 30)
PLAN = "public/kuechendienst/plan.json"


def dateien_erzeugen(content: bytes, jetzt: datetime = JETZT) -> dict[str, str]:
    """Führt das Skript aus; liefert alle Dateien, die es schreibt (Pfad → Inhalt)."""
    with tempfile.TemporaryDirectory() as tmp:
        alt = os.getcwd()
        os.chdir(tmp)
        try:
            with mock.patch.dict(os.environ, {"ICS_URL": "https://example.invalid/kalender.ics"}), \
                 mock.patch.object(kalender.requests, "get", mock.Mock(return_value=_Antwort(content))), \
                 mock.patch("sys.stdout"):
                kalender.erstelle_dienstseite(jetzt=jetzt)
            return {p.as_posix(): p.read_text(encoding="utf-8") for p in Path(".").rglob("*") if p.is_file()}
        finally:
            os.chdir(alt)


def seite_erzeugen(content: bytes, jetzt: datetime = JETZT) -> str:
    """Führt das Skript aus; liefert die Küchendienst-Seite."""
    return dateien_erzeugen(content, jetzt)["public/kuechendienst/index.html"]


def karten(seite: str) -> list[tuple[str, str, str]]:
    """(Küche, Wer, Tage) je Karte, in der Reihenfolge der Seite."""
    ergebnis = []
    for block in seite.split('<section class="dienst"')[1:]:
        kueche = re.search(r'class="kueche"[^>]*>([^<]*)<', block)
        wer = re.search(r'class="wer"[^>]*>([^<]*)<', block).group(1)
        tage = re.search(r'class="tage"[^>]*>([^<]*)<', block)   # fehlt bei der ganzen Woche
        ergebnis.append((html.unescape(kueche.group(1)) if kueche else "", html.unescape(wer),
                         html.unescape(tage.group(1)) if tage else ""))
    return ergebnis


GANZE_WOCHE = """
    UID:kd-{n}
    DTSTART;VALUE=DATE:20261130
    DTEND;VALUE=DATE:20261205
    SUMMARY:{titel}
"""

# Erst in der Woche danach: Diese Woche ist leer, der Kalender aber nicht (ohne einen Dienst entstünde keine Seite)
NAECHSTE_WOCHE = """
    UID:kd-spaeter
    DTSTART;VALUE=DATE:20261207
    DTEND;VALUE=DATE:20261212
    SUMMARY:Küchendienst Küche Nord- Team Z
"""


class TitelZerlegen(unittest.TestCase):
    def test_formen(self):
        faelle = {
            "Küchendienst Küche Nord- Team A + Team B": ("Küche Nord", "Team A + Team B"),
            "Küchendienst Küche Süd - E-Commerce": ("Küche Süd", "E-Commerce"),
            "Küchendienst Küche Süd -E-Commerce": ("Küche Süd", "E-Commerce"),
            "Küchendienst Küche Süd – Einkauf": ("Küche Süd", "Einkauf"),
            "Küchendienst: E-Commerce": ("", "E-Commerce"),
            "Küchendienst- Team A": ("", "Team A"),
            "Küchendienst - Team A": ("", "Team A"),
            "küchendienst  Anna   Muster": ("", "Anna Muster"),
            "Küchendienst": ("", ""),
            # zerlegtes „ü“ (NFD) wie aus manchen Kalendern
            "Ku\u0308chendienst Küche Nord- Team A": ("Küche Nord", "Team A"),
        }
        for titel, erwartet in faelle.items():
            with self.subTest(titel=titel):
                self.assertEqual(dienste.titel_zerlegen(titel), erwartet)

    def test_kein_kuechendienst(self):
        for titel in ("Materialausgabe Lager", "Kuchen im Büro", "", "Besprechung Küchendienst- Team A",
                      "Office Küchendienst Küche Nord- Team A", "Küchendienstplan- Team A",
                      # Mit Bindestrich oder Schrägstrich angehängt ist es ein anderes Wort (Audit 29.12.2026)
                      "Küchendienst-Besprechung Budget", "Küchendienst-Plan 2027", "Küchendienst\u2011Plan",
                      "Küchendienst–Plan- Team A", "Küchendienst/Besprechung"):
            with self.subTest(titel=titel):
                self.assertIsNone(dienste.titel_zerlegen(titel))


class TageText(unittest.TestCase):
    def test_tage(self):
        def t(*nummern):
            return dienste.tage_text(tuple(date(2026, 11, 30 + n) if n == 0 else date(2026, 12, n) for n in nummern), MONTAG)
        self.assertEqual(t(0, 1, 2, 3, 4), "Montag bis Freitag")
        self.assertEqual(t(1, 2, 3), "Dienstag bis Donnerstag")
        self.assertEqual(t(0, 2), "Montag, Mittwoch")
        self.assertEqual(t(4), "Freitag")


class Seite(unittest.TestCase):
    def test_echte_form_zwei_kuechen_ganze_woche(self):
        seite = seite_erzeugen(ics(
            GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A + Team B"),
            GANZE_WOCHE.format(n=2, titel="Küchendienst Küche Süd- Einkauf"),
            """
            UID:mat-1
            DTSTART;TZID=Europe/Vienna:20261130T094500
            DTEND;TZID=Europe/Vienna:20261130T101500
            SUMMARY:Materialausgabe Lager
            """,
        ))
        self.assertEqual(karten(seite), [
            ("Küche Nord", "Team A + Team B", ""),
            ("Küche Süd", "Einkauf", ""),
        ])
        self.assertNotIn("Materialausgabe", seite)
        # Die ganze Woche ist der Normalfall: keine Tage auf der Karte (Nutzer, 18.12.2026)
        self.assertNotIn("Montag bis Freitag", seite)
        self.assertNotIn('class="tage"', seite)
        self.assertIn("Kalenderwoche 49", seite)
        # Kopfzeile ohne das Wort „Küchendienst“: es steht schon in der Überschrift (Nutzer, 18.12.2026)
        self.assertIn('<div class="titel">Kalenderwoche 49</div>', seite)
        self.assertIn("30. November – 4. Dezember 2026", seite)
        self.assertIn(dienstseite.MERKMAL, seite)

    def test_wechsel_in_der_woche_und_serie(self):
        seite = seite_erzeugen(ics(
            """
            UID:serie
            DTSTART;VALUE=DATE:20261130
            DTEND;VALUE=DATE:20261201
            RRULE:FREQ=DAILY;COUNT=3
            SUMMARY:Küchendienst Küche Nord- Team A
            """,
            """
            UID:rest
            DTSTART;VALUE=DATE:20261203
            DTEND;VALUE=DATE:20261205
            SUMMARY:Küchendienst Küche Nord- Team B
            """,
        ))
        self.assertEqual(karten(seite), [
            ("Küche Nord", "Team A", "Montag bis Mittwoch"),
            ("Küche Nord", "Team B", "Donnerstag bis Freitag"),
        ])

    def test_teams_wechseln_sich_woechentlich_ab(self):
        # Zwei Serien über je eine ganze Woche, jede alle zwei Wochen: Nur das Team dieser Woche steht da
        def serie(n: int, montag: str, samstag: str, team: str) -> str:
            return f"""
                UID:wechsel-{n}
                DTSTART;VALUE=DATE:{montag}
                DTEND;VALUE=DATE:{samstag}
                RRULE:FREQ=WEEKLY;INTERVAL=2
                SUMMARY:Küchendienst Küche Nord- {team}
            """
        seite = seite_erzeugen(ics(serie(1, "20261102", "20261107", "Team A"), serie(2, "20261109", "20261114", "Team B")))
        self.assertEqual(karten(seite), [("Küche Nord", "Team A", "")])

    def test_privat_abgesagt_und_ausnahmen_fehlen(self):
        seite = seite_erzeugen(ics(
            GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A") + "CLASS:PRIVATE",
            GANZE_WOCHE.format(n=2, titel="Küchendienst Küche Süd- Team B") + "STATUS:CANCELLED",
            """
            UID:serie
            DTSTART;VALUE=DATE:20261130
            DTEND;VALUE=DATE:20261201
            RRULE:FREQ=DAILY;COUNT=5
            EXDATE;VALUE=DATE:20261202
            SUMMARY:Küchendienst Küche West- Team C
            """,
        ))
        self.assertEqual(karten(seite), [("Küche West", "Team C", "Montag, Dienstag, Donnerstag, Freitag")])
        self.assertNotIn("Team A", seite)
        self.assertNotIn("Team B", seite)

    def test_leere_woche(self):
        seite = seite_erzeugen(ics(NAECHSTE_WOCHE))
        self.assertEqual(karten(seite), [])
        self.assertIn("Diese Woche ist kein Küchendienst eingetragen.", seite)

    def test_titel_wird_maskiert(self):
        seite = seite_erzeugen(ics(GANZE_WOCHE.format(n=1, titel="Küchendienst <b>Nord</b>- <i>A</i> & B")))
        self.assertEqual(karten(seite), [("<b>Nord</b>", "<i>A</i> & B", "")])
        self.assertNotIn("<b>", seite)
        self.assertNotIn("<i>", seite)
        self.assertNotIn("&amp;amp;", seite)

    def test_viele_karten_bekommen_kleinere_schrift(self):
        groessen = []
        for anzahl in (1, 2, 3, 5):
            events = [GANZE_WOCHE.format(n=i, titel=f"Küchendienst Küche {i}- Team {i}") for i in range(anzahl)]
            seite = seite_erzeugen(ics(*events))
            self.assertEqual(len(karten(seite)), anzahl)
            groessen.append(int(re.search(r'class="wer" style="font-size:(\d+)px', seite).group(1)))
        self.assertEqual(groessen, sorted(groessen, reverse=True))

    def test_schriftgroessen(self):
        ganz, halb, rest, luecke = (0, 1, 2, 3, 4), (0, 1, 2), (3, 4), (0, 1, 3, 4)
        for eintraege, erwartet in (   # je Karte Küche, Wer und Tage; erwartet die Größen in dieser Reihenfolge
            # Ganze Wochen und kurze Namen: die große Stufe
            ([("Nord", "Team A", ganz)], [(44, 96, None)]),
            ([("Nord", "Team A", ganz), ("Anna Veronika", "Team B", ganz)], [(44, 84, None), (44, 84, None)]),
            ([("Nord", "Customer Service", ganz), ("Süd", "People & Culture", ganz)], [(44, 81, None), (44, 81, None)]),
            ([("Nord", "Team A", halb), ("Nord", "Team B", rest)], [(44, 84, 44), (44, 84, 44)]),
            # Tage und ein Name über zwei Zeilen: Beides zugleich wäre in der großen Stufe zu hoch
            ([("Nord", "Customer Service", luecke), ("Süd", "People & Culture", luecke)], [(32, 52, 32), (32, 52, 32)]),
            ([("Nord", "Customer Service", ganz), ("Süd", "Team B", halb)], [(32, 52, None), (32, 52, 32)]),
            # Eine Küche aus einem langen Wort wird kleiner, die andere nicht
            ([("Gemeinschaftsküche", "Team A", ganz), ("Nord", "Team B", ganz)], [(19, 84, None), (44, 84, None)]),
            ([("Nord", "Team A", ganz), ("Süd", "Team B", halb), ("Süd", "Team C", rest)], [(30, 56, None), (30, 56, 30), (30, 56, 30)]),
        ):
            seite = dienstseite.render_dienstseite([dienste.Dienst(kueche, wer, tuple(MONTAG + timedelta(days=tag) for tag in tage))
                                                    for kueche, wer, tage in eintraege], MONTAG, JETZT)
            with self.subTest(karten=eintraege):
                self.assertEqual([tuple(int(px[1]) if (px := re.search(rf'class="{art}" style="[^"]*font-size:(\d+)px', block)) else None
                                        for art in ("kueche", "wer", "tage")) for block in seite.split("<section")[1:]], erwartet)

    def test_karten_stehen_untereinander(self):
        # Immer zwei Küchen (Nutzer, 18.12.2026): die Karten als gleich breite Zeilen untereinander
        inhalt = ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Falco- PMI + PIM"),
                     GANZE_WOCHE.format(n=2, titel="Küchendienst Maria Theresia- Ecommerce"))
        seite = seite_erzeugen(inhalt)
        self.assertRegex(seite, r"\.karten \{[^}]*flex-direction: column")
        breiten = re.findall(r'<section class="dienst" style="width:(\d+)px">', seite)
        self.assertEqual(breiten, [str(dienstseite.KARTENBREITE)] * 2)

    def test_aufteilung_wie_ourriverty(self):
        # Vorlage des Nutzers (18.12.2026): schmaler grüner Streifen oben, grüne Fußleiste unten mit Logo,
        # Kalenderwoche und Datum; keine Kopfzeile mehr. Die beiden grünen Leisten bleiben so.
        seite = seite_erzeugen(ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Falco- PMI + PIM")))
        self.assertRegex(seite, r"\.streifen \{[^}]*height: 9px;[^}]*background: #527A42")
        self.assertRegex(seite, r"\.leiste \{[^}]*height: 65px;[^}]*background: #527A42")
        self.assertNotIn('class="kopf"', seite)
        leiste = re.search(r'<footer class="leiste">(.*?)</footer>', seite, re.S).group(1)
        self.assertIn('<svg class="logo" width="24" height="24"', leiste)
        self.assertIn("Kalenderwoche 49", leiste)
        self.assertIn("30. November – 4. Dezember 2026", leiste)
        # Reihenfolge: Streifen, Fläche (grau links, weiß rechts mit Mosaik), Fußleiste
        self.assertLess(seite.index('class="streifen"'), seite.index('class="flaeche"'))
        self.assertLess(seite.index('class="flaeche"'), seite.index('class="leiste"'))
        self.assertLess(seite.index('class="rechts"'), seite.index('class="mosaik"'))

    def test_tv_tauglich(self):
        seite = seite_erzeugen(ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A")))
        self.assertNotIn("<script", seite.lower())
        for verboten in ("gap:", "display: grid", "display:grid", "min(", "clamp(", "aspect-ratio"):
            self.assertNotIn(verboten, seite)
        self.assertIn('<meta http-equiv="refresh" content="1800">', seite)
        self.assertNotRegex(seite, r"https?://")   # keine externen Abrufe

    def test_platzhalter(self):
        seite = dienstseite.platzhalter()
        self.assertIn(dienstseite.MERKMAL, seite)
        self.assertIn("derzeit nicht verfügbar", seite)


class NurKuechendienste(unittest.TestCase):
    """
    Aus der ICS-Datei wird nur veröffentlicht, wer Küchendienst hat (Vorgabe des Nutzers, 22.12.2026): kein anderer
    Termin, und von einem Küchendienst weder Uhrzeit noch Ort, Beschreibung oder Personen.
    """

    # Alles, was nicht auf die Seite darf, trägt das Wort GEHEIM oder steht in VERBOTEN
    KUECHENDIENST = """
        UID:GEHEIM-uid-1
        DTSTART;TZID=Europe/Vienna:20261130T070700
        DTEND;TZID=Europe/Vienna:20261130T081800
        SUMMARY:Küchendienst Küche Nord- Team A
        LOCATION:GEHEIM-Ort
        DESCRIPTION:GEHEIM-Beschreibung
        COMMENT:GEHEIM-Kommentar
        CATEGORIES:GEHEIM-Kategorie
        URL:https://example.invalid/GEHEIM
        ORGANIZER;CN=GEHEIM-Person:mailto:GEHEIM@example.invalid
        ATTENDEE;CN=GEHEIM-Gast:mailto:GEHEIM@example.invalid
    """
    ANDERE = (
        # früher im Kalender zu sehen
        """
        UID:GEHEIM-uid-2
        DTSTART;TZID=Europe/Vienna:20261130T094500
        DTEND;TZID=Europe/Vienna:20261130T101500
        SUMMARY:Materialausgabe GEHEIM-Lager
        """,
        # Serie mit geändertem Einzeltermin
        """
        UID:GEHEIM-uid-3
        DTSTART;TZID=Europe/Vienna:20261102T100000
        DTEND;TZID=Europe/Vienna:20261102T110000
        RRULE:FREQ=DAILY
        SUMMARY:GEHEIM-Besprechung
        """,
        """
        UID:GEHEIM-uid-3
        RECURRENCE-ID;TZID=Europe/Vienna:20261201T100000
        DTSTART;TZID=Europe/Vienna:20261201T150000
        DTEND;TZID=Europe/Vienna:20261201T160000
        SUMMARY:GEHEIM-Besprechung verschoben
        """,
        # „Küchendienst“ steht nur in der Beschreibung, nicht im Titel
        """
        UID:GEHEIM-uid-4
        DTSTART;VALUE=DATE:20261202
        DTEND;VALUE=DATE:20261203
        SUMMARY:GEHEIM-Urlaub
        DESCRIPTION:Küchendienst GEHEIM-Vertretung
        """,
        # „Küchendienst“ steht im Titel, aber nicht als erstes Wort
        """
        UID:GEHEIM-uid-7
        DTSTART;VALUE=DATE:20261202
        DTEND;VALUE=DATE:20261203
        SUMMARY:GEHEIM-Besprechung Küchendienst- GEHEIM-Person
        """,
        """
        UID:GEHEIM-uid-8
        DTSTART;VALUE=DATE:20261202
        DTEND;VALUE=DATE:20261203
        SUMMARY:Küchendienstplan GEHEIM-Abteilung- GEHEIM-Person
        """,
        """
        UID:GEHEIM-uid-9
        DTSTART;VALUE=DATE:20261202
        DTEND;VALUE=DATE:20261203
        SUMMARY:Küchendienst-Besprechung GEHEIM-Projekt
        """,
        # ohne Titel
        """
        UID:GEHEIM-uid-5
        DTSTART;VALUE=DATE:20261203
        DTEND;VALUE=DATE:20261204
        LOCATION:GEHEIM-Raum
        """,
        # privat und vertraulich, trotz passendem Titel (auch ohne UID)
        """
        UID:GEHEIM-uid-6
        DTSTART;VALUE=DATE:20261203
        DTEND;VALUE=DATE:20261204
        CLASS:PRIVATE
        SUMMARY:Küchendienst GEHEIM-Küche- GEHEIM-Team
        """,
        """
        DTSTART;VALUE=DATE:20261204
        DTEND;VALUE=DATE:20261205
        CLASS:CONFIDENTIAL
        SUMMARY:Küchendienst GEHEIM-Küche- GEHEIM-Team
        """,
    )
    VERBOTEN = ("GEHEIM", "Materialausgabe", "Ohne Titel", "07:07", "08:18", "09:45")

    def test_nur_der_kuechendienst_wird_veroeffentlicht(self):
        dateien = dateien_erzeugen(ics(self.KUECHENDIENST, *self.ANDERE))
        # Es entstehen nur diese beiden Dateien, der frühere Kalender (public/calendar/) nicht mehr
        self.assertEqual(sorted(dateien), ["public/kuechendienst/index.html", PLAN])
        seite = dateien["public/kuechendienst/index.html"]
        self.assertEqual(karten(seite), [("Küche Nord", "Team A", "Montag")])
        for datei, inhalt in dateien.items():
            for wort in self.VERBOTEN:
                self.assertNotIn(wort.casefold(), inhalt.casefold(), datei)
        # Der Plan ist öffentlich abrufbar: nur Abrufzeit, Küche, Wer und Tage, in den Wochen danach nichts
        abgelegt = json.loads(dateien[PLAN])
        self.assertEqual(list(abgelegt), ["abgerufen", "wochen"])
        self.assertEqual(list(abgelegt["wochen"].values()),
                         [[{"kueche": "Küche Nord", "wer": "Team A", "tage": ["2026-11-30"]}], *[[]] * (plan.WOCHEN - 1)])

    def test_andere_termine_aendern_die_seite_nicht(self):
        # Schärfer als eine Wortliste: Mit und ohne die anderen Termine sind Seite und Plan Byte für Byte gleich
        self.assertEqual(dateien_erzeugen(ics(self.KUECHENDIENST, *self.ANDERE)), dateien_erzeugen(ics(self.KUECHENDIENST)))
        self.assertEqual(dateien_erzeugen(ics(*self.ANDERE, NAECHSTE_WOCHE)), dateien_erzeugen(ics(NAECHSTE_WOCHE)))


class AusPlan(unittest.TestCase):
    """Fällt die ICS-Quelle aus, entsteht die Seite aus dem Plan des letzten guten Laufs (Wunsch des Nutzers, 29.12.2026)."""

    # Die Teams zweier Küchen wechseln wöchentlich; in der dritten Woche übernimmt am Donnerstag ein anderes Team
    TERMINE = tuple(f"""
        UID:{nummer}@test
        DTSTART;VALUE=DATE:{beginn}
        DTEND;VALUE=DATE:{ende}
        SUMMARY:{titel}
    """ for nummer, (beginn, ende, titel) in enumerate((
        ("20261130", "20261205", "Küchendienst Nord- Team A"),
        ("20261130", "20261205", "Küchendienst Süd- E-Commerce"),
        ("20261207", "20261212", "Küchendienst Nord- Team B"),
        ("20261214", "20261217", "Küchendienst Nord- Team C <&>"),
        ("20261217", "20261219", "Küchendienst Nord- Team D"),
        ("20271129", "20271204", "Küchendienst Nord- in einem Jahr"),
        ("20271206", "20271211", "Küchendienst Nord- zu spät für den Plan"),
    )))

    def setUp(self):
        self.dateien = dateien_erzeugen(ics(*self.TERMINE))

    def aus_plan(self, jetzt: datetime, inhalt: str | None = None) -> str:
        """Erstellt die Seite aus dem Plan, ohne dass die ICS-Quelle auch nur gefragt wird."""
        with tempfile.TemporaryDirectory() as tmp:
            alt = os.getcwd()
            os.chdir(tmp)
            try:
                Path(PLAN).parent.mkdir(parents=True)
                Path(PLAN).write_text(self.dateien[PLAN] if inhalt is None else inhalt, encoding="utf-8")
                with mock.patch.object(kalender.requests, "get", side_effect=AssertionError("kein Abruf")), \
                     mock.patch("sys.stdout"):
                    sys.modules["kalender.ablauf"].seite_aus_plan(jetzt=jetzt)
                return Path(kalender.OUTPUT_HTML_FILE).read_text(encoding="utf-8")
            finally:
                os.chdir(alt)

    def test_in_derselben_woche_gleicht_die_seite_der_veroeffentlichten(self):
        # Byte für Byte, samt „Zuletzt aktualisiert“ mit der Zeit des letzten guten Abrufs
        for tage in (0, 2, 4):   # Mittwoch, Freitag, Sonntag
            self.assertEqual(self.aus_plan(JETZT + timedelta(days=tage)), self.dateien["public/kuechendienst/index.html"])

    def test_auch_mit_der_quelle_entsteht_die_seite_aus_dem_plan(self):
        # So prüft jeder Lauf den Weg mit, auf den es bei einem Ausfall ankommt
        ablauf = sys.modules["kalender.ablauf"]
        aus_dem_plan = ([dienste.Dienst("Nord", "Aus dem Plan", (date(2026, 11, 30),))], JETZT)
        with mock.patch.object(ablauf, "auspacken", return_value=aus_dem_plan) as auspacken:
            seite = seite_erzeugen(ics(*self.TERMINE))
        auspacken.assert_called_once_with(self.dateien[PLAN], date(2026, 11, 30))
        self.assertEqual(karten(seite), [("Nord", "Aus dem Plan", "Montag")])

    def test_nach_dem_wochenwechsel_stehen_die_neuen_teams_da(self):
        seite = self.aus_plan(JETZT + timedelta(weeks=1))
        self.assertEqual(karten(seite), [("Nord", "Team B", "")])
        self.assertIn("Kalenderwoche 50", seite)
        self.assertIn("Zuletzt aktualisiert am 02.12.2026 um 12:00 Uhr", seite)
        self.assertEqual(karten(self.aus_plan(JETZT + timedelta(weeks=2))), [
            ("Nord", "Team C <&>", "Montag bis Mittwoch"), ("Nord", "Team D", "Donnerstag bis Freitag")])

    def test_plan_gleicht_dem_abruf_in_jeder_woche(self):
        # Gegenprobe mit der Quelle selbst, auch für die Woche ohne Eintrag
        for woche in range(plan.WOCHEN):
            jetzt = JETZT + timedelta(weeks=woche)
            direkt = seite_erzeugen(ics(*self.TERMINE), jetzt)
            self.assertEqual(self.aus_plan(jetzt), direkt.replace(f"am {jetzt:%d.%m.%Y} um", "am 02.12.2026 um"))

    def test_plan_reicht_ein_jahr(self):
        self.assertEqual(karten(self.aus_plan(JETZT + timedelta(weeks=52))), [("Nord", "in einem Jahr", "")])
        self.assertNotIn("zu spät", self.dateien[PLAN])
        with self.assertRaises(plan.PlanFehler):
            self.aus_plan(JETZT + timedelta(weeks=plan.WOCHEN))

    def test_serie_reicht_bis_in_die_letzte_woche_des_plans(self):
        # Mit Vorkommen von Montag bis Freitag: Auch der letzte Tag des Plans gehört dazu
        self.dateien = dateien_erzeugen(ics("""
            UID:serie@test
            DTSTART;TZID=Europe/Vienna:20261130T160000
            DTEND;TZID=Europe/Vienna:20261130T170000
            RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR
            SUMMARY:Küchendienst Nord- Team A
        """))
        self.assertEqual({tuple(date.fromisoformat(tag).weekday() for tag in dienst["tage"])
                          for woche in json.loads(self.dateien[PLAN])["wochen"].values() for dienst in woche}, {(0, 2, 4)})
        self.assertEqual(karten(self.aus_plan(JETZT + timedelta(weeks=plan.WOCHEN - 1))),
                         [("Nord", "Team A", "Montag, Mittwoch, Freitag")])

    def test_vor_dem_plan_gilt_er_nicht(self):
        with self.assertRaises(plan.PlanFehler):
            self.aus_plan(JETZT - timedelta(weeks=1))

    def test_unbrauchbarer_plan(self):
        gut = json.loads(self.dateien[PLAN])
        dienst = gut["wochen"]["2026-11-30"][0]
        def mit(**anders):
            return json.dumps({**gut, "wochen": {"2026-11-30": [{**dienst, **anders}]}})
        for name, inhalt in {
            "leer": "", "HTML": "<html></html>", "Liste": "[]", "ohne Wochen": json.dumps({"abgerufen": gut["abgerufen"]}),
            "ohne Zone": json.dumps({**gut, "abgerufen": "2026-12-02T12:00:00"}), "Wer keine Zeichenkette": mit(wer=7),
            "ohne Tage": mit(tage=[]), "andere Woche": mit(tage=["2026-12-07"]), "Samstag": mit(tage=["2026-12-05"]),
        }.items():
            with self.subTest(plan=name), self.assertRaises(plan.PlanFehler):
                self.aus_plan(JETZT, inhalt)


class Takt(unittest.TestCase):
    """Der Kalender wird nur zweimal täglich abgerufen (Nutzer, 29.12.2026), dazwischen gilt der abgelegte Plan."""

    def test_faellig_ist_der_erste_lauf_ab_7_und_ab_13_uhr(self):
        def zeit(text):
            return datetime.fromisoformat(f"2026-{text}").replace(tzinfo=takt.WIEN)
        for abgerufen, jetzt, erwartet in (
            ("12-02 07:15", "12-02 07:45", False), ("12-02 07:15", "12-02 12:59", False), ("12-02 07:15", "12-02 13:00", True),
            ("12-02 13:15", "12-02 18:45", False), ("12-02 13:15", "12-03 06:59", False), ("12-02 13:15", "12-03 07:00", True),
            ("12-01 13:15", "12-02 13:15", True), ("11-02 13:15", "12-02 03:00", True),
            # Zeitumstellung: Es zählt die Wiener Uhr
            ("10-24 13:15", "10-25 06:59", False), ("10-24 13:15", "10-25 07:00", True),
        ):
            with self.subTest(abgerufen=abgerufen, jetzt=jetzt):
                self.assertEqual(takt.abruf_faellig(zeit(abgerufen), zeit(jetzt)), erwartet)
                self.assertEqual(takt.abruf_faellig(*(zeit(t).astimezone(timezone.utc) for t in (abgerufen, jetzt))), erwartet)

    def test_ein_werktag_mit_zwei_abrufen(self):
        # Die Läufe des externen Auslösers, von Montag bis Dienstag; jeder findet den Plan des vorigen vor
        laeufe = [datetime(2026, monat, tag, stunde, minute, tzinfo=takt.WIEN)
                  for monat, tag in ((11, 30), (12, 1)) for stunde in range(7, 19) for minute in (15, 45)]
        content = ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A"))
        get = mock.Mock(return_value=_Antwort(content))
        abgerufen = []
        with tempfile.TemporaryDirectory() as tmp:
            alt = os.getcwd()
            os.chdir(tmp)
            try:
                with mock.patch.dict(os.environ, {"ICS_URL": "https://example.invalid/kalender.ics"}), \
                     mock.patch.object(kalender.requests, "get", get), mock.patch("sys.stdout"):
                    for jetzt in laeufe:
                        vorher = get.call_count
                        kalender.erstelle_dienstseite(jetzt=jetzt)
                        if get.call_count > vorher:
                            abgerufen.append(f"{jetzt:%d.%m. %H:%M}")
                        seite = Path(kalender.OUTPUT_HTML_FILE).read_text(encoding="utf-8")
                        self.assertEqual(karten(seite), [("Küche Nord", "Team A", "")])
                        # Die Zeile nennt den letzten Abruf, nicht den Lauf (Nutzer, 29.12.2026)
                        stand = jetzt.replace(hour=7 if jetzt.hour < 13 else 13, minute=15)
                        self.assertIn(f"Zuletzt aktualisiert am {stand:%d.%m.%Y} um {stand:%H:%M} Uhr", seite)
            finally:
                os.chdir(alt)
        self.assertEqual(abgerufen, ["30.11. 07:15", "30.11. 13:15", "01.12. 07:15", "01.12. 13:15"])


class Ueberschrift(unittest.TestCase):
    def test_einzahl_und_mehrzahl(self):
        ein_team = ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A"))
        self.assertIn("Folgendes Team hat diese Woche Küchendienst:", seite_erzeugen(ein_team))
        zwei = ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A"),
                   GANZE_WOCHE.format(n=2, titel="Küchendienst Küche Süd- Team B"))
        self.assertIn("Folgende Teams haben diese Woche Küchendienst:", seite_erzeugen(zwei))
        # Dasselbe Team in zwei Küchen ist ein Team
        gleich = ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A"),
                     GANZE_WOCHE.format(n=2, titel="Küchendienst Küche Süd- Team A"))
        self.assertIn("Folgendes Team hat", seite_erzeugen(gleich))

    def test_leere_woche_ohne_ueberschrift(self):
        self.assertNotIn("Folgende", seite_erzeugen(ics(NAECHSTE_WOCHE)))


class Mosaik(unittest.TestCase):
    def test_bild_eingebettet(self):
        # Das Mosaik steckt als data:-URI in der Seite: kein Abruf, und auch ein übernommener Stand ist vollständig
        seite = seite_erzeugen(ics(GANZE_WOCHE.format(n=1, titel="Küchendienst Küche Nord- Team A")))
        treffer = re.search(r'<img class="mosaik" width="920" height="920" alt="" src="data:image/jpeg;base64,([^"]+)">', seite)
        self.assertIsNotNone(treffer)
        self.assertEqual(base64.b64decode(treffer.group(1)), dienstseite.MOSAIK_DATEI.read_bytes())

    def test_bild_ist_quadratisches_jpeg_in_der_richtigen_groesse(self):
        daten = dienstseite.MOSAIK_DATEI.read_bytes()
        self.assertEqual(daten[:3], b"\xff\xd8\xff")
        # Breite und Höhe aus dem SOF-Abschnitt des JPEG
        i = 2
        while i < len(daten):
            marke, laenge = daten[i + 1], int.from_bytes(daten[i + 2:i + 4], "big")
            if marke in (0xC0, 0xC1, 0xC2):
                hoehe = int.from_bytes(daten[i + 5:i + 7], "big")
                breite = int.from_bytes(daten[i + 7:i + 9], "big")
                break
            i += 2 + laenge
        self.assertEqual((breite, hoehe), (dienstseite.MOSAIK_GROESSE, dienstseite.MOSAIK_GROESSE))

    def test_auch_der_platzhalter_hat_das_mosaik(self):
        self.assertIn('<img class="mosaik"', dienstseite.platzhalter())


class Wochentext(unittest.TestCase):
    def test_monate(self):
        self.assertEqual(dienstseite.wochen_text(date(2026, 12, 14)), "14.–18. Dezember 2026")
        self.assertEqual(dienstseite.wochen_text(date(2026, 11, 30)), "30. November – 4. Dezember 2026")
        # Wie auf den Wetterseiten: „Jänner“
        self.assertEqual(dienstseite.wochen_text(date(2025, 12, 29)), "29. Dezember 2025 – 2. Jänner 2026")


# Läuft in der Seite und nennt alles, was nicht passt
_NACHMESSEN = """() => {
  const alle = wahl => [...document.querySelectorAll(wahl)], kasten = e => e.getBoundingClientRect(), fehler = [];
  // Der Text selbst, nicht das Element: Ein Element kann mit zu breitem Text mitwachsen
  const text = e => { const r = document.createRange(); r.selectNodeContents(e); return kasten(r); };
  const innerhalb = (a, b) => a.left >= b.left - 1 && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1;

  const [streifen, leiste, stand, links, rechts] = ['.streifen', '.leiste', '.stand', '.links', '.rechts'].map(w => kasten(alle(w)[0]));
  if (streifen.top !== 0 || streifen.height !== 9) fehler.push('Streifen nicht oben');
  if (leiste.top !== 1015 || leiste.bottom !== 1080) fehler.push('Fußleiste nicht an ihrem Platz: ' + leiste.top);
  if (stand.bottom > leiste.top + 1) fehler.push('„Zuletzt aktualisiert“ unter der Fußleiste');
  if (!innerhalb(kasten(alle('.mosaik')[0]), rechts)) fehler.push('Mosaik ragt hinaus');

  // Von oben nach unten: Überschrift, Karten, „Zuletzt aktualisiert“; keines überdeckt das nächste
  const reihe = [...alle('.ueberschrift').map(text), ...alle('.dienst, .leer').map(kasten), stand];
  reihe.forEach((k, i) => {
    if (k.top < (i ? reihe[i - 1].bottom : streifen.bottom)) fehler.push('überdeckt Teil ' + i);
    if (k.left < links.left || k.right > links.right) fehler.push('ragt seitlich hinaus: Teil ' + i);
  });
  for (const e of alle('.kueche, .wer, .tage, .leer')) {
    // Ein zu langes Wort bricht nicht um, sondern ragt aus seinem Feld oder schiebt es aus der Karte
    if (text(e).left < kasten(e).left || text(e).right > kasten(e).right) fehler.push('Text breiter als sein Feld: ' + e.textContent);
    if (!innerhalb(kasten(e), kasten(e.closest('.dienst, .karten')))) fehler.push('ragt aus der Karte: ' + e.textContent);
  }
  const [woche, datum] = alle('.leiste > div').map(text);
  if (woche.right > datum.left || Math.max(woche.height, datum.height) > 45) fehler.push('Fußleiste zu voll');
  return fehler;
}"""


class PasstInsBild(unittest.TestCase):
    """Zeigt Seiten mit langen Namen in echtem Chrome und misst nach (ohne Chrome übersprungen, siehe fenster_oeffnen())."""

    GANZ = (0, 1, 2, 3, 4)
    # Je Zeile die Tage der Karten; gleiche Küchen wechseln sich ab
    WOCHEN = (
        (GANZ,), ((0, 1, 3, 4),),
        (GANZ, GANZ), ((0, 1, 3, 4), (0, 1, 3, 4)), ((0, 2, 4), (1, 2, 3, 4)), (GANZ, (0, 1, 3, 4)), ((0,), GANZ),
        ((0, 1, 2), GANZ, (3, 4)), ((0, 2, 4), (0, 1, 3, 4), (1, 3)),
        ((0, 1, 2), (0, 1, 2), (3, 4), (3, 4)), ((0, 2, 4), (0, 2, 4), (1, 3), (1, 3)), (GANZ, GANZ, GANZ, GANZ),
    )
    KUECHEN = (("Nord", "Süd"), ("Maria Magdalena", "Erdgeschoss"), ("Kaffeeküche", "Teeküche 3. Stock"),
               ("Gemeinschaftsküche", "Süd"))
    NAMEN = (
        ("Team A", "Team B", "Team C", "Team D"),
        ("Customer Service", "People & Culture", "E-Commerce", "HR"),
        ("Kundenservice Österreich", "Forderungsmanagement", "Business Intelligence", "Risk Management"),
        ("Customer Service & Backoffice Team Österreich", "Datenschutz und Informationssicherheit", "Team A + Team B", "IT"),
    )

    @classmethod
    def setUpClass(cls):
        cls.fenster = fenster_oeffnen(cls)

    def maengel(self, seite: str) -> list[str]:
        self.fenster.set_content(seite)
        return self.fenster.evaluate(_NACHMESSEN)

    @staticmethod
    def seite(karten_der_woche: list[tuple[str, str, tuple[int, ...]]]) -> str:
        """Die Seite zu Karten aus Küche, Wer und Tagen (0 = Montag); die Woche mit dem längsten Datum in der Fußleiste."""
        montag = date(2025, 12, 29)
        eintraege = [dienste.Dienst(kueche, wer, tuple(montag + timedelta(days=tag) for tag in tage))
                     for kueche, wer, tage in karten_der_woche]
        return dienstseite.render_dienstseite(eintraege, montag, JETZT)

    def test_karten_mit_langen_namen(self):
        for kuechen, namen, woche in itertools.product(self.KUECHEN, self.NAMEN, self.WOCHEN):
            seite = self.seite([(kuechen[i % 2], namen[i], tage) for i, tage in enumerate(woche)])
            for schrift, inhalt in (("üblich", seite), ("breit", mit_breiterer_schrift(seite))):
                with self.subTest(kuechen=kuechen, namen=namen[:len(woche)], woche=woche, schrift=schrift):
                    self.assertEqual(self.maengel(inhalt), [])

    def test_ohne_kueche_ohne_name_ohne_dienst_und_platzhalter(self):
        for name, inhalt in {
            "ohne Küche": self.seite([("", "Customer Service & Backoffice Team Österreich", (0, 1, 3, 4))]),
            "ohne Name": self.seite([("Nord", "", (0, 1, 3, 4)), ("Süd", "", self.GANZ)]),
            "ohne Dienst": self.seite([]),
            "Platzhalter": dienstseite.platzhalter(),
        }.items():
            for schrift, seite in (("üblich", inhalt), ("breit", mit_breiterer_schrift(inhalt))):
                with self.subTest(name, schrift=schrift):
                    self.assertEqual(self.maengel(seite), [])

    def test_zu_hoher_inhalt_schiebt_die_fussleiste_nicht_hinaus(self):
        # Zugleich die Gegenprobe: Mit viel zu großer Schrift schlägt die Messung an
        seite = self.seite([("Nord", "Customer Service", (0, 1, 3, 4)), ("Süd", "People & Culture", (0, 1, 3, 4))])
        maengel = self.maengel(re.sub(r'(class="wer" style="font-size:)\d+', r"\g<1>200", seite))
        self.assertIn("„Zuletzt aktualisiert“ unter der Fußleiste", maengel)
        self.assertIn("ragt aus der Karte: Customer Service", maengel)
        self.assertEqual([m for m in maengel if m.startswith("Fußleiste")], [])


if __name__ == "__main__":
    unittest.main()
