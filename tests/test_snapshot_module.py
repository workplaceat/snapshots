#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die einzelnen Module des Render-Skripts (.github/workflows/snapshot/) – ohne Browser.

Jedes Modul hat eine Aufgabe und lässt sich für sich prüfen: mit einfachen Ersatz-Objekten statt einer
echten Seite. Das Zusammenspiel mit Chrome prüft tests/test_erstelle_snapshot.py.

Ausführen (aus dem Repo-Wurzelverzeichnis):
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import ast
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))   # die Hilfsmodule liegen neben den Tests
from hilfen import KENNUNGEN, WORKFLOW, WORKFLOWS

sys.path.insert(0, str(WORKFLOWS))
from snapshot import (  # noqa: E402
    ablauf, abschottung, adresse, aufnahme, ausgabe, browser, einstellungen, kurzcode, pruefungen, waechter,
)
from snapshot.kurzcode import Fehlschlag  # noqa: E402
from snapshot.netz import Netz  # noqa: E402

PAKET = WORKFLOWS / "snapshot"


_STUMM = -1   # Dateinummer, auf die das Modul ausgabe während dieser Tests schreibt (siehe setUpModule)


def setUpModule():
    """
    Kein Modultest schreibt ins echte Log: Was nicht über aufgefangen() gelesen wird, geht ins Leere.
    Im Testlauf auf GitHub wäre eine Zeile „::add-mask::…“ sonst ein echtes Kommando an den Runner – die
    Beispielwerte der Tests stünden im öffentlichen Protokoll (es sähe nach einer misslungenen Maskierung
    aus) und würden dort von da an maskiert, auch in den Fehlertexten anderer Tests.
    """
    global _STUMM
    _STUMM = os.open(os.devnull, os.O_WRONLY)
    ausgabe.kanal_setzen(_STUMM)


def tearDownModule():
    ausgabe.kanal_setzen(1)
    os.close(_STUMM)


def aufgefangen(aktion) -> str:
    """Führt aktion() aus und liefert, was dabei über ausgabe.sag()/melde() ins Log geschrieben wurde."""
    lesen, schreiben = os.pipe()
    vorher = ausgabe._kanal
    ausgabe.kanal_setzen(schreiben)
    try:
        aktion()
    finally:
        ausgabe.kanal_setzen(vorher)
        os.close(schreiben)
    with os.fdopen(lesen, "rb") as strom:
        return strom.read().decode("utf-8")


class GeheimeWerteZuruecksetzen(unittest.TestCase):
    """Die Liste der geheimen Werte ist ein Zustand des Moduls ausgabe; jeder Test bekommt sie leer."""

    def setUp(self):
        self._vorher = list(ausgabe._GEHEIM)
        ausgabe._GEHEIM.clear()
        self.addCleanup(lambda: ausgabe._GEHEIM.__setitem__(slice(None), self._vorher))


class Aufbau(unittest.TestCase):
    """Der modulare Aufbau selbst: Abhängigkeiten nur in eine Richtung, Playwright erst nach dem Abschotten."""

    # Modul -> Module des Pakets, die es benutzen darf
    ERLAUBT = {
        "einstellungen": set(),
        "kurzcode": set(),
        "ausgabe": set(),
        "abschottung": {"ausgabe"},
        "adresse": {"ausgabe"},
        "waechter": {"einstellungen", "kurzcode"},
        "pruefungen": {"einstellungen", "kurzcode", "waechter"},
        "netz": {"einstellungen", "kurzcode"},
        "aufnahme": {"einstellungen", "kurzcode", "netz", "pruefungen", "waechter"},
        "browser": {"ausgabe", "einstellungen", "kurzcode", "waechter"},
        "ablauf": {"abschottung", "adresse", "aufnahme", "ausgabe", "browser", "einstellungen", "kurzcode"},
    }

    @staticmethod
    def baum(name: str) -> ast.Module:
        return ast.parse((PAKET / f"{name}.py").read_text(encoding="utf-8"))

    def test_jedes_modul_ist_erfasst(self):
        vorhanden = {p.stem for p in PAKET.glob("*.py")} - {"__init__"}
        self.assertEqual(vorhanden, set(self.ERLAUBT))

    def test_abhaengigkeiten_laufen_nur_in_eine_richtung(self):
        for name, erlaubt in self.ERLAUBT.items():
            benutzt = set()
            for knoten in ast.walk(self.baum(name)):
                if isinstance(knoten, ast.ImportFrom) and knoten.level == 1:
                    benutzt.add(knoten.module or "")
                    if knoten.module is None:   # from . import x
                        benutzt.discard("")
                        benutzt.update(alias.name for alias in knoten.names)
            self.assertLessEqual(benutzt, erlaubt, f"{name}.py benutzt {sorted(benutzt - erlaubt)}")

    def test_playwright_wird_erst_nach_dem_abschotten_geladen(self):
        # Schon beim Laden kann Playwright Ausgaben erzeugen (Diagnose-Schalter). Deshalb lädt es kein Modul
        # von sich aus; nur ablauf.ausfuehren() tut es, und erst nach kanaele_abschotten().
        for name in self.ERLAUBT:
            for knoten in self.baum(name).body:
                namen = []
                if isinstance(knoten, ast.Import):
                    namen = [alias.name for alias in knoten.names]
                elif isinstance(knoten, ast.ImportFrom) and knoten.level == 0:
                    namen = [knoten.module or ""]
                self.assertFalse([n for n in namen if n.split(".")[0] == "playwright"], f"{name}.py lädt Playwright")
        funktion = next(k for k in self.baum("ablauf").body if isinstance(k, ast.FunctionDef) and k.name == "ausfuehren")
        zeile_import = min(k.lineno for k in ast.walk(funktion)
                           if isinstance(k, ast.ImportFrom) and (k.module or "").startswith("playwright"))
        zeilen_abschotten = [k.lineno for k in ast.walk(funktion)
                             if isinstance(k, ast.Call) and getattr(k.func, "id", "") in ("kanaele_abschotten", "umgebung_bereinigen")]
        self.assertEqual(len(zeilen_abschotten), 2)
        self.assertLess(max(zeilen_abschotten), zeile_import)


class Adresse(GeheimeWerteZuruecksetzen):
    def test_gueltige_adresse(self):
        self.assertEqual(adresse.adresse_pruefen("  https://Intern.Beispiel.invalid/GEHEIM/x \n"),
                         ("https://Intern.Beispiel.invalid/GEHEIM/x", "intern.beispiel.invalid"))
        self.assertEqual(adresse.adresse_pruefen("https://xn--bcher-kva.invalid:8443/x")[1], "xn--bcher-kva.invalid")

    def test_http_nur_fuer_den_eigenen_rechner(self):
        self.assertIsNotNone(adresse.adresse_pruefen("http://127.0.0.1:8080/GEHEIM/x"))
        self.assertIsNotNone(adresse.adresse_pruefen("http://localhost/GEHEIM/x"))
        self.assertIsNone(adresse.adresse_pruefen("http://beispiel.invalid/GEHEIM/x"))

    def test_unbrauchbare_adressen(self):
        for wert in ("", "   ", "beispiel.invalid/x", "ftp://beispiel.invalid/x", "https:///x", "https://a b.invalid/x",
                     "https://beispiel.invalid:abc/x", "https://beispiel.invalid/zwei teile",
                     "https://bücher.invalid/x", "javascript:alert(1)", "file:///etc/passwd"):
            with self.subTest(wert=wert):
                self.assertIsNone(adresse.adresse_pruefen(wert))

    def test_alles_ableitbare_wird_verborgen(self):
        roh = "https://Intern.Beispiel.invalid:8443/GEHEIM/seite-1/"
        adresse.adresse_verbergen(roh)
        text = aufgefangen(lambda: ausgabe.sag(
            f"a {roh} b https://Intern.Beispiel.invalid:8443/GEHEIM/seite-1 c Intern.Beispiel.invalid:8443 "
            f"d intern.beispiel.invalid e Intern.Beispiel.invalid f"))
        for verboten in ("Beispiel", "beispiel", "GEHEIM", "8443", "://"):
            self.assertNotIn(verboten, text)
        self.assertTrue(text.startswith("a ") and text.endswith(" f\n"), text)

    def test_zugangsdaten_in_der_adresse_werden_verborgen(self):
        adresse.adresse_verbergen("https://benutzer:kennwort-1@beispiel.invalid/GEHEIM")
        text = aufgefangen(lambda: ausgabe.sag("a benutzer b kennwort-1 c benutzer:kennwort-1@beispiel.invalid d"))
        self.assertEqual(text, "a ‹verborgen› b ‹verborgen› c ‹verborgen› d\n")

    def test_secret_mit_zeilenumbruch_am_ende(self):
        # Einen Wert mit Umbruch nimmt der Runner nicht an. Aufgerufen wird die bereinigte Adresse, also muss sie angemeldet sein.
        rein = "https://beispiel.invalid/GEHEIM/seite-1/"
        for ende in ("\n", "\r\n"):
            with self.subTest(ende=ende), mock.patch.object(ausgabe, "IN_ACTIONS", True):
                ausgabe._GEHEIM.clear()
                self.assertEqual(adresse.adresse_pruefen(rein + ende), (rein, "beispiel.invalid"))
                zeilen = aufgefangen(lambda: adresse.adresse_verbergen(rein + ende)).splitlines()
                self.assertIn(f"::add-mask::{rein}", zeilen)
                self.assertEqual([z for z in zeilen if not z.startswith("::add-mask::") or "%0" in z], [])

    def test_ungueltige_adresse_wird_trotzdem_verborgen(self):
        for roh in ("GEHEIM-ohne-schema.invalid/seite", "https://GEHEIM.invalid:abc/seite", "https://[kaputt/GEHEIM"):
            with self.subTest(roh=roh):
                adresse.adresse_verbergen(roh)
                self.assertEqual(aufgefangen(lambda: ausgabe.sag(f"Wert: {roh}")), "Wert: ‹verborgen›\n")

    def test_eigener_rechner_wird_nicht_als_wort_verborgen(self):
        # Sonst würde in jeder Meldung „localhost“ ersetzt; verborgen wird die Adresse als Ganzes
        adresse.adresse_verbergen("http://localhost:1234/GEHEIM/x")
        text = aufgefangen(lambda: ausgabe.sag("localhost bleibt, http://localhost:1234/GEHEIM/x nicht, localhost:1234 nicht"))
        self.assertEqual(text, "localhost bleibt, ‹verborgen› nicht, ‹verborgen› nicht\n")


class Ausgabe(GeheimeWerteZuruecksetzen):
    def test_adressen_werden_immer_ersetzt(self):
        text = aufgefangen(lambda: ausgabe.sag("Fehler bei https://unbekannt.invalid/GEHEIM?x=1 und ws://a.invalid/b."))
        self.assertEqual(text, "Fehler bei ‹adresse› und ‹adresse›\n")

    def test_zeilenumbrueche_werden_entfernt(self):
        # Sonst könnte ein Text eine eigene Zeile beginnen – und damit ein Workflow-Kommando
        text = aufgefangen(lambda: ausgabe.sag("eins\n::warning::zwei\r\ndrei"))
        self.assertEqual(text, "eins ::warning::zwei  drei\n")

    def test_melde_schreibt_ein_workflow_kommando(self):
        self.assertEqual(aufgefangen(lambda: ausgabe.melde("notice", "Hinweis")), "::notice::Hinweis\n")

    def test_kurze_werte_werden_nicht_angemeldet(self):
        ausgabe.verbergen("abc")     # zu kurz: würde in jeder Meldung Wortteile ersetzen
        ausgabe.verbergen(None)
        ausgabe.verbergen("")
        self.assertEqual(ausgabe._GEHEIM, [])

    def test_laengere_werte_zuerst(self):
        ausgabe.verbergen("geheim")
        ausgabe.verbergen("geheim-und-mehr")
        self.assertEqual(aufgefangen(lambda: ausgabe.sag("x geheim-und-mehr y geheim z")), "x ‹verborgen› y ‹verborgen› z\n")

    def test_auf_github_wird_der_wert_beim_runner_angemeldet(self):
        with mock.patch.object(ausgabe, "IN_ACTIONS", True):
            text = aufgefangen(lambda: (ausgabe.verbergen("wert-mit-100%"), ausgabe.verbergen("wert-mit-100%"),
                                        ausgabe.verbergen("mit leerzeichen")))
        # einmal je Wert; Werte mit Leerzeichen kann der Runner nicht maskieren, sag() ersetzt sie trotzdem
        self.assertEqual(text, "::add-mask::wert-mit-100%25\n")
        self.assertEqual(aufgefangen(lambda: ausgabe.sag("a mit leerzeichen b")), "a ‹verborgen› b\n")

    def test_modultests_schreiben_nicht_ins_echte_log(self):
        # siehe setUpModule(): Auf GitHub liest der Runner stdout und stderr des Testlaufs mit
        aufgefangen(lambda: None)   # auch nach dem Auffangen geht nichts ins echte Log
        with mock.patch.object(ausgabe, "IN_ACTIONS", True), mock.patch.object(os, "write", wraps=os.write) as schreibt:
            ausgabe.verbergen("ein-beispielwert")
            ausgabe.melde("warning", "nur ein Test")
        self.assertEqual({aufruf.args[0] for aufruf in schreibt.call_args_list}, {_STUMM})
        self.assertNotIn(_STUMM, (-1, 0, 1, 2))


class Kurzcode(unittest.TestCase):
    def test_netzcode_nimmt_nur_den_code(self):
        text = "Page.goto: net::ERR_CONNECTION_REFUSED at https://beispiel.invalid/GEHEIM\nCall log: ..."
        self.assertEqual(kurzcode.netzcode(text), "ERR_CONNECTION_REFUSED")
        self.assertEqual(kurzcode.netzcode("net::ERR_FAILED"), "ERR_FAILED")   # so meldet Chrome eine Anfrage
        self.assertIsNone(kurzcode.netzcode("Timeout 30000ms exceeded at https://beispiel.invalid/GEHEIM"))
        self.assertIsNone(kurzcode.netzcode("net::err_klein"))
        self.assertIsNone(kurzcode.netzcode(None))
        self.assertIsNone(kurzcode.netzcode(b"net::ERR_FAILED"))

    def test_netzcode_liest_nichts_aus_der_adresse(self):
        # Der Code steht am Anfang der Meldung, die Adresse der Seite weiter hinten. Sähe ein Stück der
        # Adresse wie ein Code aus, stünde es sonst im Kurzcode – und damit im öffentlichen Log.
        for text in (
            'Page.goto: Timeout 30000ms exceeded.\nCall log:\n  - navigating to '
            '"https://beispiel.invalid/GEHEIM/net::ERR_AUS_DER_ADRESSE/x", waiting until "load"\n',
            'Page.goto: Download is starting\nCall log:\n  - navigating to '
            '"https://beispiel.invalid/GEHEIM/x?y=net::ERR_AUS_DER_ADRESSE", waiting until "load"\n',
            "Page.goto: Navigation to https://beispiel.invalid/net::ERR_AUS_DER_ADRESSE interrupted",
            "Fehler bei https://beispiel.invalid/?x=net::ERR_AUS_DER_ADRESSE",
            " net::ERR_NICHT_AM_ANFANG",
            "https://beispiel.invalid/GEHEIM: net::ERR_NACH_EINER_ADRESSE",
        ):
            with self.subTest(text=text):
                self.assertIsNone(kurzcode.netzcode(text))
        # Der echte Code vorn zählt, auch wenn die Adresse dahinter wie ein zweiter aussieht
        text = "Page.goto: net::ERR_ABORTED at https://beispiel.invalid/net::ERR_AUS_DER_ADRESSE"
        self.assertEqual(kurzcode.netzcode(text), "ERR_ABORTED")

    def test_typname_ist_nur_der_typ(self):
        self.assertEqual(kurzcode.typname(ValueError("https://beispiel.invalid/GEHEIM")), "ValueError")
        sonderbar = type("Aus https://x.invalid/GEHEIM!", (Exception,), {})
        self.assertEqual(kurzcode.typname(sonderbar()), "AushttpsxinvalidGEHEIM")

    def test_fehlschlag(self):
        f = Fehlschlag("bot_schutz", wiederholen=False)
        self.assertEqual((f.grund, f.wiederholen), ("bot_schutz", False))
        self.assertTrue(Fehlschlag("inhalt_fehlt").wiederholen)


class _Anfrage:
    def __init__(self, url: str, art: str = "image", failure: str | None = None):
        self.url, self.resource_type, self.failure = url, art, failure


class _Antwort:
    def __init__(self, anfrage: _Anfrage, status: int = 200, kopf: dict | None = None):
        self.request, self.status, self.headers = anfrage, status, kopf or {}


class NetzTest(unittest.TestCase):
    EIGEN = "https://beispiel.invalid/GEHEIM"

    def setUp(self):
        self.netz = Netz("beispiel.invalid")

    def ruhe_abwarten(self) -> None:
        self.netz.letzte_aktivitaet -= einstellungen.NETZ_RUHE_S + 0.1

    def test_ruhig_erst_nach_der_ruhezeit(self):
        self.assertFalse(self.netz.ruhig())          # eben erst angelegt
        self.ruhe_abwarten()
        self.assertTrue(self.netz.ruhig())

    def test_offene_anfrage_ist_nie_ruhig(self):
        foto = _Anfrage(f"{self.EIGEN}/foto.png")
        self.netz.anfrage(foto)
        self.ruhe_abwarten()
        self.assertFalse(self.netz.ruhig(), "das Foto ist noch unterwegs")
        self.netz.beendet(foto)
        self.assertFalse(self.netz.ruhig(), "eben erst angekommen")
        self.ruhe_abwarten()
        self.assertTrue(self.netz.ruhig())
        self.assertEqual(self.netz.ereignisse, 2)

    def test_unwichtige_anfragen_zaehlen_nicht(self):
        self.ruhe_abwarten()
        for anfrage in (_Anfrage(f"{self.EIGEN}/film.mp4", "media"), _Anfrage(f"{self.EIGEN}/zaehler", "ping"),
                        _Anfrage(f"{self.EIGEN}/favicon.ico", "other"), _Anfrage("data:image/png;base64,AAAA"),
                        _Anfrage("blob:https://beispiel.invalid/1")):
            self.netz.anfrage(anfrage)
            self.netz.beendet(anfrage)
            self.netz.gescheitert(anfrage)
        self.assertTrue(self.netz.ruhig())
        self.assertEqual(self.netz.ereignisse, 0)
        self.netz.pruefen()

    def test_gescheiterte_anfrage_nennt_art_grund_und_ort(self):
        faelle = [
            (_Anfrage(f"{self.EIGEN}/foto.png", "image", "net::ERR_CONNECTION_RESET"), "ressource_image_ERR_CONNECTION_RESET_eigen"),
            (_Anfrage("https://anderswo.invalid/schrift.woff2", "font", "net::ERR_FAILED"), "ressource_font_ERR_FAILED_fremd"),
            (_Anfrage(f"{self.EIGEN}/daten", "fetch", None), "ressource_fetch_abgebrochen_eigen"),
            (_Anfrage(f"{self.EIGEN}/daten", "xhr", "irgendein Text mit https://beispiel.invalid/GEHEIM"), "ressource_xhr_abgebrochen_eigen"),
        ]
        for anfrage, erwartet in faelle:
            with self.subTest(erwartet=erwartet):
                netz = Netz("beispiel.invalid")
                netz.anfrage(anfrage)
                netz.gescheitert(anfrage)
                self.assertEqual(netz.offen, set())
                with self.assertRaises(Fehlschlag) as fehler:
                    netz.pruefen()
                self.assertEqual(fehler.exception.grund, erwartet)
                self.assertTrue(fehler.exception.wiederholen)

    def test_fehlerstatus_nennt_art_status_und_ort(self):
        for url, art, status, erwartet in (
            (f"{self.EIGEN}/foto.png", "image", 404, "ressource_image_404_eigen"),
            ("https://anderswo.invalid/daten", "fetch", 500, "ressource_fetch_500_fremd"),
        ):
            with self.subTest(erwartet=erwartet):
                netz = Netz("beispiel.invalid")
                netz.antwort(_Antwort(_Anfrage(url, art), status))
                with self.assertRaises(Fehlschlag) as fehler:
                    netz.pruefen()
                self.assertEqual(fehler.exception.grund, erwartet)

    def test_kopfzeilen_allein_machen_eine_antwort_nicht_zum_fehlschlag(self):
        # Bewusst so (siehe „Bekannte Grenzen“ in CLAUDE.md): Eine Prüfung allein an den Kopfzeilen beanstandete
        # auch, was die Seite gar nicht stört. Chrome erkennt ein Rasterbild (PNG, JPEG) am Inhalt, auch wenn der
        # Server es als Text beschriftet; ein verborgener Platzhalter wie <img src="#"> fragt die Adresse der Seite selbst als Bild
        # an und bekommt die Seite (Status 200, text/html); ein Zählpixel darf leer sein.
        foto = f"{self.EIGEN}/foto.png"
        for anfrage, status, kopf in (
            (_Anfrage(foto), 200, {"content-type": "image/png", "content-length": "51234"}),
            (_Anfrage(foto), 200, {}),
            (_Anfrage(foto), 200, {"content-type": "text/plain"}),                 # echtes Bild, falsch beschriftet
            (_Anfrage(self.EIGEN), 200, {"content-type": "text/html; charset=utf-8"}),             # Platzhalter
            (_Anfrage(f"{self.EIGEN}/zaehler.gif"), 200, {"content-type": "image/gif", "content-length": "0"}),
            (_Anfrage(foto), 302, {"content-type": "text/plain", "content-length": "0"}),   # Umleitung zum Bild
            (_Anfrage(foto), 204, {}),
        ):
            with self.subTest(status=status, kopf=kopf):
                netz = Netz("beispiel.invalid")
                netz.antwort(_Antwort(anfrage, status, kopf))
                netz.pruefen()

    def test_fehlerstatus_unwichtiger_anfragen_ist_kein_problem(self):
        self.netz.antwort(_Antwort(_Anfrage(f"{self.EIGEN}/zaehler", "ping"), 500))
        self.netz.antwort(_Antwort(_Anfrage(f"{self.EIGEN}/foto.png", "image"), 304))
        self.netz.pruefen()

    def test_bot_abfrage_auf_einen_datenabruf(self):
        self.netz.antwort(_Antwort(_Anfrage(f"{self.EIGEN}/daten", "fetch"), 403, {"cf-mitigated": "challenge"}))
        with self.assertRaises(Fehlschlag) as fehler:
            self.netz.pruefen()
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("bot_schutz", False))

    def test_bot_abfrage_eines_fremden_rechners_ist_keine_der_seite(self):
        self.netz.antwort(_Antwort(_Anfrage("https://anderswo.invalid/daten", "fetch"), 403, {"cf-mitigated": "challenge"}))
        with self.assertRaises(Fehlschlag) as fehler:
            self.netz.pruefen()
        self.assertEqual(fehler.exception.grund, "ressource_fetch_403_fremd")

    def test_empfaenger_stoeren_das_rendern_nie(self):
        for kaputt in (None, object(), _Antwort(None)):      # nichts davon hat die erwarteten Eigenschaften
            self.netz.anfrage(kaputt)
            self.netz.beendet(kaputt)
            self.netz.gescheitert(kaputt)
            self.netz.antwort(kaputt)
        self.netz.pruefen()

    def test_beobachten_meldet_alle_vier_ereignisse_an(self):
        seite = mock.Mock()
        self.netz.beobachten(seite)
        self.assertEqual(
            {aufruf.args[0]: aufruf.args[1] for aufruf in seite.on.call_args_list},
            {"request": self.netz.anfrage, "requestfinished": self.netz.beendet,
             "requestfailed": self.netz.gescheitert, "response": self.netz.antwort})


class RuhigesBild(unittest.TestCase):
    """Die Kontrollaufnahme – mit vorgegebenen „Aufnahmen“ statt einer Seite."""

    def lauf(self, bilder: list[bytes], bewegung_bei: tuple[int, ...] = ()) -> tuple[bytes, int, bool, int]:
        """bewegung_bei: Nummern der Aufnahmen (ab 1), während derer eine Anfrage beginnt und endet."""
        netz = Netz("beispiel.invalid")
        zaehler = {"aufnahmen": 0, "abgewartet": 0}

        def aufnehmen() -> bytes:
            zaehler["aufnahmen"] += 1
            if zaehler["aufnahmen"] in bewegung_bei:
                foto = _Anfrage("https://beispiel.invalid/GEHEIM/foto.png")
                netz.anfrage(foto)
                netz.beendet(foto)
            return bilder[min(zaehler["aufnahmen"], len(bilder)) - 1]

        def abwarten() -> None:
            zaehler["abgewartet"] += 1

        bild, aufnahmen, ruhig = aufnahme.ruhiges_bild(aufnehmen, abwarten, netz)
        self.assertEqual(aufnahmen, zaehler["aufnahmen"])
        self.assertEqual(zaehler["abgewartet"], aufnahmen - 1, "vor jeder Kontrollaufnahme wird abgewartet")
        return bild, aufnahmen, ruhig, zaehler["aufnahmen"]

    def test_zwei_gleiche_aufnahmen_genuegen(self):
        self.assertEqual(self.lauf([b"A", b"A"])[:3], (b"A", 2, True))

    def test_nachkommendes_foto_wird_bemerkt(self):
        # Erst ohne Foto, dann mit: Es zählt das Bild, das zweimal hintereinander gleich ist
        self.assertEqual(self.lauf([b"ohne", b"mit", b"mit"])[:3], (b"mit", 3, True))

    def test_dauerhaft_bewegte_seite(self):
        bilder = [bytes([i]) for i in range(20)]
        bild, aufnahmen, ruhig, _ = self.lauf(bilder)
        self.assertEqual((aufnahmen, ruhig), (einstellungen.MAX_AUFNAHMEN, False))
        self.assertEqual(bild, bilder[einstellungen.MAX_AUFNAHMEN - 1], "es zählt die letzte Aufnahme")

    def test_anfrage_waehrend_der_kontrollaufnahme(self):
        # Zwei gleiche Bilder, aber währenddessen hat die Seite etwas geladen: Das Bild kann sich gleich
        # noch ändern. Es zählt erst das nächste Paar, vor dessen erster Aufnahme alles ruhig war (3 und 4).
        self.assertEqual(self.lauf([b"A", b"A", b"A", b"A"], bewegung_bei=(2,))[:3], (b"A", 4, True))

    def test_anfrage_zwischen_den_aufnahmen(self):
        # Beginnt und endet eine Anfrage in der Wartezeit, gilt das Paar ebenfalls nicht als ruhig
        netz = Netz("beispiel.invalid")
        aufnahmen = []

        def abwarten() -> None:
            if len(aufnahmen) == 1:
                foto = _Anfrage("https://beispiel.invalid/GEHEIM/foto.png")
                netz.anfrage(foto)
                netz.beendet(foto)

        self.assertEqual(aufnahme.ruhiges_bild(lambda: aufnahmen.append(1) or b"A", abwarten, netz), (b"A", 3, True))

    def test_anfrage_waehrend_der_ersten_aufnahme(self):
        self.assertEqual(self.lauf([b"A", b"A", b"A"], bewegung_bei=(1,))[:3], (b"A", 3, True))

    def test_staendige_anfragen_gelten_als_bewegung(self):
        bild, aufnahmen, ruhig, _ = self.lauf([b"A"], bewegung_bei=tuple(range(1, 20)))
        self.assertEqual((bild, aufnahmen, ruhig), (b"A", einstellungen.MAX_AUFNAHMEN, False))


class PngPruefen(unittest.TestCase):
    @staticmethod
    def png(breite: int, hoehe: int, laenge: int = 30_000) -> bytes:
        kopf = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">IIBBBBB", breite, hoehe, 8, 2, 0, 0, 0)
        return kopf + bytes(laenge - len(kopf))

    def grund(self, daten: bytes) -> str:
        with self.assertRaises(Fehlschlag) as fehler:
            aufnahme.png_pruefen(daten)
        return fehler.exception.grund

    def test_richtiges_bild(self):
        aufnahme.png_pruefen(self.png(1920, 1080))

    def test_falsche_groesse(self):
        self.assertEqual(self.grund(self.png(1280, 720)), "bild_groesse")
        self.assertEqual(self.grund(self.png(1080, 1920)), "bild_groesse")

    def test_kein_oder_zu_kleines_png(self):
        self.assertEqual(self.grund(b""), "bild_ungueltig")
        self.assertEqual(self.grund(b"<html>Fehlerseite</html>" * 2000), "bild_ungueltig")
        self.assertEqual(self.grund(self.png(1920, 1080, laenge=einstellungen.MIN_BYTES - 1)), "bild_ungueltig")


class Aufnahme(unittest.TestCase):
    """Die Schritte von seite_aufnehmen() mit einer Ersatz-Seite."""

    @staticmethod
    def seite(zutreffend: set[str], url: str = "https://beispiel.invalid/GEHEIM/x") -> mock.Mock:
        """Ersatz-Seite: Die Prüfungen in zutreffend treffen zu, alle anderen laufen in ihr Zeitlimit."""
        zeitlimit = type("TimeoutError", (Exception,), {})

        def wait_for_function(quelltext, **_):
            if quelltext not in zutreffend:
                raise zeitlimit("Timeout 250ms exceeded")

        seite = mock.Mock()
        seite.url = url
        seite.wait_for_function.side_effect = wait_for_function
        return seite

    def netz(self, ruhig: bool = True) -> Netz:
        netz = Netz("beispiel.invalid")
        if ruhig:
            netz.letzte_aktivitaet -= einstellungen.NETZ_RUHE_S + 0.1
        return netz

    def test_rest_ms_haelt_die_frist_ein(self):
        self.assertEqual(aufnahme.rest_ms(time.monotonic() + 1000, 15), 15000)
        self.assertLessEqual(aufnahme.rest_ms(time.monotonic() + 2, 15), 2000)
        with self.assertRaises(Fehlschlag) as fehler:
            aufnahme.rest_ms(time.monotonic() + 0.1, 15)
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("zeitbudget", False))

    def test_aussehen_des_bildes_ist_festgelegt(self):
        # Fenster, Skalierung, Sprache, Zeitzone und die Art der Aufnahme bestimmen das Bild Pixel für Pixel.
        # Die Werte stehen hier bewusst noch einmal: Wer sie ändert, vergleicht vorher die Bilder eines Probelaufs
        # mit den veröffentlichten (siehe CLAUDE.md, „Aussehen“).
        browser_ersatz, _, seite = Waechter.ersatz_browser()
        aufnahme.seite_aufnehmen(browser_ersatz, "https://beispiel.invalid/GEHEIM/x", "beispiel.invalid",
                                 time.monotonic() + 60)
        browser_ersatz.new_context.assert_called_once_with(
            viewport={"width": 1920, "height": 1080}, device_scale_factor=1, locale="de-AT",
            timezone_id="Europe/Vienna")
        self.assertGreaterEqual(seite.screenshot.call_count, 2)
        for aufruf in seite.screenshot.call_args_list:
            self.assertEqual(aufruf.args, ())
            self.assertEqual({name: wert for name, wert in aufruf.kwargs.items() if name != "timeout"},
                             {"type": "png", "full_page": False})

    def test_umleitung_nach_der_aufnahme_wird_bemerkt(self):
        # Die Seite wechselt erst während des Fotografierens auf einen anderen Rechner (z. B. zur Anmeldung):
        # Das fertige Bild darf dann nicht mehr übernommen werden.
        browser_ersatz, _, seite = Waechter.ersatz_browser()
        bild = seite.screenshot.return_value

        def aufnahme_dann_woanders(**_):
            seite.url = "https://anmeldung.invalid/GEHEIM/x"
            return bild

        seite.screenshot.side_effect = aufnahme_dann_woanders
        with self.assertRaises(Fehlschlag) as fehler:
            aufnahme.seite_aufnehmen(browser_ersatz, "https://beispiel.invalid/GEHEIM/x", "beispiel.invalid",
                                     time.monotonic() + 60)
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("umleitung", False))

    def aufnehmen_mit(self, beim_fotografieren, beim_warten=lambda _: None) -> bytes:
        """
        seite_aufnehmen() mit einer Ersatz-Seite, ohne Pausen. beim_fotografieren(nummer, bild, zutreffend, ereignisse) liefert
        das Bild und kann die Seite dabei verändern: zutreffend sind die Prüfungen, die zutreffen, ereignisse („response“ …)
        die Empfänger, die sich bei der Seite angemeldet haben. beim_warten(zutreffend) läuft bei jeder Pause.
        """
        P = pruefungen
        zutreffend = {P.ANTWORTET_JS, P.BEREIT_JS, P.SCHRIFTEN_GUT_JS}
        browser_ersatz, _, seite = Waechter.ersatz_browser()
        bild = seite.screenshot.return_value
        seite.wait_for_function.side_effect = self.seite(zutreffend).wait_for_function.side_effect
        seite.wait_for_timeout.side_effect = lambda _: beim_warten(zutreffend)
        seite.screenshot.side_effect = lambda **_: beim_fotografieren(
            seite.screenshot.call_count, bild, zutreffend, {a.args[0]: a.args[1] for a in seite.on.call_args_list})
        with mock.patch.object(aufnahme, "SETZEN_S", 0), mock.patch.object(aufnahme, "KONTROLLE_S", 0), \
                mock.patch("snapshot.netz.NETZ_RUHE_S", 0):
            return aufnahme.seite_aufnehmen(browser_ersatz, "https://beispiel.invalid/GEHEIM/x", "beispiel.invalid",
                                            time.monotonic() + 60)[0]

    def test_nach_der_letzten_aufnahme_wird_noch_einmal_geprueft(self):
        # Was erst während der letzten Aufnahme schiefgeht, bemerkt keine Prüfung davor mehr
        def foto_fehlt(nummer, bild, _, ereignisse):
            if nummer == 2:
                ereignisse["response"](_Antwort(_Anfrage("https://beispiel.invalid/GEHEIM/foto.png"), 404))
            return bild

        def schrift_unbrauchbar(nummer, bild, zutreffend, _):
            if nummer == 2:
                zutreffend.discard(pruefungen.SCHRIFTEN_GUT_JS)
            return bild

        self.assertEqual(self.aufnehmen_mit(lambda _, bild, *__: bild), PngPruefen.png(1920, 1080))
        for beim_fotografieren, erwartet in ((foto_fehlt, "ressource_image_404_eigen"), (schrift_unbrauchbar, "schrift_fehler"),
                                             (lambda *_: b"<html>kein Bild</html>" * 2000, "bild_ungueltig"),
                                             (lambda *_: PngPruefen.png(1280, 720), "bild_groesse")):
            with self.subTest(erwartet=erwartet), self.assertRaises(Fehlschlag) as fehler:
                self.aufnehmen_mit(beim_fotografieren)
            self.assertEqual(fehler.exception.grund, erwartet)

    def test_kontrollaufnahme_erst_wenn_die_seite_wieder_bereit_ist(self):
        # Nach der ersten Aufnahme wechselt die Seite den Beitrag: Fotografiert wird erst wieder, wenn der nächste fertig ist
        pausen = []

        def wechsel(nummer, bild, zutreffend, _):
            self.assertIn(pruefungen.BEREIT_JS, zutreffend, f"Aufnahme {nummer}, obwohl die Seite nicht bereit ist")
            if nummer == 1:
                zutreffend.discard(pruefungen.BEREIT_JS)
                pausen.clear()
            return bild

        def warten(zutreffend):
            pausen.append(1)
            if len(pausen) == 4:
                zutreffend.add(pruefungen.BEREIT_JS)

        self.aufnehmen_mit(wechsel, warten)
        self.assertGreaterEqual(len(pausen), 4)

    def test_warum_nicht_bereit(self):
        P = pruefungen
        A = P.ANTWORTET_JS
        faelle = [
            ({A, P.ABFRAGE_JS, P.KEIN_BEITRAG_JS}, True, ("bot_schutz", False)),
            # Merkmale einer Abfrage, aber ein Beitrag steht im Dokument: Es ist die Seite selbst, keine Abfrage
            ({A, P.ABFRAGE_JS, P.BEREIT_JS}, False, ("netz_unruhig", True)),
            ({A, P.ABFRAGE_JS}, True, ("inhalt_fehlt", True)),
            ({A, P.BEREIT_JS}, False, ("netz_unruhig", True)),
            ({A, P.KEIN_BEITRAG_JS}, True, ("kein_beitrag", False)),
            ({A, P.KEIN_BEITRAG_JS}, False, ("inhalt_fehlt", True)),   # es wird noch geladen: Der Beitrag kann noch kommen
            ({A}, True, ("inhalt_fehlt", True)),                       # der Titel ist da, aber nicht zu sehen
            (set(), True, ("seite_haengt", False)),                    # die Seite antwortet auf gar nichts mehr
            ({P.ABFRAGE_JS, P.BEREIT_JS, P.KEIN_BEITRAG_JS}, True, ("seite_haengt", False)),
        ]
        for zutreffend, ruhig, erwartet in faelle:
            with self.subTest(erwartet=erwartet, ruhig=ruhig):
                f = aufnahme.nicht_bereit(self.seite(zutreffend), self.netz(ruhig))
                self.assertEqual((f.grund, f.wiederholen), erwartet)

    def test_unbrauchbare_schrift(self):
        P = pruefungen
        aufnahme.schriften_pruefen(self.seite({P.SCHRIFTEN_GUT_JS}))
        with self.assertRaises(Fehlschlag) as fehler:
            aufnahme.schriften_pruefen(self.seite({P.ANTWORTET_JS}))
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("schrift_fehler", True))

    def test_ausbleibende_antwort_ist_kein_schriftfehler(self):
        P = pruefungen
        # Die Seite antwortet auf nichts mehr: Ihr Skript hängt, über die Schriften sagt das nichts
        with self.assertRaises(Fehlschlag) as fehler:
            aufnahme.schriften_pruefen(self.seite(set()))
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("seite_haengt", False))
        # Die Seite war nur kurz beschäftigt: Die erste Antwort blieb aus, die zweite Frage klärt es
        seite = self.seite({P.ANTWORTET_JS, P.SCHRIFTEN_GUT_JS})
        normal = seite.wait_for_function.side_effect
        fragen = []

        def erst_keine_antwort(quelltext, **weitere):
            fragen.append(quelltext)
            if len(fragen) == 1:
                raise type("TimeoutError", (Exception,), {})("Timeout 250ms exceeded")
            return normal(quelltext, **weitere)

        seite.wait_for_function.side_effect = erst_keine_antwort
        aufnahme.schriften_pruefen(seite)
        self.assertEqual(fragen, [P.SCHRIFTEN_GUT_JS, P.ANTWORTET_JS, P.SCHRIFTEN_GUT_JS])

    def test_anderer_rechner_ist_eine_umleitung(self):
        aufnahme.rechner_pruefen(self.seite(set(), "https://BEISPIEL.invalid/anderer/pfad"), "beispiel.invalid")
        for url in ("https://anmeldung.invalid/GEHEIM/x", "https://beispiel.invalid.boese.invalid/x", "about:blank"):
            with self.subTest(url=url), self.assertRaises(Fehlschlag) as fehler:
                aufnahme.rechner_pruefen(self.seite(set(), url), "beispiel.invalid")
            self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("umleitung", False))

    def test_warten_endet_erst_bei_bereit_und_ruhe(self):
        P = pruefungen
        seite = self.seite({P.ANTWORTET_JS, P.BEREIT_JS, P.SCHRIFTEN_GUT_JS})
        aufnahme.auf_beitrag_warten(seite, self.netz(), time.monotonic() + 5)
        # Bereit, aber das Foto ist noch unterwegs: Nach Ablauf der Zeit „netz_unruhig“, kein Bild
        netz = self.netz()
        netz.anfrage(_Anfrage("https://beispiel.invalid/GEHEIM/foto.png"))
        with self.assertRaises(Fehlschlag) as fehler:
            aufnahme.auf_beitrag_warten(seite, netz, time.monotonic() - 1)
        self.assertEqual(fehler.exception.grund, "netz_unruhig")

    def test_warten_bricht_bei_gescheiterter_anfrage_sofort_ab(self):
        netz = self.netz()
        netz.antwort(_Antwort(_Anfrage("https://beispiel.invalid/GEHEIM/foto.png"), 404))
        with self.assertRaises(Fehlschlag) as fehler:
            aufnahme.auf_beitrag_warten(self.seite({pruefungen.BEREIT_JS}), netz, time.monotonic() + 60)
        self.assertEqual(fehler.exception.grund, "ressource_image_404_eigen")


class Pruefungen(unittest.TestCase):
    def test_pruefungen_sind_funktionen(self):
        # Als Ausdruck (statt als Funktion) ließen sie sich auf einer Seite mit strenger CSP nicht auswerten
        for name in ("BEREIT_JS", "ABFRAGE_JS", "KEIN_BEITRAG_JS", "SCHRIFTEN_GUT_JS", "ANTWORTET_JS"):
            with self.subTest(name=name):
                self.assertTrue(getattr(pruefungen, name).strip().startswith("() =>"), name)

    def test_trifft_zu_unterscheidet_zeitlimit_und_fehler(self):
        seite = mock.Mock()
        self.assertTrue(pruefungen.trifft_zu(seite, "() => true"))
        seite.wait_for_function.assert_called_once_with("() => true", timeout=einstellungen.PRUEFEN_MS, polling=50)
        seite.wait_for_function.side_effect = type("TimeoutError", (Exception,), {})("Timeout")
        self.assertFalse(pruefungen.trifft_zu(seite, "() => false"))
        seite.wait_for_function.side_effect = type("TargetClosedError", (Exception,), {})("zu")
        with self.assertRaises(Exception) as fehler:
            pruefungen.trifft_zu(seite, "() => true")
        self.assertEqual(type(fehler.exception).__name__, "TargetClosedError")


class Browser(unittest.TestCase):
    def test_startgrund(self):
        self.assertEqual(browser.startgrund(Exception("Chromium distribution 'chrome' is not found at /opt/x")), "nicht_gefunden")
        self.assertEqual(browser.startgrund(Exception("Failed to launch chromium because executable doesn't exist at /x")),
                         "nicht_gefunden")
        self.assertEqual(browser.startgrund(TimeoutError("https://beispiel.invalid/GEHEIM")), "TimeoutError")

    def test_runner_abbild(self):
        with mock.patch.dict(os.environ, {"ImageOS": "ubuntu24", "ImageVersion": "20261201.1.0"}):
            self.assertEqual(browser.runner_abbild(), ", Abbild ubuntu24 20261201.1.0")
        with mock.patch.dict(os.environ, {"ImageOS": "ubuntu24", "ImageVersion": "nicht erlaubt: https://x.invalid"}):
            self.assertEqual(browser.runner_abbild(), ", Abbild ubuntu24")
        with mock.patch.dict(os.environ, clear=True):
            self.assertEqual(browser.runner_abbild(), "")

    def test_start_mit_dem_vorinstallierten_chrome(self):
        # Maßgeblich für das Aussehen: channel="chrome", headless, keine eigenen Start-Schalter
        playwright = mock.Mock()
        with mock.patch.dict(os.environ, clear=True):
            browser.browser_starten(playwright)
        playwright.chromium.launch.assert_called_once_with(
            headless=True, timeout=einstellungen.ZEIT_BROWSERSTART_S * 1000, channel="chrome")

    def test_neustart_nach_absturz_ist_begrenzt(self):
        playwright = mock.Mock()
        playwright.chromium.launch.side_effect = lambda **_: mock.Mock(**{"is_connected.return_value": False})
        chrome = browser.Chrome(playwright)
        chrome.starten()
        texte = []
        for _ in range(einstellungen.MAX_NEUSTARTS):
            texte.append(aufgefangen(chrome.holen))
        self.assertEqual(texte, ["Chrome lief nicht mehr und wurde neu gestartet.\n"] * einstellungen.MAX_NEUSTARTS)
        with self.assertRaises(Fehlschlag) as fehler:
            chrome.holen()
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("chrome_abgestuerzt", False))
        self.assertEqual(playwright.chromium.launch.call_count, 1 + einstellungen.MAX_NEUSTARTS)

    def test_neustarts_reichen_auch_wenn_jede_seite_haengt(self):
        # Hängt jede Seite und beendet der Wächter jedes Mal Chrome, braucht jede Seite nach der ersten einen
        # Neustart. Mit weniger hieße die letzte Seite „chrome_abgestuerzt“, obwohl sie selbst nie versucht wurde.
        self.assertEqual(einstellungen.MAX_NEUSTARTS, len(KENNUNGEN) - 1)

    def test_laufender_browser_wird_weiterverwendet(self):
        playwright = mock.Mock()
        chrome = browser.Chrome(playwright)
        erster = chrome.starten()
        erster.is_connected.return_value = True
        self.assertIs(chrome.holen(), erster)
        self.assertEqual(playwright.chromium.launch.call_count, 1)

    @staticmethod
    def browser_mit_prozessen(antwort) -> tuple[mock.Mock, mock.Mock]:
        sitzung = mock.Mock()
        sitzung.send.side_effect = antwort if callable(antwort) else (lambda _: antwort)
        return mock.Mock(**{"new_browser_cdp_session.return_value": sitzung}), sitzung

    def test_prozessnummer_des_browsers(self):
        prozesse = {"processInfo": [{"type": "GPU", "id": 4712, "cpuTime": 0.1}, {"type": "browser", "id": 4711, "cpuTime": 1.5},
                                    {"type": "renderer", "id": 4713, "cpuTime": 0.2}]}
        ersatz, sitzung = self.browser_mit_prozessen(prozesse)
        self.assertEqual(browser.prozessnummer(ersatz), 4711)
        sitzung.send.assert_called_once_with("SystemInfo.getProcessInfo")
        sitzung.detach.assert_called_once_with()

    def test_prozessnummer_nur_wenn_sie_sicher_ist(self):
        def fehler(_):
            raise RuntimeError("Protokollfehler bei https://beispiel.invalid/GEHEIM")

        for antwort in ({"processInfo": []}, {"processInfo": [{"type": "renderer", "id": 4713}]}, {}, None, fehler,
                        {"processInfo": [{"type": "browser", "id": "4711"}]}, {"processInfo": [{"type": "browser", "id": 1}]},
                        {"processInfo": [{"type": "browser", "id": True}]}, {"processInfo": [{"type": "browser"}]},
                        {"processInfo": ["browser"]}, mock.MagicMock()):
            with self.subTest(antwort=antwort):
                ersatz, sitzung = self.browser_mit_prozessen(antwort)
                self.assertIsNone(browser.prozessnummer(ersatz))
                sitzung.detach.assert_called_once_with()

    def test_start_nennt_dem_waechter_den_chrome_und_das_ende_nimmt_ihn_wieder(self):
        self.addCleanup(waechter.chrome_merken, None)
        kind = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(kind.wait)
        self.addCleanup(kind.kill)
        gestartet, _ = self.browser_mit_prozessen({"processInfo": [{"type": "browser", "id": kind.pid}]})
        playwright = mock.Mock(**{"chromium.launch.return_value": gestartet})
        chrome = browser.Chrome(playwright)
        self.assertFalse(chrome.bewacht)
        chrome.starten()
        self.assertTrue(chrome.bewacht)
        chrome.beenden()
        self.assertFalse(chrome.bewacht)
        gestartet.close.assert_called_once_with()
        self.assertIsNone(kind.poll(), "ein ordentlich beendeter Browser wird nicht zusätzlich abgeschossen")

    def test_vom_waechter_beendeter_chrome_wird_ersetzt(self):
        # Playwright erfährt vom Ende des Browsers erst mit einem späteren Aufruf (is_connected() meldet noch
        # „verbunden“); der Wächter weiß es sofort. Die nächste Seite bekommt trotzdem ein frisches Chrome.
        self.addCleanup(waechter.chrome_merken, None)
        kind = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(kind.wait)
        self.addCleanup(kind.kill)
        gestartet, _ = self.browser_mit_prozessen({"processInfo": [{"type": "browser", "id": kind.pid}]})
        gestartet.is_connected.return_value = True
        playwright = mock.Mock(**{"chromium.launch.return_value": gestartet})
        chrome = browser.Chrome(playwright)
        chrome.starten()
        self.assertIs(chrome.holen(), gestartet)
        self.assertFalse(waechter.hat_chrome_beendet())
        with mock.patch.object(waechter, "KULANZ_S", 0), self.assertRaises(Fehlschlag):
            with waechter.frist(0):
                kind.wait(timeout=30)
        self.assertTrue(waechter.hat_chrome_beendet())
        self.assertEqual(aufgefangen(chrome.holen), "Chrome lief nicht mehr und wurde neu gestartet.\n")
        self.assertEqual(playwright.chromium.launch.call_count, 2)
        self.assertFalse(waechter.hat_chrome_beendet(), "der neu gestartete Chrome gilt noch als beendet")

    def test_zeile_im_log_nennt_einen_fehlenden_waechter(self):
        self.addCleanup(waechter.chrome_merken, None)
        kind = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(kind.wait)
        self.addCleanup(kind.kill)
        umgebung = mock.patch.dict(os.environ, {"ImageOS": "ubuntu24", "ImageVersion": "20261201.1.0"})
        version = mock.patch.object(browser, "playwright_version", return_value=", Playwright 1.65.3")
        with umgebung, version:
            for prozesse, ende in (({"processInfo": [{"type": "browser", "id": kind.pid}]}, "."),
                                   ({"processInfo": []}, ", ohne Wächter.")):
                with self.subTest(ende=ende):
                    gestartet, _ = self.browser_mit_prozessen(prozesse)
                    gestartet.version = "158.0.8127.36"
                    chrome = browser.Chrome(mock.Mock(**{"chromium.launch.return_value": gestartet}))
                    chrome.starten()
                    self.assertEqual(chrome.zeile(412),
                                     "Chrome 158.0.8127.36, Playwright 1.65.3, Start 412 ms, Abbild ubuntu24 20261201.1.0" + ende)


class Waechter(unittest.TestCase):
    """Der Wächter – mit einem schlafenden Prozess an Stelle von Chrome."""

    def setUp(self):
        self.chrome = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(self.chrome.wait)
        self.addCleanup(self.chrome.kill)
        self.addCleanup(waechter.chrome_merken, None)
        kulanz = mock.patch.object(waechter, "KULANZ_S", 0.2)
        kulanz.start()
        self.addCleanup(kulanz.stop)

    def laeuft(self) -> bool:
        return self.chrome.poll() is None

    def test_haengender_aufruf_beendet_chrome(self):
        waechter.chrome_merken(self.chrome.pid)
        beginn = time.monotonic()
        with self.assertRaises(Fehlschlag) as fehler:
            with waechter.frist(0.1):
                self.chrome.wait(timeout=30)    # der „Aufruf“ kommt erst zurück, wenn Chrome beendet ist
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("seite_haengt", False))
        self.assertEqual(self.chrome.returncode, -signal.SIGKILL)
        self.assertLess(time.monotonic() - beginn, 10)

    def test_puenktlicher_aufruf_bleibt_unberuehrt(self):
        waechter.chrome_merken(self.chrome.pid)
        with waechter.frist(0.1):
            pass
        time.sleep(0.6)     # deutlich länger als Zeitlimit und Kulanz: Die Uhr ist wirklich angehalten
        self.assertTrue(self.laeuft())

    def test_fehler_eines_puenktlichen_aufrufs_bleibt_erhalten(self):
        waechter.chrome_merken(self.chrome.pid)
        with self.assertRaises(ValueError):
            with waechter.frist(0.1):
                raise ValueError("vom Aufruf")
        self.assertTrue(self.laeuft())

    def test_nach_dem_eingreifen_zaehlt_nur_noch_seite_haengt(self):
        # Was der Aufruf nach dem Ende von Chrome noch meldet (meist ein Zeitlimit), ist ohne Belang
        waechter.chrome_merken(self.chrome.pid)
        with self.assertRaises(Fehlschlag) as fehler:
            with waechter.frist(0):
                self.chrome.wait(timeout=30)
                raise TimeoutError("Timeout 250ms exceeded")
        self.assertEqual(fehler.exception.grund, "seite_haengt")
        self.assertIsNone(fehler.exception.__cause__)

    def test_ohne_bekannten_chrome_wird_nichts_beendet(self):
        waechter.chrome_merken(None)
        self.assertFalse(waechter.kennt_chrome())
        with waechter.frist(0):
            time.sleep(0.6)
        self.assertTrue(self.laeuft())

    def test_nur_die_nummer_eines_anderen_prozesses_gilt(self):
        # Der Wächter beendet nie etwas auf Verdacht: Was keine Prozessnummer ist, gilt als „kein Chrome“
        for wert in (None, 0, 1, -7, True, 12.0, "4711", str(self.chrome.pid), os.getpid(), os.getppid(), mock.Mock()):
            with self.subTest(wert=wert):
                waechter.chrome_merken(self.chrome.pid)
                waechter.chrome_merken(wert)
                self.assertFalse(waechter.kennt_chrome())
        waechter.chrome_merken(self.chrome.pid)
        self.assertTrue(waechter.kennt_chrome())

    def test_schon_beendeter_chrome_ist_kein_fehler(self):
        waechter.chrome_merken(self.chrome.pid)
        self.chrome.kill()
        self.chrome.wait()
        with self.assertRaises(Fehlschlag):
            with waechter.frist(0):
                time.sleep(0.6)

    @unittest.skipUnless(os.path.exists(f"/proc/{os.getpid()}/stat"), "nur mit /proc (Linux)")
    def test_fremder_prozess_mit_derselben_nummer_bleibt_unberuehrt(self):
        # Chrome ist längst beendet, und seine Nummer gehört inzwischen einem anderen Prozess (erkennbar an
        # der anderen Startzeit): Der Aufruf scheitert wie sonst, der fremde Prozess läuft weiter.
        self.assertRegex(waechter._startzeit(self.chrome.pid) or "", r"^[0-9]+$")
        self.assertEqual(waechter._startzeit(self.chrome.pid), waechter._startzeit(self.chrome.pid))
        waechter.chrome_merken(self.chrome.pid)
        with mock.patch.object(waechter, "_startzeit", return_value="eine andere Startzeit"):
            with self.assertRaises(Fehlschlag) as fehler:
                with waechter.frist(0):
                    time.sleep(0.6)
        self.assertEqual(fehler.exception.grund, "seite_haengt")
        self.assertTrue(self.laeuft())

    @unittest.skipUnless(os.path.exists(f"/proc/{os.getpid()}/stat"), "nur mit /proc (Linux)")
    def test_nur_ein_nachfahre_des_skripts_gilt_als_chrome(self):
        # Ein Prozess, der nicht von uns abstammt: Seine Nummer nähme der Wächter nie an – etwa wenn Chrome
        # in einem eigenen Prozessraum liefe und eine Nummer meldete, die hier einem anderen Prozess gehört.
        start = subprocess.run(["sh", "-c", "sleep 60 >/dev/null 2>&1 & echo $!"], capture_output=True, text=True, timeout=30)
        fremd = int(start.stdout)
        self.addCleanup(lambda: os.kill(fremd, signal.SIGKILL) if waechter._angaben(fremd) else None)
        self.assertFalse(waechter._stammt_von_uns(fremd), "der Prozess hängt noch an uns")
        waechter.chrome_merken(fremd)
        self.assertFalse(waechter.kennt_chrome())
        with waechter.frist(0):
            time.sleep(0.6)
        self.assertIsNotNone(waechter._angaben(fremd), "der fremde Prozess wurde beendet")
        # Das eigene Kind dagegen gilt, auch als Enkel
        self.assertTrue(waechter._stammt_von_uns(self.chrome.pid))
        enkel = subprocess.Popen(["sh", "-c", "sleep 60 & echo $!; wait"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(enkel.wait)
        self.addCleanup(enkel.kill)
        self.addCleanup(enkel.stdout.close)
        enkel_nummer = int(enkel.stdout.readline())
        self.addCleanup(lambda: os.kill(enkel_nummer, signal.SIGKILL) if waechter._angaben(enkel_nummer) else None)
        self.assertTrue(waechter._stammt_von_uns(enkel_nummer))

    def test_ohne_proc_zaehlt_die_nummer(self):
        # Außerhalb von Linux lässt sich die Abstammung nicht prüfen; dort gibt es auch keine Prozessräume.
        # Was gar keine Nummer eines anderen Prozesses ist, gilt aber auch dort nicht.
        with mock.patch.object(waechter, "_angaben", return_value=None):
            for wert in (None, 0, 1, -7, True, 12.0, "4711", os.getpid(), os.getppid()):
                with self.subTest(wert=wert):
                    waechter.chrome_merken(wert)
                    self.assertFalse(waechter.kennt_chrome())
            waechter.chrome_merken(self.chrome.pid)
        self.assertTrue(waechter.kennt_chrome())

    def test_startzeit_eines_beendeten_prozesses_gibt_es_nicht(self):
        self.chrome.kill()
        self.chrome.wait()
        self.assertIsNone(waechter._startzeit(self.chrome.pid))

    def test_pruefung_in_haengender_seite(self):
        # Wie in echt: wait_for_function() kommt trotz timeout nicht zurück; erst als Chrome beendet ist,
        # meldet es sein Zeitlimit. Daraus darf kein „trifft nicht zu“ werden.
        waechter.chrome_merken(self.chrome.pid)

        def wait_for_function(*_, **__):
            self.chrome.wait(timeout=30)
            raise type("TimeoutError", (Exception,), {})("Timeout 250ms exceeded")

        seite = mock.Mock()
        seite.wait_for_function.side_effect = wait_for_function
        with self.assertRaises(Fehlschlag) as fehler:
            pruefungen.trifft_zu(seite, "() => false", limit_ms=100)
        self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("seite_haengt", False))

    def neuer_chrome(self) -> None:
        """Ein frischer schlafender Prozess an Stelle von Chrome (der vorige ist beendet)."""
        self.chrome = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(self.chrome.wait)
        self.addCleanup(self.chrome.kill)
        waechter.chrome_merken(self.chrome.pid)

    @staticmethod
    def ersatz_browser() -> tuple[mock.Mock, mock.Mock, mock.Mock]:
        """Browser, Kontext und Seite, mit denen seite_aufnehmen() ohne Chrome ein Bild liefert."""
        seite = Aufnahme.seite({pruefungen.ANTWORTET_JS, pruefungen.BEREIT_JS, pruefungen.SCHRIFTEN_GUT_JS})
        seite.goto.return_value = mock.Mock(status=200, headers={})
        seite.screenshot.return_value = PngPruefen.png(1920, 1080)
        seite.wait_for_timeout.side_effect = lambda ms: time.sleep(ms / 1000)
        kontext = mock.Mock(**{"new_page.return_value": seite})
        return mock.Mock(**{"new_context.return_value": kontext}), kontext, seite

    def aufnehmen(self, browser_ersatz: mock.Mock) -> bytes:
        with mock.patch.object(aufnahme, "ZEIT_AUFRUF_S", 0.1), mock.patch.object(aufnahme, "ZEIT_AUFNAHME_S", 0.3), \
                mock.patch.object(aufnahme, "ZEIT_LADEN_S", 0.3):
            return aufnahme.seite_aufnehmen(
                browser_ersatz, "https://beispiel.invalid/GEHEIM/x", "beispiel.invalid", time.monotonic() + 60)[0]

    def test_jeder_aufruf_an_den_browser_ist_bewacht(self):
        # Anlegen, Laden, Prüfen, Fotografieren: Kommt einer dieser Aufrufe nicht zurück, beendet der Wächter
        # Chrome, und die Seite scheitert mit „seite_haengt“ (statt den ganzen Lauf aufzuhalten).
        waechter.chrome_merken(self.chrome.pid)
        self.assertEqual(self.aufnehmen(self.ersatz_browser()[0]), PngPruefen.png(1920, 1080), "die Ersatz-Seite taugt nicht")
        self.assertTrue(self.laeuft(), "ohne hängenden Aufruf darf der Wächter nicht eingreifen")
        for stelle in ("new_context", "new_page", "goto", "wait_for_function", "screenshot"):
            with self.subTest(stelle=stelle):
                self.neuer_chrome()
                browser_ersatz, kontext, seite = self.ersatz_browser()
                ziel = {"new_context": browser_ersatz, "new_page": kontext}.get(stelle, seite)
                getattr(ziel, stelle).side_effect = lambda *_, **__: self.chrome.wait(timeout=30)
                with self.assertRaises(Fehlschlag) as fehler:
                    self.aufnehmen(browser_ersatz)
                self.assertEqual((fehler.exception.grund, fehler.exception.wiederholen), ("seite_haengt", False))
                self.assertEqual(self.chrome.returncode, -signal.SIGKILL)

    def test_haengendes_schliessen_kostet_das_fertige_bild_nicht(self):
        waechter.chrome_merken(self.chrome.pid)
        browser_ersatz, kontext, _ = self.ersatz_browser()
        kontext.close.side_effect = lambda *_, **__: self.chrome.wait(timeout=30)
        self.assertEqual(self.aufnehmen(browser_ersatz), PngPruefen.png(1920, 1080))
        self.assertEqual(self.chrome.returncode, -signal.SIGKILL, "das hängende Schließen wurde nicht beendet")


class Abschottung(unittest.TestCase):
    def test_umgebung_wird_bereinigt(self):
        umgebung = {"SNAPSHOT_URL_1": "https://beispiel.invalid/GEHEIM", "GITHUB_TOKEN": "x", "ACTIONS_RUNTIME_TOKEN": "x",
                    "NODE_OPTIONS": "--require=/x.js", "PATH": "/usr/bin", "DEBUG": "pw:api"}
        with mock.patch.dict(os.environ, umgebung, clear=True):
            abschottung.umgebung_bereinigen(["SNAPSHOT_URL_1", "NICHT_GESETZT"])
            self.assertEqual(dict(os.environ), {"PATH": "/usr/bin", "DEBUG": "pw:api"})

    def test_zugangsdaten_des_laufs_stehen_auf_der_liste(self):
        for name in ("GITHUB_TOKEN", "ACTIONS_RUNTIME_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_URL"):
            self.assertIn(name, abschottung.UMGEBUNG_ENTFERNEN)


class Zeitbudget(unittest.TestCase):
    """Wie sich die Zeit auf die Seiten verteilt – mit nachgestellter Uhr und Seiten, die verschieden lange brauchen."""

    NIE = float("inf")   # so lange bräuchte eine Seite, die nie fertig wird

    def lauf(self, *dauern: float) -> tuple[list[float], list[bool], float]:
        """Rendert je Dauer eine Seite. Liefert, wie viel Zeit jede bekam, ob sie gelang, und wie lange alles dauerte."""
        uhr, bekommen, gelungen = [1000.0], [], []

        def seite_rendern(_chrome, _kennung, _adresse, _host, _ziel, frist):
            bekommen.append(frist - uhr[0])
            dauer = dauern[len(gelungen)]
            gelungen.append(dauer <= bekommen[-1])
            uhr[0] += min(dauer, bekommen[-1])
            return gelungen[-1]

        auftraege = [(f"s-{n}", f"https://beispiel.invalid/GEHEIM/{n}", "beispiel.invalid") for n in range(len(dauern))]
        with mock.patch.object(ablauf, "seite_rendern", seite_rendern), \
                mock.patch.object(ablauf, "time", mock.Mock(monotonic=lambda: uhr[0])):
            gescheitert = ablauf.alle_rendern(mock.Mock(), auftraege, Path("ziel"))
        self.assertEqual(gescheitert, gelungen.count(False))
        return bekommen, gelungen, uhr[0] - 1000

    def test_langsame_seiten_kosten_die_letzte_nicht_ihr_bild(self):
        bekommen, gelungen, dauer = self.lauf(self.NIE, self.NIE, self.NIE, 5)
        self.assertEqual(gelungen, [False, False, False, True])
        self.assertEqual(bekommen, [einstellungen.ZEIT_GESAMT_S / 4] * 4)
        self.assertLess(dauer, einstellungen.ZEIT_GESAMT_S)

    def test_uebrige_zeit_kommt_den_naechsten_seiten_zugute(self):
        # Eine normale Seite braucht 3 bis 5 s. Danach darf eine langsame länger brauchen als ein Viertel der Zeit.
        bekommen, gelungen, _ = self.lauf(5, 5, 5, 100)
        self.assertEqual(gelungen, [True] * 4)
        self.assertEqual(bekommen[-1], einstellungen.ZEIT_GESAMT_S - 15)

    def test_zusammen_nie_laenger_als_das_budget(self):
        self.assertEqual(self.lauf(*[self.NIE] * 4)[2], einstellungen.ZEIT_GESAMT_S)
        self.assertEqual(self.lauf(self.NIE)[0], [einstellungen.ZEIT_GESAMT_S], "eine einzelne Seite bekommt alles")

    def test_alles_endet_vor_dem_zeitlimit_des_workflow_schritts(self):
        # Griffe „timeout“ im Schritt R4, käme die letzte Seite nicht mehr dran, und niemand erführe warum. Zu Browserstart
        # und Budget kommen: ein Aufruf, der sein Limit überzieht, das Schließen der Seite und des Browsers (je mit Kulanz)
        # und 20 s für den Start von Python und Playwright. Nicht eingerechnet ist ein Neustart von Chrome ganz am Ende.
        limits = re.findall(r"timeout --kill-after=\d+ (\d+) python \.github/workflows/erstelle_snapshot\.py",
                            WORKFLOW.read_text(encoding="utf-8"))
        self.assertEqual(len(limits), 1)
        E = einstellungen
        reserve = E.KULANZ_S + 2 * (E.ZEIT_AUFRUF_S + E.KULANZ_S) + 20
        self.assertLess(E.ZEIT_BROWSERSTART_S + E.ZEIT_GESAMT_S + reserve, int(limits[0]))


class Versuche(unittest.TestCase):
    """Wann seite_rendern() eine Seite ein zweites Mal versucht – mit einer Ersatz-Seite."""

    def test_fehler_des_servers_wird_wiederholt_der_eigene_nicht(self):
        # Ab 500 liegt es am Server, das kann beim zweiten Mal vorbei sein. Darunter käme dieselbe Antwort noch einmal.
        for status, versuche in ((500, 2), (502, 2), (503, 2), (404, 1), (403, 1), (429, 1), (499, 1)):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as ordner:
                browser_ersatz, _, seite = Waechter.ersatz_browser()
                seite.goto.return_value = mock.Mock(status=status, headers={})
                chrome = mock.Mock(**{"holen.return_value": browser_ersatz})
                text = aufgefangen(lambda: self.assertFalse(ablauf.seite_rendern(
                    chrome, "a-1", "https://beispiel.invalid/GEHEIM/x", "beispiel.invalid", Path(ordner), time.monotonic() + 60)))
                self.assertEqual(text, f"::warning::Snapshot a-1: Rendern fehlgeschlagen (http_{status}).\n")
                self.assertEqual(seite.goto.call_count, versuche)
                self.assertEqual(list(Path(ordner).iterdir()), [])


class Aufruf(unittest.TestCase):
    def test_gueltiger_aufruf(self):
        self.assertEqual(ablauf.aufruf_lesen(["--ziel", "/tmp/x", "470-842-351=SNAPSHOT_URL_470", "a_b-1=_V2"]),
                         (Path("/tmp/x"), [("470-842-351", "SNAPSHOT_URL_470"), ("a_b-1", "_V2")]))
        self.assertEqual(ablauf.aufruf_lesen(["a-1=T_A", "--ziel", "x"]), (Path("x"), [("a-1", "T_A")]))

    def test_ungueltiger_aufruf(self):
        for argumente in ([], ["--ziel", "x"], ["a-1=T_A"], ["--ziel"], ["--ziel", "x", "ohne-variable"],
                          ["--ziel", "x", "../x=T_A"], ["--ziel", "x", "a/b=T_A"], ["--ziel", "x", ".versteckt=T_A"],
                          ["--ziel", "x", "a-1=T_A", "a-1=T_B"], ["--ziel", "x", "a-1=1UNGUELTIG"],
                          ["--ziel", "x", "a-1=https://beispiel.invalid/GEHEIM"], ["--ziel", "x", "a-1="]):
            with self.subTest(argumente=argumente):
                self.assertIsNone(ablauf.aufruf_lesen(argumente))


if __name__ == "__main__":
    unittest.main()
