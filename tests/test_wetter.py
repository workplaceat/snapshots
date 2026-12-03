#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die Wetterseiten (.github/workflows/erstelle_wetter.py und Paket wetter/).

Grundlage ist eine echte Antwort von Open-Meteo für Wien vom 03.12.2026, 13:45 Uhr
(tests/daten/open_meteo_wien_2026-12-03.json). Netzwerkzugriffe werden gemockt.

Ausführen (aus dem Repo-Wurzelverzeichnis):
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
sys.path.insert(0, str(WORKFLOWS))

import erstelle_wetter  # noqa: E402
from wetter import format as fmt  # noqa: E402
from wetter import layout, modell, quelle, symbole, wettercodes  # noqa: E402
from wetter.seiten import SEITEN  # noqa: E402

BEISPIEL = Path(__file__).resolve().parent / "daten" / "open_meteo_wien_2026-12-03.json"


def beispiel() -> dict:
    return json.loads(BEISPIEL.read_text(encoding="utf-8"))


def ausfuehren(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = erstelle_wetter.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class FormatTest(unittest.TestCase):
    def test_runden_ohne_minus_null(self):
        self.assertEqual(fmt.grad(-0.4), "0°")
        self.assertEqual(fmt.grad(-0.5), "−1°")
        self.assertEqual(fmt.grad(2.5), "3°")
        self.assertEqual(fmt.grad(-1.9), "−2°")
        self.assertEqual(fmt.grad(None), "–")

    def test_einheiten(self):
        self.assertEqual(fmt.millimeter(0.1), "0,1 mm")
        self.assertEqual(fmt.millimeter(12.4), "12 mm")
        self.assertEqual(fmt.prozent(45), "45 %")
        self.assertEqual(fmt.km_h(9.7), "10 km/h")

    def test_datum(self):
        self.assertEqual(fmt.datum_lang(date(2026, 12, 3)), "Donnerstag, 3. Dezember")
        self.assertEqual(fmt.datum_lang(date(2027, 1, 4)), "Montag, 4. Jänner")
        heute = date(2026, 12, 3)
        self.assertEqual(fmt.tagesname(heute, heute), "Heute")
        self.assertEqual(fmt.tagesname(date(2026, 12, 4), heute), "Morgen")
        self.assertEqual(fmt.tagesname(date(2026, 12, 4), heute, kurz=True), "Fr")
        self.assertEqual(fmt.tagesname(date(2026, 12, 5), heute), "Samstag")


class WettercodeTest(unittest.TestCase):
    def test_alle_codes_haben_ein_symbol(self):
        for code in wettercodes.CODES:
            for tag in (True, False):
                self.assertIn(wettercodes.symbol(code, tag), symbole.ARTEN, code)

    def test_nachts_mond_statt_sonne(self):
        self.assertEqual(wettercodes.symbol(0, ist_tag=False), "nacht")
        self.assertEqual(wettercodes.text(0, ist_tag=False), "Klar")
        self.assertEqual(wettercodes.symbol(2, ist_tag=False), "nacht_wolke")
        self.assertEqual(wettercodes.symbol(63, ist_tag=False), "regen")

    def test_unbekannter_code(self):
        self.assertEqual(wettercodes.text(42), "–")
        self.assertIn(wettercodes.symbol(42), symbole.ARTEN)


class ModellTest(unittest.TestCase):
    def setUp(self):
        self.w = modell.einlesen(beispiel())

    def test_aktuell(self):
        self.assertEqual(self.w.stand, datetime(2026, 12, 3, 13, 45))
        self.assertEqual(self.w.aktuell.temperatur, -1.9)
        self.assertEqual(self.w.aktuell.code, 2)

    def test_naechste_stunden_beginnen_nach_dem_stand(self):
        stunden = self.w.naechste_stunden(12)
        self.assertEqual(len(stunden), 12)
        self.assertEqual(stunden[0].zeit, datetime(2026, 12, 3, 14, 0))
        self.assertEqual(stunden[-1].zeit, datetime(2026, 12, 4, 1, 0))

    def test_tage_ab_heute(self):
        tage = self.w.tage_ab_heute(7)
        self.assertEqual([t.datum.day for t in tage], [3, 4, 5, 6, 7, 8, 9])

    def test_tagessymbol_aus_den_stunden(self):
        """Open-Meteo meldet für alle Tage „bedeckt“ (3), obwohl z. B. der Samstag sonnig ist."""
        codes = {t.datum.day: t.code for t in self.w.tage}
        self.assertEqual(codes[3], 2)    # heute: tagsüber teilweise bewölkt
        self.assertEqual(codes[5], 0)    # Samstag: tagsüber durchgehend 0/1 → sonnig
        self.assertEqual(codes[6], 3)    # Sonntag: bedeckt
        self.assertEqual(codes[9], 71)   # Mittwoch: Schneefall hat Vorrang

    def test_tagescode_ohne_stunden_bleibt(self):
        tag = self.w.tage[0]
        self.assertEqual(modell.tagescode(tag, ()), tag.code)

    def test_fehlende_aktuelle_werte(self):
        d = beispiel()
        del d["current"]
        with self.assertRaises(modell.DatenFehler):
            modell.einlesen(d)

    def test_unplausible_temperatur(self):
        d = beispiel()
        d["current"]["temperature_2m"] = 99.0
        with self.assertRaises(modell.DatenFehler):
            modell.einlesen(d)

    def test_zu_wenige_tage(self):
        d = beispiel()
        for feld, werte in d["daily"].items():
            d["daily"][feld] = werte[:3]
        with self.assertRaises(modell.DatenFehler):
            modell.einlesen(d)

    def test_zeitreihe_unvollstaendig(self):
        d = beispiel()
        d["hourly"]["temperature_2m"] = d["hourly"]["temperature_2m"][:-1]
        with self.assertRaises(modell.DatenFehler):
            modell.einlesen(d)

    def test_fehlende_optionale_werte(self):
        d = beispiel()
        d["current"]["apparent_temperature"] = None
        del d["hourly"]["precipitation_probability"]
        d["daily"]["precipitation_probability_max"] = [None] * len(d["daily"]["time"])
        w = modell.einlesen(d)
        self.assertIsNone(w.aktuell.gefuehlt)
        self.assertIsNone(w.naechste_stunden(1)[0].regen_wkt)
        for modul in SEITEN.values():
            self.assertIn("–", modul.html(w))


class SeitenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ziel = Path(self.tmp.name) / "wetter"

    def tearDown(self):
        self.tmp.cleanup()

    def test_alle_seiten_werden_geschrieben(self):
        code, out, err = ausfuehren("--json", str(BEISPIEL), "--ziel", str(self.ziel))
        self.assertEqual(code, 0, err)
        for name in SEITEN:
            inhalt = (self.ziel / name / "index.html").read_text(encoding="utf-8")
            self.assertIn(layout.MERKMAL, inhalt)
            self.assertIn('<meta http-equiv="refresh" content="1800">', inhalt)
            self.assertIn("Stand 13:45 Uhr", inhalt)
            self.assertIn("Open-Meteo.com", inhalt)  # Quellenangabe (CC BY 4.0)
        index = (self.ziel / "index.html").read_text(encoding="utf-8")
        for name in SEITEN:
            self.assertIn(f'href="./{name}/"', index)

    def test_tauglich_fuer_altes_chromium(self):
        """Tizen 4.0 ≈ Chromium 56: kein JavaScript, kein CSS-Grid, kein gap, keine externen Abrufe."""
        w = modell.einlesen(beispiel())
        for name, modul in SEITEN.items():
            inhalt = modul.html(w)
            with self.subTest(seite=name):
                self.assertNotIn("<script", inhalt.lower())
                self.assertIsNone(re.search(r"display:\s*grid", inhalt))
                self.assertIsNone(re.search(r"(?<![-\w])gap\s*:", inhalt))
                self.assertIsNone(re.search(r"(src|href)=\"https?://", inhalt))

    def test_inhalte(self):
        w = modell.einlesen(beispiel())
        jetzt = SEITEN["jetzt"].html(w)
        self.assertIn("Teilweise bewölkt", jetzt)
        self.assertIn("Gefühlt −6°C", jetzt)
        self.assertIn("Morgen", jetzt)
        stunden = SEITEN["stunden"].html(w)
        self.assertEqual(stunden.count('class="std-zeit"'), 12)
        self.assertIn("14 Uhr", stunden)
        woche = SEITEN["woche"].html(w)
        self.assertEqual(woche.count('class="tag"'), 7)
        self.assertIn("9,4 mm", woche)
        uebersicht = SEITEN["uebersicht"].html(w)
        self.assertEqual(uebersicht.count('class="std"'), 6)
        self.assertEqual(uebersicht.count('class="tag"'), 5)

    def test_unveraenderte_daten_ergeben_gleiches_html(self):
        w = modell.einlesen(beispiel())
        for modul in SEITEN.values():
            self.assertEqual(modul.html(w), modul.html(modell.einlesen(beispiel())))

    def test_platzhalter_nur_fuer_fehlende_seiten(self):
        vorhanden = self.ziel / "jetzt" / "index.html"
        vorhanden.parent.mkdir(parents=True)
        vorhanden.write_text("alt", encoding="utf-8")
        code, out, _ = ausfuehren("--platzhalter", "--ziel", str(self.ziel))
        self.assertEqual(code, 0)
        self.assertEqual(vorhanden.read_text(encoding="utf-8"), "alt")
        neu = (self.ziel / "woche" / "index.html").read_text(encoding="utf-8")
        self.assertIn("nicht verfügbar", neu)
        self.assertIn(layout.MERKMAL, neu)
        self.assertIn("::warning::", out)
        self.assertNotIn("jetzt", out.split("Platzhalter für")[1])

    def test_fehlerhafte_daten_schreiben_nichts(self):
        d = beispiel()
        d["current"]["weather_code"] = "x"
        datei = Path(self.tmp.name) / "kaputt.json"
        datei.write_text(json.dumps(d), encoding="utf-8")
        code, _, err = ausfuehren("--json", str(datei), "--ziel", str(self.ziel))
        self.assertEqual(code, 3)
        self.assertFalse(self.ziel.exists())
        self.assertNotIn("Traceback", err)

    def test_unerwarteter_fehler_nur_mit_typ(self):
        with mock.patch.object(erstelle_wetter, "daten_laden", side_effect=RuntimeError("geheim")):
            code, _, err = ausfuehren("--ziel", str(self.ziel))
        self.assertEqual(code, 3)
        self.assertIn("RuntimeError", err)
        self.assertNotIn("geheim", err)


class QuelleTest(unittest.TestCase):
    def _antwort(self, daten):
        r = mock.Mock()
        r.raise_for_status.return_value = None
        r.json.return_value = daten
        return r

    def test_freie_api_ohne_key(self):
        with mock.patch.object(quelle.requests, "get", return_value=self._antwort({"a": 1})) as get:
            self.assertEqual(quelle.lade(), {"a": 1})
        url = get.call_args.args[0]
        params = get.call_args.kwargs["params"]
        self.assertEqual(url, quelle.FREIE_API)
        self.assertNotIn("apikey", params)
        self.assertEqual(params["models"], "geosphere_seamless")
        self.assertEqual(params["timezone"], "Europe/Vienna")

    def test_kunden_api_mit_key(self):
        with mock.patch.object(quelle.requests, "get", return_value=self._antwort({})) as get:
            quelle.lade("GEHEIM123")
        self.assertEqual(get.call_args.args[0], quelle.KUNDEN_API)
        self.assertEqual(get.call_args.kwargs["params"]["apikey"], "GEHEIM123")

    def test_fehler_ohne_key_im_log(self):
        fehler = quelle.requests.ConnectionError("https://customer-api.open-meteo.com/?apikey=GEHEIM123")
        err = io.StringIO()
        with mock.patch.object(quelle.requests, "get", side_effect=fehler), \
                mock.patch.object(quelle.time, "sleep"), contextlib.redirect_stderr(err):
            with self.assertRaises(quelle.AbrufFehler) as ctx:
                quelle.lade("GEHEIM123")
        self.assertNotIn("GEHEIM123", err.getvalue())
        self.assertNotIn("GEHEIM123", str(ctx.exception))
        self.assertEqual(err.getvalue().count("ConnectionError"), 3)

    def test_main_meldet_abruffehler(self):
        with mock.patch.object(quelle.requests, "get", side_effect=quelle.requests.Timeout()), \
                mock.patch.object(quelle.time, "sleep"), tempfile.TemporaryDirectory() as tmp:
            code, _, err = ausfuehren("--ziel", tmp)
        self.assertEqual(code, 2)
        self.assertIn("Timeout", err)


if __name__ == "__main__":
    unittest.main()
