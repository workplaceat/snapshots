#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die Störungsseiten (public/stoerungen/<Nummer>/index.html, Paket .github/workflows/stoerungen/).

Der Feed ist nachgebaut (stoerungsfeed.py). Geprüft wird, wie Meldungen zerlegt werden, was auf den Seiten steht,
dass sie auf dem TV funktionieren (ohne JavaScript, nur CSS für Chromium 56), dass alles ins Bild passt (in echtem
Chrome nachgemessen) und was bei Fehlern passiert. Den Workflow-Schritt prüft test_stoerungen_workflow.py.
"""

from __future__ import annotations

import ast
import contextlib
import html
import io
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))   # die Hilfsmodule liegen neben den Tests
from hilfen import WORKFLOWS, fenster_oeffnen, mit_breiterer_schrift  # noqa: E402

sys.path.insert(0, str(WORKFLOWS))

import requests  # noqa: E402

from stoerungen import ablage, ablauf, geplant, herkunft, linien, masse, quelle, seite  # noqa: E402
from stoerungen.meldung import Feed, Meldung, meldung, text_zerlegen, titel_zerlegen  # noqa: E402
from stoerungsfeed import AKTUELLE, BEISPIELE, GEPLANTE, LANGE, NBSP, OHNE_LINIE, feed_xml, zehn  # noqa: E402

STAND = datetime(2026, 12, 22, 11, 2, tzinfo=ZoneInfo("Europe/Vienna"))


def sichtbar(seite_html: str) -> str:
    """Der sichtbare Text einer Seite (ohne Kopf, Markup und Maskierung)."""
    rumpf = re.sub(r"<[^>]+>", " ", seite_html.partition("<body")[2].partition(">")[2])
    return " ".join(html.unescape(rumpf).replace(NBSP, " ").split())


def kacheln(seite_html: str) -> list[str]:
    """Die Linien auf den Kacheln in der Reihenfolge der Seite."""
    return [html.unescape(linie) for linie in re.findall(r'<div class="linie"[^>]*>([^<]*)</div>', seite_html)]


def seite_zu(titel: str, text: str = "Text. [Heute]", quelle_name: str = "Wiener Linien") -> str:
    return seite.meldungsseite(meldung(titel, text, quelle_name), 1, 10, STAND)


class Zerlegen(unittest.TestCase):
    def test_titel(self):
        faelle = {
            "U6: Neue Station": (("U6",), "Neue Station"),
            "1/71/D: Testplatz, Theater": (("1", "71", "D"), "Testplatz, Theater"),
            "93A/96A/N91R: Haltestellenverlegung": (("93A", "96A", "N91R"), "Haltestellenverlegung"),
            "R40/REX41/S40: Teststadt ↔ Testdorf": (("R40", "REX41", "S40"), "Teststadt ↔ Testdorf"),
            "60/O/LB/26E: Unfall": (("60", "O", "LB", "26E"), "Unfall"),
            "U1 / U4: Störung": (("U1", "U4"), "Störung"),
            "13A/13A: Störung": (("13A",), "Störung"),
            "2: Demonstration: Umleitung": (("2",), "Demonstration: Umleitung"),
            # keine Linie davor: Der ganze Titel bleibt stehen
            "Wien Testfeld ↔ Teststadt": ((), "Wien Testfeld ↔ Teststadt"),
            "Verzögerung auf der Strecke: Wien": ((), "Verzögerung auf der Strecke: Wien"),
            "Achtung: Stau": ((), "Achtung: Stau"),
            "U6:": ((), "U6:"),
            "": ((), ""),
        }
        for titel, erwartet in faelle.items():
            with self.subTest(titel=titel):
                self.assertEqual(titel_zerlegen(titel), erwartet)

    def test_jede_linie_wird_im_titel_erkannt(self):
        alle = LinienFarben.im_titel()
        self.assertGreater(len(alle), 200)
        for linie in alle:
            with self.subTest(linie=linie):
                self.assertEqual(titel_zerlegen(f"{linie}: Testplatz"), ((linie,), "Testplatz"))
        self.assertEqual(titel_zerlegen("/".join(alle) + ": Testplatz"), (alle, "Testplatz"))

    def test_text(self):
        faelle = {
            "Wegen Arbeiten. [Bis 15.03.2027]": ("Wegen Arbeiten.", "Bis 15.03.2027"),
            f"Text … [Ab{NBSP}Mi{NBSP}24.12.]": ("Text …", f"Ab{NBSP}Mi{NBSP}24.12."),
            "[Heute]": ("", "Heute"),   # manche Meldungen haben nur die Zeitangabe
            "Gleis [1] gesperrt. [Heute]": ("Gleis [1] gesperrt.", "Heute"),
            "Ohne Zeitangabe.": ("Ohne Zeitangabe.", ""),
            "Gleis [1] gesperrt.": ("Gleis [1] gesperrt.", ""),
            "Text []": ("Text []", ""),
            "": ("", ""),
        }
        for text, erwartet in faelle.items():
            with self.subTest(text=text):
                self.assertEqual(text_zerlegen(text), erwartet)

    def test_leerraum(self):
        m = meldung("  U6:\n  Neue   Station ", f" Erste Zeile\n   zweite. [Seit{NBSP}09:32]\n", " Wiener Linien ")
        self.assertEqual(m, Meldung(("U6",), "Neue Station", "Erste Zeile zweite.", f"Seit{NBSP}09:32", "Wiener Linien"))
        self.assertEqual(meldung(None, None, None), Meldung((), "", "", "", ""))

    def test_zahl_und_einheit_bleiben_in_einer_zeile(self):
        m = meldung("18: Kein Halt bis 22:30 Uhr", "Etwa 10 Minuten, 24.2 min, 30 Meter, 3 Minderheiten. [Heute]", "")
        self.assertEqual(m.titel, f"Kein Halt bis 22:30{NBSP}Uhr")
        self.assertEqual(m.text, f"Etwa 10{NBSP}Minuten, 24.2{NBSP}min, 30{NBSP}Meter, 3 Minderheiten.")


class FeedEinlesen(unittest.TestCase):
    def test_meldungen_in_der_reihenfolge_des_feeds(self):
        feed = quelle.feed_einlesen(feed_xml(*BEISPIELE))
        self.assertEqual([m.linien for m in feed.meldungen], [("U6",), ("U4", "13A", "N31R"), (), ("74A",)])
        self.assertEqual(
            feed.meldungen[1],
            Meldung(linien=("U4", "13A", "N31R"), titel="Bahnsteigsanierung Teststation",
                    text="Die Züge halten nur in einer Richtung.", zeit="Bis 15.03.2027", quelle="Wiener Linien",
                    gemeldet=STAND.replace(hour=9, minute=32), beginn=STAND.replace(hour=9, minute=32)))

    def test_zeitpunkte(self):
        (m,) = quelle.feed_einlesen(feed_xml(GEPLANTE[1])).meldungen
        self.assertEqual([f"{z:%d.%m.%Y %H:%M}" for z in (m.gemeldet, m.beginn, m.ende)],
                         ["14.12.2026 14:00", "30.11.2026 12:02", "15.03.2027 01:00"])
        # Fehlt einer oder ist er unlesbar, gilt die Meldung trotzdem
        kaputt = feed_xml(GEPLANTE[1]).replace(b"<ext:ends_at>Mon,", b"<ext:ends_at>GEHEIM").replace(b"first_seen", b"anders")
        (m,) = quelle.feed_einlesen(kaputt).meldungen
        self.assertEqual((m.titel, m.gemeldet, m.ende), ("Bahnsteigsanierung", None, None))

    def test_zeitpunkt_der_sich_nicht_umrechnen_laesst(self):
        # In Wien wäre es schon das Jahr 10000, und das zweite Jahr ist für einen Zeitpunkt zu groß: Die Meldung gilt trotzdem
        ende = b"Mon, 15 Mar 2027 01:00:00 +0100"
        feed = feed_xml(GEPLANTE[1])
        self.assertEqual(feed.count(ende), 1)
        for unmoeglich in (b"Fri, 31 Dec 9999 23:59:59 +0000", b"Fri, 31 Dec 99999999999 23:59:59 +0000"):
            with self.subTest(unmoeglich):
                (m,) = quelle.feed_einlesen(feed.replace(ende, unmoeglich)).meldungen
                self.assertEqual((m.titel, m.ende), ("Bahnsteigsanierung", None))

    def test_stand_in_wiener_zeit(self):
        for uhrzeit in ("11:02:23 +0100", "10:02:23 +0000", "10:02:23 GMT"):
            with self.subTest(uhrzeit=uhrzeit):
                stand = quelle.feed_einlesen(feed_xml(stand=f"Tue, 22 Dec 2026 {uhrzeit}")).stand
                self.assertEqual(f"{stand:%d.%m.%Y %H:%M}", "22.12.2026 11:02")

    def test_ohne_meldungen_ist_gueltig(self):
        self.assertEqual(quelle.feed_einlesen(feed_xml()).meldungen, ())

    def test_leere_meldung_wird_uebergangen(self):
        feed = quelle.feed_einlesen(feed_xml(("", "", "ÖBB"), BEISPIELE[0]))
        self.assertEqual([m.titel for m in feed.meldungen], ["Rettungseinsatz"])

    def test_sonderzeichen_und_fehlende_quelle(self):
        (m,) = quelle.feed_einlesen(feed_xml(("18: Lauf & Fest <Wien>", "A & B < C. [Heute]", ""))).meldungen
        self.assertEqual((m.titel, m.text, m.quelle), ("Lauf & Fest <Wien>", "A & B < C.", ""))

    def test_unbrauchbar(self):
        gueltig = feed_xml(*BEISPIELE)
        faelle = {
            "leer": b"",
            "Webseite": b"<html><body>Wartung</body></html>",
            "abgeschnitten": gueltig[:len(gueltig) // 2],
            "kein RSS": b"<?xml version='1.0'?><feed/>",
            "ohne Zeitpunkt": feed_xml(*BEISPIELE, stand=None),
            "Zeitpunkt ungültig": feed_xml(*BEISPIELE, stand="GEHEIM"),
            "Zeitpunkt ohne Zone": feed_xml(*BEISPIELE, stand="Tue, 22 Dec 2026 11:02:23"),
            "Zeitpunkt nicht umrechenbar": feed_xml(*BEISPIELE, stand="Fri, 31 Dec 9999 23:59:59 +0000"),
            "eigene Entitäten": gueltig.replace(b"<rss", b'<!DOCTYPE rss [<!ENTITY a "GEHEIM">]><rss', 1),
            "riesig": gueltig + b" " * quelle.MAX_BYTES,
        }
        for name, daten in faelle.items():
            with self.subTest(name), self.assertRaises(quelle.DatenFehler) as fehler:
                quelle.feed_einlesen(daten)
            self.assertNotRegex(str(fehler.exception), "GEHEIM|Rettungseinsatz")   # der Text kommt ins Log


class LadeFeed(unittest.TestCase):
    """Abruf mit nachgestellten Antworten: je Adresse eine Liste, die der Reihe nach verbraucht wird."""

    REPO = "https://raw.githubusercontent.com/Origamihase/wien-oepnv/main/docs/feed.xml"
    PAGES = "https://origamihase.github.io/wien-oepnv/feed.xml"
    JETZT = datetime(2026, 12, 22, 12, 45, 17, tzinfo=STAND.tzinfo)

    def laden(self, repo: list, pages: list) -> tuple[object, list[str], str]:
        """neuester_feed(); liefert (Ergebnis oder Ausnahme, die abgefragten Adressen, Ausgabe)."""
        antworten, abfragen = {self.REPO: list(repo), self.PAGES: list(pages)}, []

        def get(adresse, *, timeout):
            abfragen.append(adresse)
            antwort = antworten[adresse].pop(0)
            if isinstance(antwort, Exception):
                raise antwort
            return antwort

        ausgabe = io.StringIO()
        with mock.patch.object(quelle.requests, "get", get), mock.patch.object(quelle.time, "sleep"), \
             contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(ausgabe):
            try:
                ergebnis = quelle.neuester_feed(self.JETZT)
            except quelle.AbrufFehler as e:
                ergebnis = e
        return ergebnis, abfragen, ausgabe.getvalue()

    @staticmethod
    def antwort(status: int, inhalt: bytes = b"") -> requests.Response:
        r = requests.Response()
        r.status_code, r._content = status, inhalt
        return r

    def fassung(self, uhrzeit: str) -> requests.Response:
        """Der Feed, erstellt um uhrzeit; seine einzige Meldung nennt sie im Titel."""
        return self.antwort(200, feed_xml((f"U6: Fassung {uhrzeit}", "[Heute]", "Wiener Linien"),
                                          stand=f"Tue, 22 Dec 2026 {uhrzeit}:17 +0100"))

    def test_die_neuere_fassung_zaehlt(self):
        # Wie am 22.12.2026 um 12:46: GitHub Pages lieferte noch den Feed von 12:00
        for repo, pages in (("12:32", "12:00"), ("12:00", "12:32"), ("12:32", "12:32")):
            with self.subTest(repo=repo, pages=pages):
                feed, abfragen, ausgabe = self.laden([self.fassung(repo)], [self.fassung(pages)])
                self.assertEqual([m.titel for m in feed.meldungen], ["Fassung 12:32"])
                self.assertEqual(f"{feed.stand:%H:%M}", "12:32")
                self.assertEqual(abfragen, [self.REPO, self.PAGES])
                self.assertEqual(ausgabe, f"Störungs-Feed: Repo 22.12. {repo}, GitHub Pages 22.12. {pages}\n")

    def test_eine_adresse_genuegt(self):
        kaputt = {
            "HTTP 404": ([self.antwort(404)] * 2, "nicht abrufbar, HTTP 404"),
            "keine Verbindung": ([requests.ConnectionError("Einzelheiten")] * 2, "nicht abrufbar, ConnectionError"),
            "Wartungsseite": ([self.antwort(200, b"<html>Wartung</html>")], "kein RSS-Kanal"),
        }
        for name, (antworten, grund) in kaputt.items():
            for ort in ("Repo", "GitHub Pages"):
                with self.subTest(name, ort=ort):
                    gut = [self.fassung("12:32")]
                    feed, _, ausgabe = self.laden(*((antworten, gut) if ort == "Repo" else (gut, antworten)))
                    self.assertEqual([m.titel for m in feed.meldungen], ["Fassung 12:32"])
                    self.assertIn(f"::notice::Störungen: Feed ({ort}) nicht verwendbar ({grund}).\n", ausgabe)
                    self.assertNotIn("Einzelheiten", ausgabe)

    def test_fassung_aus_der_zukunft_zaehlt_nicht(self):
        # Sonst hielte sie sich als „neuere“, bis die Zeit sie einholt. Eine Stunde Abweichung der Uhren ist erlaubt.
        for uhrzeit, gilt in (("13:45", True), ("13:46", False)):
            for ort in ("Repo", "GitHub Pages"):
                with self.subTest(uhrzeit=uhrzeit, ort=ort):
                    voraus, gut = [self.fassung(uhrzeit)], [self.fassung("12:32")]
                    feed, _, ausgabe = self.laden(*((voraus, gut) if ort == "Repo" else (gut, voraus)))
                    self.assertEqual(f"{feed.stand:%H:%M}", uhrzeit if gilt else "12:32")
                    hinweis = f"::notice::Störungen: Feed ({ort}) nicht verwendbar (Stand liegt in der Zukunft).\n"
                    self.assertEqual(hinweis in ausgabe, not gilt)
        self.assertIsInstance(self.laden([self.fassung("15:00")], [self.fassung("15:00")])[0], quelle.AbrufFehler)

    def test_zweiter_versuch_nach_einem_fehler(self):
        feed, abfragen, ausgabe = self.laden([self.antwort(503), self.fassung("12:32")], [self.fassung("12:00")])
        self.assertEqual(f"{feed.stand:%H:%M}", "12:32")
        self.assertEqual(abfragen, [self.REPO, self.REPO, self.PAGES])
        self.assertNotIn("::notice::", ausgabe)

    def test_keine_adresse_brauchbar(self):
        ergebnis, abfragen, _ = self.laden([self.antwort(429)] * 2, [self.antwort(200, b"")])
        self.assertIsInstance(ergebnis, quelle.AbrufFehler)
        self.assertEqual(str(ergebnis), "Störungs-Feed an keiner Adresse verwendbar.")
        self.assertEqual(abfragen, [self.REPO, self.REPO, self.PAGES])


class LinienFarben(unittest.TestCase):
    # Je Verkehrsmittel eine Farbe. Alle Linien aus der offenen Liste der Wiener Linien (data.wien.gv.at, CC BY 4.0,
    # Stand Dezember 2026), damit keine grau bleibt; die 26E steht dort als Straßenbahn, siehe WEITERE.
    AMTLICH = {
        "Straßenbahn": "1 2 5 6 9 10 11 12 18 25 26 27 30 31 37 38 40 41 42 43 44 46 49 52 60 62 71 D O E4",
        "Badner Bahn": "LB",
        "Autobus": "1A 2A 3A 4A 5A 7A 8A 9A 10A 11A 12A 13A 14A 15A 16A 17A 19A 20A 22A 24A 25A 26A 27A 28A 29A 30A "
                   "31A 32A 33A 34A 35A 36A 37A 38A 39A 40A 41A 42A 43A 44A 45A 46A 47A 48A 49A 50A 51A 52A 53A 54A "
                   "56A 57A 58A 59A 60A 61A 62A 63A 64A 65A 66A 67A 68A 69A 70A 71A 72A 73A 74A 76A 77A 78A 79A 80A "
                   "82A 84A 85A 86A 87A 88A 89A 92A 93A 94A 95A 96A 97A 98A 99A 5B 7B 20B 27B 29B 36B 38B 39B 43B 46B "
                   "47B 50B 51B 52B 54B 56B 58B 61B 64B 67B 68B 71B 73B 76B 79B 88B 92B 95B 99B "
                   "25BR 44BR 49BR 41AR 86AR 89AR",
        "Nachtbus": "N6 N8 N20 N23 N25 N29 N31 N35 N38 N41 N43 N46 N49 N60 N62 N65 N66 N67 N71 N75 "
                    "N17R N24R N30R N35R N36R N54R N61R N64R N68R N81R N84R N90R N91R",
        "S-Bahn": "S1 S2 S3 S4 S7 S40 S50 S60 S80",
        "S45": "S45",
    }
    # Was nicht in der Liste steht: Ersatzlinien, Züge, ältere Schreibweisen und die Wörter für Meldungen ohne Linie
    WEITERE = {
        "Straßenbahn": ("E3", "33"),
        "Badner Bahn": ("WLB",),
        "Autobus": ("26E", "41E", "71E", "U6E", "SEV U1", "250", "250A"),
        "S-Bahn": ("S-Bahn",),
        "Regionalzug": ("R40", "R81", "R"),
        "Cityjet Xpress": ("CJX5", "CJX9"),
        "REX und Fernzug": ("REX", "REX41", "RJ", "RJX", "RJ162", "IC", "ICE", "EC", "EN", "NJ", "D816", "WB", "CAT"),
        "Baustelle": ("Baustelle",),
        "sonst": ("Bahn", "U7", "U", "…"),
    }

    @classmethod
    def gruppen(cls) -> dict[str, tuple[str, ...]]:
        return {name: (*cls.AMTLICH.get(name, "").split(), *cls.WEITERE.get(name, ()))
                for name in {**cls.AMTLICH, **cls.WEITERE}}

    @classmethod
    def im_titel(cls) -> tuple[str, ...]:
        """Alle Linien, wie sie der Feed schreibt („SEVU1“), ohne die Wörter für Meldungen ohne Linie."""
        gruppen = (*cls.gruppen().values(), tuple(linien.U_BAHN))
        alle = (linie.replace(" ", "") for gruppe in gruppen for linie in gruppe)
        return tuple(linie for linie in alle if linie == linie.upper() and linie != "…")

    def test_verkehrsmittel(self):
        farben = {}
        for name, gruppe in self.gruppen().items():
            farben[name] = linien.farben(gruppe[0])
            for linie in gruppe:
                with self.subTest(name, linie=linie):
                    self.assertEqual(linien.farben(linie), farben[name])
        self.assertEqual(len(set(farben.values())), len(farben))
        self.assertEqual(farben["sonst"], linien.NEUTRAL)

    def test_u_bahn_linien_haben_eigene_farben(self):
        alle = {linien.farben(f"U{n}").flaeche for n in range(1, 7)}
        self.assertEqual(len(alle), 6)
        self.assertNotIn(linien.NEUTRAL.flaeche, alle)

    def test_schrift_auf_jeder_farbe_lesbar(self):
        # Kontrast nach WCAG, ab 3:1 für große, fette Schrift. U3 und S-Bahn liegen mit Weiß knapp darunter: So
        # sehen die Schilder in Wien aus, und die Kürzel sind auf dem TV mindestens 40 px groß.
        def helligkeit(farbe: str) -> float:
            werte = [int(farbe[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            r, g, b = (w / 12.92 if w <= 0.03928 else ((w + 0.055) / 1.055) ** 2.4 for w in werte)
            return 0.2126 * r + 0.7152 * g + 0.0722 * b
        for linie in (*linien.U_BAHN, *(gruppe[-1] for gruppe in self.gruppen().values())):
            hell, dunkel = sorted(map(helligkeit, linien.farben(linie)), reverse=True)
            with self.subTest(linie=linie):
                self.assertGreater((hell + 0.05) / (dunkel + 0.05), 2.7 if linie in ("U3", "S-Bahn") else 3)

    def test_kennzeichen(self):
        faelle = {
            (("S80",), "Wien Nord ↔ Wien Süd", "ÖBB"): ("S80",),
            # Der Feed zieht „SEV U1“ (Schienenersatzverkehr) zusammen, in der Linienzeile stört das
            (("N25", "SEVU1"), "Testplatz", "Wiener Linien"): ("N25", "SEV U1"),
            # ohne Linie im Titel
            ((), "Wien Nord ↔ Wien Süd", "ÖBB"): ("Bahn",),
            ((), "S-Bahn Stammstrecke Verspätungen", "VOR/VAO"): ("S-Bahn",),
            ((), "Verspätungen", "VOR/VAO"): ("Bahn",),
            ((), "Testgasse 67", "Stadt Wien"): ("Baustelle",),
            ((), "Haltestelle Testplatz aufgelassen", "Wiener Linien"): (),
            ((), "Test", ""): (),
        }
        for (alle, titel, name), erwartet in faelle.items():
            with self.subTest(titel=titel, quelle=name):
                self.assertEqual(linien.kennzeichen(alle, titel, name), erwartet)


class Geplant(unittest.TestCase):
    """Fällt der Feed aus, zeigen die Seiten nur noch Geplantes (Wunsch des Nutzers, 29.12.2026)."""

    @staticmethod
    def titel(feed: Feed) -> list[str]:
        return [m.titel for m in feed.meldungen]

    @staticmethod
    def nach(eintraege, **spaeter) -> Feed:
        """Was bei einem Ausfall von diesen Meldungen bleibt, so lange nach dem Stand des Feeds."""
        return geplant.nur_geplantes(quelle.feed_einlesen(feed_xml(*eintraege)), STAND + timedelta(**spaeter))

    def test_erkennen(self):
        for eintraege, erwartet in ((GEPLANTE, True), (AKTUELLE, False)):
            for m in quelle.feed_einlesen(feed_xml(*eintraege)).meldungen:
                with self.subTest(titel=m.titel, zeit=m.zeit):
                    self.assertEqual(geplant.ist_geplant(m), erwartet)
        # Ohne Zeitangabe oder ohne Zeitpunkte ist nichts bekannt: im Zweifel nicht
        self.assertFalse(geplant.ist_geplant(meldung("U6: Test", "Text. [Bis 15.03.2027]", "Wiener Linien")))
        (ohne,) = quelle.feed_einlesen(feed_xml(("7A: Test", "Ohne Angabe.", *GEPLANTE[2][2:]))).meldungen
        self.assertFalse(geplant.ist_geplant(ohne))
        (ohne_quelle,) = quelle.feed_einlesen(feed_xml((*GEPLANTE[2][:2], "", *GEPLANTE[2][3:]))).meldungen
        self.assertFalse(geplant.ist_geplant(ohne_quelle))

    def test_grenzen(self):
        # Beginn und Meldung am selben Tag mit Uhrzeit: Es zählt allein, wie lange im Voraus das Ende feststeht
        beginn = STAND.replace(hour=10, minute=0)
        def geplant_mit(gemeldet: datetime, ende: datetime | None) -> bool:
            zeitpunkte = {"gemeldet": gemeldet, "beginn": beginn, "ende": ende}
            return geplant.ist_geplant(meldung("2: Test", "Text. [Bis 15.03.2027]", "Wiener Linien", **zeitpunkte))
        for name, gemeldet, dauer, erwartet in (
            ("13 Tage", beginn, timedelta(days=13), False),
            ("fast 14 Tage", beginn, timedelta(days=14, seconds=-1), False),
            ("14 Tage", beginn, timedelta(days=14), True),
            ("am selben Tag früher gemeldet", STAND.replace(hour=0, minute=0), None, False),
            ("am Vortag gemeldet", STAND.replace(day=21, hour=23, minute=59), None, True),
        ):
            with self.subTest(name):
                self.assertEqual(geplant_mit(gemeldet, beginn + dauer if dauer else None), erwartet)

    def test_heute_gilt_nur_heute(self):
        # Eine angekündigte Demonstration bleibt bis Mitternacht (oder bis zu ihrem Ende), auch wenn der Feed ein späteres
        # Ende nennt; aus „Seit heute“ wird das Datum, wie im Feed am nächsten Tag
        demo = ("13A: Demonstration", "Umleitung. [Heute]", "Wiener Linien", "2026-12-20T08:00:00+01:00", "2026-12-22T00:00:00+01:00")
        eintraege = ((*demo, "2026-12-22T15:00:00+01:00"), ("2: Test", *demo[1:], "2026-12-23T04:00:00+01:00"),
                     ("71: Umleitung", f"Text. [Seit{NBSP}heute]", *demo[2:], ""))
        for stunden, erwartet in ((3, ["Demonstration", "Test", "Umleitung"]), (12, ["Test", "Umleitung"]), (13, ["Umleitung"])):
            with self.subTest(stunden=stunden):
                feed = self.nach(eintraege, hours=stunden)
                self.assertEqual(self.titel(feed), erwartet)
                self.assertEqual(feed.meldungen[-1].zeit, f"Seit{NBSP}22.12.")

    def test_aktuelles_entfaellt(self):
        feed = self.nach((*AKTUELLE, *GEPLANTE))
        self.assertEqual(feed, self.nach(GEPLANTE))
        self.assertEqual(len(feed.meldungen), len(GEPLANTE))

    def test_abgelaufenes_faellt_weg(self):
        for tage, erwartet in ((0, ["Testgasse", "Bahnsteigsanierung", "Bauarbeiten", "Wien Nordtest ↔ Wien Südtest"]),
                               (1, ["Testgasse", "Bahnsteigsanierung", "Wien Nordtest ↔ Wien Südtest"]),
                               (9, ["Testgasse", "Bahnsteigsanierung"]), (90, ["Testgasse"])):
            with self.subTest(tage=tage):
                self.assertEqual(self.titel(self.nach(GEPLANTE, days=tage)), erwartet)


class Ablage(unittest.TestCase):
    """Alle Seiten entstehen aus der Ablage: Sie muss den ganzen Feed unverändert wiedergeben."""

    def test_hin_und_zurueck(self):
        # Auch der Zeitraum: Über die Zeitumstellung im März hinweg sind zwei Wochen eine Stunde kürzer (im Herbst eine
        # länger). Als geplant erkannt werden sie nur, wenn beide Zeitpunkte Wiener Zeit sind.
        umstellung = ("2: Test", "Text. [Bis 03.04.2027]", "Wiener Linien", "2027-03-20T12:00:00+01:00",
                      "2027-03-20T12:00:00+01:00", "2027-04-03T12:00:00+02:00")
        feed = quelle.feed_einlesen(feed_xml(*BEISPIELE, *OHNE_LINIE, *LANGE, *AKTUELLE, *GEPLANTE, umstellung))
        zurueck = ablage.auspacken(ablage.packen(feed))
        self.assertEqual(zurueck, feed)
        self.assertTrue(geplant.ist_geplant(zurueck.meldungen[-1]))
        self.assertEqual(geplant.nur_geplantes(zurueck, STAND), geplant.nur_geplantes(feed, STAND))
        self.assertEqual(ablage.auspacken(ablage.packen(Feed(STAND, ()))), Feed(STAND, ()))

    def test_unbrauchbar(self):
        gut = json.loads(ablage.packen(quelle.feed_einlesen(feed_xml(*GEPLANTE))))
        def mit(**anders):
            return json.dumps({**gut, "meldungen": [{**gut["meldungen"][0], **anders}]})
        for name, inhalt in {"leer": "", "HTML": "<html>GEHEIM</html>", "Liste": "[]", "ohne Meldungen": '{"stand": "x"}',
                             "Stand ohne Zone": json.dumps({**gut, "stand": "2026-12-22T11:02:00"}),
                             "Titel fehlt": mit(titel=None), "Linie keine Zeichenkette": mit(linien=[6]),
                             "Ende unlesbar": mit(ende="GEHEIM"), "Beginn ohne Zone": mit(beginn="2026-12-22T11:02:00")}.items():
            with self.subTest(name), self.assertRaises(ablage.AblageFehler) as fehler:
                ablage.auspacken(inhalt)
            self.assertNotIn("GEHEIM", str(fehler.exception))


class Seite(unittest.TestCase):
    def test_was_auf_der_seite_steht(self):
        s = seite.meldungsseite(meldung(*BEISPIELE[1]), 3, 10, STAND)
        self.assertEqual(
            sichtbar(s),
            "U4 13A N31R Bahnsteigsanierung Teststation Die Züge halten nur in einer Richtung. Bis 15.03.2027 "
            "Quelle: Wiener Linien – data.wien.gv.at (CC BY 4.0), gekürzt und bearbeitet, ohne Gewähr "
            "ÖPNV-Störungen Wien & Pendler Meldung 3 von 10 Stand 22.12.2026, 11:02 Uhr")
        self.assertEqual(kacheln(s), ["U4", "13A", "N31R"])
        self.assertIn(f"background:{linien.U_BAHN['U4'].flaeche}", s)

    def test_hinweis_wenn_nur_geplantes_da_ist(self):
        normal, ausfall = (seite.meldungsseite(meldung(*BEISPIELE[1]), 3, 5, STAND, nur_geplant=g) for g in (False, True))
        self.assertIn('<div class="nummer">Meldung 3 von 5 (nur Geplantes)</div>', ausfall)
        self.assertEqual(ausfall.replace(" (nur Geplantes)", ""), normal)

    def test_zeitraum_rot_nur_wenn_heute_begonnen(self):
        faelle = {
            f"Seit{NBSP}09:32": True, f"Seit{NBSP}heute": True,
            "Seit 16.11.": False, "Heute": False, "Bis 15.03.2027": False, f"Ab{NBSP}Mi{NBSP}23.12.": False,
        }
        for zeit, rot in faelle.items():
            with self.subTest(zeit=zeit):
                klasse = "zeit heute" if rot else "zeit"
                s = seite_zu("U6: Test", f"Text. [{zeit}]")
                self.assertIn(f'<div class="{klasse}">{zeit}</div>', s)
        # Rot ist erst das Aussehen der Klasse „heute“; sie steht nach „.zeit“, sonst bliebe es grün
        self.assertRegex(s, r"(?s)\.zeit \{[^}]*background: #527A42; color: #E7E4E2;.*"
                            r"\.zeit\.heute \{ background: #EF706B; color: #282828; \}")

    def test_fehlende_teile(self):
        ohne_text = seite_zu("12: Umleitung", "[Heute]")
        self.assertNotIn('class="text"', ohne_text)
        self.assertIn('<div class="zeit">Heute</div>', ohne_text)
        self.assertNotIn('class="zeit', seite_zu("12: Umleitung", "Ohne Zeitangabe."))

    def test_ohne_linie_sagt_die_kachel_worum_es_geht(self):
        self.assertEqual([kacheln(seite_zu(*eintrag)) for eintrag in (BEISPIELE[2], *OHNE_LINIE)],
                         [["Bahn"], ["Baustelle"], ["S-Bahn"], ["N25", "SEV U1"], []])
        self.assertIn(f"background:{linien.BAUSTELLE.flaeche};color:{linien.BAUSTELLE.schrift}",
                      seite_zu(*OHNE_LINIE[0]))
        self.assertNotIn('class="linien"', seite_zu(*OHNE_LINIE[3]))   # keine leere graue Fläche

    def test_alles_wird_maskiert(self):
        boese = '<img src=x onerror="alert(1)">'
        s = seite_zu(f"U6: {boese} → {boese}", f"{boese} & Text. [{boese}]", boese)
        self.assertNotIn("<img", s)
        self.assertEqual(sichtbar(s).count(boese), 5)
        self.assertNotIn("&amp;amp;", s)

    def test_pfeile_sind_gezeichnet(self):
        # Ob die Schrift des TVs Pfeile enthält, ist nicht bekannt, und „↔“ kann als buntes Emoji erscheinen
        s = seite_zu("S80: Wien Nord ↔ Wien Süd", "Testgasse 1-3 → Testgasse 5. A→B. [Heute]")
        self.assertNotRegex(s, "[→↔]")
        self.assertEqual(s.count('<svg class="pfeil"'), 3)
        # Ein Pfeil bleibt beim Wort davor (nie am Anfang einer Zeile), und keine Station bricht um
        self.assertIn('<span class="fest">1-3 <svg class="pfeil"', s)
        self.assertRegex(s, r'<span class="fest">Wien <span class="fest">Nord <svg .*?</svg></span></span> '
                            r'<span class="fest">Wien Süd</span></h1>')

    def test_herkunft_und_lizenz(self):
        # CC BY 4.0 verlangt Quelle, Link zur Lizenz und den Hinweis auf die Bearbeitung
        for name in ("Wiener Linien", "Stadt Wien"):
            with self.subTest(name):
                s = seite_zu("13A: Test", quelle_name=name)
                self.assertIn(f"Quelle: {name} – data.wien.gv.at (CC BY 4.0), gekürzt und bearbeitet", s)
                self.assertIn(f'<link rel="license" href="{herkunft.CC_BY}">', s)
        bahn = seite_zu("S1: Test", quelle_name="ÖBB")
        self.assertIn("Quelle: © ÖBB", bahn)
        self.assertNotIn("license", bahn)
        self.assertIn("VAO-„Start“-Zugang der Verkehrsauskunft Österreich VAO GmbH",
                      seite_zu("Test", quelle_name="VOR/VAO"))
        self.assertIn("Quelle: Neue Quelle,", seite_zu("Test", quelle_name="Neue Quelle"))
        self.assertNotIn("Quelle:", seite_zu("Test", quelle_name=""))

    def test_tv_tauglich(self):
        seiten = {"Meldung": seite_zu(*BEISPIELE[2][:2]), "leer": seite.leerseite(STAND),
                  "Platzhalter": seite.platzhalter()}
        for name, s in seiten.items():
            with self.subTest(name):
                self.assertNotIn("<script", s.lower())
                # Kann Chromium 56 nicht (oder, bei align-content, nur mit mehreren Reihen)
                for verboten in ("gap:", "grid", "min(", "max(", "clamp(", "aspect-ratio", "inset:", "align-content"):
                    self.assertNotIn(verboten, s)
                # Keine Abrufe; die einzige Adresse ist der Link zur Lizenz
                self.assertNotRegex(s, r"\b(?:src|srcset)=|url\(|@import")
                self.assertNotRegex(s.replace(herkunft.CC_BY, ""), r"https?://")
                self.assertIn('<meta http-equiv="refresh" content="600">', s)
                self.assertRegex(s, r"body \{[^}]*width: 1920px; height: 1080px; overflow: hidden")
                self.assertIn(seite.MERKMAL, s)

    def test_gruene_leisten_wie_kuechendienst(self):
        s = seite_zu("U6: Test")
        self.assertRegex(s, r"\.streifen \{[^}]*height: 9px;[^}]*background: #527A42")
        self.assertRegex(s, r"\.leiste \{[^}]*height: 65px;[^}]*background: #527A42")
        self.assertIn('<svg class="logo" width="24" height="24"', s)


class Masse(unittest.TestCase):
    def test_je_mehr_linien_desto_kleiner(self):
        groessen = [masse.kachel(("13A",) * n) for n in range(1, masse.MAX_LINIEN + 1)]
        for gross, klein in zip(groessen, groessen[1:]):
            self.assertTrue(all(k <= g for k, g in zip(klein, gross)), (gross, klein))

    def test_kacheln_passen_in_die_graue_flaeche(self):
        hoehe = masse.HOEHE - masse.STREIFEN - masse.LEISTE
        rand = 2 * masse.KACHEL_ABSTAND
        for n in range(1, masse.MAX_LINIEN + 1):
            k = masse.kachel(("N91R",) * n)
            reihen = -(-n // (masse.LINKS_BREITE // (k.breite + rand)))
            with self.subTest(linien=n):
                self.assertLessEqual(reihen * (k.hoehe + rand), hoehe - 40)

    def test_wort_ist_aus_der_ferne_lesbar(self):
        # „Baustelle“ in der Kachel für eine Linie hätte nur 54 px; die für Wörter ist breiter und flacher
        linie = masse.kachel(("N91R",))
        for wort in ("Bahn", "S-Bahn", "Baustelle"):
            k = masse.kachel((wort,))
            with self.subTest(wort=wort):
                self.assertGreaterEqual(k.schrift, 72)
                self.assertTrue(k.breite > linie.breite and k.hoehe < linie.hoehe)

    def test_mehr_linien_als_platz(self):
        alle = tuple(f"{n}A" for n in range(1, 60))
        gezeigt = kacheln(seite.meldungsseite(Meldung(alle, "Test", "", "", ""), 1, 10, STAND))
        self.assertEqual(gezeigt, [*alle[:masse.MAX_LINIEN - 1], "…"])

    def test_langer_text_wird_kleiner_statt_abgeschnitten(self):
        kurz, lang = (masse.satz("Störung", "Wort " * n, mit_zeit=True, mit_linien=True).text_px for n in (10, 90))
        self.assertGreater(kurz, lang)

    def test_stationen_brechen_nicht_um(self):
        faelle = {
            "Wien Nord ↔ Wien Süd / Wien West": ("Wien Nord ↔", "Wien Süd /", "Wien West"),
            # zu lang für eine Zeile: Umbruch zwischen den Wörtern, der Pfeil bleibt beim letzten
            "Teststadt am langen Fluss ↔ Wien Süd": ("Teststadt", "am", "langen", "Fluss ↔", "Wien Süd"),
            "Umleitung zum Testplatz": ("Umleitung", "zum", "Testplatz"),
        }
        for titel, erwartet in faelle.items():
            with self.subTest(titel=titel):
                self.assertEqual(masse.stuecke(titel, 20), erwartet)


# Läuft in der Seite und nennt alles, was nicht passt
_NACHMESSEN = """() => {
  const eins = wahl => document.querySelector(wahl), kasten = e => e.getBoundingClientRect(), fehler = [];
  // Der Text selbst, nicht das Element: Ein Element kann mit zu breitem Text mitwachsen
  const text = e => { const r = document.createRange(); r.selectNodeContents(e); return kasten(r); };
  const titel = eins('.titel'), zeit = eins('.zeit');
  if (kasten(titel).top < 9 + 24) fehler.push('Titel zu weit oben');
  if (kasten(zeit).bottom > kasten(eins('.herkunft')).top) fehler.push('Inhalt überdeckt die Quellenangabe');
  for (const e of [titel, eins('.text'), zeit]) {
    if (text(e).right > 1920 - 70 + 1) fehler.push('ragt rechts hinaus: ' + e.className);
  }
  for (const e of document.querySelectorAll('.linie')) {
    const k = kasten(e), grau = kasten(eins('.linien'));
    if (text(e).width > k.width - 10) fehler.push('Kürzel breiter als die Kachel: ' + e.textContent);
    if (k.left < 0 || k.right > grau.right || k.top < grau.top || k.bottom > grau.bottom) {
      fehler.push('Kachel außerhalb: ' + e.textContent);
    }
  }
  if (Math.abs(kasten(eins('.leiste')).bottom - 1080) > 0.5) fehler.push('Leiste nicht am unteren Rand');
  return fehler;
}"""


class PasstInsBild(unittest.TestCase):
    """Zeigt lange Meldungen in echtem Chrome und misst nach (ohne Chrome übersprungen, siehe fenster_oeffnen())."""

    @classmethod
    def setUpClass(cls):
        cls.fenster = fenster_oeffnen(cls)

    def maengel(self, seite_html: str) -> list[str]:
        self.fenster.set_content(seite_html)
        return self.fenster.evaluate(_NACHMESSEN)

    def test_jede_art_und_lange_meldungen(self):
        for eintrag in (*BEISPIELE, *OHNE_LINIE, *LANGE):
            s = seite_zu(*eintrag)
            for schrift, inhalt in (("üblich", s), ("breit", mit_breiterer_schrift(s))):
                with self.subTest(titel=eintrag[0], schrift=schrift):
                    self.assertEqual(self.maengel(inhalt), [])

    def test_fussleiste_mit_hinweis(self):
        s = seite.meldungsseite(meldung(*BEISPIELE[1]), 10, 10, STAND, nur_geplant=True)
        self.fenster.set_content(mit_breiterer_schrift(s))
        kaesten = self.fenster.evaluate("""() => [...document.querySelectorAll('.leiste > div')].map(e => {
          const r = document.createRange(); r.selectNodeContents(e); const k = r.getBoundingClientRect();
          return [k.left, k.right, k.height]; })""")
        self.assertEqual(len(kaesten), 3)
        for (_, rechts, hoehe), (links, _, _) in zip(kaesten, [*kaesten[1:], (1920, 0, 0)]):
            self.assertLess(rechts, links)      # nichts überlappt oder ragt hinaus
            self.assertLess(hoehe, 45)          # eine Zeile

    def test_titel_braucht_hoechstens_drei_zeilen(self):
        for eintrag in LANGE:
            self.fenster.set_content(seite_zu(*eintrag))
            hoehe, schrift = self.fenster.evaluate(
                "() => { const t = document.querySelector('.titel'); "
                "return [t.getBoundingClientRect().height, parseFloat(getComputedStyle(t).fontSize)]; }")
            with self.subTest(titel=eintrag[0]):
                self.assertLessEqual(round(hoehe / (schrift * masse.ZEILENHOEHE_TITEL)), 3)

    def test_nachmessen_bemerkt_zu_grosse_schrift(self):
        # Gegenprobe: Mit viel größerem Text schlägt die Messung an
        s = re.sub(r'(class="text" style="font-size:)\d+', r"\g<1>120", seite_zu(*LANGE[2]))
        self.assertIn("Inhalt überdeckt die Quellenangabe", self.maengel(s))


class Ablauf(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        self.ziel = self.ordner / "stoerungen"

    def lauf(self, *argumente: str, feed: bytes | Exception | None = None, jetzt: datetime = STAND) -> tuple[int, str]:
        """main() mit nachgestelltem Feed und fester Uhr; liefert (Exit-Code, Ausgabe)."""
        laden = mock.Mock(side_effect=feed) if isinstance(feed, Exception) else lambda _: quelle.feed_einlesen(feed)
        ausgabe = io.StringIO()
        with mock.patch.object(ablauf, "neuester_feed", laden), \
             contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(ausgabe):
            code = ablauf.main(["--ziel", str(self.ziel), *argumente], jetzt=jetzt)
        return code, ausgabe.getvalue()

    def lies(self, nummer: int) -> str:
        return (self.ziel / str(nummer) / "index.html").read_text(encoding="utf-8")

    def test_je_meldung_eine_seite(self):
        code, ausgabe = self.lauf(feed=feed_xml(*zehn()))
        self.assertEqual(code, 0, ausgabe)
        dateien = {p.relative_to(self.ziel).as_posix() for p in self.ziel.rglob("*") if p.is_file()}
        self.assertEqual(dateien, {"index.html", "geplant.json", *(f"{n}/index.html" for n in range(1, 11))})
        for n in range(1, 11):
            self.assertIn(f"Meldung Nummer {n} Text {n}. Heute", sichtbar(self.lies(n)))
            self.assertIn(f"Meldung {n} von 10", sichtbar(self.lies(n)))

    def test_die_seiten_entstehen_aus_der_ablage(self):
        # Auch wenn der Feed da ist: Gezeigt wird, was die Ablage liefert, und mit ihr allein entstünde dasselbe
        self.assertEqual(self.lauf(feed=feed_xml(*AKTUELLE, *GEPLANTE))[0], 0)
        vorher = [self.lies(n) for n in range(1, 11)]
        ablauf.anzeigen((self.ziel / "geplant.json").read_text(encoding="utf-8"), self.ziel)
        self.assertEqual([self.lies(n) for n in range(1, 11)], vorher)
        anders = Feed(STAND, (meldung("U1: Aus der Ablage", "[Heute]", "Wiener Linien"),))
        with mock.patch.object(ablage, "auspacken", return_value=anders):
            self.lauf(feed=feed_xml(*zehn()))
        self.assertIn("Aus der Ablage", self.lies(1))

    def test_weniger_meldungen_beginnen_von_vorn(self):
        # Die Adressen stehen fest in der Playlist: Keine Seite bleibt leer, und keine liefert einen 404
        self.lauf(feed=feed_xml(*zehn()[:4]))
        gezeigt = [re.search(r"Meldung (\d+) von (\d+)", sichtbar(self.lies(n))).groups() for n in range(1, 11)]
        self.assertEqual(gezeigt, [(str(n), "4") for n in (1, 2, 3, 4, 1, 2, 3, 4, 1, 2)])
        self.assertEqual(self.lies(5), self.lies(1))

    def test_mehr_meldungen_als_seiten(self):
        self.lauf(feed=feed_xml(*zehn(), *BEISPIELE))
        self.assertIn("Meldung 10 von 10", sichtbar(self.lies(10)))
        self.assertFalse((self.ziel / "11").exists())

    def test_keine_meldungen(self):
        code, _ = self.lauf(feed=feed_xml())
        self.assertEqual(code, 0)
        for n in range(1, 11):
            self.assertEqual(sichtbar(self.lies(n)), "Derzeit sind keine Störungen gemeldet. "
                                                     "ÖPNV-Störungen Wien & Pendler Stand 22.12.2026, 11:02 Uhr")

    def test_uebersicht(self):
        self.lauf(feed=feed_xml(*zehn()))
        s = (self.ziel / "index.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'<li><a href="\./(\d+)/">', s), [str(n) for n in range(1, 11)])
        for link in (herkunft.CC_BY, herkunft.HINWEISE, quelle.FEED_URL):
            self.assertIn(f'href="{link}"', s)
        # Jede Quelle des Feeds ist genannt, die VAO mit dem Satz, den ihr Vertrag verlangt
        for name in ("Wiener Linien", "Stadt Wien", "© ÖBB", herkunft.angabe("VOR/VAO")):
            self.assertIn(name, html.unescape(s))

    def test_fehler_schreiben_nichts_und_nennen_keine_inhalte(self):
        faelle = {
            "Abruf": (quelle.AbrufFehler("Störungs-Feed an keiner Adresse verwendbar."), 2),
            "Daten": (b"<html>GEHEIM", 3),
            "unerwartet": (RuntimeError("GEHEIM"), 3),
        }
        for name, (feed, erwartet) in faelle.items():
            with self.subTest(name):
                code, ausgabe = self.lauf(feed=feed)
                self.assertEqual(code, erwartet)
                self.assertFalse(self.ziel.exists())
                self.assertRegex(ausgabe, r"\AFehler: [^\n]+\n\Z")
                self.assertNotIn("GEHEIM", ausgabe)

    def test_scheitert_eine_seite_bleibt_nichts_halb_fertig(self):
        echt = seite.meldungsseite
        with mock.patch.object(seite, "meldungsseite", side_effect=lambda m, n, *a: echt(m, n, *a) if n < 7 else 1 / 0):
            code, ausgabe = self.lauf(feed=feed_xml(*zehn()))
        self.assertEqual(code, 3)
        self.assertEqual(ausgabe, "Fehler: Störungsseiten konnten nicht erstellt werden (ZeroDivisionError)\n")
        self.assertFalse(self.ziel.exists())

    def test_platzhalter_nur_fuer_fehlende_seiten(self):
        (self.ziel / "2").mkdir(parents=True)
        (self.ziel / "2" / "index.html").write_text("bleibt", encoding="utf-8")
        code, ausgabe = self.lauf("--platzhalter")
        self.assertEqual(code, 0)
        self.assertEqual(self.lies(2), "bleibt")
        self.assertIn("derzeit nicht verfügbar", self.lies(1))
        self.assertTrue((self.ziel / "index.html").exists())
        self.assertIn("::warning::Störungen: noch keine Seite veröffentlicht – Platzhalter für 9 Seiten.", ausgabe)
        self.assertNotIn("::warning::", self.lauf("--platzhalter")[1])   # jetzt fehlt keine mehr

    def ausfall(self, *eintraege, jetzt: datetime = STAND) -> tuple[int, str]:
        """Ein guter Lauf mit diesen Meldungen, danach einer ohne Feed."""
        self.assertEqual(self.lauf(feed=feed_xml(*eintraege))[0], 0)
        return self.lauf("--aus-ablage", feed=AssertionError("kein Abruf erwartet"), jetzt=jetzt)

    def test_ausfall_zeigt_nur_geplantes(self):
        code, ausgabe = self.ausfall(*AKTUELLE, *GEPLANTE)
        self.assertEqual((code, ausgabe), (0, "Störungsseiten aus 4 geplanten Meldungen erstellt (Stand des Feeds 22.12.2026 11:02).\n"))
        for n in range(1, 11):
            platz = (n - 1) % 4
            self.assertIn(GEPLANTE[platz][0].split(": ")[-1].split(" ↔")[0], sichtbar(self.lies(n)))
            self.assertIn(f"Meldung {platz + 1} von 4 (nur Geplantes) Stand 22.12.2026, 11:02 Uhr", sichtbar(self.lies(n)))
        # Die Ablage bleibt für den nächsten Lauf, wie sie war
        self.assertEqual((self.ziel / "geplant.json").read_text(encoding="utf-8"),
                         ablage.packen(quelle.feed_einlesen(feed_xml(*AKTUELLE, *GEPLANTE))))

    def test_ausfall_ohne_geplantes(self):
        # „Keine Störungen gemeldet“ wäre falsch: Ohne den Feed weiß das niemand
        for eintraege, jetzt in ((AKTUELLE, STAND), ((GEPLANTE[2],), STAND + timedelta(days=5))):
            code, _ = self.ausfall(*eintraege, jetzt=jetzt)
            self.assertEqual(code, 0)
            self.assertEqual({self.lies(n) for n in range(1, 11)}, {seite.platzhalter()})

    def test_ausfall_mit_unbrauchbarer_ablage_aendert_nichts(self):
        self.ziel.mkdir()
        for inhalt in (None, "<html>GEHEIM</html>"):
            if inhalt:
                (self.ziel / "geplant.json").write_text(inhalt, encoding="utf-8")
            code, ausgabe = self.lauf("--aus-ablage")
            self.assertEqual(code, 3)
            self.assertRegex(ausgabe, r"\AFehler: Störungsseiten konnten nicht erstellt werden \((FileNotFoundError|AblageFehler)\)\n\Z")
            self.assertFalse((self.ziel / "1").exists())

    def test_liste(self):
        self.assertEqual(self.lauf("--liste"), (0, "".join(f"{n}\n" for n in range(1, 11))))

    def test_datei_statt_netz(self):
        datei = self.ordner / "feed.xml"
        datei.write_bytes(feed_xml(*BEISPIELE))
        # Auch ein alter Feed erscheint ganz: Hier geht es nur ums Ansehen
        code, ausgabe = self.lauf("--datei", str(datei), feed=AssertionError("kein Abruf erwartet"),
                                  jetzt=STAND + timedelta(days=30))
        self.assertEqual(code, 0)
        self.assertEqual(ausgabe, "Fertig! 10 Störungsseiten aus 4 Meldungen erstellt (Stand des Feeds 22.12.2026 11:02).\n")
        self.assertIn("Rettungseinsatz", self.lies(1))
        self.assertIn("Meldung 1 von 4 Stand", sichtbar(self.lies(1)))

    def test_stillstehender_feed_zeigt_nur_geplantes(self):
        # Er ist erreichbar, wird aber nicht mehr erneuert: Störungen von damals sind wahrscheinlich vorbei, und am nächsten
        # Tag stimmte „Heute“ nicht mehr
        xml = feed_xml(*AKTUELLE, *GEPLANTE)
        stand = quelle.feed_einlesen(xml).stand
        for alter, stunden, geplante in ((timedelta(hours=3), 3, 4), (timedelta(hours=29), 29, 3)):
            with self.subTest(alter=alter):
                code, ausgabe = self.lauf(feed=xml, jetzt=(stand + alter).astimezone(timezone.utc))
                self.assertEqual(code, 0)
                self.assertEqual(ausgabe, f"::warning::Störungen: Der Feed ist seit {stunden} Stunden nicht mehr aktualisiert "
                                          "worden – Seiten zeigen nur geplante Meldungen.\n"
                                          f"Fertig! 10 Störungsseiten aus {geplante} geplanten Meldungen erstellt "
                                          "(Stand des Feeds 22.12.2026 11:02).\n")
                for n in range(1, 11):
                    platz = (n - 1) % geplante + 1
                    self.assertIn(f"Meldung {platz} von {geplante} (nur Geplantes) Stand 22.12.2026, 11:02 Uhr",
                                  sichtbar(self.lies(n)))
                    self.assertNotRegex(self.lies(n), "Polizeieinsatz|Falschparker")
                # Die Ablage bleibt vollständig: Was davon noch gilt, entscheidet jeder Lauf neu
                self.assertEqual((self.ziel / "geplant.json").read_text(encoding="utf-8"),
                                 ablage.packen(quelle.feed_einlesen(xml)))

    def test_feed_knapp_unter_der_grenze_erscheint_ganz(self):
        xml = feed_xml(*AKTUELLE, *GEPLANTE)
        jetzt = quelle.feed_einlesen(xml).stand + timedelta(hours=3, seconds=-1)
        code, ausgabe = self.lauf(feed=xml, jetzt=jetzt)
        self.assertEqual((code, ausgabe.count("::warning::")), (0, 0))
        self.assertIn("Polizeieinsatz", self.lies(1))
        self.assertIn("Meldung 1 von 10 Stand", sichtbar(self.lies(1)))


class Aufbau(unittest.TestCase):
    """Ein Modul je Aufgabe; Abhängigkeiten nur in eine Richtung (siehe stoerungen/__init__.py)."""

    PAKET = WORKFLOWS / "stoerungen"

    # Modul -> Module des Pakets, die es benutzen darf
    ERLAUBT = {
        "meldung": set(),
        "linien": set(),
        "herkunft": set(),
        "masse": set(),
        "quelle": {"meldung"},
        "ablage": {"meldung", "herkunft"},
        "geplant": {"meldung"},
        "seite": {"meldung", "linien", "herkunft", "masse"},
        "ablauf": {"meldung", "quelle", "ablage", "geplant", "seite"},
    }

    def test_jedes_modul_ist_erfasst(self):
        self.assertEqual({p.stem for p in self.PAKET.glob("*.py")} - {"__init__"}, set(self.ERLAUBT))

    def test_abhaengigkeiten_laufen_nur_in_eine_richtung(self):
        for name, erlaubt in self.ERLAUBT.items():
            benutzt = set()
            for knoten in ast.walk(ast.parse((self.PAKET / f"{name}.py").read_text(encoding="utf-8"))):
                if isinstance(knoten, ast.ImportFrom) and knoten.level == 1:
                    benutzt.update([knoten.module] if knoten.module else [alias.name for alias in knoten.names])
            self.assertLessEqual(benutzt, erlaubt, f"{name}.py benutzt {sorted(benutzt - erlaubt)}")


if __name__ == "__main__":
    unittest.main()
