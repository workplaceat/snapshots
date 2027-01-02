#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die Wetterseiten (.github/workflows/erstelle_wetter.py und Paket wetter/).

Grundlage sind echte Antworten vom 03.12.2026, etwa 14:15 Uhr Wiener Zeit
(tests/daten/wien-2026-12-03/): Messstation (GeoSphere), Vorhersagemodell (GeoSphere)
und MET Norway (auf die 6-Stunden-Blöcke gekürzt). Netzwerkzugriffe werden gemockt.
Für die Ersatzquellen dazu Antworten vom 29.12.2026, etwa 21:25 Uhr (tests/daten/wien-2026-12-29/), als die
GeoSphere-Vorhersage ausgefallen war: Messstation, gemeldete Bewölkung (himmel.csv, die ersten Spalten), Deutscher
Wetterdienst (dwd.kml, nur die verwendeten Elemente und 180 Stunden) und MET Norway mit stündlichen Werten, dazu der Nowcast
der GeoSphere von 22:00 Uhr. Sonnenschein und Wolken je Höhe fehlen darin; Tests, die sie brauchen, setzen sie ein. Alle
Daten: CC BY 4.0, gekürzt.

Ausführen (aus dem Repo-Wurzelverzeichnis):
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
import zlib
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
sys.path.insert(0, str(WORKFLOWS))

import erstelle_wetter  # noqa: E402
import vergleiche_wetter  # noqa: E402
from wetter import format as fmt  # noqa: E402
from wetter import (  # noqa: E402
    abgleich, ablage, archiv, auswahl, bewoelkung, farben, himmel, layout, modell, sammeln, sonne, symbole, uv, vergleich,
    wettercodes, zeitrechnung)
from wetter.quellen import VORHERSAGEN, abruf, beobachter, dwd, geosphere, metno, nowcast, station  # noqa: E402
from wetter.seiten import SEITEN  # noqa: E402

DATEN = Path(__file__).resolve().parent / "daten" / "wien-2026-12-03"
WIEN = modell.WIEN
JETZT = datetime(2026, 12, 3, 14, 16, tzinfo=WIEN)
# Ausfall der GeoSphere-Vorhersage: Messung, DWD und MET Norway von diesem Abend
AUSFALL = DATEN.parent / "wien-2026-12-29"
AUSFALL_JETZT = datetime(2026, 12, 29, 21, 25, tzinfo=WIEN)


def roh(name: str) -> dict:
    return json.loads((DATEN / f"{name}.json").read_text(encoding="utf-8"))


def wetter(messung=None, vorhersage=None, met=None, jetzt=JETZT) -> modell.Wetter:
    return modell.zusammenfuehren(
        station.einlesen(messung or roh("messung")),
        geosphere.einlesen(vorhersage or roh("vorhersage")),
        metno.einlesen(met or roh("metno")),
        jetzt,
    )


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
        self.assertEqual(fmt.grad(-2.2), "−2°")
        self.assertEqual(fmt.grad(None), "–")

    def test_einheiten(self):
        self.assertEqual(fmt.millimeter(0.0), "0 mm")
        self.assertEqual(fmt.millimeter(0.04), "0 mm")
        self.assertEqual(fmt.millimeter(0.1), "0,1 mm")
        self.assertEqual(fmt.millimeter(12.4), "12 mm")
        # Kaufmännisch, auch wenn die Rechnung knapp danebenliegt (das Mittel aus 5,8 und 0,1), und erst danach: mit
        # oder ohne Nachkommastelle?
        for menge, text in ((0.05, "0,1 mm"), (0.25, "0,3 mm"), (0.24, "0,2 mm"), ((5.8 + 0.1) / 2, "3,0 mm"),
                            (9.94, "9,9 mm"), (9.96, "10 mm"), (10.4, "10 mm"), (10.5, "11 mm"), (None, "–")):
            with self.subTest(menge=menge):
                self.assertEqual(fmt.millimeter(menge), text)
        self.assertEqual(fmt.prozent(71), "71 %")
        self.assertEqual(fmt.km_h(11.16), "11 km/h")

    def test_uv_index(self):
        self.assertEqual([fmt.uv_index(w) for w in (None, 0.0, 0.49, 0.5, 2.5, 10.6)], ["–", "0", "0", "1", "3", "11"])

    def test_datum(self):
        self.assertEqual(fmt.datum_lang(date(2026, 12, 3)), "Donnerstag, 3. Dezember 2026")
        self.assertEqual(fmt.datum_lang(date(2027, 1, 4)), "Montag, 4. Jänner 2027")
        heute = date(2026, 12, 3)
        self.assertEqual(fmt.tagesname(heute, heute), "Heute")
        self.assertEqual(fmt.tagesname(date(2026, 12, 4), heute), "Morgen")
        self.assertEqual(fmt.tagesname(date(2026, 12, 4), heute, kurz=True), "Fr")
        self.assertEqual(fmt.tagesname(date(2026, 12, 5), heute), "Samstag")


class WettercodeTest(unittest.TestCase):
    def test_alle_geosphere_codes_haben_text_und_symbol(self):
        self.assertEqual(sorted(wettercodes.CODES), list(range(1, 33)))
        for code in wettercodes.CODES:
            for tag in (True, False):
                self.assertIn(wettercodes.symbol(code, tag), symbole.ARTEN, code)

    def test_text_und_symbol_je_code(self):
        """Nach der Liste der GeoSphere: leicht, normal und stark, je Regen, Schneeregen und Schnee, dann Schauer und Gewitter."""
        erwartet = (
            ("Sonnig", "sonnig"), ("Überwiegend sonnig", "heiter"), ("Teilweise bewölkt", "teilweise_bewoelkt"),
            ("Stark bewölkt", "bedeckt"), ("Bedeckt", "bedeckt"), ("Nebel", "nebel"), ("Hochnebel", "bedeckt"),
            ("Leichter Regen", "niesel"), ("Regen", "regen"), ("Starker Regen", "starkregen"),
            *[("Schneeregen", "schneeregen")] * 3,
            ("Leichter Schneefall", "schnee_leicht"), ("Schneefall", "schnee"), ("Starker Schneefall", "schnee_stark"),
            *[("Regenschauer", "schauer")] * 2, ("Starke Regenschauer", "starkregen"),
            *[("Schneeregenschauer", "schneeregen")] * 3,
            *[("Schneeschauer", "schneeschauer")] * 2, ("Starke Schneeschauer", "schnee_stark"),
            *[("Gewitter", "gewitter")] * 2, ("Schweres Gewitter", "gewitter"),
            ("Gewitter mit Schneeregen", "gewitter_schneeregen"), ("Schweres Gewitter mit Schneeregen", "gewitter_schneeregen"),
            ("Gewitter mit Schnee", "gewitter_schnee"), ("Schweres Gewitter mit Schnee", "gewitter_schnee"),
        )
        self.assertEqual([(wettercodes.text(c), wettercodes.symbol(c)) for c in range(1, 33)], list(erwartet))
        nachts = {c: wettercodes.text(c, False) for c in range(1, 33) if wettercodes.text(c, False) != wettercodes.text(c)}
        self.assertEqual(nachts, {1: "Klar", 2: "Überwiegend klar"})

    def test_nachts_mond_statt_sonne(self):
        self.assertEqual(wettercodes.symbol(1, ist_tag=False), "nacht")
        self.assertEqual(wettercodes.text(1, ist_tag=False), "Klar")
        self.assertEqual(wettercodes.symbol(3, ist_tag=False), "nacht_wolke")
        self.assertEqual(wettercodes.symbol(9, ist_tag=False), "regen")

    def test_unbekannter_code(self):
        self.assertEqual(wettercodes.text(99), "–")
        self.assertIn(wettercodes.symbol(99), symbole.ARTEN)

    def test_code_zur_menge_einer_anderen_quelle(self):
        for code, menge, temperatur, erwartet in (
                (3, 0.0, 5.0, 3), (3, 0.09, 5.0, 3), (9, 1.0, 5.0, 9), (17, 0.9, 20.0, 17), (26, 2.0, 20.0, 26),  # einig
                (9, 0.0, 5.0, 4), (14, 0.09, -3.0, 4), (19, 0.0, 20.0, 4), (27, 0.0, 20.0, 4),  # doch trocken: Wolken
                (3, 0.1, 5.0, 8), (1, 1.0, 1.5, 9), (6, 4.9, 5.0, 9), (6, 5.0, 5.0, 10),  # doch nass
                (5, 0.1, 1.4, 11), (5, 1.0, 0.5, 12), (5, 5.0, 1.0, 13),
                (5, 0.1, 0.4, 14), (5, 1.0, -5.0, 15), (5, 5.0, -5.0, 16),
                # Die Art bleibt, wie vorhergesagt, auch wenn die Temperatur nicht passt; die Stärke folgt der Menge
                (9, 0.1, 0.0, 8), (10, 1.0, 5.0, 9), (8, 5.0, 5.0, 10), (13, 0.5, 5.0, 11), (16, 2.0, 5.0, 15),
                (17, 5.0, 20.0, 19), (19, 1.0, 20.0, 18), (22, 0.2, 1.0, 20), (23, 1.0, -1.0, 24), (28, 0.1, 20.0, 28)):
            with self.subTest(code=code, menge=menge, temperatur=temperatur):
                self.assertEqual(wettercodes.zur_menge(code, menge, temperatur), erwartet)

    def test_mittlere_bewoelkung(self):
        for codes, erwartet in (([1, 1, 1], 1), ([1, 3, 5], 3), ([5, 1, 2], 2), ([5, 5, 1], 5), ([2, 9, 26], 4), ([5, 9, 5], 5),
                                ([1, 6, 3], 3), ([6, 1, 7], 6), ([6, 5, 9], 5),  # Nebel nur, wenn ihn zwei sehen
                                ([1, 3], 3), ([5, 2], 5), ([9, 2], 4), ([7, 1], 4), ([6, 6], 6)):  # zwei: die trübere
            with self.subTest(codes=codes):
                self.assertEqual(wettercodes.mittlere_bewoelkung(codes), erwartet)

    def test_stufe_nach_dem_sonnenschein(self):
        for anteil, erwartet in ((1.0, 1), (0.9, 1), (0.89, 2), (0.7, 2), (0.69, 3), (0.4, 3), (0.39, 4), (0.11, 4), (0.1, 5), (0.0, 5)):
            with self.subTest(anteil=anteil):
                self.assertEqual(wettercodes.nach_sonne(anteil), erwartet)

    def test_fuer_schnee_zu_warm(self):
        for code in wettercodes.CODES:
            with self.subTest(code=code):
                self.assertEqual(wettercodes.zur_temperatur(code, 2.9), code)
                warm = wettercodes.zur_temperatur(code, 3.0)
                self.assertNotIn("chnee", wettercodes.text(warm))
                self.assertEqual(wettercodes.staerke(warm), wettercodes.staerke(code))
                self.assertEqual(warm in wettercodes.SCHAUER, code in wettercodes.SCHAUER)
                self.assertEqual(warm in wettercodes.GEWITTER, code in wettercodes.GEWITTER)

    def test_met_symbole(self):
        self.assertEqual(metno.symbolcode("clearsky_day"), 1)
        self.assertEqual(metno.symbolcode("partlycloudy_night"), 3)
        self.assertEqual(metno.symbolcode("lightsleetshowers_day"), 20)
        self.assertEqual(metno.symbolcode("heavyrainandthunder"), 28)
        self.assertEqual(metno.symbolcode("lightsnowshowersandthunder_day"), 31)
        with self.assertRaises(modell.DatenFehler):
            metno.symbolcode("unbekannt")


class QuellenTest(unittest.TestCase):
    def test_messung_innere_stadt(self):
        m = station.einlesen(roh("messung"))
        self.assertEqual(m.zeit, datetime(2026, 12, 3, 14, 10, tzinfo=WIEN))
        self.assertEqual(m.temperatur, -2.2)
        self.assertEqual(m.feuchte, 71)
        self.assertAlmostEqual(m.wind, 4.68)

    def test_messung_ersatzstation(self):
        d = roh("messung")
        d["features"][0]["properties"]["parameters"]["TL"]["data"] = [None]
        self.assertEqual(station.einlesen(d).temperatur, -3.6)  # Hohe Warte

    def test_messung_keine_station(self):
        d = roh("messung")
        for f in d["features"]:
            f["properties"]["parameters"]["TL"]["data"] = [None]
        self.assertIsNone(station.einlesen(d))

    def test_was_die_messung_ueber_regen_und_sonne_sagt(self):
        def gelesen(**werte) -> tuple:
            d = json.loads((AUSFALL / "messung.json").read_text(encoding="utf-8"))
            for name, wert in werte.items():
                parameter = d["features"][0]["properties"]["parameters"]
                if wert is KeyError:
                    del parameter[name]
                else:
                    parameter[name]["data"] = [wert]
            m = station.einlesen(d)
            self.assertEqual(m.temperatur, 9.6)
            return m.niederschlag, m.regenzeit, m.sonne

        self.assertEqual(gelesen(), (0.0, 1.0, 0.0))
        self.assertEqual(gelesen(RR=0.3, RRM=10, SO=450), (0.3, 10.0, 0.75))
        # Fehlt einer dieser Werte oder ist er unlesbar, gelten die übrigen trotzdem
        for fehlt in (None, "x", KeyError):
            with self.subTest(fehlt=fehlt):
                self.assertEqual(gelesen(RR=fehlt), (None, 1.0, 0.0))
                self.assertEqual(gelesen(RRM=fehlt, SO=fehlt), (0.0, None, None))

    def test_gemeldete_bewoelkung(self):
        echt = (AUSFALL / "himmel.csv").read_text(encoding="utf-8")
        self.assertEqual(beobachter.einlesen(echt.encode()), modell.Himmel(datetime(2026, 12, 29, 20, 0, tzinfo=WIEN), 4))
        for prozent, code in ((0, 1), (10, 1), (25, 2), (40, 3), (50, 3), (60, 3), (75, 4), (90, 4), (100, 5), ("37,5", 3)):
            with self.subTest(prozent=prozent):
                self.assertEqual(beobachter.einlesen(echt.replace("19:00;90", f"19:00;{prozent}").encode()).code, code)
        # Nachts fehlen Meldungen: Dann gilt die letzte davor, gleich in welcher Reihenfolge sie stehen
        frueher = modell.Himmel(datetime(2026, 12, 29, 19, 0, tzinfo=WIEN), 1)
        luecke = echt.replace("19:00;90", "19:00;---").replace("18:00;90", "18:00;0")
        kopf, (neu, alt) = luecke.splitlines()[:3], luecke.splitlines()[3:]
        for text in (luecke, "\n".join([*kopf, alt, neu]), "\n".join([*kopf, neu, alt, "", "29.12.26;17:00"])):
            self.assertEqual(beobachter.einlesen(text.encode()), frueher)
        self.assertEqual(beobachter.einlesen("\n".join([*kopf, alt, neu.replace("---", "40", 1)]).encode()).code, 3)
        # Die Spalte zählt nach ihrem Namen
        getauscht = "\n".join(";".join((a, b, d, c)) for a, b, c, d in (z.split(";") for z in echt.splitlines()))
        self.assertEqual(beobachter.einlesen(getauscht.encode()), beobachter.einlesen(echt.encode()))
        self.assertIsNone(beobachter.einlesen("\n".join([*kopf, neu]).encode()))
        self.assertIsNone(beobachter.einlesen(echt.replace(";90;", ";-1;").encode()))

    def test_unbrauchbare_meldung_der_bewoelkung(self):
        echt = (AUSFALL / "himmel.csv").read_text(encoding="utf-8")
        for name, inhalt in {
            "leer": "", "Fehlerseite": "<html>503</html>", "ohne die Spalte": echt.replace("cloud_cover_total", "anderes"),
            "keine Zahl": echt.replace(";90;", ";viel;"), "andere Zeitangabe": echt.replace("29.12.26", "2026-12-29"),
            "kein Text": "\udcff",
        }.items():
            with self.subTest(name), self.assertRaises(modell.DatenFehler):
                beobachter.einlesen(inhalt.encode("utf-8", "surrogateescape"))

    def test_vorhersage(self):
        stunden = geosphere.einlesen(roh("vorhersage"))
        self.assertEqual(len(stunden), 54)
        self.assertEqual(stunden[0].zeit, datetime(2026, 12, 3, 14, 0, tzinfo=WIEN))
        self.assertEqual(stunden[0].code, 3)
        self.assertTrue(stunden[0].ist_tag)       # 14 Uhr
        self.assertTrue(stunden[2].ist_tag)       # 16 Uhr: Sonnenuntergang 16:01
        self.assertFalse(stunden[3].ist_tag)      # 17 Uhr
        self.assertFalse(stunden[5].ist_tag)      # 19 Uhr
        self.assertEqual(stunden[2].zeit.hour, 16)
        self.assertAlmostEqual(stunden[0].wind, 3.6 * (0.9 ** 2 + 0.5 ** 2) ** 0.5)

    def test_vorhersage_unvollstaendig(self):
        d = roh("vorhersage")
        d["features"][0]["properties"]["parameters"]["2t"]["data"].pop()
        with self.assertRaises(modell.DatenFehler):
            geosphere.einlesen(d)

    def test_vorhersage_unplausibel(self):
        d = roh("vorhersage")
        d["features"][0]["properties"]["parameters"]["2t"]["data"][3] = 99.0
        with self.assertRaises(modell.DatenFehler):
            geosphere.einlesen(d)

    def test_stehengebliebener_modelllauf_gilt_nicht(self):
        # Die Quelle antwortet, rechnet aber nicht mehr neu; beim Deutschen Wetterdienst prüft das DwdTest
        def ohne_angabe(d: dict) -> dict:
            d.pop("reference_time", None)
            d["properties"].pop("meta") if "properties" in d else None
            return d

        for quelle, name, erstellt in ((geosphere, "vorhersage", datetime(2026, 12, 3, 7, 0, tzinfo=WIEN)),
                                       (metno, "metno", datetime(2026, 12, 3, 12, 20, 45, tzinfo=WIEN))):
            with self.subTest(quelle=name):
                quelle.stand(roh(name), erstellt + timedelta(hours=24))
                with self.assertRaisesRegex(modell.DatenFehler, "veraltet"):
                    quelle.stand(roh(name), erstellt + timedelta(hours=24, seconds=1))
                quelle.stand(ohne_angabe(roh(name)), erstellt + timedelta(days=9))  # keine Angabe: kein Grund zu verzichten

    def test_unplausible_mengen_und_windwerte(self):
        """Ein Wert über der Grenze ist ein Fehler in der Antwort, wie bei der Temperatur."""
        def geo(name: str, wert: float):
            d = roh("vorhersage")
            d["features"][0]["properties"]["parameters"][name]["data"][3] = wert
            return geosphere.einlesen(d)[3]

        def met(name: str, wert: float, teil: str = "instant"):
            d = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
            nummer = 4 if teil == "next_6_hours" else 3  # ein Block beginnt um 0, 6, 12 oder 18 Uhr UTC
            d["properties"]["timeseries"][nummer]["data"][teil]["details"][name] = wert
            return metno.stunden_einlesen(d)[4 if teil == "next_1_hours" else 3], metno.einlesen(d)

        def now(name: str, wert: float):
            d = json.loads((AUSFALL / "nowcast.json").read_text(encoding="utf-8"))
            d["features"][0]["properties"]["parameters"][name]["data"][4] = wert
            return nowcast.einlesen(d)[1]

        def deutsch(name: str, wert: float):
            kml = (AUSFALL / "dwd.kml").read_text(encoding="utf-8")
            kml = re.sub(rf'(elementName="{name}">\s*<dwd:value>\s*)[^ ]+', rf"\g<1>{wert}", kml, count=1)
            return dwd.einlesen(kml.encode(), AUSFALL_JETZT)[0]

        def gemessen(name: str, wert: float):
            d = json.loads((AUSFALL / "messung.json").read_text(encoding="utf-8"))
            d["features"][0]["properties"]["parameters"][name]["data"] = [wert]
            return station.einlesen(d)

        sturm, viel = 400 / 3.6, 300.0
        for lies, name, grenze, *teil in (
                (geo, "tp", viel), (geo, "10fg", sturm), (geo, "10u", sturm - 0.1), (met, "wind_speed", sturm),
                (met, "wind_speed_of_gust", sturm), (met, "precipitation_amount", viel, "next_1_hours"),
                (met, "precipitation_amount", viel, "next_6_hours"), (now, "rr", viel), (now, "ff", sturm), (now, "fx", sturm),
                (deutsch, "RR1c", viel), (deutsch, "FF", sturm), (deutsch, "FX1", sturm),
                (gemessen, "FF", sturm), (gemessen, "FFX", sturm)):
            with self.subTest(quelle=lies.__name__, wert=name, teil=teil):
                lies(name, round(grenze - 0.001, 3), *teil)
                for zu_viel in (grenze + 0.3, float("inf")):
                    with self.assertRaisesRegex(modell.DatenFehler, "Unplausible"):
                        lies(name, zu_viel, *teil)
        # Ohne den Regenmesser gibt es noch alle übrigen Messwerte
        self.assertIsNone(gemessen("RR", 300.3).niederschlag)

    def test_negative_mengen_zaehlen_als_nichts(self):
        d = roh("vorhersage")
        d["features"][0]["properties"]["parameters"]["tp"]["data"][:2] = [-0.02, 0.3]
        self.assertEqual([s.niederschlag for s in geosphere.einlesen(d)[:2]], [0.0, 0.3])

    def test_wind_von_met_norway_in_km_h(self):
        d = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        d["properties"]["timeseries"][0]["data"]["instant"]["details"].update(wind_speed=10.0, wind_speed_of_gust=20.0)
        s = metno.stunden_einlesen(d)[0]
        self.assertEqual((s.wind, s.boeen), (36.0, 72.0))

    def test_sonnenschein_der_geosphere(self):
        def gelesen(werte) -> list:
            d = roh("vorhersage")
            if werte is not None:
                d["features"][0]["properties"]["parameters"]["sund"] = {"data": werte}
            stunden = geosphere.einlesen(d)
            self.assertEqual(len(stunden), 54)
            return [s.sonne for s in stunden]

        self.assertEqual(gelesen([3600.0, 0.0, 900.0, None] + [0.0] * 50)[:4], [1.0, 0.0, 0.25, None])
        # Ohne ihn zählt die Bewölkung; die Vorhersage gilt trotzdem
        for fehlt in (None, [0.0] * 53, ["x"] + [0.0] * 53):
            self.assertEqual(gelesen(fehlt), [None] * 54)
        antwort = mock.Mock(**{"json.return_value": {}})
        with mock.patch.object(abruf.requests, "get", return_value=antwort) as get:
            geosphere.lade()
        self.assertEqual(get.call_args.kwargs["params"]["parameters"], "2t,sy,tp,10u,10v,10fg,sund,ssrd,2r")

    def test_strahlung_und_uv_index_der_quellen(self):
        def geo(werte) -> list:
            d = roh("vorhersage")
            d["features"][0]["properties"]["parameters"]["ssrd"] = {"data": werte}
            return [s.strahlung for s in geosphere.einlesen(d)]

        self.assertEqual(geo([233.9, None, -0.2, 1500.0, 1501.0] + [0.0] * 49)[:6], [233.9, None, 0.0, 1500.0, None, 0.0])
        d = roh("messung")
        reihe = d["features"][0]["properties"]["parameters"]
        for gemessen, erwartet in ((212.0, 212.0), (-1.0, 0.0), (1600.0, None), (None, None), ("x", None)):
            reihe["GLOW"] = {"data": [gemessen]}
            m = station.einlesen(d)
            self.assertEqual((m.temperatur, m.strahlung), (-2.2, erwartet))
        met = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        self.assertEqual({s.uv_klar for s in metno.stunden_einlesen(met)}, {None})
        for genannt, erwartet in ((0.7, 0.7), (0, 0.0), (21.0, None), ("x", None)):
            met["properties"]["timeseries"][3]["data"]["instant"]["details"]["ultraviolet_index_clear_sky"] = genannt
            stunden = metno.stunden_einlesen(met)
            # Er gilt um diese Zeit, nicht wie Symbol und Menge für die Stunde danach
            self.assertEqual([s.uv_klar for s in stunden[2:5]], [None, erwartet, None])
        # Fehlt die Strahlung ganz, gilt die Vorhersage trotzdem
        self.assertEqual(set(geo([0.0] * 53)), {None})

    def test_luftfeuchte_der_quellen(self):
        nowcast_roh = json.loads((AUSFALL / "nowcast.json").read_text(encoding="utf-8"))
        for quelle, d, parameter in ((geosphere, roh("vorhersage"), "2r"), (nowcast, nowcast_roh, "rh2m")):
            zeiten, ohne = d["timestamps"], quelle.einlesen(d)
            self.assertEqual({s.feuchte for s in ohne}, {None})
            zweite = next(i for i, z in enumerate(zeiten) if modell.zeitpunkt(z, "") == ohne[1].zeit)
            # Ein Modell rechnet sich auch knapp über 100 %. Was unmöglich ist, gilt als unbekannt, und die Vorhersage trotzdem
            for genannt, erwartet in ((65.4, 65.4), (100.3, 100.0), (0.0, 0.0), (111.0, None), (None, None), ("x", None)):
                d["features"][0]["properties"]["parameters"][parameter] = {
                    "data": [genannt if i == zweite else None for i in range(len(zeiten))]}
                stunden = quelle.einlesen(d)
                self.assertEqual([s.feuchte for s in stunden], [erwartet if i == 1 else None for i in range(len(ohne))])
                self.assertEqual(tuple(replace(s, feuchte=None) for s in stunden), ohne)
        met = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        ohne = [s.feuchte for s in metno.stunden_einlesen(met)]
        for genannt, erwartet in ((71.8, 71.8), (100.4, 100.0), (120, None), ("x", None), (None, None)):
            met["properties"]["timeseries"][3]["data"]["instant"]["details"]["relative_humidity"] = genannt
            # Sie gilt um diese Zeit, nicht wie Symbol und Menge für die Stunde danach
            self.assertEqual([s.feuchte for s in metno.stunden_einlesen(met)], [*ohne[:3], erwartet, *ohne[4:]])

    def test_met_tage(self):
        tage = {t.datum.day: t for t in metno.einlesen(roh("metno"))}
        self.assertNotIn(3, tage)                  # nur ein Block → kein ganzer Tag
        self.assertEqual(tage[9].code, 12)         # Schneeregen
        self.assertEqual(tage[9].niederschlag, 8.4)
        self.assertEqual((tage[11].min, tage[11].max), (-8.6, -1.5))
        self.assertEqual(tage[11].code, 1)         # tagsüber klar

    def test_met_tagesmenge_nur_aus_bloecken_mit_niederschlag(self):
        # MET Norway zeigt Regen erst ab etwa 0,5 mm in sechs Stunden: Neben Wolken stünde sonst eine Menge
        def tag(*bloecke: tuple) -> tuple:
            d = roh("metno")
            for eintrag, (symbol, menge) in zip(d["properties"]["timeseries"][25:29], bloecke):  # die vier vom 10.12.
                sechs = eintrag["data"]["next_6_hours"]
                sechs["summary"]["symbol_code"], sechs["details"]["precipitation_amount"] = symbol, menge
            t = {t.datum: t for t in metno.einlesen(d)}[date(2026, 12, 10)]
            return t.code, t.niederschlag

        trocken = ("cloudy", 0.3)
        self.assertEqual(tag(trocken, trocken, trocken, ("fog", 0.4)), (5, 0.0))
        self.assertEqual(tag(trocken, ("lightrain", 0.7), trocken, ("rain", 2.1)), (9, 2.8))


class WolkenschichtenTest(unittest.TestCase):
    """Der Sonnenschein aus den Wolken in drei Höhen, wie MET Norway sie nennt (metno.py)."""

    MITTAG = datetime(2026, 12, 29, 12, 0, tzinfo=WIEN)  # die Sonne steht 18,6° hoch
    SCHICHTEN = ("low", "medium", "high")

    def antwort(self, *eintraege, mittag: datetime = MITTAG) -> dict:
        """Je Eintrag: Stunden nach mittag, Wolken (tief, mittelhoch, hoch) in %, Symbol."""
        def eintrag(stunden: int, wolken: tuple, symbol: str) -> dict:
            schichten = {f"cloud_area_fraction_{s}": w for s, w in zip(self.SCHICHTEN, wolken) if w is not None}
            zusammen = {"summary": {"symbol_code": symbol}}
            return {"time": (mittag + timedelta(hours=stunden)).isoformat(), "data": {
                "instant": {"details": {"air_temperature": 5.0, **schichten}},
                "next_1_hours": {**zusammen, "details": {"precipitation_amount": 0.0}},
                "next_6_hours": {**zusammen, "details": {
                    "air_temperature_max": 6.0, "air_temperature_min": 4.0, "precipitation_amount": 0.0}}}}
        return {"properties": {"timeseries": [eintrag(*e) for e in eintraege]}}

    def test_stunden(self):
        def anteil(wolken: tuple, stunden: int = 1):
            davor, zeit = metno.stunden_einlesen(self.antwort((stunden - 1, (0, 0, 0), "cloudy"), (stunden, wolken, "cloudy")))
            self.assertEqual(zeit.code, 5)  # das Symbol bleibt, wie MET Norway es nennt
            return zeit.sonne if zeit.sonne is None else round(zeit.sonne, 2)

        for wolken, erwartet in (((0, 0, 0), 1.0), ((50, 0, 0), 0.5), ((0, 50, 0), 0.5), ((50, 50, 0), 0.25), ((100, 0, 0), 0.0),
                                 ((0, 0, 100), 0.36), ((0, 0, 50), 0.68), ((50, 0, 100), 0.18),  # hohe verdecken nur einen Teil
                                 ((None, 0, 0), None), ((0, None, 0), None), ((0, 0, None), None), ((0, 0, "x"), None)):
            with self.subTest(wolken=wolken):
                self.assertEqual(anteil(wolken), erwartet)
        self.assertEqual(anteil((0, 0, 100), 4), 0.0)  # um 15:30 Uhr steht sie 4° hoch: Der Weg durch die Wolken ist zu lang
        self.assertIsNone(anteil((0, 0, 0), 10))  # nachts
        sommer = self.MITTAG.replace(month=6, day=21)
        hoch = {f"cloud_area_fraction_{s}": w for s, w in zip(self.SCHICHTEN, (0, 0, 100))}
        self.assertAlmostEqual(metno._sonnenschein(hoch, sommer), 0.78, delta=0.005)  # bei 63°

    def test_tage(self):
        klar, bedeckt = (0, 0, 0), (100, 0, 0)

        def codes(symbol: str, *wolken: tuple) -> list:
            reihe = [(6 * i + 1, w, symbol) for i, w in enumerate(wolken)]  # Blöcke ab 13, 19, 1, 7 und 13 Uhr
            (tag,) = metno.einlesen(self.antwort(*reihe))
            self.assertEqual([b.mitte.hour for b in tag.bloecke], [4, 10, 16, 22])
            return [b.code for b in tag.bloecke]

        davor = (klar, klar)
        # Es zählt der Sonnenschein am Anfang und am Ende des Blocks, aber nur bei Tag
        self.assertEqual(codes("cloudy", *davor, klar, klar, klar, klar, klar), [5, 1, 1, 5])
        self.assertEqual(codes("clearsky_day", *davor, *[bedeckt] * 5), [1, 5, 5, 1])
        self.assertEqual(codes("cloudy", *davor, klar, klar, bedeckt, bedeckt, klar), [5, 3, 5, 5])
        # Ohne die Wolken an einem der beiden Zeitpunkte zählt der andere, ohne beide das Symbol
        self.assertEqual(codes("cloudy", *davor, klar, (None, 0, 0), bedeckt, klar, klar), [5, 5, 3, 5])
        self.assertEqual(codes("fair_day", *davor, klar, *[(None, 0, 0)] * 3, klar), [2, 2, 2, 2])
        # Hohe Wolken: Es zählt der Sonnenstand in der Mitte des Blocks (10 und 16 Uhr: 14 und 0° hoch)
        self.assertEqual(codes("clearsky_day", *davor, *[(0, 0, 100)] * 5), [1, 4, 5, 1])
        # Niederschlag und Nebel bleiben
        self.assertEqual(codes("lightrain", *davor, *[klar] * 5), [8] * 4)
        self.assertEqual(codes("fog", *davor, *[klar] * 5), [6] * 4)
        # Im Sommer liegen die Blöcke eine Stunde später
        (tag,) = metno.einlesen(self.antwort(*[(6 * i + 2, klar, "cloudy") for i in range(2, 6)],
                                             mittag=self.MITTAG.replace(month=6)))
        self.assertEqual([(b.mitte.hour, b.code) for b in tag.bloecke], [(5, 5), (11, 1), (17, 1), (23, 5)])


class ModellTest(unittest.TestCase):
    def setUp(self):
        self.w = wetter()

    def test_aktuell_aus_der_messung(self):
        a = self.w.aktuell
        self.assertTrue(a.gemessen)
        self.assertEqual(self.w.stand, datetime(2026, 12, 3, 14, 10, tzinfo=WIEN))
        self.assertEqual(a.temperatur, -2.2)
        self.assertEqual(a.code, 3)

    def test_naechste_stunden_beginnen_nach_dem_stand(self):
        stunden = self.w.naechste_stunden(12)
        self.assertEqual(len(stunden), 12)
        self.assertEqual(stunden[0].zeit.hour, 15)

    def test_tage_geosphere_dann_met(self):
        tage = self.w.tage_ab_heute(7)
        self.assertEqual([t.datum.day for t in tage], [3, 4, 5, 6, 7, 8, 9])
        self.assertEqual([t.quelle for t in tage],
                         ["GeoSphere Austria"] * 3 + ["MET Norway"] * 4)
        self.assertEqual(tage[2].code, 1)  # Samstag tagsüber sonnig (GeoSphere)

    def test_nach_uebermorgen_gilt_met_auch_wenn_die_stunden_weiter_reichen(self):
        beginn = datetime(2026, 12, 3, 0, 0, tzinfo=WIEN)
        stunden = tuple(modell.Stunde(beginn + timedelta(hours=i), 5.0, 3, False, 0.0) for i in range(8 * 24 + 1))
        met = tuple(modell.Tag(date(2026, 12, 3) + timedelta(days=i), 9, 6.0, 4.0, 3.0, modell.METNO) for i in range(6))
        w = modell.zusammenfuehren(None, stunden, met, JETZT)
        self.assertEqual([(t.datum.day, t.quelle, t.niederschlag) for t in w.tage[:8]],
                         [(d, modell.GEOSPHERE, 0.0) for d in (3, 4, 5)] + [(d, modell.METNO, 3.0) for d in (6, 7, 8)]
                         + [(d, modell.GEOSPHERE, 0.0) for d in (9, 10)])  # keine Lücke, wo MET Norway aufhört

    @staticmethod
    def stundenweise(*zeiten: tuple[int, int]) -> tuple[modell.Stunde, ...]:
        """zeiten: je (erste, letzte) Stunde seit dem 3.12.2026, 0 Uhr."""
        beginn = datetime(2026, 12, 3, 0, 0, tzinfo=WIEN)
        return tuple(modell.Stunde(beginn + timedelta(hours=i), 5.0, 3, False, 0.0)
                     for ab, bis in zeiten for i in range(ab, bis + 1))

    def test_ein_tag_braucht_stunden_bis_18_uhr(self):
        # Reichen sie nicht so weit, fehlte dem Tag der Nachmittag: Dann gilt MET Norway
        met = tuple(modell.Tag(date(2026, 12, 3) + timedelta(days=i), 9, 6.0, 4.0, 3.0, modell.METNO) for i in range(4))
        for bis, quelle in ((17, modell.METNO), (18, modell.GEOSPHERE)):
            w = modell.zusammenfuehren(None, self.stundenweise((14, 48 + bis)), met, JETZT)
            self.assertEqual([t.quelle for t in w.tage], [modell.GEOSPHERE] * 2 + [quelle, modell.METNO], bis)

    def test_ein_tag_beginnt_spaetestens_um_1_uhr(self):
        # Mit einer Lücke in der Nacht wäre es kein Tiefstwert mehr
        met = (modell.Tag(date(2026, 12, 5), 9, 6.0, 4.0, 3.0, modell.METNO),)
        for ab, quelle in ((1, modell.GEOSPHERE), (2, modell.METNO)):
            w = modell.zusammenfuehren(None, self.stundenweise((14, 47), (48 + ab, 71)), met, JETZT)
            self.assertEqual([t.quelle for t in w.tage], [modell.GEOSPHERE] * 2 + [quelle], ab)

    def test_mindestens_drei_tage(self):
        self.assertEqual(len(modell.zusammenfuehren(None, self.stundenweise((14, 48 + 18)), (), JETZT).tage), 3)
        with self.assertRaisesRegex(modell.DatenFehler, "Zu wenige Vorhersagetage"):
            modell.zusammenfuehren(None, self.stundenweise((14, 48 + 17)), (), JETZT)

    def test_ohne_met_nur_geosphere_tage(self):
        w = modell.zusammenfuehren(
            station.einlesen(roh("messung")),
            geosphere.einlesen(roh("vorhersage")), (), JETZT)
        self.assertEqual(len(w.tage_ab_heute(7)), 3)
        for modul in SEITEN.values():
            modul.html(w)  # muss auch mit weniger Tagen funktionieren

    def test_alte_messung_wird_ersetzt(self):
        spaeter = datetime(2026, 12, 3, 17, 5, tzinfo=WIEN)
        w = wetter(jetzt=spaeter)
        self.assertFalse(w.aktuell.gemessen)
        self.assertEqual(w.aktuell.temperatur, -1.7)  # Vorhersage 17 Uhr
        self.assertEqual(w.stand, datetime(2026, 12, 3, 17, 0, tzinfo=WIEN))
        self.assertIn("Messstation ausgefallen", SEITEN["jetzt"].html(w))

    def test_was_kommt_beginnt_nie_vor_der_laufenden_stunde(self):
        # Antwortet die Station nicht, gilt die letzte Messung bis zu zwei Stunden, auch über die volle Stunde und den Tag hinaus
        beginn = datetime(2026, 12, 3, 0, 0, tzinfo=WIEN)
        stunden = tuple(modell.Stunde(z, float(z.day), 9 if z.hour in (0, 1) else 3, False, 1.0 if z.hour in (0, 1) else 0.0)
                        for z in (beginn + timedelta(hours=i) for i in range(97)))

        def gezeigt(gemessen: tuple, lauf: tuple) -> tuple:
            stand, jetzt = (datetime(2026, 12, *t, tzinfo=WIEN) for t in (gemessen, lauf))
            w = modell.zusammenfuehren(modell.Messung(stand, 3.5, None, None, None), stunden, (), jetzt)
            seiten = {name: modul.html(w) for name, modul in SEITEN.items()}
            for inhalt in seiten.values():
                self.assertIn(f'class="stand">Stand {stand:%H:%M} Uhr<', inhalt)  # der Stand bleibt die Zeit der Messung
                self.assertIn(f'class="datum">{fmt.datum_lang(jetzt.date())}<', inhalt)
            erste = [re.search(r'std-zeit">(\d+) Uhr', seiten[name])[1] for name in ("stunden", "uebersicht")]
            heute = [re.search(r'<div class="tag-name balken">Heute <span class="tag-datum">([\d.]+)<', seiten[name])[1]
                     for name in ("woche", "uebersicht")]
            self.assertEqual((erste[0], heute), (erste[1], [fmt.datum_kurz(jetzt.date())] * 2))
            # „Morgen“ ist der Tag danach: Dort sind es so viele Grad wie im Datum
            self.assertIn(f'<div class="balken">Morgen</div><div class="j-tag-temp"><span class="tmin gedaempft">{jetzt.day + 1}°',
                          seiten["jetzt"])
            return int(erste[0]), w.tage_ab_heute(1)[0].niederschlag, "neuer-tag" in seiten["stunden"].split("</style>")[1]

        self.assertEqual(gezeigt((3, 14, 10), (3, 14, 16)), (15, 1.0, False))
        self.assertEqual(gezeigt((3, 13, 50), (3, 14, 1)), (15, 1.0, False))
        self.assertEqual(gezeigt((3, 13, 10), (3, 15, 5)), (16, 1.0, False))  # acht Stunden, die letzte um 23 Uhr
        self.assertEqual(gezeigt((3, 15, 50), (3, 16, 1)), (17, 1.0, True))
        self.assertEqual(gezeigt((3, 23, 40), (3, 23, 46)), (0, 1.0, True))
        # Nach Mitternacht ist der neue Tag „Heute“; was davor gefallen ist, zählt nicht mehr
        self.assertEqual(gezeigt((3, 23, 50), (4, 0, 1)), (1, 2.0, False))
        self.assertEqual(gezeigt((3, 23, 10), (4, 1, 5)), (2, 1.0, False))

    def test_regen_kurz_vor_mitternacht_zaehlt_noch_zu_diesem_tag(self):
        # Menge und Symbol gelten für die Stunde bis zur genannten Uhrzeit, „0 Uhr“ also für 23 bis 24 Uhr
        def tage(stand: datetime, nasse_stunde: datetime) -> list[tuple]:
            beginn = datetime(2026, 12, 3, 0, 0, tzinfo=WIEN)
            stunden = tuple(
                modell.Stunde(z, float(z.hour), 9 if z == nasse_stunde else 3, False, 6.0 if z == nasse_stunde else 0.0)
                for z in (beginn + timedelta(hours=i) for i in range(73)))
            w = modell.zusammenfuehren(modell.Messung(stand, 12.0, None, None, None), stunden, (), stand)
            self.assertIn(f"Niederschlag bis 24 Uhr {fmt.millimeter(w.tage[0].niederschlag)}", SEITEN["jetzt"].html(w))
            return [(t.niederschlag, t.code, t.min, t.max) for t in w.tage]

        mittag, spaet = datetime(2026, 12, 3, 14, 10, tzinfo=WIEN), datetime(2026, 12, 3, 23, 10, tzinfo=WIEN)
        vier, fuenf = datetime(2026, 12, 4, 0, 0, tzinfo=WIEN), datetime(2026, 12, 5, 0, 0, tzinfo=WIEN)
        eins = vier + timedelta(hours=1)
        # Die Temperatur um 0 Uhr bleibt beim neuen Tag
        self.assertEqual(tage(mittag, vier), [(6.0, 9, 12, 23), (0.0, 3, 0, 23), (0.0, 3, 0, 23)])
        self.assertEqual(tage(mittag, eins), [(0.0, 3, 12, 23), (6.0, 9, 0, 23), (0.0, 3, 0, 23)])
        self.assertEqual(tage(mittag, fuenf), [(0.0, 3, 12, 23), (6.0, 9, 0, 23), (0.0, 3, 0, 23)])
        # Auch in der letzten Stunde des Tages, wenn für heute keine Temperatur mehr kommt
        self.assertEqual(tage(spaet, vier), [(6.0, 9, 12, 12), (0.0, 3, 0, 23), (0.0, 3, 0, 23)])

    def test_hoechst_und_tiefstwert_zwischen_den_vollen_stunden(self):
        # Heute zählen sie nur, solange ihre Stunde noch kommt; der Messwert von jetzt zählt immer
        beginn, stand = datetime(2026, 12, 3, 0, 0, tzinfo=WIEN), datetime(2026, 12, 3, 14, 10, tzinfo=WIEN)
        waermer, kaelter = {14: 3.0, 15: 0.7, 24 + 13: 1.2}, {7: 3.0, 23: 0.4, 48 + 6: 0.9}
        stunden = tuple(modell.Stunde(beginn + timedelta(hours=i), 5.0, 3, False, 0.0, waermer=waermer.get(i, 0.0),
                                      kaelter=kaelter.get(i, 0.0)) for i in range(73))
        for gemessen, heute in ((5.0, (5.7, 4.6)), (6.5, (6.5, 4.6)), (4.0, (5.7, 4.0))):
            w = modell.zusammenfuehren(modell.Messung(stand, gemessen, None, None, None), stunden, (), stand)
            self.assertEqual([(t.max, t.min) for t in w.tage], [heute, (6.2, 5.0), (5.0, 4.1)])
            self.assertEqual({s.temperatur for s in w.stunden}, {5.0})  # die Stunden selbst zeigen die volle Stunde

    def test_kein_schnee_wenn_zu_warm_gemessen(self):
        # Die Stunde davor war noch kalt genug, der Messwert ist es nicht mehr
        stunden = tuple(replace(s, code=15, temperatur=2.8) for s in geosphere.einlesen(roh("vorhersage")))
        for gemessen, code in ((2.9, 15), (3.0, 9)):
            w = modell.zusammenfuehren(modell.Messung(JETZT, gemessen, None, None, None), stunden, (), JETZT)
            self.assertEqual(w.aktuell.code, code)

    def test_tagescode(self):
        self.assertEqual(modell.tagescode([(5, False), (1, True), (2, True), (3, True)]), 2)
        self.assertEqual(modell.tagescode([(1, True), (9, False)]), 9)
        self.assertIsNone(modell.tagescode([]))

    def test_tagescode_nimmt_das_staerkste_wetter_nicht_den_hoechsten_code(self):
        def tag(*codes_und_stunden):
            return [(c, True) for c, n in codes_und_stunden for _ in range(n)]

        # Starkregen den ganzen Tag, ein leichter Schauer: Starkregen (früher „Regenschauer“, Code 17)
        self.assertEqual(modell.tagescode(tag((10, 8), (17, 1))), 10)
        # Starker Schneefall, ein leichter Schneeregenschauer: Starker Schneefall (früher Code 20)
        self.assertEqual(modell.tagescode(tag((16, 8), (20, 1))), 16)
        # Schweres Gewitter vor Gewitter mit Schneeregen (früher Code 29)
        self.assertEqual(modell.tagescode(tag((28, 2), (29, 1))), 28)
        # Gewitter vor jedem Niederschlag, auch vor starkem
        self.assertEqual(modell.tagescode(tag((10, 8), (26, 1))), 26)
        # Gleiche Stärke: der häufigere Code
        self.assertEqual(modell.tagescode(tag((9, 3), (15, 5))), 15)
        self.assertEqual(modell.tagescode(tag((9, 5), (15, 3))), 9)
        # Gleiche Stärke und Häufigkeit: Dauerniederschlag vor Schauer
        self.assertEqual(modell.tagescode(tag((18, 2), (9, 2))), 9)
        # Niederschlag hat weiter Vorrang vor Wolken
        self.assertEqual(modell.tagescode(tag((1, 10), (8, 1))), 8)

    def test_jeder_niederschlagscode_hat_eine_staerke(self):
        for code in range(8, 33):
            self.assertIn(wettercodes.staerke(code), (1, 2, 3), code)
        for code in range(1, 8):
            self.assertEqual(wettercodes.staerke(code), 0, code)

    def test_gefuehlt(self):
        self.assertEqual(modell.gefuehlte_temperatur(-2.2, 4.68), -2.2)  # zu wenig Wind
        self.assertAlmostEqual(modell.gefuehlte_temperatur(0, 20), -5.2, places=1)
        self.assertEqual(modell.gefuehlte_temperatur(15, 30), 15)
        # Ohne Windwert lässt sich nichts dazu sagen, solange der Wind etwas ausmacht
        self.assertIsNone(modell.gefuehlte_temperatur(-2.2, None))
        self.assertIsNone(modell.gefuehlte_temperatur(10, None))
        self.assertEqual(modell.gefuehlte_temperatur(10.1, None), 10.1)

    def test_zu_wenige_stunden(self):
        with self.assertRaises(modell.DatenFehler):
            wetter(jetzt=datetime(2026, 12, 5, 12, 0, tzinfo=WIEN))


class SeitenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ziel = Path(self.tmp.name) / "wetter"

    def tearDown(self):
        self.tmp.cleanup()

    def erzeugen(self, daten: Path = DATEN):
        return ausfuehren("--daten", str(daten), "--jetzt", JETZT.isoformat(), "--ziel", str(self.ziel))

    def test_alle_seiten_werden_geschrieben(self):
        code, out, err = self.erzeugen()
        self.assertEqual(code, 0, err)
        for name in SEITEN:
            inhalt = (self.ziel / name / "index.html").read_text(encoding="utf-8")
            self.assertIn(layout.MERKMAL, inhalt)
            self.assertIn('<meta http-equiv="refresh" content="1800">', inhalt)
            self.assertIn("Stand 14:10 Uhr", inhalt)
            self.assertIn("GeoSphere Austria – data.hub.geosphere.at", inhalt)  # Quellenangabe
            self.assertIn("MET Norway", inhalt)
        index = (self.ziel / "index.html").read_text(encoding="utf-8")
        for name in SEITEN:
            self.assertIn(f'href="./{name}/"', index)

    def test_ausfall_met_und_station_nur_warnung(self):
        teil = Path(self.tmp.name) / "teil"
        teil.mkdir()
        shutil.copy(DATEN / "vorhersage.json", teil)
        code, out, err = self.erzeugen(teil)
        self.assertEqual(code, 0, err)
        self.assertIn("::warning::Wetter: Messwerte nicht verfügbar", out)
        self.assertIn("::warning::Wetter: MET Norway nicht verfügbar", out)

    def test_sonnenschein_statt_vorhersage(self):
        # Am 3.12.2026 um 14:10 Uhr schien an der Station die Sonne, vorhergesagt war es teilweise bewölkt
        teil = Path(self.tmp.name) / "teil"
        shutil.copytree(DATEN, teil)
        messung = roh("messung")
        for sekunden, text in ((None, "Teilweise bewölkt"), (600, "Überwiegend sonnig"), (0, "Stark bewölkt")):
            messung["features"][0]["properties"]["parameters"]["SO"] = {"data": [sekunden]}
            (teil / "messung.json").write_text(json.dumps(messung), encoding="utf-8")
            code, _, err = self.erzeugen(teil)
            self.assertEqual(code, 0, err)
            self.assertIn(f'class="j-text">{text}<', (self.ziel / "jetzt" / "index.html").read_text(encoding="utf-8"))

    def test_inhalte(self):
        w = wetter()
        jetzt = SEITEN["jetzt"].html(w)
        self.assertIn("Teilweise bewölkt", jetzt)
        self.assertIn("−2<span", jetzt)
        self.assertIn("Morgen", jetzt)
        stunden = SEITEN["stunden"].html(w)
        self.assertEqual(stunden.count('class="std-zeit"'), 8)
        self.assertIn(">Die nächsten 8 Stunden<", stunden)
        self.assertIn("15 Uhr", stunden)
        woche = SEITEN["woche"].html(w)
        self.assertEqual(woche.count('class="tag"'), 7)
        self.assertIn("8,4 mm", woche)
        uebersicht = SEITEN["uebersicht"].html(w)
        self.assertEqual(uebersicht.count('class="std"'), 6)
        self.assertEqual(uebersicht.count('class="tag"'), 5)

    def test_gleiche_daten_gleiches_html(self):
        for modul in SEITEN.values():
            self.assertEqual(modul.html(wetter()), modul.html(wetter()))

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
        self.assertNotIn("jetzt", out.split("Platzhalter für")[1])

    def test_fehlerhafte_vorhersage_schreibt_nichts(self):
        kaputt = Path(self.tmp.name) / "kaputt"
        shutil.copytree(DATEN, kaputt)
        d = roh("vorhersage")
        d["features"][0]["properties"]["parameters"]["sy"]["data"][0] = "x"
        (kaputt / "vorhersage.json").write_text(json.dumps(d), encoding="utf-8")
        code, _, err = self.erzeugen(kaputt)
        self.assertEqual(code, 3)
        self.assertFalse(self.ziel.exists())
        self.assertNotIn("Traceback", err)

    def test_ohne_vorhersage_abbruch(self):
        leer = Path(self.tmp.name) / "leer"
        leer.mkdir()
        code, _, err = self.erzeugen(leer)
        self.assertEqual(code, 2)
        self.assertFalse(self.ziel.exists())

    def test_unerwarteter_fehler_nur_mit_typ(self):
        with mock.patch.object(erstelle_wetter, "wetter_laden", side_effect=RuntimeError("geheim")):
            code, _, err = ausfuehren("--ziel", str(self.ziel))
        self.assertEqual(code, 3)
        self.assertIn("RuntimeError", err)
        self.assertNotIn("geheim", err)


def abgelegt(quelle: str, stunden, jetzt: datetime, tage=()) -> ablage.Ablage:
    """Ablage mit einer Quelle."""
    return ablage.Ablage({quelle: modell.Stand(jetzt, tuple(stunden), tuple(tage))})


class AblageTest(unittest.TestCase):
    """Antwortet keine Quelle, entstehen die Seiten aus der zuletzt abgelegten Vorhersage."""

    SPAETER = JETZT + timedelta(hours=5)   # 19:16

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ziel = Path(self.tmp.name) / "wetter"
        # Rohdaten für 19:16 Uhr: neue Messung und die Tage von MET Norway, aber keine stündliche Vorhersage
        self.daten = Path(self.tmp.name) / "daten"
        self.daten.mkdir()
        shutil.copy(DATEN / "metno.json", self.daten)
        messung = roh("messung")
        messung["timestamps"] = ["2026-12-03T18:10+00:00"]
        self.schreiben("messung", messung)

    def schreiben(self, name: str, inhalt) -> None:
        (self.daten / f"{name}.json").write_text(json.dumps(inhalt), encoding="utf-8")

    def ablegen(self) -> ablage.Ablage:
        a = abgelegt(modell.GEOSPHERE, geosphere.einlesen(roh("vorhersage")), JETZT)
        self.schreiben("ablage", ablage.packen(a))
        return a

    def erzeugen(self, jetzt: datetime = SPAETER):
        return ausfuehren("--daten", str(self.daten), "--jetzt", jetzt.isoformat(), "--ziel", str(self.ziel))

    def seite(self, name: str) -> str:
        return (self.ziel / name / "index.html").read_text(encoding="utf-8")

    def neue_ablage(self) -> ablage.Ablage:
        return ablage.auspacken(json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8")))

    def test_jeder_gute_lauf_legt_die_vorhersage_ab(self):
        code, out, err = ausfuehren("--daten", str(DATEN), "--jetzt", JETZT.isoformat(), "--ziel", str(self.ziel))
        self.assertEqual(code, 0, err)
        # Von diesem Tag fehlen in den Beispieldaten die Werte des DWD und die stündlichen von MET Norway
        self.assertEqual(out.count("::warning::"), 3)
        self.assertIn("Temperatur von GeoSphere Austria", out)
        self.assertEqual(out.count("Regen und Bewölkung ohne diese Quelle."), 2)
        self.assertIn("Wetter: Wolkenbeobachtung nicht verwendbar (AbrufFehler).", err)  # auch die; das ist keine Warnung wert
        neu = self.neue_ablage()
        self.assertIsNone(neu.himmel)
        self.assertEqual(neu.staende[modell.GEOSPHERE].abgerufen, JETZT)
        self.assertEqual(len(neu.staende[modell.GEOSPHERE].stunden), 54)
        self.assertEqual(neu.staende[modell.METNO].tage, metno.einlesen(roh("metno")))
        archiviert = json.loads((self.ziel / "archiv.json").read_text(encoding="utf-8"))
        self.assertEqual(list(archiviert[modell.GEOSPHERE]), ["2026-12-03T14:16+01:00"])
        gezeigt = archiviert[modell.ANGEZEIGT]["2026-12-03T14:16+01:00"]
        self.assertEqual((gezeigt["vorhersage"], gezeigt["messung"]),
                         (modell.GEOSPHERE, ["2026-12-03T14:10+01:00", -2.2, 4.7, None, 71.0]))
        self.assertEqual(gezeigt["niederschlag"], archiviert[modell.GEOSPHERE]["2026-12-03T14:16+01:00"]["niederschlag"])
        self.assertNotEqual(gezeigt["temperatur"], archiviert[modell.GEOSPHERE]["2026-12-03T14:16+01:00"]["temperatur"])
        for name in SEITEN:
            self.assertNotIn("Vorhersage vom", self.seite(name))

    def test_was_abgelegt_ist_kommt_wieder_heraus(self):
        for quelle, stunden in ((modell.GEOSPHERE, geosphere.einlesen(roh("vorhersage"))),
                                (modell.DWD, dwd.einlesen((AUSFALL / "dwd.kml").read_bytes(), AUSFALL_JETZT))):
            wieder = ablage.auspacken(json.loads(json.dumps(ablage.packen(abgelegt(quelle, stunden, JETZT)))))
            zurueck = wieder.staende[quelle].stunden
            self.assertEqual([(s.zeit, s.code, s.ist_tag) for s in zurueck], [(s.zeit, s.code, s.ist_tag) for s in stunden])
            for a, b in zip(zurueck, stunden):
                self.assertAlmostEqual(a.temperatur, b.temperatur, delta=0.006)
                self.assertAlmostEqual(a.niederschlag, b.niederschlag, delta=0.006)

    def test_sonnenschein_in_der_ablage(self):
        s = modell.Stunde(datetime(2026, 12, 3, 15, 0, tzinfo=WIEN), 1.5, 5, True, 0.0, 5.0, 9.0, 0.42)
        for stunde in (s, replace(s, sonne=0.0), replace(s, sonne=None)):
            a = abgelegt(modell.GEOSPHERE, (stunde,), JETZT)
            self.assertEqual(ablage.auspacken(json.loads(json.dumps(ablage.packen(a)))), a)

    def test_hoechst_und_tiefstwert_in_der_ablage(self):
        s = modell.Stunde(datetime(2026, 12, 3, 15, 0, tzinfo=WIEN), 1.5, 5, True, 0.0, 5.0, 9.0, 0.42, 0.7, 0.3)
        a = abgelegt(modell.DWD, (s, replace(s, waermer=0.0)), JETZT)
        self.assertEqual(ablage.auspacken(json.loads(json.dumps(ablage.packen(a)))), a)
        # So stand es am 30.12.2026 in der Ablage, davor auch ohne den Sonnenschein
        s7 = replace(s, waermer=0.0, kaelter=0.0)
        for spalten, erwartet in ((7, s7), (6, replace(s7, sonne=None))):
            frueher = ablage.packen(abgelegt(modell.DWD, (s,), JETZT))
            del frueher["quellen"][modell.DWD]["stunden"][0][spalten:]
            self.assertEqual(ablage.auspacken(frueher).staende[modell.DWD].stunden, (erwartet,))

    def test_strahlung_und_uv_in_der_ablage(self):
        s = modell.Stunde(datetime(2026, 12, 3, 15, 0, tzinfo=WIEN), 1.5, 5, True, 0.0, 5.0, 9.0, 0.42, 0.7, 0.3,
                          strahlung=138.5, uv_klar=0.6)
        a = abgelegt(modell.DWD, (s, replace(s, strahlung=None), replace(s, uv_klar=None)), JETZT)
        self.assertEqual(ablage.auspacken(json.loads(json.dumps(ablage.packen(a)))), a)
        # So stand es bis zum 1.1.2027 in der Ablage
        frueher = ablage.packen(abgelegt(modell.DWD, (s,), JETZT))
        del frueher["quellen"][modell.DWD]["stunden"][0][9:]
        self.assertEqual(ablage.auspacken(frueher).staende[modell.DWD].stunden, (replace(s, strahlung=None, uv_klar=None),))

    def test_luftfeuchte_in_der_ablage(self):
        # MET Norway kommt oft von hier, solange seine Vorhersage gilt: Ohne sie fehlte sie dann auch im Archiv
        s = modell.Stunde(datetime(2026, 12, 3, 15, 0, tzinfo=WIEN), 1.5, 5, True, 0.0, 5.0, 9.0, 0.42, 0.7, 0.3,
                          uv_klar=0.6, feuchte=71.8)
        a = abgelegt(modell.METNO, (s, replace(s, feuchte=None)), JETZT)
        self.assertEqual(ablage.auspacken(json.loads(json.dumps(ablage.packen(a)))), a)
        # So stand es bis zum 2.1.2027 in der Ablage
        frueher = ablage.packen(abgelegt(modell.METNO, (s,), JETZT))
        del frueher["quellen"][modell.METNO]["stunden"][0][11:]
        self.assertEqual(ablage.auspacken(frueher).staende[modell.METNO].stunden, (replace(s, feuchte=None),))

    def test_beobachtungen_in_der_ablage(self):
        zeit = datetime(2026, 12, 3, 14, 10, tzinfo=WIEN)
        ganz = modell.Messung(zeit, 1.5, 80.0, 5.0, 9.0, 0.3, 10.0, 0.75, 212.0)
        for m in (ganz, modell.Messung(zeit, 1.5, None, None, None)):
            a = ablage.Ablage({}, m, modell.Himmel(zeit - timedelta(minutes=10), 2))
            self.assertEqual(ablage.auspacken(json.loads(json.dumps(ablage.packen(a)))), a)
        # So stand es bis zum 1.1.2027 in der Ablage: ohne die Strahlung
        frueher = ablage.packen(ablage.Ablage({}, ganz))
        del frueher["messung"][8:]
        self.assertEqual(ablage.auspacken(frueher).messung, replace(ganz, strahlung=None))
        # So stand es bis 30.12.2026 in der Ablage: ohne Niederschlag, Sonnenschein und Bewölkung
        frueher = {"quellen": {}, "messung": ["2026-12-03T14:10+01:00", 1.5, 80.0, 5.0, 9.0]}
        self.assertEqual(ablage.auspacken(frueher), ablage.Ablage({}, modell.Messung(zeit, 1.5, 80.0, 5.0, 9.0)))
        for unlesbar in ({**frueher, "himmel": ["2026-12-03T14:00+01:00", None]}, {**frueher, "himmel": [3]},
                         {**frueher, "messung": [*frueher["messung"], 0.1]}):
            with self.assertRaises(modell.DatenFehler):
                ablage.auspacken(unlesbar)

    def test_ausfall_seiten_bleiben_aktuell(self):
        self.ablegen()
        code, out, err = self.erzeugen()
        self.assertEqual(code, 0, err)
        self.assertIn("::warning::Wetter: keine Quelle verfügbar – letzte Vorhersage vom 03.12., 14:16 Uhr verwendet "
                      "(GeoSphere Austria).", out)
        for name in SEITEN:
            self.assertIn("Stand 19:10 Uhr", self.seite(name))
            self.assertIn("Vorhersage vom 3.12., 14:16 Uhr · Datenquelle: GeoSphere Austria", self.seite(name))
        stunden = re.findall(r'class="std-zeit">(\d+ Uhr)', self.seite("stunden"))
        self.assertEqual((stunden[0], len(stunden)), ("20 Uhr", 8))
        self.assertNotIn("Messstation ausgefallen", self.seite("jetzt"))
        # Wieder abgelegt, mit der alten Abrufzeit: Sonst fehlte sie nach diesem Deploy oder sähe neu aus
        self.assertEqual(self.neue_ablage().staende[modell.GEOSPHERE].abgerufen, JETZT)
        archiviert = json.loads((self.ziel / "archiv.json").read_text(encoding="utf-8"))
        self.assertEqual(archiviert[modell.GEOSPHERE], {})  # kein neuer Abruf
        self.assertEqual(archiviert[modell.ANGEZEIGT]["2026-12-03T19:16+01:00"]["vorhersage"], modell.GEOSPHERE)

    def test_die_neueste_abgelegte_gilt(self):
        a = self.ablegen()
        alt = a.staende[modell.GEOSPHERE]
        neuer = modell.Stand(JETZT + timedelta(hours=1), alt.stunden)
        self.schreiben("ablage", ablage.packen(ablage.Ablage({modell.GEOSPHERE: alt, modell.DWD: neuer})))
        _, out, _ = self.erzeugen()
        self.assertIn("vom 03.12., 15:16 Uhr verwendet (Deutscher Wetterdienst)", out)
        self.assertIn("Vorhersage vom 3.12., 15:16 Uhr · Datenquelle: ", self.seite("jetzt"))

    def test_auch_bei_unbrauchbarer_vorhersage(self):
        self.ablegen()
        kaputt = roh("vorhersage")
        kaputt["features"] = []
        self.schreiben("vorhersage", kaputt)
        code, out, err = self.erzeugen()
        self.assertEqual(code, 0, err)
        self.assertIn("GeoSphere Austria nicht verwendbar (DatenFehler)", err)
        self.assertIn("Stand 19:10 Uhr", self.seite("jetzt"))

    def test_zu_alte_ablage_schreibt_nichts(self):
        # Reicht sie nicht mehr weit genug voraus, bleibt der veröffentlichte Stand (wetter_schritt.sh)
        self.ablegen()
        code, _, err = self.erzeugen(JETZT + timedelta(days=2))
        self.assertEqual(code, 2)
        self.assertFalse(self.ziel.exists())

    def test_ohne_brauchbare_ablage_gilt_der_fehler_der_geosphere(self):
        gut = ablage.packen(self.ablegen())
        quelle = gut["quellen"][modell.GEOSPHERE]
        for name, inhalt in {
            "fehlt": None, "leer": {}, "früheres Format": {"abgerufen": JETZT.isoformat(), "vorhersage": roh("vorhersage")},
            "ohne Zeit": {**gut, "quellen": {modell.GEOSPHERE: {k: v for k, v in quelle.items() if k != "abgerufen"}}},
            "ohne Zone": {**gut, "quellen": {modell.GEOSPHERE: {**quelle, "abgerufen": "2026-12-03T14:16:00"}}},
            "unvollständig": {**gut, "quellen": {modell.GEOSPHERE: {**quelle, "stunden": [["2026-12-03T15:00+01:00", 1]]}}},
            "ohne Symbol": {**gut, "quellen": {modell.GEOSPHERE: {
                **quelle, "stunden": [[*s[:2], None, *s[3:]] for s in quelle["stunden"]]}}},
        }.items():
            with self.subTest(ablage=name):
                (self.daten / "ablage.json").unlink(missing_ok=True)
                if inhalt is not None:
                    self.schreiben("ablage", inhalt)
                code, _, err = self.erzeugen()
                self.assertEqual(code, 2)
                self.assertIn("keine abgelegten Vorhersagen verwendbar", err)
                self.assertFalse(self.ziel.exists())

    def test_adresse_der_ablage(self):
        antwort = mock.Mock(**{"json.return_value": {"a": 1}})
        with mock.patch.object(abruf.requests, "get", return_value=antwort) as get:
            self.assertEqual(ablage.lade("https://beispiel.invalid/snapshots"), {"a": 1})
        self.assertEqual(get.call_args.args[0], "https://beispiel.invalid/snapshots/wetter/vorhersage.json")
        with self.assertRaises(abruf.AbrufFehler):
            ablage.lade("")


class DwdTest(unittest.TestCase):
    """Die Stationsvorhersage des Deutschen Wetterdienstes (quellen/dwd.py)."""

    def setUp(self):
        self.kml = (AUSFALL / "dwd.kml").read_bytes()

    def aendern(self, alt: str, neu: str) -> bytes:
        text = self.kml.decode("latin-1")
        self.assertIn(alt, text)
        return text.replace(alt, neu, 1).encode("latin-1")

    def test_stunden(self):
        stunden = dwd.einlesen(self.kml, AUSFALL_JETZT)
        self.assertEqual(len(stunden), 180)
        s = {x.zeit: x for x in stunden}
        abend = s[datetime(2026, 12, 29, 21, 0, tzinfo=WIEN)]
        self.assertEqual((abend.temperatur, abend.code, abend.niederschlag), (9.9, 3, 0.0))  # gemessen: 9,6
        self.assertAlmostEqual(abend.wind, 4.63 * 3.6)
        self.assertAlmostEqual(abend.boeen, 8.75 * 3.6)
        self.assertFalse(abend.ist_tag)
        regen = s[datetime(2026, 12, 31, 16, 0, tzinfo=WIEN)]
        self.assertEqual((regen.code, regen.niederschlag), (8, 1.1))

    def test_jeder_wetterschluessel_hat_einen_code(self):
        # Alle Schlüssel, die am 29.12.2026 in den Vorhersagen für 5648 Stationen vorkamen
        for ww in (0, 1, 2, 3, 45, 49, 51, 53, 55, 56, 61, 63, 65, 66, 67, 68, 69, 71, 73, 75, 80, 81, 82, 83, 84,
                   85, 86, 95):
            self.assertIn(dwd.wettercode(float(ww), 80.0), wettercodes.CODES, ww)
        self.assertEqual(dwd.wettercode(3.0, 93.0), 4)     # stark bewölkt
        self.assertEqual(dwd.wettercode(3.0, 100.0), 5)    # bedeckt
        self.assertEqual(dwd.wettercode(3.0, None), 5)
        with self.assertRaises(modell.DatenFehler):
            dwd.wettercode(99.0, 80.0)

    def mit_reihen(self, **reihen) -> tuple[modell.Stunde, ...]:
        """Die Vorhersage, ergänzt um weitere Zeitreihen (in den Beispieldaten stehen nur die nötigen)."""
        element = '<dwd:Forecast dwd:elementName="ww">'
        neu = "".join(element.replace("ww", name) + f"<dwd:value>{' '.join(map(str, werte))}</dwd:value></dwd:Forecast>"
                      for name, werte in reihen.items())
        stunden = dwd.einlesen(self.aendern(element, neu + element), AUSFALL_JETZT)
        self.assertEqual(len(stunden), 180)
        return stunden

    def test_hoechst_und_tiefstwert(self):
        def gelesen(tx: dict, tn: dict) -> tuple[dict, dict]:
            """{Nummer der Stunde: Kelvin} → je Stunde, was dort zur Temperatur dazukommt."""
            stunden = self.mit_reihen(TX=[tx.get(i, "-") for i in range(180)], TN=[tn.get(i, "-") for i in range(180)])
            self.assertEqual([s.temperatur for s in stunden], [s.temperatur for s in dwd.einlesen(self.kml, AUSFALL_JETZT)])
            return ({i: s.waermer for i, s in enumerate(stunden) if s.waermer},
                    {i: s.kaelter for i, s in enumerate(stunden) if s.kaelter})

        # Stunde 0 ist 17 Uhr; um 7 und um 19 Uhr (Nr. 2, 14, 26, 38 …) nennt er die Werte der zwölf Stunden davor
        self.assertEqual(gelesen({26: 284.15}, {14: 280.85, 26: 279.9}), ({21: 0.7}, {14: 0.3, 26: 0.15}))
        s = self.mit_reihen(TX=[284.15 if i == 26 else "-" for i in range(180)])[21]
        self.assertEqual((s.zeit, s.temperatur), (datetime(2026, 12, 30, 14, 0, tzinfo=WIEN), 10.3))
        self.assertAlmostEqual(s.hoechst, 11.0)
        self.assertEqual(s.tiefst, s.temperatur)
        # War es davor noch wärmer, gehört der Wert nicht hierher: Am ersten Abend ist es der vom Nachmittag, und in der
        # zweiten Nacht wird es von Anfang an kühler
        self.assertEqual(gelesen({2: 285.15, 38: 280.05}, {}), ({}, {}))
        self.assertEqual(gelesen({14: 283.35}, {}), ({4: 0.3}, {}))  # in der ersten war es erst um 21 Uhr am wärmsten
        # Unbrauchbares zählt nicht: kein Extremwert oder viel zu weit weg
        self.assertEqual(gelesen({26: 283.0}, {26: 281.0}), ({}, {}))
        self.assertEqual(gelesen({26: 9999.0}, {26: 0.0}), ({}, {}))
        self.assertEqual(gelesen({26: 283.45 + 8.0}, {26: 280.05 - 8.0}), ({21: 8.0}, {26: 8.0}))
        self.assertEqual(gelesen({26: 283.45 + 8.1}, {26: 280.05 - 8.1}), ({}, {}))

    def test_es_zaehlen_zwoelf_stunden(self):
        # Der Wert von 7 Uhr (Nr. 14) gilt für die Stunden Nr. 3 bis 14: Eine wärmere davor zählt nicht mehr dazu
        alt = self.kml.decode("latin-1").split('elementName="TTT">')[1].split("</dwd:value>")[0]
        vorlage = self.kml
        for waermste, erwartet in ((2, {14: 1.5}), (3, {3: 0.5})):
            self.kml = vorlage
            self.kml = self.aendern(alt, "<dwd:value>" + " ".join("281.0" if i == waermste else "280.0" for i in range(180)))
            stunden = self.mit_reihen(TX=[281.5 if i == 14 else "-" for i in range(180)])
            self.assertEqual({i: s.waermer for i, s in enumerate(stunden) if s.waermer}, erwartet)

    def test_gleich_warme_stunden(self):
        # Der Höchstwert zählt bei der letzten davon: So steht er auf den Seiten, solange er noch kommen kann
        self.kml = self.aendern("283.25 283.45 282.95", "283.45 283.45 282.95")
        stunden = self.mit_reihen(TX=[284.15 if i == 26 else "-" for i in range(180)])
        self.assertEqual({i: s.waermer for i, s in enumerate(stunden) if s.waermer}, {21: 0.7})

    def test_ohne_hoechst_und_tiefstwert_gilt_die_vorhersage(self):
        ohne = dwd.einlesen(self.kml, AUSFALL_JETZT)
        self.assertEqual({(s.waermer, s.kaelter) for s in ohne}, {(0.0, 0.0)})
        self.assertEqual(self.mit_reihen(TX=[290.0] * 179, TN=["x"] * 180), ohne)

    def test_regenchance(self):
        self.assertEqual({s.regenchance for s in dwd.einlesen(self.kml, AUSFALL_JETZT)}, {None})
        stunden = self.mit_reihen(R101=["35.00", "-", "0.00", *["100.00"] * 177])
        self.assertEqual([s.regenchance for s in stunden[:4]], [0.35, None, 0.0, 1.0])

    def test_strahlung_in_watt(self):
        # Der DWD nennt kJ/m² in der Stunde, also das 3,6-Fache
        stunden = self.mit_reihen(Rad1h=["720.00", "-", "0.00", *["99999.00"] * 177])
        self.assertEqual([s.strahlung for s in stunden[:4]], [200.0, None, 0.0, None])
        self.assertEqual({s.strahlung for s in dwd.einlesen(self.kml, AUSFALL_JETZT)}, {None})

    def test_luftfeuchte_aus_dem_taupunkt(self):
        # Gegen die Tafel des Sättigungsdampfdrucks über Wasser (hPa): Die Feuchte ist das Verhältnis am Taupunkt und in der Luft
        tafel = {-10: 2.86, 0: 6.11, 10: 12.27, 20: 23.37, 30: 42.43}
        for taupunkt, grad in ((-10, 0), (0, 10), (10, 20), (20, 30), (0, 30)):
            self.assertAlmostEqual(dwd._feuchte(grad + 273.15, taupunkt + 273.15), 100 * tafel[taupunkt] / tafel[grad], delta=0.2)
        erste = dwd.einlesen(self.kml, AUSFALL_JETZT)
        self.assertEqual({s.feuchte for s in erste}, {None})
        kelvin = [round(s.temperatur + 273.15, 2) for s in erste]
        # Gleich warm wie der Taupunkt heißt gesättigt; knapp darüber rundet nur der DWD, weit darüber stimmt etwas nicht
        stunden = self.mit_reihen(Td=[kelvin[0], kelvin[1] + 0.1, "-", kelvin[3] + 5, 30.0, *[kelvin[5] - 3] * 175])
        self.assertEqual([s.feuchte for s in stunden[:5]], [100.0, 100.0, None, None, None])
        self.assertTrue(75 < stunden[5].feuchte < 85)
        self.assertEqual(tuple(replace(s, feuchte=None) for s in stunden), erste)

    def test_sonnenschein(self):
        def gelesen(*sekunden) -> list:
            return [s.sonne for s in self.mit_reihen(SunD1=sekunden)]

        self.assertEqual(gelesen(3600, "-", 900, *[0] * 177), [1.0, None, 0.25] + [0.0] * 177)
        # Ohne ihn (wie in den Beispieldaten) zählt die Bewölkung; die Vorhersage gilt trotzdem
        self.assertEqual({s.sonne for s in dwd.einlesen(self.kml, AUSFALL_JETZT)}, {None})
        for unbrauchbar in ([0] * 179, ["x"] * 180):
            self.assertEqual(set(gelesen(*unbrauchbar)), {None})

    def test_luecken_werden_uebersprungen(self):
        stunden = dwd.einlesen(self.aendern("<dwd:value>283.25 283.05", "<dwd:value>- 283.05"), AUSFALL_JETZT)
        self.assertEqual(len(stunden), 179)
        self.assertEqual(stunden[0].zeit, datetime(2026, 12, 29, 18, 0, tzinfo=WIEN))

    def test_stehengebliebene_vorhersage_gilt_nicht(self):
        # Sie reicht zehn Tage: Ohne diese Prüfung zeigten die Seiten unbemerkt eine tagealte Vorhersage
        dwd.einlesen(self.kml, AUSFALL_JETZT + timedelta(hours=18))
        with self.assertRaisesRegex(modell.DatenFehler, "veraltet"):
            dwd.einlesen(self.kml, AUSFALL_JETZT + timedelta(hours=20))

    def test_unbrauchbare_antworten(self):
        for name, kml in {
            "kein XML": b"<html>",
            "ohne Zeit": self.aendern("<dwd:IssueTime>", "<dwd:X>").replace(b"</dwd:IssueTime>", b"</dwd:X>"),
            "Zeit unlesbar": self.aendern("dwd:IssueTime>2026", "dwd:IssueTime>x2026"),
            "Element fehlt": self.aendern('elementName="ww"', 'elementName="xx"'),
            "zu kurz": self.aendern("<dwd:value>283.25 ", "<dwd:value>"),
            "keine Zahl": self.aendern("<dwd:value>283.25 ", "<dwd:value>x "),
            "nicht in Kelvin": self.aendern("<dwd:value>283.25 ", "<dwd:value>10.1 "),
            "nan": self.aendern("<dwd:value>283.25 ", "<dwd:value>nan "),
        }.items():
            with self.subTest(name), self.assertRaises(modell.DatenFehler):
                dwd.einlesen(kml, AUSFALL_JETZT)

    @staticmethod
    def kmz(**dateien: bytes) -> bytes:
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as archiv:
            for name, inhalt in dateien.items():
                archiv.writestr(name.replace("_", "."), inhalt)
        return puffer.getvalue()

    def test_abruf_entpackt_das_archiv(self):
        antwort = mock.Mock(content=self.kmz(a_kml=self.kml))
        with mock.patch.object(abruf.requests, "get", return_value=antwort) as get:
            self.assertEqual(dwd.lade(), self.kml)
        self.assertIn("/11034/", get.call_args.args[0])
        self.assertIn(dwd.STATION, station.STATIONEN)

    def test_beschaedigtes_archiv_gilt_als_ausfall(self):
        kmz = self.kmz(a_kml=self.kml)
        kaputt = kmz[:200] + b"\xff" * 60 + kmz[260:]
        with self.assertRaises(zlib.error), zipfile.ZipFile(io.BytesIO(kaputt)) as archiv:
            archiv.read("a.kml")  # daran brach der Lauf früher ab
        antwort = mock.Mock(content=kaputt)
        with mock.patch.object(abruf.requests, "get", return_value=antwort), mock.patch.object(abruf.time, "sleep"), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(abruf.AbrufFehler):
            dwd.lade()

    def test_unerwartetes_archiv(self):
        for name, inhalt in {
            "kein Archiv": b"<html>", "leer": self.kmz(), "zwei Dateien": self.kmz(a_kml=b"a", b_kml=b"b"),
            "riesig": self.kmz(a_kml=b"0" * (dwd.MAX_BYTES + 1)), "abgeschnitten": self.kmz(a_kml=self.kml)[:900],
        }.items():
            with self.subTest(name), self.assertRaises(ValueError):
                dwd.entpacken(inhalt)


class ErsatzTest(unittest.TestCase):
    """Welche Quelle gilt, und was von den übrigen aufgehoben wird (sammeln.py, auswahl.py)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ziel = Path(self.tmp.name) / "wetter"
        self.daten = Path(self.tmp.name) / "daten"
        shutil.copytree(AUSFALL, self.daten)

    def erzeugen(self) -> str:
        code, out, err = ausfuehren("--daten", str(self.daten), "--jetzt", AUSFALL_JETZT.isoformat(),
                                    "--ziel", str(self.ziel))
        self.assertEqual(code, 0, err)
        return out + err

    def seite(self, name: str) -> str:
        return (self.ziel / name / "index.html").read_text(encoding="utf-8")

    def neue_ablage(self) -> ablage.Ablage:
        return ablage.auspacken(json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8")))

    def neues_archiv(self) -> dict:
        return json.loads((self.ziel / "archiv.json").read_text(encoding="utf-8"))

    @staticmethod
    def geosphere_ab(beginn: datetime) -> dict:
        d = roh("vorhersage")
        d["timestamps"] = [(beginn + timedelta(hours=i)).isoformat() for i in range(len(d["timestamps"]))]
        d["reference_time"] = (beginn - timedelta(hours=5)).isoformat()
        return d

    def ablegen(self) -> datetime:
        """Alle drei Quellen, um 14 Uhr abgerufen."""
        beginn = datetime(2026, 12, 29, 14, 0, tzinfo=WIEN)
        met = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        a = ablage.Ablage({
            modell.GEOSPHERE: modell.Stand(beginn, geosphere.einlesen(self.geosphere_ab(beginn))),
            modell.METNO: modell.Stand(beginn, metno.stunden_einlesen(met), metno.einlesen(met)),
        })
        (self.daten / "ablage.json").write_text(json.dumps(ablage.packen(a)), encoding="utf-8")
        frueher = {modell.GEOSPHERE: {"2026-12-29T14:00+01:00": {"ab": "2026-12-29T15:00+01:00"}}}
        (self.daten / "archiv.json").write_text(json.dumps(frueher), encoding="utf-8")
        return beginn

    def test_die_geosphere_zuerst_die_anderen_nur_in_die_ablage(self):
        d = self.geosphere_ab(datetime(2026, 12, 29, 21, 0, tzinfo=WIEN))
        (self.daten / "vorhersage.json").write_text(json.dumps(d), encoding="utf-8")
        self.assertNotIn("::warning::", self.erzeugen())
        self.assertIn("Datenquelle: GeoSphere Austria", self.seite("jetzt"))
        neu = self.neue_ablage()
        self.assertEqual(set(neu.staende), set(modell.ABGELEGT))
        self.assertEqual([len(self.neues_archiv()[n]) for n in modell.ARCHIVIERT], [1] * 5)

    def mit_geosphere(self) -> None:
        d = self.geosphere_ab(datetime(2026, 12, 29, 21, 0, tzinfo=WIEN))
        (self.daten / "vorhersage.json").write_text(json.dumps(d), encoding="utf-8")

    def angezeigt(self) -> dict:
        return self.neues_archiv()[modell.ANGEZEIGT]["2026-12-29T21:25+01:00"]

    def test_die_temperatur_kommt_vom_deutschen_wetterdienst(self):
        self.mit_geosphere()
        (self.daten / "nowcast.json").unlink()
        self.assertNotIn("::warning::", self.erzeugen())
        quellen = {n: e["2026-12-29T21:25+01:00"] for n, e in self.neues_archiv().items() if e}
        dwd_, geo, gezeigt = quellen[modell.DWD], quellen[modell.GEOSPHERE], quellen[modell.ANGEZEIGT]
        # Nach einem Tag ist der Abgleich mit dem Messwert abgeklungen
        self.assertEqual(gezeigt["temperatur"][30:], dwd_["temperatur"][30:48])
        self.assertNotEqual(gezeigt["temperatur"][30:], geo["temperatur"][30:48])
        self.assertEqual((gezeigt["vorhersage"], gezeigt["temperatur_von"]), (modell.GEOSPHERE, modell.DWD))
        for name in SEITEN:
            self.assertIn("Datenquelle: GeoSphere Austria – data.hub.geosphere.at · Deutscher Wetterdienst – "
                          "opendata.dwd.de · MET Norway – api.met.no (CC BY 4.0", self.seite(name))

    def test_der_wind_ist_das_mittel_von_geosphere_und_deutschem_wetterdienst(self):
        self.mit_geosphere()
        self.erzeugen()
        geo, dwd_, met, gezeigt = (self.neues_archiv()[n]["2026-12-29T21:25+01:00"]["wind"]
                                   for n in (modell.GEOSPHERE, modell.DWD, modell.METNO, modell.ANGEZEIGT))
        self.assertGreater(max(abs(m - g) for m, g in zip(met[12:48], gezeigt[12:])), 3)  # sonst prüfte das nichts
        for g, d, w in zip(geo[12:48], dwd_[12:48], gezeigt[12:]):  # bis dahin ist der Abgleich mit dem Messwert abgeklungen
            self.assertAlmostEqual(w, (g + d) / 2, delta=0.11)

    def test_wind_bei_einem_ausfall(self):
        # Ohne GeoSphere zählt der Deutsche Wetterdienst allein, ohne beide MET Norway
        for fehlt, quelle in ((), modell.DWD), (("dwd.kml",), modell.METNO):
            for datei in fehlt:
                (self.daten / datei).unlink()
            self.erzeugen()
            archiviert = self.neues_archiv()
            with self.subTest(quelle=quelle):
                self.assertEqual(self.angezeigt()["vorhersage"], quelle)
                self.assertEqual(self.angezeigt()["wind"][12:], archiviert[quelle]["2026-12-29T21:25+01:00"]["wind"][12:48])

    def test_auch_die_spaeteren_tage(self):
        self.mit_geosphere()
        met = json.loads((self.daten / "metno.json").read_text(encoding="utf-8"))
        jeder_tag = {t.datum: t for t in metno.einlesen(met)}
        self.erzeugen()
        je_tag: dict[date, list[float]] = {}
        for s in self.neue_ablage().staende[modell.DWD].stunden:
            je_tag.setdefault(s.zeit.date(), []).append(s.temperatur)
        samstag = date(2027, 1, 2)
        self.assertNotEqual(fmt.grad(jeder_tag[samstag].max), fmt.grad(max(je_tag[samstag])))  # sonst prüfte das nichts
        karte = self.seite("woche").split('Sa <span class="tag-datum">2.1.')[1].split('class="tag"')[0]
        self.assertIn(fmt.grad(max(je_tag[samstag])), karte)
        self.assertIn(fmt.grad(min(je_tag[samstag])), karte)

    def test_temperatur_aus_der_ablage_einen_tag_lang(self):
        self.mit_geosphere()
        (self.daten / "himmel.csv").unlink()  # auch sie kommt vom DWD und stünde sonst in der Fußzeile
        self.erzeugen()
        a = json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8"))
        (self.daten / "dwd.kml").unlink()
        warnung = ("::warning::Wetter: Deutscher Wetterdienst nicht verfügbar (AbrufFehler) – "
                   "Temperatur von GeoSphere Austria.")
        for abgerufen, von in (("2026-12-28T21:25+01:00", modell.DWD), ("2026-12-28T21:24+01:00", modell.GEOSPHERE)):
            with self.subTest(abgerufen=abgerufen):
                a["quellen"][modell.DWD]["abgerufen"] = abgerufen
                (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
                self.assertEqual(warnung in self.erzeugen(), von == modell.GEOSPHERE)
                self.assertEqual(self.angezeigt()["temperatur_von"], von)
                self.assertEqual("Deutscher Wetterdienst" in self.seite("jetzt"), von == modell.DWD)

    def test_temperatur_mit_luecke_gilt_nicht(self):
        self.mit_geosphere()
        self.erzeugen()
        a = json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8"))
        del a["quellen"][modell.DWD]["stunden"][20]
        (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
        (self.daten / "dwd.kml").unlink()
        self.assertIn("– Temperatur von GeoSphere Austria.", self.erzeugen())

    def met_norway_ueberall(self, menge: float, symbol: str) -> None:
        d = json.loads((self.daten / "metno.json").read_text(encoding="utf-8"))
        for eintrag in d["properties"]["timeseries"]:
            if eine := eintrag["data"].get("next_1_hours"):
                eine["summary"]["symbol_code"] = symbol
                eine["details"]["precipitation_amount"] = menge
        (self.daten / "metno.json").write_text(json.dumps(d), encoding="utf-8")

    def dwd_ueberall(self, menge: float, wetter: int) -> None:
        kml = (self.daten / "dwd.kml").read_text(encoding="utf-8")
        for element, wert in (("RR1c", menge), ("ww", wetter)):
            kml = re.sub(rf'(elementName="{element}">\s*<dwd:value>)([^<]*)',
                         lambda m: m[1] + f" {wert}" * len(m[2].split()), kml)
        (self.daten / "dwd.kml").write_text(kml, encoding="utf-8")

    def test_ueber_regen_entscheidet_die_mehrheit(self):
        (self.daten / "nowcast.json").unlink()
        d = self.geosphere_ab(datetime(2026, 12, 29, 21, 0, tzinfo=WIEN))
        reihen = d["features"][0]["properties"]["parameters"]
        n = len(d["timestamps"])
        reihen["tp"]["data"], reihen["sy"]["data"] = [0.4] * n, [8] * n  # leichter Regen in jeder Stunde
        (self.daten / "vorhersage.json").write_text(json.dumps(d), encoding="utf-8")

        def gezeigt() -> tuple:
            return set(self.angezeigt()["niederschlag"]), set(self.angezeigt()["code"])

        self.dwd_ueberall(0.0, 3)
        self.met_norway_ueberall(0.0, "fair_day")
        self.assertNotIn("::warning::", self.erzeugen())
        self.assertEqual(gezeigt()[0], {0.0})
        self.assertNotIn("0,4 mm", self.seite("stunden"))
        a = json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8"))
        self.assertEqual({s[3] for s in a["quellen"][modell.GEOSPHERE]["stunden"]}, {0.4})  # die Ablage behält ihn

        self.met_norway_ueberall(0.8, "rain")
        self.erzeugen()
        self.assertEqual(gezeigt(), ({0.4}, {8}))
        self.assertEqual(self.seite("stunden").count("0,4 mm"), 8)
        self.met_norway_ueberall(0.0, "fair_day")
        self.dwd_ueberall(1.2, 61)
        self.erzeugen()
        self.assertEqual(gezeigt(), ({0.5}, {8}))

        # Ohne MET Norway zählt seine letzte Vorhersage noch einen Tag, danach nur noch die beiden anderen
        (self.daten / "metno.json").unlink()
        for abgerufen, menge in (("2026-12-28T21:25+01:00", 0.5), ("2026-12-28T21:24+01:00", 0.8)):
            with self.subTest(abgerufen=abgerufen):
                a["quellen"][modell.METNO].update(abgerufen=abgerufen, gueltig_bis=None)
                (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
                self.assertIn("MET Norway nicht verfügbar", self.erzeugen())
                self.assertEqual(gezeigt()[0], {menge})

    def test_bei_tag_entscheidet_der_sonnenschein(self):
        # Dünne hohe Wolken: Alle drei melden „bedeckt“, und doch scheint die Sonne
        (self.daten / "nowcast.json").unlink()
        d = self.geosphere_ab(datetime(2026, 12, 29, 21, 0, tzinfo=WIEN))
        reihen, n = d["features"][0]["properties"]["parameters"], len(d["timestamps"])
        reihen["tp"]["data"], reihen["sy"]["data"], reihen["sund"] = [0.0] * n, [5] * n, {"data": [2880.0] * n}
        self.dwd_ueberall(0.0, 3)
        kml = (self.daten / "dwd.kml").read_text(encoding="utf-8")
        ww = '<dwd:Forecast dwd:elementName="ww">'
        sund1 = ww.replace("ww", "SunD1") + "<dwd:value>" + "3600 " * 180 + "</dwd:value></dwd:Forecast>"
        (self.daten / "dwd.kml").write_text(kml.replace(ww, sund1 + ww), encoding="utf-8")
        self.met_norway_ueberall(0.0, "cloudy")
        met = json.loads((self.daten / "metno.json").read_text(encoding="utf-8"))
        for eintrag in met["properties"]["timeseries"]:
            eintrag["data"].setdefault("instant", {}).setdefault("details", {}).update(
                cloud_area_fraction_low=0.0, cloud_area_fraction_medium=0.0, cloud_area_fraction_high=100.0)
        (self.daten / "metno.json").write_text(json.dumps(met), encoding="utf-8")

        def mittags_und_nachts() -> tuple:
            (self.daten / "vorhersage.json").write_text(json.dumps(d), encoding="utf-8")
            self.assertNotIn("::warning::", self.erzeugen())
            codes = self.angezeigt()["code"]  # ab 22 Uhr
            return codes[14], codes[26]

        self.assertEqual(mittags_und_nachts(), (2, 5))  # 80, 100 und 36 % Sonnenschein: heiter
        karte = self.seite("woche").split('Mi <span class="tag-datum">30.12.')[1].split('class="tag"')[0]
        self.assertIn(symbole.svg(wettercodes.symbol(2), 150, layout.HINTERGRUND), karte)
        del reihen["sund"]
        self.assertEqual(mittags_und_nachts(), (4, 5))  # jetzt sagt die GeoSphere „bedeckt“, MET Norway stark bewölkt

    def test_warnung_wenn_eine_stimme_fehlt(self):
        self.mit_geosphere()
        self.assertNotIn("::warning::", self.erzeugen())
        d = json.loads((self.daten / "metno.json").read_text(encoding="utf-8"))
        for eintrag in d["properties"]["timeseries"][11:]:
            eintrag["data"].pop("next_1_hours", None)
        (self.daten / "metno.json").write_text(json.dumps(d), encoding="utf-8")
        meldungen = self.erzeugen()
        self.assertEqual(meldungen.count("::warning::"), 1)
        self.assertIn("::warning::Wetter: MET Norway ohne Stundenwerte – Regen und Bewölkung ohne diese Quelle.",
                      meldungen)
        self.assertEqual(self.neue_ablage().staende[modell.METNO].tage, metno.einlesen(d))  # die Tage gelten trotzdem
        (self.daten / "dwd.kml").unlink()
        self.assertIn("::warning::Wetter: Deutscher Wetterdienst ohne Stundenwerte – Regen und Bewölkung ohne diese Quelle.",
                      self.erzeugen())

    def test_ablage_von_frueher_ohne_bloecke(self):
        self.erzeugen()
        a = json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8"))
        neu = ablage.auspacken(a).staende[modell.METNO].tage
        self.assertTrue(all(t.bloecke for t in neu))
        a["quellen"][modell.METNO]["tage"] = [t[:5] for t in a["quellen"][modell.METNO]["tage"]]
        self.assertEqual(ablage.auspacken(a).staende[modell.METNO].tage, tuple(replace(t, bloecke=()) for t in neu))

    def test_bei_einem_ausfall_stimmt_die_geosphere_noch_einen_tag_lang_mit(self):
        (self.daten / "nowcast.json").unlink()
        beginn = datetime(2026, 12, 29, 21, 0, tzinfo=WIEN)
        nass = tuple(modell.Stunde(beginn + timedelta(hours=i), -9.0, 8, False, 0.4) for i in range(60))
        self.dwd_ueberall(0.0, 3)
        self.met_norway_ueberall(0.8, "rain")
        self.erzeugen()  # von ihr ist nichts abgelegt: Zu zweit müssen beide Regen sehen
        temperaturen = self.angezeigt()["temperatur"]
        self.assertEqual(set(self.angezeigt()["niederschlag"]), {0.0})
        for alter, menge in ((timedelta(hours=24), 0.4), (timedelta(hours=24, minutes=1), 0.0)):
            with self.subTest(alter=alter):
                a = ablage.packen(abgelegt(modell.GEOSPHERE, nass, AUSFALL_JETZT - alter))
                (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
                meldungen = self.erzeugen()
                self.assertIn("Ersatz: Deutscher Wetterdienst.", meldungen)
                self.assertEqual(meldungen.count("::warning::"), 1)
                self.assertEqual(set(self.angezeigt()["niederschlag"]), {menge})
                self.assertEqual(self.angezeigt()["temperatur"], temperaturen)  # die bleibt vom DWD

    def test_dann_der_deutsche_wetterdienst(self):
        beginn = self.ablegen()
        meldungen = self.erzeugen()
        self.assertIn("::warning::Wetter: GeoSphere-Vorhersage nicht verfügbar (AbrufFehler) – "
                      "Ersatz: Deutscher Wetterdienst.", meldungen)
        self.assertEqual(meldungen.count("::warning::"), 1)
        for name in SEITEN:
            self.assertIn("Stand 21:20 Uhr", self.seite(name))
            self.assertNotIn("Vorhersage vom", self.seite(name))
        w, _ = self.lauf()
        self.assertEqual([t.quelle for t in w.tage_ab_heute(7)], [modell.DWD] * 3 + [modell.METNO] * 4)
        self.assertEqual(self.seite("stunden").count('class="std-zeit"'), 8)
        self.assertEqual(self.seite("woche").count('class="tag"'), 7)
        # Von der ausgefallenen Quelle bleibt der vorige Stand, die anderen sind neu
        neu = self.neue_ablage()
        self.assertEqual({n: s.abgerufen for n, s in neu.staende.items()},
                         {modell.GEOSPHERE: beginn, modell.DWD: AUSFALL_JETZT, modell.METNO: AUSFALL_JETZT,
                          modell.NOWCAST: AUSFALL_JETZT})
        self.assertEqual(list(self.neues_archiv()[modell.GEOSPHERE]), ["2026-12-29T14:00+01:00"])

    def test_beim_deutschen_wetterdienst_fehlt_der_regen_der_spaeteren_tage_nicht(self):
        # Seine Stunden nennen so weit voraus kaum noch Regen; in dieser Woche sagt MET Norway welchen an
        def tage() -> list[modell.Tag]:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                w, _, _ = erstelle_wetter.wetter_laden(str(self.daten), AUSFALL_JETZT)
            return list(w.tage_ab_heute(7))

        met = {t.datum: t for t in metno.einlesen(json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8")))}
        ausfall = tage()
        self.assertGreater(sum(t.niederschlag or 0 for t in ausfall[3:]), 1)  # sonst prüfte das nichts
        self.assertEqual([(t.code, t.niederschlag) for t in ausfall[3:]],
                         [(met[t.datum].code, met[t.datum].niederschlag) for t in ausfall[3:]])
        # So sähe die Woche auch ohne Ausfall aus, samt der Temperatur vom Deutschen Wetterdienst
        self.mit_geosphere()
        self.assertEqual(ausfall[3:], tage()[3:])
        # Ohne MET Norway bleiben seine Stunden, damit die Woche nicht kürzer wird
        (self.daten / "vorhersage.json").unlink()
        (self.daten / "metno.json").unlink()
        self.assertEqual([t.quelle for t in tage()], [modell.DWD] * 7)
        self.dwd_ueberall(0.0, 61)  # Regen ohne Menge: Auch an diesen Tagen passen Symbol und Niederschlag zusammen
        self.assertEqual({(t.code, t.niederschlag) for t in tage()}, {(4, 0.0)})

    def lauf(self, jetzt: datetime = AUSFALL_JETZT) -> tuple[modell.Wetter, str]:
        """Was die Seiten zeigen, samt der Meldungen; geschrieben wird nichts."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            w, _, _ = erstelle_wetter.wetter_laden(str(self.daten), jetzt)
        return w, out.getvalue()

    def test_ohne_met_norway_kommen_die_uebrigen_tage_vom_deutschen_wetterdienst(self):
        def woche(w: modell.Wetter) -> list[tuple]:
            return [(t.datum.isoformat()[5:], t.code, round(t.min, 2), round(t.max, 2), round(t.niederschlag, 2))
                    for t in w.tage_ab_heute(7)]

        self.mit_geosphere()
        (self.daten / "metno.json").unlink()
        w, meldungen = self.lauf()
        self.assertIn("::warning::Wetter: MET Norway nicht verfügbar (AbrufFehler) – spätere Tage vom Deutschen Wetterdienst.",
                      meldungen)
        self.assertEqual(w.quelle, modell.GEOSPHERE)
        self.assertEqual([t.quelle for t in w.tage_ab_heute(7)], [modell.GEOSPHERE] * 3 + [modell.DWD] * 4)
        self.assertEqual(w.quellen, (modell.GEOSPHERE, modell.DWD))
        self.erzeugen()
        self.assertEqual(self.seite("woche").count('class="tag"'), 7)
        self.assertEqual(self.angezeigt()["vorhersage"], modell.GEOSPHERE)
        # Diese Tage sehen so aus, als führte er selbst (die GeoSphere stimmt dann aus der Ablage mit)
        shutil.copy(self.ziel / "vorhersage.json", self.daten / "ablage.json")
        (self.daten / "vorhersage.json").unlink()
        fuehrend, meldungen = self.lauf()
        self.assertEqual((fuehrend.quelle, woche(fuehrend)[3:]), (modell.DWD, woche(w)[3:]))
        self.assertIn("spätere Tage vom Deutschen Wetterdienst.", meldungen)
        # Fehlt auch er, reicht die Vorschau nur so weit wie die der GeoSphere
        self.mit_geosphere()
        for datei in ("dwd.kml", "ablage.json"):
            (self.daten / datei).unlink()
        w, meldungen = self.lauf()
        self.assertIn("MET Norway nicht verfügbar (AbrufFehler) – Vorschau nur so weit wie GeoSphere Austria.", meldungen)
        self.assertEqual(len(w.tage_ab_heute(7)), 3)

    def test_auch_an_diesen_tagen_passen_symbol_und_menge_zusammen(self):
        # Der Deutsche Wetterdienst nennt oft Regen und dazu 0,0 mm
        self.mit_geosphere()
        self.erzeugen()
        a = self.neue_ablage()
        dwd_ = a.staende[modell.DWD]
        for menge, code, summe in ((0.0, 4, 0.0), (0.5, 8, 12.0)):
            stunden = tuple(replace(s, code=8, niederschlag=menge) for s in dwd_.stunden)
            staende = {modell.GEOSPHERE: a.staende[modell.GEOSPHERE], modell.DWD: replace(dwd_, stunden=stunden)}
            with contextlib.redirect_stdout(io.StringIO()):
                w = auswahl.zeigen(replace(a, staende=staende), {modell.METNO: abruf.AbrufFehler("aus")}, AUSFALL_JETZT)
            self.assertEqual({(t.quelle, t.code, t.niederschlag) for t in w.tage_ab_heute(7)[4:]}, {(modell.DWD, code, summe)})

    def test_am_vormittag_reicht_die_geosphere_allein_nicht(self):
        # Ihr Lauf endet dann übermorgen vor 18 Uhr: Ohne die übrigen Tage gäbe es gar keine neuen Seiten
        d = self.geosphere_ab(datetime(2026, 12, 29, 21, 0, tzinfo=WIEN))
        d["timestamps"] = d["timestamps"][:35]
        for reihe in d["features"][0]["properties"]["parameters"].values():
            reihe["data"] = reihe["data"][:35]
        (self.daten / "vorhersage.json").write_text(json.dumps(d), encoding="utf-8")
        (self.daten / "metno.json").unlink()
        w, _ = self.lauf()
        self.assertEqual([t.quelle for t in w.tage_ab_heute(7)], [modell.GEOSPHERE] * 2 + [modell.DWD] * 5)
        self.assertEqual([t.datum for t in w.tage_ab_heute(7)], [date(2026, 12, 29) + timedelta(days=i) for i in range(7)])

    def test_wo_die_letzten_tage_von_met_norway_enden_geht_es_weiter(self):
        self.mit_geosphere()
        self.erzeugen()
        a = json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8"))
        a["quellen"][modell.METNO]["tage"] = [t for t in a["quellen"][modell.METNO]["tage"] if t[0] <= "2027-01-02"]
        a["quellen"][modell.METNO]["gueltig_bis"] = None
        (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
        (self.daten / "metno.json").unlink()
        w, meldungen = self.lauf(AUSFALL_JETZT + timedelta(minutes=10))
        self.assertIn("spätere Tage vom letzten Abruf.", meldungen)
        self.assertEqual([t.quelle for t in w.tage_ab_heute(7)], [modell.GEOSPHERE] * 3 + [modell.METNO] * 2 + [modell.DWD] * 2)

    def test_met_norway_mit_zu_wenigen_tagen_gilt_als_ausgefallen(self):
        self.mit_geosphere()
        self.erzeugen()
        shutil.copy(self.ziel / "vorhersage.json", self.daten / "ablage.json")
        spaeter = AUSFALL_JETZT + timedelta(minutes=10)
        gut = self.neue_ablage().staende[modell.METNO]
        d = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        # Bis zum sechsten Tag nach heute (4.1.) reicht die Woche auf den Seiten
        for letzter, brauchbar in (("2027-01-04", True), ("2027-01-03", False)):
            with self.subTest(letzter=letzter):
                kurz = [e for e in d["properties"]["timeseries"] if e["time"] < f"{letzter}T19"]
                (self.daten / "metno.json").write_text(json.dumps({"properties": {"timeseries": kurz}}), encoding="utf-8")
                w, meldungen = self.lauf(spaeter)
                self.assertEqual("MET Norway nicht verfügbar (DatenFehler) – spätere Tage vom letzten Abruf." in meldungen,
                                 not brauchbar)
                self.assertEqual("MET Norway nicht verwendbar (DatenFehler)" in meldungen, not brauchbar)
                self.assertEqual(len(w.tage_ab_heute(7)), 7)
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    _, neu, _ = erstelle_wetter.wetter_laden(str(self.daten), spaeter)
                self.assertEqual(neu.staende[modell.METNO] == gut, not brauchbar)  # die gute bleibt

    def test_unerwarteter_aufbau_haelt_nur_diese_quelle_auf(self):
        self.mit_geosphere()
        for datei in ("messung.json", "himmel.csv", "vorhersage.json", "nowcast.json", "dwd.kml", "metno.json"):
            echt = erstelle_wetter._datei

            def unerwartet(verzeichnis: str, name: str):
                if name == datei:
                    raise AttributeError("geheim")
                return echt(verzeichnis, name)

            with self.subTest(datei=datei), mock.patch.object(erstelle_wetter, "_datei", unerwartet):
                meldungen = self.erzeugen()
                self.assertIn("nicht verwendbar (AttributeError).", meldungen)
                self.assertNotIn("geheim", meldungen)
                self.assertEqual(self.seite("woche").count('class="tag"'), 7)
        # So etwa, wenn ein Wetterdienst seine Antwort umbaut
        (self.daten / "metno.json").write_text('{"properties": {"timeseries": [{"time": "2026-12-29T20:00Z", "data": "neu"}]}}',
                                               encoding="utf-8")
        self.assertIn("MET Norway nicht verwendbar (AttributeError).", self.erzeugen())

    def test_dann_met_norway(self):
        for fall in ("fehlt", "veraltet"):
            with self.subTest(dwd=fall):
                if fall == "fehlt":
                    (self.daten / "dwd.kml").unlink()
                else:
                    kml = (AUSFALL / "dwd.kml").read_bytes().replace(b"IssueTime>2026-12-29", b"IssueTime>2026-12-27")
                    (self.daten / "dwd.kml").write_bytes(kml)
                meldungen = self.erzeugen()
                self.assertIn("Deutscher Wetterdienst nicht verwendbar", meldungen)
                self.assertIn("Ersatz: MET Norway.", meldungen)
                self.assertEqual(self.angezeigt()["vorhersage"], modell.METNO)
                self.assertEqual(self.seite("stunden").count('class="std-zeit"'), 8)
                self.assertEqual(self.seite("woche").count('class="tag"'), 7)
                self.assertNotIn(modell.DWD, self.neue_ablage().staende)

    def test_alles_ausgefallen(self):
        self.ablegen()
        (self.daten / "dwd.kml").unlink()
        (self.daten / "metno.json").unlink()
        meldungen = self.erzeugen()
        self.assertIn("letzte Vorhersage vom 29.12., 14:00 Uhr verwendet (GeoSphere Austria)", meldungen)
        self.assertIn("Vorhersage vom 29.12., 14:00 Uhr · Datenquelle: GeoSphere Austria", self.seite("jetzt"))
        self.assertIn("spätere Tage vom letzten Abruf", meldungen)
        self.assertEqual(self.seite("woche").count('class="tag"'), 7)

    def test_met_norway_erst_nach_der_ablaufzeit_wieder_fragen(self):
        """Bis dahin gilt der abgelegte Stand, ohne Warnung und auch als Ersatz; danach zählt wieder nur ein neuer Abruf."""
        abgerufen = AUSFALL_JETZT - timedelta(minutes=30)
        met = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        for minuten, erneut in ((1, False), (0, True), (-1, True)):
            with self.subTest(noch_gueltig_minuten=minuten):
                bis = AUSFALL_JETZT + timedelta(minutes=minuten)
                stand = modell.Stand(abgerufen, metno.stunden_einlesen(met), metno.einlesen(met), bis)
                a = ablage.packen(ablage.Ablage({modell.METNO: stand}))
                (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
                meldungen = self.erzeugen()
                self.assertNotIn("MET Norway nicht", meldungen)
                self.assertEqual("MET Norway vom 29.12., 20:55 Uhr gilt noch bis 21:26 Uhr." in meldungen, not erneut)
                neu = self.neue_ablage().staende[modell.METNO]
                self.assertEqual(neu.abgerufen, AUSFALL_JETZT if erneut else abgerufen)
                self.assertEqual(neu.gueltig_bis, None if erneut else bis)
                self.assertEqual(self.seite("woche").count('class="tag"'), 7)
                # Im Archiv fehlt MET Norway trotzdem nicht: Sonst käme es dort nur auf jeden zweiten Eintrag
                eintrag = self.neues_archiv()[modell.METNO]["2026-12-29T21:25+01:00"]
                self.assertEqual((eintrag["ab"], len(eintrag["temperatur"])), ("2026-12-29T22:00+01:00", 48))

    def test_noch_gueltige_met_vorhersage_als_ersatz(self):
        met = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        stand = modell.Stand(AUSFALL_JETZT - timedelta(minutes=30), metno.stunden_einlesen(met), metno.einlesen(met),
                             AUSFALL_JETZT + timedelta(minutes=1))
        (self.daten / "ablage.json").write_text(json.dumps(ablage.packen(ablage.Ablage({modell.METNO: stand}))),
                                                encoding="utf-8")
        for datei in ("dwd.kml", "metno.json"):  # MET Norway wird gar nicht erst gefragt
            (self.daten / datei).unlink()
        self.assertIn("Ersatz: MET Norway.", self.erzeugen())
        self.assertEqual(self.angezeigt()["vorhersage"], modell.METNO)

    def test_jede_seite_sagt_wenn_die_messstation_ausgefallen_ist(self):
        hinweis = "Messstation ausgefallen · "
        self.erzeugen()
        for name in SEITEN:
            self.assertNotIn("Messstation", self.seite(name))
        (self.daten / "messung.json").unlink()
        self.erzeugen()
        for name in SEITEN:
            self.assertIn(f'<footer class="fuss">{hinweis}Datenquelle: ', self.seite(name))
        # Auch zusammen mit dem Hinweis auf eine alte Vorhersage
        shutil.copy(self.ziel / "vorhersage.json", self.daten / "ablage.json")
        for datei in ("dwd.kml", "metno.json"):
            (self.daten / datei).unlink()
        self.erzeugen()
        for name in SEITEN:
            self.assertIn(f'<footer class="fuss">{hinweis}Vorhersage vom 29.12., 21:25 Uhr · Datenquelle: ', self.seite(name))

    def test_fusszeile_nennt_wer_beigetragen_hat(self):
        """Quellenangabe nach CC BY 4.0: jeder Wetterdienst, von dem etwas auf den Seiten steht, sonst keiner."""
        self.mit_geosphere()
        (self.daten / "voll").mkdir()
        namen = ("messung.json", "himmel.csv", "vorhersage.json", "nowcast.json", "dwd.kml", "metno.json")
        for datei in namen:
            shutil.move(self.daten / datei, self.daten / "voll" / datei)
        geo, dwd_, met = "GeoSphere Austria", "Deutscher Wetterdienst", "MET Norway"
        for fehlt, erwartet in (
                ((), (geo, dwd_, met)), (("vorhersage.json",), (geo, dwd_, met)),
                (("vorhersage.json", "messung.json"), (geo, dwd_, met)),  # noch der Nowcast
                (("vorhersage.json", "nowcast.json"), (geo, dwd_, met)),  # noch die Messung
                (("vorhersage.json", "messung.json", "nowcast.json"), (dwd_, met)),
                (("messung.json", "nowcast.json"), (geo, dwd_, met)),  # von ihr nur die Vorhersage
                (("himmel.csv",), (geo, dwd_, met)), (("vorhersage.json", "himmel.csv"), (geo, dwd_, met)),
                (("dwd.kml",), (geo, dwd_, met)), (("dwd.kml", "himmel.csv"), (geo, met)),  # die Bewölkung kommt auch vom DWD
                (("metno.json",), (geo, dwd_)), (("metno.json", "dwd.kml", "himmel.csv"), (geo,))):
            with self.subTest(fehlt=fehlt):
                for datei in namen:
                    (self.daten / datei).unlink(missing_ok=True)
                    if datei not in fehlt:
                        shutil.copy(self.daten / "voll" / datei, self.daten)
                self.erzeugen()
                for name in SEITEN:
                    fuss = self.seite(name).split('<footer class="fuss">')[1].split("</footer>")[0]
                    self.assertEqual(tuple(n for n in (geo, dwd_, met) if n in fuss), erwartet)
                    self.assertEqual(fuss.startswith("Datenquelle: "), "messung.json" not in fehlt)
                    self.assertTrue(fuss.endswith(" (CC BY 4.0, Daten bearbeitet)"), fuss)

    def test_ablaufzeit_hilft_einer_zu_kurzen_vorhersage_nicht(self):
        # Ohne genug Stunden taugt der Stand nicht als Ersatz: Dann lieber gleich noch einmal fragen
        met = json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8"))
        stand = modell.Stand(AUSFALL_JETZT - timedelta(minutes=30), (), metno.einlesen(met), AUSFALL_JETZT + timedelta(minutes=1))
        (self.daten / "ablage.json").write_text(json.dumps(ablage.packen(ablage.Ablage({modell.METNO: stand}))),
                                                encoding="utf-8")
        self.erzeugen()
        self.assertEqual(self.neue_ablage().staende[modell.METNO].abgerufen, AUSFALL_JETZT)

    def test_zu_kurze_vorhersage_der_geosphere_zaehlt_als_ausfall(self):
        # Die Daten vom 03.12. sind gültig, liegen aber ganz in der Vergangenheit
        beginn = self.ablegen()
        kurz = {**roh("vorhersage"), "reference_time": AUSFALL_JETZT.isoformat()}
        (self.daten / "vorhersage.json").write_text(json.dumps(kurz), encoding="utf-8")
        self.assertIn("nicht verfügbar (DatenFehler) – Ersatz: Deutscher Wetterdienst.", self.erzeugen())
        self.assertEqual(self.neue_ablage().staende[modell.GEOSPHERE].abgerufen, beginn)  # die gute bleibt

    def nowcast(self) -> dict:
        return json.loads((AUSFALL / "nowcast.json").read_text(encoding="utf-8"))

    def test_nowcast(self):
        d = self.nowcast()
        d["features"][0]["properties"]["parameters"]["rr"]["data"] = [9.0] + [0.1 * i for i in range(1, 11)]
        stunden = nowcast.einlesen(d)
        self.assertEqual([s.zeit.hour for s in stunden], [22, 23, 0])
        self.assertEqual([s.temperatur for s in stunden], [8.52, 7.45, 7.06])
        # Die Viertelstunden vor 22 Uhr fehlen schon; 22:15 bis 23:00 ergeben die Menge bei 23 Uhr
        self.assertIsNone(stunden[0].niederschlag)
        self.assertAlmostEqual(stunden[1].niederschlag, 0.1 + 0.2 + 0.3 + 0.4)
        self.assertAlmostEqual(stunden[1].wind, 5.74 * 3.6)
        self.assertAlmostEqual(stunden[1].boeen, 9.21 * 3.6)
        self.assertIsNone(stunden[1].code)

    def mit_regen(self, menge: float) -> dict:
        d = self.nowcast()
        d["features"][0]["properties"]["parameters"]["rr"]["data"] = [menge / 4] * len(d["timestamps"])
        return d

    def test_nowcast_auf_den_seiten(self):
        self.erzeugen()
        trocken = {name: self.seite(name) for name in SEITEN}
        neu = self.neue_ablage()
        # Ablage und Archiv behalten die Werte, wie sie kamen
        self.assertEqual(neu.staende[modell.NOWCAST].stunden[0].temperatur, 8.52)
        self.assertEqual(self.neues_archiv()[modell.NOWCAST]["2026-12-29T21:25+01:00"]["temperatur"], [8.5, 7.5, 7.1])
        self.assertNotIn("1,2 mm", trocken["stunden"])
        (self.daten / "nowcast.json").write_text(json.dumps(self.mit_regen(1.2)), encoding="utf-8")
        self.erzeugen()
        # 23 und 24 Uhr; für 22 Uhr kennt der Nowcast nicht mehr die ganze Menge
        self.assertEqual(self.seite("stunden").count("1,2 mm"), 2)
        self.assertEqual(self.seite("uebersicht").count("1,2 mm"), 2)
        self.assertEqual(self.seite("uebersicht").count("2,4 mm"), 1)  # heute: beide Stunden bis Mitternacht
        self.assertEqual(self.neue_ablage().staende[modell.DWD], neu.staende[modell.DWD])

    def test_ohne_nowcast_keine_warnung(self):
        for fall in ("fehlt", "veraltet"):
            with self.subTest(nowcast=fall):
                (self.daten / "nowcast.json").unlink(missing_ok=True)
                if fall == "veraltet":
                    d = self.nowcast()
                    d["timestamps"] = [z.replace("12-29", "12-28") for z in d["timestamps"]]
                    (self.daten / "nowcast.json").write_text(json.dumps(d), encoding="utf-8")
                meldungen = self.erzeugen()
                self.assertIn("Wetter: GeoSphere-Nowcast nicht verwendbar", meldungen)
                self.assertEqual(meldungen.count("::warning::"), 1)  # nur die zum Ausfall der Vorhersage
                self.assertNotIn(modell.NOWCAST, self.neue_ablage().staende)

    def test_nowcast_aus_der_ablage_nur_eine_stunde_lang(self):
        (self.daten / "nowcast.json").write_text(json.dumps(self.mit_regen(1.2)), encoding="utf-8")
        self.erzeugen()
        (self.daten / "nowcast.json").unlink()
        a = json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8"))
        for abgerufen, zaehlt in (("2026-12-29T20:25+01:00", True), ("2026-12-29T20:24+01:00", False)):
            a["quellen"][modell.NOWCAST]["abgerufen"] = abgerufen
            (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
            self.erzeugen()
            self.assertEqual("1,2 mm" in self.seite("stunden"), zaehlt, abgerufen)

    def test_nowcast_ist_nie_der_ersatz(self):
        # Auch nicht, wenn er lang genug wäre: Ohne Wettersymbol lässt sich keine Seite zeichnen
        beginn = datetime(2026, 12, 29, 21, 0, tzinfo=WIEN)
        stunden = tuple(modell.Stunde(beginn + timedelta(hours=i), 5.0, None, False, 0.0) for i in range(80))
        a = ablage.Ablage({modell.NOWCAST: modell.Stand(beginn, stunden)})
        (self.daten / "ablage.json").write_text(json.dumps(ablage.packen(a)), encoding="utf-8")
        for datei in ("dwd.kml", "metno.json", "nowcast.json"):
            (self.daten / datei).unlink()
        code, _, err = ausfuehren("--daten", str(self.daten), "--jetzt", AUSFALL_JETZT.isoformat(),
                                  "--ziel", str(self.ziel))
        self.assertEqual(code, 2, err)

    def test_letzte_messung_aus_der_ablage(self):
        self.erzeugen()
        frisch = self.neue_ablage()
        self.assertEqual(frisch.messung.zeit, datetime(2026, 12, 29, 21, 20, tzinfo=WIEN))
        mit = {name: self.seite(name) for name in SEITEN}
        (self.daten / "messung.json").unlink()
        shutil.copy(self.ziel / "vorhersage.json", self.daten / "ablage.json")
        self.assertIn("Messwerte nicht verfügbar (AbrufFehler) – letzte Messung von 21:20 Uhr verwendet.",
                      self.erzeugen())
        self.assertEqual({name: self.seite(name) for name in SEITEN}, mit)
        self.assertEqual(self.neue_ablage().messung, frisch.messung)
        # Älter als zwei Stunden gilt sie nicht mehr
        alt = json.loads((self.daten / "ablage.json").read_text(encoding="utf-8"))
        alt["messung"][0] = "2026-12-29T19:20+01:00"
        (self.daten / "ablage.json").write_text(json.dumps(alt), encoding="utf-8")
        self.assertIn("Messwerte nicht verfügbar (AbrufFehler) – Werte aus der Vorhersage.", self.erzeugen())
        self.assertIn("Messstation ausgefallen", self.seite("jetzt"))

    def test_veraltete_messung(self):
        # Die Station antwortet, aber mit einem alten Wert
        messung = json.loads((AUSFALL / "messung.json").read_text(encoding="utf-8"))
        messung["timestamps"] = ["2026-12-29T17:00+00:00"]
        (self.daten / "messung.json").write_text(json.dumps(messung), encoding="utf-8")
        self.assertIn("::warning::Wetter: Messwerte veraltet – Werte aus der Vorhersage.", self.erzeugen())
        self.assertIn("Messstation ausgefallen", self.seite("jetzt"))

    def gemessen(self, **werte: float) -> None:
        d = json.loads((AUSFALL / "messung.json").read_text(encoding="utf-8"))
        for name, wert in werte.items():
            d["features"][0]["properties"]["parameters"][name]["data"] = [wert]
        (self.daten / "messung.json").write_text(json.dumps(d), encoding="utf-8")

    def bewoelkung(self, prozent: int) -> None:
        text = (AUSFALL / "himmel.csv").read_text(encoding="utf-8").replace("19:00;90", f"19:00;{prozent}")
        (self.daten / "himmel.csv").write_text(text, encoding="utf-8")

    def jetzt_steht(self) -> str:
        return re.search(r'class="j-text">([^<]*)<', self.seite("jetzt"))[1]

    def test_ob_es_gerade_regnet_sagt_die_station(self):
        self.dwd_ueberall(0.0, 3)
        self.met_norway_ueberall(0.0, "cloudy")
        self.gemessen(RR=0.2)
        self.assertEqual(self.erzeugen().count("::warning::"), 1)  # nur die zum Ausfall der GeoSphere
        self.assertEqual(self.jetzt_steht(), "Regen")  # 0,2 mm in zehn Minuten, also 1,2 mm in der Stunde
        # Die laufende Stunde ist damit nass, die danach nicht
        self.assertEqual((self.angezeigt()["niederschlag"][:3], self.angezeigt()["code"][0]), ([0.2, 0.0, 0.0], 8))
        self.assertEqual(self.neue_ablage().staende[modell.DWD].stunden[0].niederschlag, 0.0)  # abgelegt wie vorhergesagt
        # Schlägt nur der Regenmelder an, ist noch nichts messbar; auch dann ist die laufende Stunde nass
        (self.daten / "nowcast.json").unlink()
        self.gemessen(RR=0.0, RRM=7)
        self.erzeugen()
        self.assertEqual(self.jetzt_steht(), "Leichter Regen")
        self.assertEqual((self.angezeigt()["niederschlag"][:3], self.angezeigt()["code"][0]), ([0.1, 0.0, 0.0], 8))
        self.assertIn("Niederschlag bis 24 Uhr 0,1 mm", self.seite("jetzt"))
        shutil.copy(AUSFALL / "nowcast.json", self.daten)
        # Umgekehrt: vorhergesagt, aber es fällt nichts
        (self.daten / "nowcast.json").unlink()
        self.dwd_ueberall(1.2, 61)
        self.met_norway_ueberall(1.2, "rain")
        self.gemessen()
        self.erzeugen()
        self.assertEqual(self.jetzt_steht(), "Stark bewölkt")
        self.assertEqual(self.angezeigt()["niederschlag"][0], 1.2)

    def test_wie_bewoelkt_es_gerade_ist_sagt_die_meldung(self):
        self.dwd_ueberall(0.0, 3)
        self.met_norway_ueberall(0.0, "cloudy")
        self.erzeugen()
        self.assertEqual(self.neue_ablage().himmel, modell.Himmel(datetime(2026, 12, 29, 20, 0, tzinfo=WIEN), 4))
        ohne = self.angezeigt()["code"]
        self.bewoelkung(0)  # um 20 Uhr wolkenlos
        self.erzeugen()
        mit = self.angezeigt()["code"]
        self.assertIn(self.jetzt_steht(), ("Überwiegend klar", "Teilweise bewölkt"))
        self.assertLess(mit[0], ohne[0])
        self.assertEqual(mit[8:], ohne[8:])  # am Morgen gilt die Vorhersage
        # Fehlt die Meldung, zählt die abgelegte noch sechs Stunden
        a = json.loads((self.ziel / "vorhersage.json").read_text(encoding="utf-8"))
        (self.daten / "himmel.csv").unlink()
        for zeit, zaehlt in (("2026-12-29T20:00+01:00", True), ("2026-12-29T15:25+01:00", True),
                             ("2026-12-29T15:24+01:00", False)):
            with self.subTest(zeit=zeit), mock.patch.object(himmel, "ABKLINGEN", 0.9):
                a["himmel"][0] = zeit
                (self.daten / "ablage.json").write_text(json.dumps(a), encoding="utf-8")
                meldungen = self.erzeugen()
                self.assertIn("Wetter: Wolkenbeobachtung nicht verwendbar (AbrufFehler).", meldungen)
                self.assertEqual(meldungen.count("::warning::"), 1)
                self.assertEqual(self.angezeigt()["code"][0] < 4, zaehlt)
                self.assertEqual(self.neue_ablage().himmel.code, 1)  # bleibt abgelegt
        self.bewoelkung(100)
        self.erzeugen()
        self.assertEqual(self.neue_ablage().himmel.code, 5)  # eine neue ersetzt sie

    def test_station_ohne_gueltige_werte(self):
        self.gemessen(TL=None)
        d = json.loads((self.daten / "messung.json").read_text(encoding="utf-8"))
        d["features"].pop()  # die zweite Station
        (self.daten / "messung.json").write_text(json.dumps(d), encoding="utf-8")
        self.assertIn("Messwerte nicht verfügbar (DatenFehler) – Werte aus der Vorhersage.", self.erzeugen())

    def test_met_stunden(self):
        stunden = metno.stunden_einlesen(json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8")))
        self.assertEqual(len(stunden), 64)
        s = {x.zeit: x for x in stunden}
        # Regen von 15 bis 16 Uhr (bei MET unter 15 Uhr) steht wie bei der GeoSphere bei 16 Uhr
        self.assertEqual(s[datetime(2026, 12, 31, 15, 0, tzinfo=WIEN)].code, 8)
        self.assertEqual(s[datetime(2026, 12, 31, 16, 0, tzinfo=WIEN)].code, 10)
        self.assertIsNone(stunden[0].niederschlag)
        self.assertIsNone(stunden[0].boeen)


class AbgleichTest(unittest.TestCase):
    """Messwert, Nowcast und Vorhersage gehen ohne Sprung ineinander über (abgleich.py)."""

    UM_ACHT = datetime(2026, 12, 29, 20, 0, tzinfo=WIEN)

    def stunden(self, *temperaturen: float, code=3, menge=0.0, ab=0) -> tuple[modell.Stunde, ...]:
        return tuple(modell.Stunde(self.UM_ACHT + timedelta(hours=ab + i), t, code, False, menge)
                     for i, t in enumerate(temperaturen))

    def messung(self, temperatur: float, minute=0) -> modell.Messung:
        return modell.Messung(self.UM_ACHT + timedelta(minutes=minute), temperatur, None, None, None)

    def temperaturen(self, *args) -> list[float]:
        return [round(s.temperatur, 3) for s in abgleich.abstimmen(*args)]

    def test_ohne_beide_bleibt_die_vorhersage(self):
        s = self.stunden(5, 4, 3)
        self.assertEqual(abgleich.abstimmen(s, (), None), s)

    def test_die_abweichung_der_messung_klingt_ab(self):
        s, r = self.stunden(*[5.0] * 30), abgleich.ABKLINGEN
        t = [s.temperatur for s in abgleich.abstimmen(s, (), self.messung(7.0))]
        for i in (0, 1, 2, 3, 10):
            self.assertAlmostEqual(t[i], 5 + 2 * r ** i)
        self.assertLess(t[24] - 5, 0.05)  # nach einem Tag gilt die Vorhersage

    def test_messung_zwischen_zwei_stunden(self):
        # Um 20:30 wären 4 °C zu erwarten; bis 21 Uhr vergeht nur eine halbe Stunde
        s = self.stunden(5, 3, 3)
        self.assertEqual(self.temperaturen(s, (), self.messung(4.0, 30)), [5, 3, 3])
        r = abgleich.ABKLINGEN
        self.assertEqual(self.temperaturen(s, (), self.messung(3.0, 30)),
                         [4, round(3 - r ** 0.5, 3), round(3 - r ** 1.5, 3)])  # davor gilt der Unterschied ganz

    def test_vorhersage_beginnt_erst_nach_der_messung(self):
        t = self.temperaturen(self.stunden(5, 5, ab=1), (), self.messung(7.0, 30))
        self.assertEqual(t[0], round(5 + 2 * abgleich.ABKLINGEN ** 0.5, 3))
        # Weiter weg sagt die Vorhersage nichts über den Zeitpunkt der Messung
        self.assertEqual(self.temperaturen(self.stunden(5, 5, ab=2), (), self.messung(7.0, 30)), [5, 5])

    def mit_wind(self, *winde, ab=0) -> tuple[modell.Stunde, ...]:
        return tuple(replace(s, wind=w, boeen=None if w is None else 2 * w)
                     for s, w in zip(self.stunden(*[5.0] * len(winde), ab=ab), winde))

    def test_wind_und_boeen_als_mittel(self):
        eine, andere = self.mit_wind(10.0, None, 30.0, None), self.mit_wind(20.0, 8.0, ab=0)
        fuehrend = self.mit_wind(40.0, 40.0, 40.0, 40.0)
        s = abgleich.mit_mittel(fuehrend, [eine, andere])
        self.assertEqual([x.wind for x in s], [15.0, 8.0, 30.0, 40.0])  # nennt ihn keine der beiden, bleibt der eigene
        self.assertEqual([x.boeen for x in s], [30.0, 16.0, 60.0, 80.0])
        hell, truebe = (tuple(replace(x, strahlung=w) for x in fuehrend) for w in (400.0, 100.0))
        self.assertEqual([x.strahlung for x in abgleich.mit_mittel(fuehrend, [hell, truebe])], [250.0] * 4)
        self.assertEqual([replace(x, wind=None, boeen=None) for x in s], [replace(x, wind=None, boeen=None) for x in fuehrend])
        self.assertEqual(abgleich.mit_mittel(fuehrend, []), fuehrend)

    def test_der_wind_beginnt_beim_messwert(self):
        r = abgleich.ABKLINGEN_WIND
        self.assertLess(r, abgleich.ABKLINGEN)
        for gemessen in (30.0, 12.0):
            m = replace(self.messung(5.0, 30), wind=gemessen)
            s = abgleich.abstimmen(self.mit_wind(20.0, 20.0, 20.0, 20.0), (), m)
            for x, erwartet in zip(s, (gemessen, *(20 + (gemessen - 20) * r ** (i + 0.5) for i in range(3)))):
                self.assertAlmostEqual(x.wind, erwartet)
            self.assertEqual([x.temperatur for x in s], [5.0] * 4)

    def test_wind_nie_unter_null_und_auch_ohne_angabe(self):
        still = replace(self.messung(5.0), wind=0.0)
        self.assertEqual([x.wind for x in abgleich.abstimmen(self.mit_wind(20.0, 2.0, 2.0), (), still)][:2], [0.0, 0.0])
        luecke = self.mit_wind(None, 20.0, None)
        self.assertEqual([x.wind for x in abgleich.abstimmen(luecke, (), self.messung(5.0))], [None, 20.0, None])
        self.assertEqual([x.wind for x in abgleich.abstimmen(luecke, (), still)], [None, 20 - 20 * abgleich.ABKLINGEN_WIND, None])
        nur_spaeter = self.mit_wind(20.0, ab=2)
        self.assertEqual(abgleich.abstimmen(nur_spaeter, (), still), nur_spaeter)

    def test_die_temperatur_des_nowcasts_zaehlt_nicht(self):
        # Er fällt rasch zum Modell der GeoSphere zurück und machte am 29.12.2026 jede Vorhersage schlechter
        for messung in (None, self.messung(7.0)):
            with self.subTest(messung=messung):
                s = self.stunden(5, 5, 5, 5)
                self.assertEqual(abgleich.abstimmen(s, self.stunden(9, 9, 8, ab=1), messung),
                                 abgleich.abstimmen(s, (), messung))

    def test_kein_sprung(self):
        # Die GeoSphere 2 °C zu kalt (so am 29.12.2026): Der Verlauf beginnt beim Messwert
        s = abgleich.abstimmen(self.stunden(*[7.5] * 24), self.stunden(8.5, 8.0, 7.5, ab=1), self.messung(9.6))
        verlauf = [9.6] + [x.temperatur for x in s[1:]]
        schritte = [a - b for a, b in zip(verlauf, verlauf[1:])]
        self.assertGreater(min(schritte), 0)  # es wird durchgehend kühler
        self.assertLess(max(schritte), 0.6)
        self.assertAlmostEqual(verlauf[-1], 7.5, delta=0.1)

    def test_niederschlag_und_symbol_passen_zusammen(self):
        nass, trocken = {"code": 9, "menge": 2.0}, {"code": 3, "menge": 0.0}
        for vorhersage, menge, erwartet in ((trocken, 1.5, (1.5, 9)), (nass, 0.0, (0.0, 4)), (nass, 0.5, (0.5, 8)),
                                            (trocken, 0.1, (0.1, 8)), (nass, None, (2.0, 9)), (trocken, None, (0.0, 3)),
                                            # Weniger zählt nicht: Neben den Wolken stünde sonst gerundet „0,1 mm“
                                            (trocken, 0.09, (0.0, 3)), (nass, 0.05, (0.0, 4))):
            with self.subTest(vorhersage=vorhersage, nowcast=menge):
                s = abgleich.abstimmen(self.stunden(5, 5, **vorhersage), self.stunden(5, code=None, menge=menge), None)
                self.assertEqual((s[0].niederschlag, s[0].code), erwartet)
                self.assertEqual((s[1].niederschlag, s[1].code), (vorhersage["menge"], vorhersage["code"]))

    def test_in_der_laufenden_stunde_zaehlt_was_schon_gefallen_ist(self):
        def gezeigt(gemessen, minute=20, nowcast=(), regenzeit=None, **vorhersage) -> list[tuple]:
            m = replace(self.messung(5.0, minute), niederschlag=gemessen, regenzeit=regenzeit)
            return [(s.niederschlag, s.code) for s in abgleich.abstimmen(self.stunden(5, 5, 5, **vorhersage), nowcast, m)]

        trocken = [(0.0, 3)] * 3
        self.assertEqual(gezeigt(0.3), [(0.0, 3), (0.3, 8), (0.0, 3)])  # 20:20: die Stunde bis 21 Uhr
        self.assertEqual(gezeigt(0.3, minute=60), [(0.0, 3), (0.3, 8), (0.0, 3)])  # 21:00 gehört noch dazu
        self.assertEqual(gezeigt(0.3, minute=61), [(0.0, 3), (0.0, 3), (0.3, 8)])
        self.assertEqual(gezeigt(0.0), trocken)
        self.assertEqual(gezeigt(None), trocken)
        # Auch, wenn der Nowcast nichts davon weiß; mehr Vorhergesagtes bleibt, ebenso ein Gewitter
        self.assertEqual(gezeigt(1.2, nowcast=self.stunden(5, ab=1, code=None))[1], (1.2, 9))
        self.assertEqual(gezeigt(0.3, code=9, menge=2.0)[1], (2.0, 9))
        self.assertEqual(gezeigt(4.0, code=27, menge=3.0)[1], (4.0, 27))
        # Der Regenmelder zählt wie beim Symbol für „Jetzt“, auch wenn noch nichts messbar ist
        for gemessen in (0.0, None):
            self.assertEqual(gezeigt(gemessen, regenzeit=5.0), [(0.0, 3), (0.1, 8), (0.0, 3)])
            self.assertEqual(gezeigt(gemessen, regenzeit=4.0), trocken)
        self.assertEqual(gezeigt(0.3, regenzeit=5.0)[1], (0.3, 8))
        self.assertEqual(gezeigt(0.0, regenzeit=10.0, code=9, menge=2.0)[1], (2.0, 9))

    def mehrheit(self, *stimmen) -> tuple:
        """(Menge, Code) je Quelle, zuerst die GeoSphere → was die Seiten zeigen"""
        erste, *andere = (self.stunden(t, menge=menge, code=code) for t, (menge, code) in enumerate(stimmen))
        (s,) = abgleich.nach_mehrheit(erste, andere)
        self.assertEqual(s.temperatur, 0)
        return s.niederschlag and round(s.niederschlag, 3), s.code

    def test_die_mehrheit_entscheidet(self):
        for *stimmen, erwartet in (
                ((0.4, 8), (0.8, 9), (0.6, 8), (0.6, 8)),  # alle nass: das Mittel, das Symbol der GeoSphere
                ((0.6, 8), (0.3, 9), (0.0, 1), (0.3, 8)), ((0.6, 8), (0.0, 2), (0.3, 9), (0.3, 8)),  # zwei von drei
                ((0.0, 1), (0.3, 15), (0.6, 8), (0.3, 14)),  # auch ohne die GeoSphere: die Art von der nächsten
                ((3.0, 9), (6.0, 10), (6.3, 10), (5.1, 10)), ((0.6, 9), (0.0, 1), (6.0, 10), (2.2, 9)),  # Stärke nach dem Mittel
                ((0.2, 8), (0.25, 8), (0.0, 2), (0.15, 8)), ((0.2, 8), (0.2, 8), (0.0, 2), (0.0, 4)),  # im Mittel genug?
                ((0.9, 8), (0.0, 2), (0.05, 5), (0.0, 4)), ((0.0, 2), (4.0, 10), (0.0, 1), (0.0, 2)),  # nur eine: trocken
                ((1.2, 9), (0.0, 2), (0.0, 1), (0.4, 8)),  # nur die GeoSphere, aber deutlich
                ((0.0, 1), (0.0, 5), (0.0, 3), (0.0, 3)), ((0.0, 5), (0.0, 1), (0.0, 1), (0.0, 1)),  # Wolken: die mittlere
                ((0.4, 8), (None, 9), (0.0, 1), (0.2, 8)), ((0.4, 8), (None, 2), (0.0, 1), (0.0, 2)),  # Menge unbekannt
                ((None, 9), (0.0, 1), (0.0, 1), (None, 9)),
                ((0.3, 27), (0.0, 1), (0.0, 1), (0.0, 1)), ((0.0, 1), (4.0, 28), (0.0, 2), (0.0, 2)),  # Gewitter zählt wie Regen
                ((0.3, 27), (0.6, 8), (0.0, 1), (0.3, 27)), ((0.0, 1), (0.6, 28), (0.6, 8), (0.4, 28)),
                ((1.5, 27), (0.0, 1), (0.0, 1), (0.5, 27))):
            with self.subTest(stimmen=stimmen):
                self.assertEqual(self.mehrheit(*stimmen), erwartet)

    def test_bei_zwei_quellen_muessen_beide_zustimmen(self):
        for geosphere_, andere, erwartet in (
                ((0.4, 8), (0.8, 9), (0.6, 8)), ((0.2, 14), (0.1, 8), (0.15, 14)), ((0.1, 14), (0.1, 8), (0.0, 4)),
                ((0.9, 8), (0.0, 2), (0.0, 4)), ((0.0, 2), (3.0, 10), (0.0, 4)), ((1.0, 9), (0.0, 2), (0.5, 8)),
                ((0.0, 1), (0.0, 3), (0.0, 3)), ((0.0, 5), (0.0, 1), (0.0, 5)), ((0.4, 8), (None, 9), (0.4, 8))):
            with self.subTest(geosphere=geosphere_, andere=andere):
                self.assertEqual(self.mehrheit(geosphere_, andere), erwartet)

    def test_je_stunde_stimmt_ab_wer_sie_kennt(self):
        s = self.stunden(5, 5, 5, 5, code=8, menge=0.4)
        eine, andere = self.stunden(5, 5, ab=1, code=2), self.stunden(5, ab=2, code=9, menge=0.8)
        self.assertEqual([(x.code, round(x.niederschlag, 3)) for x in abgleich.nach_mehrheit(s, (eine, andere))],
                         [(8, 0.4), (4, 0.0), (8, 0.4), (8, 0.4)])
        for allein in (s, self.stunden(5, 5, code=2), self.stunden(5, code=9, menge=None)):
            self.assertEqual(abgleich.nach_mehrheit(allein, ()), allein)
            self.assertEqual(abgleich.nach_mehrheit(allein, ((), ())), allein)

    def test_steht_eine_quelle_allein_zaehlt_ihre_menge(self):
        # Der Deutsche Wetterdienst nennt oft Regen und dazu 0,0 mm
        for stimme, erwartet in (((0.0, 8), (0.0, 4)), ((0.09, 9), (0.0, 4)), ((0.0, 27), (0.0, 4)), ((0.05, 2), (0.0, 2)),
                                 ((0.1, 8), (0.1, 8)), ((0.4, 10), (0.4, 8)), ((1.2, 17), (1.2, 18)), ((0.4, 3), (0.4, 14)),
                                 ((0.4, 27), (0.4, 27)), ((None, 9), (None, 9)), ((None, 3), (None, 3))):
            with self.subTest(stimme=stimme):
                self.assertEqual(self.mehrheit(stimme), erwartet)

    def test_temperatur_einer_anderen_quelle(self):
        s, andere = self.stunden(1, 1, 1, code=15, menge=1.0), self.stunden(9, 2.9, 3, 4, code=1)
        tag = modell.Tag(self.UM_ACHT.date(), 15, 1.0, -1.0, 2.0, modell.METNO)
        neu, tage = abgleich.mit_temperatur(s, (tag,), andere, self.UM_ACHT)
        # Symbol, Menge und Zeit bleiben; ob es für Schnee zu warm ist, entscheidet erst die abgestimmte Temperatur
        self.assertEqual([(x.temperatur, x.code, x.niederschlag) for x in neu],
                         [(9, 15, 1.0), (2.9, 15, 1.0), (3, 15, 1.0)])
        self.assertEqual(tage, (tag,))  # von diesem Tag kennt die andere Quelle nur vier Stunden
        # Fehlt eine kommende Stunde, gilt sie gar nicht; eine vergangene fällt weg
        self.assertIsNone(abgleich.mit_temperatur(s, (), andere[:2], self.UM_ACHT))
        neu, _ = abgleich.mit_temperatur(s, (), andere[1:], self.UM_ACHT)
        self.assertEqual([x.temperatur for x in neu], [2.9, 3])

    def test_schnee_nur_wenn_es_am_ende_kalt_genug_ist(self):
        def codes(temperatur, messung=None, nowcast=()):
            return [s.code for s in abgleich.abstimmen(self.stunden(*[temperatur] * 4, code=15, menge=1.0), nowcast, messung)]

        self.assertEqual(codes(2.9), [15] * 4)
        self.assertEqual(codes(3.0), [9] * 4)
        # Der Messwert hebt den Verlauf über die Grenze (4,6; 4,1; 3,7; 3,4 °C) oder drückt ihn darunter (2,90; 2,98; 3,03 °C)
        self.assertEqual(codes(2.5, self.messung(4.6)), [9] * 4)
        self.assertEqual(codes(3.2, self.messung(2.9)), [15, 15, 9, 9])
        # Auch, wenn erst der Nowcast den Schnee bringt oder seine Menge zählt
        self.assertEqual(codes(2.5, self.messung(4.6), self.stunden(5, 5, code=None, menge=2.0)), [9] * 4)

    def test_tage_einer_anderen_quelle(self):
        # Auch der kürzeste Tag (Beginn der Sommerzeit, 23 Stunden) zählt als ganzer
        for datum, stunden in ((date(2027, 3, 28), 23), (date(2027, 3, 27), 24)):
            beginn = datetime.combine(datum, datetime.min.time(), WIEN).timestamp()
            andere = tuple(modell.Stunde(datetime.fromtimestamp(beginn + 3600 * i, WIEN), 4.0 + i, 1, True, 0.0)
                           for i in range(stunden))
            tag = modell.Tag(datum, 14, 1.0, -1.0, 2.0, modell.METNO)
            _, (neu,) = abgleich.mit_temperatur((), (tag,), andere, self.UM_ACHT)
            self.assertEqual(neu, replace(tag, max=4.0 + stunden - 1, min=4.0))  # ohne Blöcke bleibt das Symbol
            _, (neu,) = abgleich.mit_temperatur((), (tag,), andere[2:], self.UM_ACHT)
            self.assertEqual(neu, tag)
            # Zwischen den vollen Stunden ist es noch wärmer und kälter
            mit = tuple(replace(s, waermer=0.5 if i == stunden - 1 else 0.0, kaelter=0.25 if i == 0 else 0.0)
                        for i, s in enumerate(andere))
            _, (neu,) = abgleich.mit_temperatur((), (tag,), mit, self.UM_ACHT)
            self.assertEqual((neu.max, neu.min), (4.0 + stunden - 1 + 0.5, 3.75))

    def test_der_abstand_zum_hoechstwert_wandert_mit(self):
        # Er kommt mit der Temperatur vom Deutschen Wetterdienst und bleibt, wenn der Messwert den Verlauf verschiebt
        andere = tuple(replace(s, waermer=0.7, kaelter=0.2) for s in self.stunden(5, 5))
        neu, _ = abgleich.mit_temperatur(self.stunden(1, 1), (), andere, self.UM_ACHT)
        self.assertEqual(neu, andere)
        jetzt = abgleich.abstimmen(abgleich.nach_mehrheit(neu, ()), (), self.messung(7.0))[0]
        self.assertEqual((jetzt.temperatur, jetzt.hoechst, jetzt.tiefst), (7.0, 7.7, 6.8))

    def test_schnee_an_spaeteren_tagen_nur_wenn_es_dann_kalt_genug_ist(self):
        # Je sechs Stunden: ab 1 Uhr, 7 Uhr, 13 Uhr, 19 Uhr. Davor so warm wie im ersten Block
        def code(temperaturen, codes):
            beginn = datetime(2027, 1, 3, 0, 0, tzinfo=WIEN)
            je_stunde = [temperaturen[0]] * 2 + [t for t in temperaturen for _ in range(6)]
            andere = tuple(modell.Stunde(beginn + timedelta(hours=i), t, 1, True, 0.0) for i, t in enumerate(je_stunde))
            bloecke = tuple(modell.Block(beginn + timedelta(hours=1 + 6 * i), c) for i, c in enumerate(codes))
            tag = modell.Tag(beginn.date(), modell.code_aus_bloecken(bloecke), 1.0, -1.0, 1.1, modell.METNO, bloecke)
            _, (neu,) = abgleich.mit_temperatur((), (tag,), andere, self.UM_ACHT)
            self.assertEqual((neu.min, neu.max, neu.niederschlag), (min(temperaturen), max(temperaturen), 1.1))
            return neu.code

        # So am 30.12.2026 für den 3.1.2027: Schneeregen am Morgen bei 4 °C, unter 3 °C erst am Abend
        self.assertEqual(code((4.0, 4.0, 4.0, 2.5), (11, 5, 5, 3)), 8)
        self.assertEqual(code((2.9, 4.0, 5.0, 4.0), (11, 5, 5, 3)), 11)
        self.assertEqual(code((3.0, 4.0, 5.0, 4.0), (11, 5, 5, 3)), 8)
        # Jeder Block für sich: morgens Regen statt Schnee, abends bleibt der stärkere Schnee
        self.assertEqual(code((4.0, 4.0, 4.0, 0.5), (14, 5, 5, 15)), 15)
        self.assertEqual(code((0.5, 4.0, 4.0, 4.0), (14, 5, 5, 15)), 9)
        self.assertEqual(code((9.0, 9.0, 9.0, 9.0), (5, 2, 3, 5)), 2)  # ohne Schnee ändert sich nichts

    def test_block_mittelt_seine_sechs_stunden(self):
        beginn = datetime(2027, 1, 3, 0, 0, tzinfo=WIEN)
        for sechs, code in (((5, 4, 3, 2, 2, 2), 8), ((5, 3, 3, 2, 2, 2), 14)):  # im Mittel 3,0 und 2,8 °C
            andere = tuple(modell.Stunde(beginn + timedelta(hours=i), float(t), 1, True, 0.0)
                           for i, t in enumerate((-9, -9, *sechs, *[-9] * 16)))
            tag = modell.Tag(beginn.date(), 14, 1.0, -1.0, 1.1, modell.METNO,
                             (modell.Block(beginn + timedelta(hours=1), 14),))
            _, (neu,) = abgleich.mit_temperatur((), (tag,), andere, self.UM_ACHT)
            self.assertEqual(neu.code, code)

    def test_ein_gewitter_bleibt(self):
        # Der Nowcast verschiebt, was schon da ist; neue Gewitter sieht er nicht kommen
        gewitter = self.stunden(20, code=27, menge=3.0)
        for menge, erwartet in ((0.0, 3.0), (6.0, 6.0)):
            s = abgleich.abstimmen(gewitter, self.stunden(20, code=None, menge=menge), None)
            self.assertEqual((s[0].niederschlag, s[0].code), (erwartet, 27))

    def test_zeitumstellung(self):
        # 2 Uhr gibt es in dieser Nacht zweimal
        zwei = [datetime(2026, 10, 25, 2, 0, tzinfo=WIEN, fold=f) for f in (0, 1)]
        s = tuple(modell.Stunde(z, 5.0, 3, False, 0.0) for z in zwei)
        n = (modell.Stunde(zwei[1], 5.0, None, False, 1.0),)
        self.assertEqual([x.niederschlag for x in abgleich.abstimmen(s, n, None)], [0.0, 1.0])


class ZeitumstellungTest(unittest.TestCase):
    """
    Am 31.10.2027 gibt es die Stunde ab 2 Uhr zweimal, am 28.3.2027 gar nicht. Python vergleicht Wiener Zeiten nach der Wanduhr;
    die Seiten müssen trotzdem zeigen, was wirklich als Nächstes kommt (zeitrechnung.py).
    """

    @staticmethod
    def um(*utc: int) -> datetime:
        return datetime(2027, *utc, tzinfo=timezone.utc).astimezone(WIEN)

    def setUp(self):
        self.zweimal = [self.um(10, 31, 0, 30), self.um(10, 31, 1, 30)]  # beide Male 2:30 Uhr
        self.assertEqual({f"{z:%H:%M}" for z in self.zweimal}, {"02:30"})

    def test_zeitrechnung(self):
        erstes, zweites = self.zweimal
        eine, keine = timedelta(hours=1), timedelta(0)
        self.assertEqual([zeitrechnung.vergangen(a, b) for a in self.zweimal for b in self.zweimal], [keine, eine, -eine, keine])
        self.assertEqual([zeitrechnung.ist_nach(a, b) for a in self.zweimal for b in self.zweimal], [False, False, True, False])
        self.assertEqual(zeitrechnung.plus(erstes, eine).isoformat(), zweites.isoformat())
        self.assertEqual(zeitrechnung.plus(self.um(3, 28, 0, 30), eine).isoformat(), "2027-03-28T03:30:00+02:00")
        self.assertEqual(zeitrechnung.vergangen(self.um(3, 28, 0, 30), self.um(3, 28, 1, 30)), eine)

    # ---- alle Quellen: dasselbe wie mit einer Uhr, die nicht umgestellt wird ----

    def rohdaten(self, jetzt: datetime, messung_vor: timedelta) -> dict:
        """Die Antworten vom 29.12.2026, dazu die GeoSphere, so verschoben, dass sie zu diesem Lauf passen."""
        verschiebung = zeitrechnung.vergangen(AUSFALL_JETZT, jetzt)

        def verschoben(text: str, um: timedelta = verschiebung) -> str:
            return re.sub(r"202\d-\d\d-\d\dT\d\d:\d\d", lambda m: (datetime.fromisoformat(m[0]) + um).isoformat()[:16], text)

        def csv(m: re.Match) -> str:
            return f"{datetime.strptime(m[0], '%d.%m.%y;%H:%M') + verschiebung:%d.%m.%y;%H:%M}"

        roh_ = {q.DATEI: verschoben((AUSFALL / q.DATEI).read_text(encoding="utf-8")) for q in (dwd, metno, nowcast)}
        geo = ErsatzTest.geosphere_ab(datetime(2026, 12, 29, 20, 0, tzinfo=timezone.utc))
        roh_[geosphere.DATEI] = verschoben(json.dumps(geo))
        roh_[station.DATEI] = verschoben((AUSFALL / station.DATEI).read_text(encoding="utf-8"),
                                         verschiebung + timedelta(minutes=5) - messung_vor)
        himmel_ = re.sub(r"\d\d\.\d\d\.\d\d;\d\d:\d\d", csv, (AUSFALL / beobachter.DATEI).read_text(encoding="utf-8"))
        roh_[beobachter.DATEI] = himmel_.replace(";90;", ";10;", 1)  # sonst wäre es in beiden Stunden gleich bewölkt
        fertig = {name: json.loads(t) if name.endswith(".json") else t.encode() for name, t in roh_.items()}
        # Die 6-Stunden-Blöcke von MET Norway beginnen immer um 0, 6, 12 oder 18 Uhr UTC
        reihe = fertig[metno.DATEI]["properties"]["timeseries"]
        sechs = next(s for e in reihe if (s := e["data"].pop("next_6_hours", None)))
        reihe[:] = [e for e in reihe if "next_1_hours" in e["data"]]
        ab = datetime.fromisoformat(reihe[0]["time"].replace("Z", "+00:00"))
        je_zeit = {datetime.fromisoformat(e["time"].replace("Z", "+00:00")): e for e in reihe}
        for z in (ab + timedelta(hours=i) for i in range(10 * 24)):
            if z.hour % 6 == 0:
                if z not in je_zeit:
                    reihe.append({"time": z.isoformat(), "data": {}})
                je_zeit.get(z, reihe[-1])["data"]["next_6_hours"] = sechs
        return fertig

    def gezeigt(self, jetzt: datetime, fehlt: str, messung_vor: timedelta) -> tuple:
        roh_ = self.rohdaten(jetzt, messung_vor)

        def holen(quelle):
            if quelle.DATEI == fehlt:
                raise abruf.AbrufFehler("aus")
            return roh_[quelle.DATEI]

        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            neu, ausfaelle = sammeln.sammeln(holen, ablage.Ablage(), jetzt)
            # Einmal durch die Ablage, wie die Vorhersage eines früheren Laufs
            w = auswahl.zeigen(ablage.auspacken(json.loads(json.dumps(ablage.packen(neu)))), ausfaelle, jetzt)
        a = w.aktuell
        return (out.getvalue(), a.zeit.timestamp(), a.temperatur, a.code, a.gemessen,
                [(s.zeit.timestamp(), round(s.temperatur, 6), s.code, s.niederschlag) for s in w.naechste_stunden(48)])

    def test_wie_mit_einer_uhr_die_nicht_umgestellt_wird(self):
        ohne_umstellung = timezone(timedelta(hours=1))
        for monat, tag in ((10, 31), (3, 28)):
            for stunde in (-1, 0, 1, 2, 3):
                jetzt = zeitrechnung.plus(self.um(monat, tag, 0, 25), timedelta(hours=stunde))
                for fehlt in ("", geosphere.DATEI, dwd.DATEI):
                    for messung_vor, gemessen in ((5, True), (35, True), (105, True), (135, False)):
                        with self.subTest(lauf=jetzt.isoformat(), fehlt=fehlt, messung_vor=messung_vor):
                            alter = timedelta(minutes=messung_vor)
                            ergebnis = self.gezeigt(jetzt, fehlt, alter)
                            self.assertEqual(ergebnis[4], gemessen)
                            zeiten = [z for z, *_ in ergebnis[5]]
                            self.assertEqual([z - jetzt.timestamp() for z in zeiten], [35 * 60 + 3600 * i for i in range(48)])
                            with mock.patch.object(modell, "WIEN", ohne_umstellung), \
                                    mock.patch.object(beobachter, "WIEN", ohne_umstellung):
                                self.assertEqual(self.gezeigt(jetzt.astimezone(ohne_umstellung), fehlt, alter), ergebnis)

    # ---- Grenzen, auf die es nur selten ankommt ----

    def test_wie_alt_etwas_ist(self):
        erstes, zweites = self.zweimal
        frueher, spaeter = self.um(10, 30, 0, 30), self.um(3, 28, 1, 30)
        with self.assertRaisesRegex(modell.DatenFehler, "veraltet"):
            modell.nicht_veraltet(frueher.isoformat(), zweites, "x")  # 25 Stunden, nach der Wanduhr 24
        modell.nicht_veraltet(self.um(3, 27, 1, 30).isoformat(), spaeter, "x")  # 24 Stunden, nach der Wanduhr 25
        for bis, noch in ((zweites, True), (erstes, False)):  # abgerufen um 2:30 oder 1:30 Uhr, jetzt ist es das erste Mal 2:30
            stand = modell.Stand(self.um(10, 30, 23, 30), (), gueltig_bis=bis)
            self.assertEqual(stand.aktuell(erstes), noch)
        self.assertFalse(modell.Stand(erstes, ()).aktuell(zweites))
        stunden = tuple(modell.Stunde(zeitrechnung.plus(self.um(10, 31, 0, 0), timedelta(hours=i)), 5.0, 3, False, 0.0)
                        for i in range(13))
        self.assertTrue(modell.Stand(erstes, stunden).reicht(erstes, 12))
        self.assertFalse(modell.Stand(erstes, stunden).reicht(zweites, 12))

    def stunden(self, *stunden_utc: int, **werte) -> tuple[modell.Stunde, ...]:
        """Volle Stunden seit dem 31.10.2027, 0 Uhr UTC (das ist 2 Uhr, das erste Mal); werte: {Feld: {Stunde: Wert}}."""
        return tuple(modell.Stunde(**{"zeit": zeitrechnung.plus(self.um(10, 31, 0, 0), timedelta(hours=h)), "temperatur": 5.0,
                                      "code": 3, "ist_tag": False, "niederschlag": 0.0,
                                      **{feld: w[h] for feld, w in werte.items() if h in w}}) for h in stunden_utc)

    def test_ablage_gilt_nur_so_lange_wie_sonst(self):
        jetzt = self.um(10, 31, 2, 10)  # 3:10 Uhr, nach der Wanduhr eine Stunde zu wenig seit gestern Abend
        for himmel_um, gilt in ((self.um(10, 30, 20, 10), True), (self.um(10, 30, 20, 0), False)):
            a = ablage.Ablage(himmel=modell.Himmel(himmel_um, 1))
            self.assertEqual(auswahl._gemeldet(a, jetzt) is not None, gilt)
        for abgerufen, gilt in ((self.um(10, 30, 2, 10), True), (self.um(10, 30, 2, 0), False)):
            a = ablage.Ablage({modell.DWD: modell.Stand(abgerufen, self.stunden(2, 3))})
            self.assertEqual(bool(auswahl._ergaenzung(a, modell.DWD, jetzt)), gilt)
        # Fällt alles aus, gilt die neueste: MET Norway, abgerufen beim zweiten Mal
        a = ablage.Ablage({modell.GEOSPHERE: modell.Stand(self.um(10, 31, 0, 40), self.stunden(*range(75))),
                           modell.METNO: modell.Stand(self.um(10, 31, 1, 10), self.stunden(*range(75)))})
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(auswahl._quelle(a, dict.fromkeys(modell.QUELLEN, abruf.AbrufFehler("aus")), jetzt), modell.METNO)
        eintraege = {archiv._schluessel(z): {} for z in (self.um(9, 30, 2, 10), self.um(9, 30, 2, 0))}
        self.assertEqual(list(archiv._noch_aufzuheben(eintraege, jetzt)), ["2027-09-30T04:10+02:00"])

    def test_was_in_der_doppelten_stunde_geschieht(self):
        erstes, _ = self.zweimal
        alle = self.stunden(*range(75))
        # Der Regen fällt zwischen 2 Uhr und 2 Uhr
        w = modell.zusammenfuehren(None, self.stunden(*range(75), niederschlag={1: 1.0}), (), erstes)
        self.assertEqual(w.tage[0].niederschlag, 1.0)
        # Gemessen um 2:30 Uhr zählt für die Stunde bis zum zweiten Mal 2 Uhr
        nass = modell.Messung(erstes, 5.0, None, None, None, niederschlag=0.4)
        self.assertEqual([s.niederschlag for s in abgleich.abstimmen(alle[:4], (), nass)], [0.0, 0.4, 0.0, 0.0])
        # Fehlt die Stunde bis dahin beim Deutschen Wetterdienst, hat er eine Lücke
        self.assertIsNone(abgleich.mit_temperatur(alle, (), self.stunden(0, *range(2, 75)), erstes))
        # Eine Vorhersage ab 3 Uhr beginnt erst in eineinhalb Stunden
        with self.assertRaisesRegex(modell.DatenFehler, "für jetzt"):
            modell.zusammenfuehren(None, alle[2:], (), erstes)

    def test_warnung_bei_zu_wenigen_stunden(self):
        erstes, zweites = self.zweimal
        for jetzt, gewarnt in ((erstes, False), (zweites, True)):  # danach kommen noch zwölf Stunden oder elf
            a = ablage.Ablage({modell.GEOSPHERE: modell.Stand(jetzt, self.stunden(*range(75))),
                               modell.DWD: modell.Stand(jetzt, self.stunden(*range(75))),
                               modell.METNO: modell.Stand(jetzt, self.stunden(*range(13)))})
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                auswahl.zeigen(a, {}, jetzt)
            self.assertEqual("MET Norway ohne Stundenwerte" in out.getvalue(), gewarnt, out.getvalue())

    def test_met_norway(self):
        reihe = [{"time": f"2027-10-31T{h:02}:00:00Z", "data": {
            "instant": {"details": {"air_temperature": 5.0}},
            "next_1_hours": {"summary": {"symbol_code": symbol}, "details": {"precipitation_amount": menge}}}}
            for h, symbol, menge in ((0, "rain", 1.2), (1, "cloudy", 0.0), (2, "fog", 0.0))]
        stunden = metno.stunden_einlesen({"properties": {"timeseries": reihe}})
        self.assertEqual([(s.zeit.hour, s.code, s.niederschlag) for s in stunden], [(2, 9, None), (2, 9, 1.2), (3, 5, 0.0)])
        ablauf = "Sun, 31 Oct 2027 01:10:00 GMT"
        self.assertEqual(metno._gueltig_bis(ablauf, self.zweimal[0]).isoformat(), "2027-10-31T02:10:00+01:00")
        self.assertIsNone(metno._gueltig_bis(ablauf, self.zweimal[1]))
        spaet = metno._gueltig_bis("Sun, 31 Oct 2027 23:00:00 GMT", self.zweimal[0])
        self.assertEqual(zeitrechnung.vergangen(self.zweimal[0], spaet), metno.MAX_GUELTIG)
        frueh = metno._gueltig_bis("Sun, 31 Oct 2027 00:40:00 GMT", self.um(10, 30, 22, 30))  # früher als drei Stunden später
        self.assertEqual(frueh.isoformat(), "2027-10-31T02:40:00+02:00")
        self.assertEqual(modell.Block(self.um(10, 31, 0, 0), 1).mitte.isoformat(), "2027-10-31T04:00:00+01:00")

    def test_die_juengste_meldung(self):
        kopf = (AUSFALL / "himmel.csv").read_text(encoding="utf-8").splitlines()[:3]
        inhalt = "\n".join([*kopf, "31.10.27;00:00;100;---", "31.10.27;01:00;0;---"]).encode()
        self.assertEqual(beobachter.einlesen(inhalt).code, 1)

    def test_archiv_alle_drei_stunden(self):
        def eintraege(vorher: datetime, jetzt: datetime) -> dict:
            stunden = tuple(modell.Stunde(zeitrechnung.plus(vorher, timedelta(minutes=30, hours=i)), 5.0, 3, False, 0.0)
                            for i in range(75))
            w = modell.zusammenfuehren(None, stunden, (), jetzt)
            a: dict = {}
            for z in (vorher, jetzt):
                a = archiv.ergaenzen(a, {modell.DWD: modell.Stand(z, stunden)}, w, z)
            return {z: e["ab"] for z, e in a[modell.DWD].items()}

        self.assertEqual(eintraege(self.um(10, 30, 21, 30), self.um(10, 31, 0, 30)),
                         {"2027-10-30T23:30+02:00": "2027-10-31T00:00+02:00", "2027-10-31T02:30+02:00": "2027-10-31T02:00+01:00"})
        self.assertEqual(eintraege(self.um(10, 30, 23, 30), self.um(10, 31, 2, 30)),
                         {"2027-10-31T01:30+02:00": "2027-10-31T02:00+02:00", "2027-10-31T03:30+01:00": "2027-10-31T04:00+01:00"})
        self.assertEqual(eintraege(self.um(3, 27, 23, 30), self.um(3, 28, 1, 30)),
                         {"2027-03-28T00:30+01:00": "2027-03-28T01:00+01:00"})


class BewoelkungTest(unittest.TestCase):
    """Bei Tag zählt, wie viel Sonne die Wolken durchlassen (bewoelkung.py)."""

    MITTAG = datetime(2026, 12, 29, 12, 0, tzinfo=WIEN)

    def stunde(self, code: int, anteil=None, zeit: datetime = MITTAG, menge=0.0) -> modell.Stunde:
        return modell.Stunde(zeit, 5.0, code, sonne.ist_tag(zeit), menge, sonne=anteil)

    def test_stufe(self):
        for code, anteil, erwartet in (
                (5, 1.0, 1), (5, 0.8, 2), (4, 0.5, 3), (1, 0.2, 4), (1, 0.0, 5),  # die Bewölkung sagt etwas anderes
                (3, None, 3), (5, None, 5),  # kein Sonnenschein genannt
                (8, 0.8, 2), (8, 0.0, 5), (27, 0.5, 3), (8, None, 4),  # sieht sie Regen: wie es ohne ihn aussähe
                (6, 0.0, 6), (7, 0.2, 7), (6, 0.5, 3), (7, 0.95, 1), (6, None, 6)):  # Nebel, solange die Sonne kaum scheint
            with self.subTest(code=code, anteil=anteil):
                self.assertEqual(bewoelkung.stufe(self.stunde(code, anteil)), erwartet)

    def test_nachts_und_bei_tiefer_sonne_zaehlt_die_bewoelkung(self):
        # Am 29.12. steht die Sonne nur von etwa 8:40 bis 15:15 Uhr hoch genug; es zählen ganze Stunden
        nach_sonne = [h for h in range(24) if bewoelkung.stufe(self.stunde(5, 1.0, self.MITTAG.replace(hour=h))) == 1]
        self.assertEqual(nach_sonne, [10, 11, 12, 13, 14, 15])

    def test_die_mehrheit_nach_dem_sonnenschein(self):
        def gezeigt(*stimmen) -> modell.Stunde:
            erste, *andere = ((self.stunde(code, anteil, menge=menge),) for code, anteil, menge in stimmen)
            (s,) = abgleich.nach_mehrheit(erste, andere)
            self.assertIsNone(s.sonne)  # er steckt jetzt im Symbol
            return s

        for *stimmen, erwartet in (
                ((5, 0.95, 0.0), (5, 0.8, 0.0), (5, 0.3, 0.0), 2),  # laut Bewölkung überall bedeckt: dünne hohe Wolken
                ((1, 0.0, 0.0), (1, 0.05, 0.0), (1, 1.0, 0.0), 5),
                ((5, 0.95, 0.0), (5, None, 0.0), (3, None, 0.0), 3),  # nur eine nennt den Sonnenschein
                ((8, 0.8, 0.3), (5, 0.75, 0.0), (1, 0.0, 0.0), 2),  # den Regen sieht nur eine, ihre Sonne zählt
                ((5, 0.95, 0.0), 1), ((5, 0.95, 0.0), (5, 0.5, 0.0), 3)):  # eine oder zwei Quellen
            with self.subTest(stimmen=stimmen):
                self.assertEqual(gezeigt(*stimmen).code, erwartet)
        self.assertEqual(gezeigt((8, 0.9, 0.3), (8, 0.9, 0.3), (1, 1.0, 0.0)).code, 8)  # Regen bleibt Regen
        self.assertEqual(gezeigt((8, 0.9, 0.3)).code, 8)


class UvTest(unittest.TestCase):
    """UV-Index (uv.py). Im Sommer, weil er im Winter kaum über 1 kommt; 11 Uhr UTC ist 13 Uhr in Wien."""

    MITTAG = datetime(2026, 6, 26, 11, 0, tzinfo=timezone.utc)

    def tag(self, anteil=1.0, ab=-2, anzahl=5, **mehr) -> tuple[modell.Stunde, ...]:
        """Stunden um den Mittag, in denen so viel Sonnenstrahlung ankommt (Anteil von der bei klarem Himmel)."""
        zeiten = [self.MITTAG + timedelta(hours=ab + i) for i in range(anzahl)]
        return tuple(modell.Stunde(z.astimezone(WIEN), 25.0, 1, True, 0.0, strahlung=self.strahlung(anteil, z), **mehr)
                     for z in zeiten)

    @staticmethod
    def strahlung(anteil: float, bis: datetime, minuten: int = 60) -> float:
        return anteil * sum(uv.klare_strahlung(bis - timedelta(minutes=(i + 0.5) * minuten / 60)) for i in range(60)) / 60

    def messung(self, anteil, zeit=None) -> modell.Messung:
        zeit = (zeit or self.MITTAG).astimezone(WIEN)
        return modell.Messung(zeit, 25.0, 40.0, 5.0, 9.0, strahlung=None if anteil is None else self.strahlung(anteil, zeit, 10))

    @staticmethod
    def klar(stunden, wert=8.0) -> tuple[modell.Stunde, ...]:
        """MET Norway: der UV-Index für klaren Himmel, derselbe für alle Stunden."""
        return tuple(replace(s, strahlung=None, uv_klar=wert) for s in stunden)

    def test_strahlung_bei_klarem_himmel(self):
        # Gemessen an wolkenlosen Tagen an der Station Innere Stadt (Mittel der zehn Minuten davor)
        for zeit, gemessen in (("2026-06-26T11:00", 920), ("2026-06-26T08:00", 705), ("2026-06-27T11:00", 914),
                               ("2026-09-08T11:00", 757), ("2025-12-29T11:00", 359)):
            with self.subTest(zeit=zeit):
                mitte = datetime.fromisoformat(zeit + "+00:00") - timedelta(minutes=5)
                self.assertAlmostEqual(uv.klare_strahlung(mitte) / gemessen, 1, delta=0.08)
        self.assertEqual(uv.klare_strahlung(datetime(2026, 6, 26, 23, 0, tzinfo=timezone.utc)), 0)

    def test_wolken_halten_uv_weniger_zurueck(self):
        # Getrennt davon nachgerechnet (Staiger u. a. 2008, Gleichungen 2 und 4)
        for zeit, anteil, erwartet in ((datetime(2026, 6, 21, 11), 0.5, 0.5259), (datetime(2026, 6, 21, 11), 0.2, 0.2172),
                                       (datetime(2026, 6, 21, 6), 0.5, 0.6792), (datetime(2026, 12, 21, 11), 0.5, 0.7181)):
            self.assertAlmostEqual(uv.durchlass(anteil, zeit.replace(tzinfo=timezone.utc)), erwartet, places=3)
        self.assertEqual([uv.durchlass(a, self.MITTAG) for a in (0.0, 1.0)], [0.0, 1.0])

    def test_klarer_und_bewoelkter_himmel(self):
        for anteil, erwartet in ((1.0, 8.0), (0.5, 8 * 0.5259), (0.0, 0.0)):
            stunden = self.tag(anteil)
            s = uv.mit_uv(stunden, self.klar(stunden), None)
            with self.subTest(anteil=anteil):
                self.assertAlmostEqual(s[2].uv, erwartet, delta=0.03)
                # Was nur zum Rechnen da war, steht nicht mehr darin, alles andere bleibt
                self.assertEqual([replace(x, uv=None) for x in s], [replace(x, strahlung=None) for x in stunden])
        # Zwischen hellen Wolken kommt etwas mehr an, aber nie viel mehr
        hell = self.tag(3.0)
        self.assertLess(uv.mit_uv(hell, self.klar(hell), None)[2].uv, 8 * uv.MAX_ANTEIL)

    def test_die_stunde_davor_und_danach_zaehlen_gleich(self):
        davor, danach = self.tag(0.2, anzahl=3), self.tag(0.8, ab=1, anzahl=1)
        klar = self.klar(self.tag())
        s = uv.mit_uv((*davor, *danach), klar, None)
        self.assertAlmostEqual(s[2].uv, 8 * uv.durchlass(0.5, self.MITTAG), delta=0.02)
        # Reicht die Vorhersage nicht weiter, zählt nur die davor; fehlt die davor, nur die danach
        self.assertAlmostEqual(uv.mit_uv(davor, klar, None)[2].uv, 8 * uv.durchlass(0.2, self.MITTAG), delta=0.02)
        ohne = (*davor[:2], replace(davor[2], strahlung=None), *danach)
        self.assertAlmostEqual(uv.mit_uv(ohne, klar, None)[2].uv, 8 * uv.durchlass(0.8, self.MITTAG), delta=0.02)

    def test_fehlt_etwas_steht_bei_tag_kein_wert_da(self):
        stunden = self.tag()
        ohne_strahlung = tuple(replace(s, strahlung=None) for s in stunden)
        for s in (uv.mit_uv(stunden, (), self.messung(1.0)), uv.mit_uv(ohne_strahlung, self.klar(stunden), self.messung(1.0))):
            self.assertEqual({x.uv for x in s}, {None})
        self.assertIsNone(uv.jetzt((), self.messung(1.0)))

    def test_nachts_null_auch_ohne_jede_angabe(self):
        nacht = self.tag(ab=10, anzahl=4)  # 23 bis 2 Uhr
        for klar in ((), self.klar(nacht, 0.0)):
            self.assertEqual({s.uv for s in uv.mit_uv(nacht, klar, None)}, {0.0})
        self.assertEqual(uv.jetzt((), self.messung(None, nacht[0].zeit)), 0.0)

    def test_fast_null_gilt_ohne_wolken(self):
        # Morgens und im Winter: „0“ steht dann immer da, die Strahlung sagt bei so tiefer Sonne nichts Genaues
        stunden = self.tag(0.3)
        ohne = tuple(replace(s, strahlung=None) for s in stunden)
        for x in (stunden, ohne):
            self.assertEqual({s.uv for s in uv.mit_uv(x, self.klar(x, 0.4), None)}, {0.4})
        self.assertEqual(uv.jetzt(self.klar(stunden, 0.4), self.messung(None)), 0.4)

    def test_bei_tiefer_sonne_sagt_die_strahlung_nichts(self):
        frueh = datetime(2026, 6, 26, 3, 10, tzinfo=timezone.utc)  # Die Sonne steht 1,5° hoch
        self.assertGreater(sonne.hoehe(frueh), 0)
        self.assertIsNone(uv._anteil(3.0, frueh, timedelta(minutes=10)))
        # Die Messung zählt erst, wenn die Sonne 6° hoch steht, wie beim Sonnenschein (himmel.py)
        flach = datetime(2026, 6, 26, 3, 40, tzinfo=timezone.utc)
        self.assertFalse(sonne.steht_hoch(flach))
        stunden = tuple(replace(s, zeit=(flach + timedelta(minutes=20 + 60 * i)).astimezone(WIEN))
                        for i, s in enumerate(self.tag()))
        self.assertIsNone(uv.jetzt(self.klar(stunden), self.messung(0.2, flach)))
        klar = self.klar(stunden)
        self.assertEqual(uv.mit_uv(stunden, klar, self.messung(0.2, flach)), uv.mit_uv(stunden, klar, None))

    def test_jetzt_nach_der_gemessenen_strahlung(self):
        stunden = self.tag()
        klar = (*self.klar(stunden[:3], 8.0), *self.klar(stunden[3:], 6.0))
        for anteil, minuten, erwartet in ((1.0, 0, 8.0), (1.0, 30, 7.0), (0.5, 0, 8 * 0.5259), (0.0, 0, 0.0)):
            with self.subTest(anteil=anteil, minuten=minuten):
                m = self.messung(anteil, self.MITTAG + timedelta(minutes=minuten))
                self.assertAlmostEqual(uv.jetzt(klar, m), erwartet, delta=0.03)
        self.assertIsNone(uv.jetzt(klar, self.messung(None)))
        self.assertIsNone(uv.jetzt(klar, None))

    def test_der_verlauf_beginnt_bei_der_messung(self):
        vorhergesagt, gemessen = 0.8, 0.3
        stunden = self.tag(vorhergesagt, ab=-1, anzahl=6)
        klar = self.klar(stunden)
        ohne, mit = uv.mit_uv(stunden, klar, None), uv.mit_uv(stunden, klar, self.messung(gemessen))
        unterschied = uv.jetzt(klar, self.messung(gemessen)) - ohne[1].uv
        self.assertLess(unterschied, -2)
        # Was vor der Messung war, bleibt, auch die Stunde zur selben Zeit: Gezeigt werden erst die danach
        self.assertEqual(mit[:2], ohne[:2])
        for i in range(2, 6):
            self.assertAlmostEqual(mit[i].uv - ohne[i].uv, unterschied * uv.ABKLINGEN ** (i - 1), delta=0.02)
        # Eine halbe Stunde vor der vollen ist schon die Hälfte der Zeit um
        spaeter = uv.mit_uv(stunden, klar, self.messung(gemessen, self.MITTAG + timedelta(minutes=30)))
        self.assertAlmostEqual(spaeter[2].uv - ohne[2].uv, unterschied * uv.ABKLINGEN ** 0.5, delta=0.1)

    def test_der_wert_bleibt_im_moeglichen(self):
        # Die Vorhersage kippt nach der Messung: Der Unterschied dazu ginge dann über das Mögliche hinaus
        for jetzt, spaeter, gemessen, grenze in ((0.9, 0.05, 0.0, 0.0), (0.1, 1.2, 1.2, 8 * uv.MAX_ANTEIL)):
            stunden = (*self.tag(jetzt, ab=-1, anzahl=2), *self.tag(spaeter, ab=1, anzahl=3))
            klar = self.klar(stunden)
            werte = [s.uv for s in uv.mit_uv(stunden, klar, self.messung(gemessen))]
            with self.subTest(gemessen=gemessen):
                self.assertEqual(werte[2], grenze)
                self.assertTrue(all(0 <= w <= 8 * uv.MAX_ANTEIL for w in werte), werte)

    def wetter(self, messung, **ohne) -> modell.Wetter:
        """Ein Sommertag über alle Schritte: Die GeoSphere sagt viel Sonne voraus, der Deutsche Wetterdienst wenig."""
        jetzt = self.MITTAG.astimezone(WIEN)
        staende = {n: modell.Stand(jetzt, s) for n, s in {
            modell.GEOSPHERE: self.tag(0.9, anzahl=60), modell.DWD: self.tag(0.5, anzahl=60),
            modell.METNO: self.klar(self.tag(anzahl=60))}.items() if n not in ohne.get("fehlt", ())}
        ausfaelle = {n: abruf.AbrufFehler("aus") for n in ohne.get("fehlt", ())}
        with contextlib.redirect_stdout(io.StringIO()):
            return auswahl.zeigen(ablage.Ablage(staende, messung), ausfaelle, jetzt)

    def test_ueber_alle_schritte(self):
        w = self.wetter(self.messung(None))
        # Ohne Messung zählt das Mittel der beiden, auch für „Jetzt“
        self.assertAlmostEqual(w.aktuell.uv, 8 * uv.durchlass(0.7, self.MITTAG), delta=0.05)
        self.assertAlmostEqual(w.naechste_stunden(1)[0].uv, 8 * uv.durchlass(0.7, w.naechste_stunden(1)[0].zeit), delta=0.05)
        w = self.wetter(self.messung(0.2))
        self.assertAlmostEqual(w.aktuell.uv, 8 * uv.durchlass(0.2, self.MITTAG), delta=0.05)
        self.assertLess(w.aktuell.uv, w.naechste_stunden(1)[0].uv)
        self.assertIn(f"UV-Index {fmt.uv_index(w.aktuell.uv)}<", SEITEN["jetzt"].html(w))
        self.assertIn(f'{layout.uv_symbol(48)}<span class="menge">{fmt.uv_index(w.naechste_stunden(1)[0].uv)}<', SEITEN["stunden"].html(w))

    def test_bei_einem_ausfall(self):
        for fehlt, anteil in ((modell.GEOSPHERE, 0.5), (modell.DWD, 0.9)):
            w = self.wetter(self.messung(None), fehlt=(fehlt,))
            self.assertAlmostEqual(w.aktuell.uv, 8 * uv.durchlass(anteil, self.MITTAG), delta=0.05)
        # Ohne MET Norway sagt niemand, wie hoch er bei klarem Himmel wäre
        w = self.wetter(self.messung(1.0), fehlt=(modell.METNO,))
        self.assertIsNone(w.aktuell.uv)
        self.assertNotIn("UV-Index", SEITEN["jetzt"].html(w))
        self.assertIn(f'{layout.uv_symbol(48)}<span class="menge">–<', SEITEN["stunden"].html(w))
        # MET Norway allein nennt keine Strahlung. Misst die Station, steht er bei „Jetzt“ trotzdem da
        w = self.wetter(self.messung(1.0), fehlt=(modell.GEOSPHERE, modell.DWD))
        self.assertAlmostEqual(w.aktuell.uv, 8.0, delta=0.05)
        self.assertIsNone(w.naechste_stunden(1)[0].uv)

    def test_im_archiv(self):
        w = self.wetter(self.messung(0.2))
        staende = {n: modell.Stand(w.stand, s) for n, s in (
            (modell.GEOSPHERE, self.tag(0.9, anzahl=60)), (modell.METNO, self.klar(self.tag(anzahl=60), 7.46)))}
        a = archiv.ergaenzen({}, staende, w, w.stand)
        geo, met, gezeigt = (next(iter(a[n].values())) for n in (modell.GEOSPHERE, modell.METNO, modell.ANGEZEIGT))
        self.assertEqual(geo["strahlung"][0], round(self.strahlung(0.9, self.MITTAG + timedelta(hours=1))))
        self.assertEqual(met["uv_klar"][:3], [7.5] * 3)
        self.assertEqual(gezeigt["uv"][:3], [round(s.uv, 1) for s in w.naechste_stunden(3)])
        self.assertEqual(gezeigt["messung"][3], round(w.aktuell.uv, 1))
        # Jede Größe steht nur dort, wo es sie gibt
        self.assertEqual([("strahlung" in e, "uv_klar" in e, "uv" in e) for e in (geo, met, gezeigt)],
                         [(True, False, False), (False, True, False), (False, False, True)])
        # Und der Vergleich rechnet damit: Gemessen war immer ein Fünftel der Strahlung
        gemessen = {z: self.strahlung(0.2, z) for z in (self.MITTAG + timedelta(hours=i) for i in range(1, 5))}
        text = vergleiche_wetter.bericht(a, {**dict.fromkeys(("temperatur", "niederschlag", "wind", "feuchte"), {}), "strahlung": gemessen})
        self.assertRegex(text, r"Sonnenstrahlung .*\n   1– 3 h voraus  GeoSphere Austria +3 Stunden  Fehler \d{3}")
        self.assertRegex(text, r"UV-Index .*\n   1– 3 h voraus  Angezeigt +3 Stunden  Fehler +[1-3]\.\d\d  Verzerrung +\+[1-3]\.")

    def test_gemessener_uv_index_fuer_den_vergleich(self):
        a = {modell.METNO: {
            # Der jüngste Abruf zählt, auch wenn er nicht zuletzt dasteht
            "2026-06-26T12:00+02:00": {"ab": "2026-06-26T13:00+02:00", "uv_klar": [8.0, 7.0]},
            "2026-06-26T09:00+02:00": {"ab": "2026-06-26T10:00+02:00", "uv_klar": [2.0, 3.0, 4.0, 5.0, 6.0]}}}
        strahlung = {self.MITTAG + timedelta(hours=i): self.strahlung(0.5, self.MITTAG + timedelta(hours=i)) for i in (-1, 0, 1)}
        strahlung[self.MITTAG + timedelta(hours=12)] = 0.0
        gemessen = vergleich.gemessener_uv(a, strahlung)
        self.assertEqual(sorted(gemessen), [self.MITTAG + timedelta(hours=i) for i in (-1, 0, 1)])
        for i, klar in ((-1, 4.0), (0, 8.0), (1, 7.0)):
            zeit = self.MITTAG + timedelta(hours=i)
            self.assertAlmostEqual(gemessen[zeit], klar * uv.durchlass(0.5, zeit), delta=0.05)
        self.assertEqual(vergleich.gemessener_uv({}, strahlung), {})


class HimmelTest(unittest.TestCase):
    """Was gerade zu sehen ist → Symbol für „Jetzt“ und Bewölkung der nächsten Stunden (himmel.py)."""

    MITTAG = datetime(2026, 12, 29, 12, 0, tzinfo=WIEN)

    def stunden(self, *codes: int, ab: datetime = MITTAG) -> tuple[modell.Stunde, ...]:
        return tuple(modell.Stunde(ab + timedelta(hours=i), 5.0, c, True, 0.4 if wettercodes.staerke(c) else 0.0)
                     for i, c in enumerate(codes))

    def jetzt(self, vorhergesagt: int, gemeldet=None, zeit: datetime = MITTAG, temperatur=5.0, **gemessen) -> int:
        s, m = self.stunden(vorhergesagt, ab=zeit), modell.Messung(zeit, temperatur, None, None, None, **gemessen)
        meldung = modell.Himmel(zeit, gemeldet) if gemeldet else None
        return himmel.symbol(s, m, himmel.beobachtet(m, meldung, s))

    def test_ob_es_regnet_sagt_die_station(self):
        for vorhergesagt, gemessen, erwartet in (
                (3, {"niederschlag": 0.1}, 8), (3, {"niederschlag": 0.2}, 9), (3, {"niederschlag": 0.9}, 10),
                (3, {"niederschlag": 0.0, "regenzeit": 5.0}, 8), (3, {"regenzeit": 10.0}, 8),  # noch nicht messbar
                (3, {"niederschlag": 0.0, "regenzeit": 4.0}, 3),
                (9, {"niederschlag": 0.0, "regenzeit": 0.0}, 4), (9, {"niederschlag": 0.0}, 4), (9, {"regenzeit": 0.0}, 4),
                (17, {"niederschlag": 0.1}, 17), (3, {"niederschlag": 0.1, "temperatur": 0.0}, 14),  # die Art wie sonst
                (27, {"niederschlag": 0.1}, 27), (27, {"niederschlag": 0.0}, 4),  # Gewitter
                (3, {}, 3), (9, {}, 9), (27, {}, 27)):  # Regenmesser und Regenmelder ausgefallen
            with self.subTest(vorhergesagt=vorhergesagt, gemessen=gemessen):
                self.assertEqual(self.jetzt(vorhergesagt, **gemessen), erwartet)
        self.assertEqual([self.jetzt(c, gemeldet=1) for c in (5, 9)], [1, 9])  # auch dann zählt die gemeldete Bewölkung

    def test_bei_tageslicht_zaehlt_der_sonnenschein(self):
        for vorhergesagt, gemeldet, sonnenschein, erwartet in (
                (5, None, 1.0, 2), (5, None, 0.8, 2), (1, None, 1.0, 1), (5, 1, 1.0, 1), (1, 5, 1.0, 2),
                (5, None, 0.79, 3), (1, None, 0.1, 3), (1, 1, 0.5, 3),
                (1, None, 0.09, 4), (1, 1, 0.0, 4), (5, None, 0.0, 5), (1, 5, 0.0, 5), (5, 4, 0.0, 4),
                (9, None, 1.0, 2), (9, None, 0.0, 4),  # vorhergesagter Regen, der nicht fällt
                (6, None, 1.0, 2), (6, None, 0.0, 6), (7, 5, 0.0, 7)):  # Nebel bleibt, solange nichts dagegen spricht
            with self.subTest(vorhergesagt=vorhergesagt, gemeldet=gemeldet, sonnenschein=sonnenschein):
                self.assertEqual(self.jetzt(vorhergesagt, gemeldet, sonne=sonnenschein, niederschlag=0.0), erwartet)

    def test_bei_tiefer_sonne_und_nachts_zaehlt_die_meldung(self):
        tief = next(z for i in range(600) if sonne.hoehe(z := self.MITTAG + timedelta(minutes=i)) < sonne.HOCH_AB)
        self.assertEqual(self.jetzt(1, 1, tief - timedelta(minutes=1), sonne=0.0, niederschlag=0.0), 4)
        for zeit in (tief, self.MITTAG + timedelta(hours=9)):
            self.assertEqual(self.jetzt(3, 1, zeit, sonne=0.0, niederschlag=0.0), 1)
            self.assertEqual(self.jetzt(3, None, zeit, sonne=0.0, niederschlag=0.0), 3)  # ohne Meldung die Vorhersage

    def test_die_beobachtung_geht_in_die_vorhersage_ueber(self):
        def danach(gesehen: int, *codes: int, **ab) -> list:
            return [s.code for s in himmel.fortsetzen(self.stunden(*codes, **ab), modell.Himmel(self.MITTAG, gesehen))]

        self.assertEqual(danach(1, *[5] * 8), [1, 2, 3, 4, 4, 4, 5, 5])
        self.assertEqual(danach(5, *[1] * 8), [5, 4, 3, 2, 2, 2, 1, 1])
        self.assertEqual(danach(3, 3, 3), [3, 3])
        self.assertEqual(danach(1, 5, 5, ab=self.MITTAG - timedelta(hours=1)), [1, 1])  # davor zählt sie ganz
        self.assertEqual(danach(1, 5, 9, 27, 5), [1, 9, 27, 4])  # Niederschlag bleibt
        self.assertEqual(danach(4, 6, 6, 6, 7), [4, 4, 6, 7])  # Nebel und Hochnebel, sobald es wieder bedeckt ist
        self.assertEqual(danach(5, 6, 7), [6, 7])
        self.assertEqual(danach(7, 1, 1, 1), danach(5, 1, 1, 1))  # auch gesehener Hochnebel ist nur eine Stufe
        s = self.stunden(1, 5, 9)
        self.assertEqual(himmel.fortsetzen(s, None), s)

    def test_eine_alte_meldung_zaehlt_auch_jetzt_schon_weniger(self):
        zeit = self.MITTAG + timedelta(hours=9)
        for alter, erwartet in ((0, 1), (1, 2), (2, 3), (3, 4), (5, 4), (6, 5)):
            meldung = modell.Himmel(zeit - timedelta(hours=alter), 1)
            m = modell.Messung(zeit, 5.0, None, None, None, niederschlag=0.0)
            self.assertEqual(himmel.symbol(self.stunden(5, ab=zeit), m, meldung), erwartet)


class Aufbau(unittest.TestCase):
    """Quellen → Ablage → Anzeige: ein Modul je Aufgabe, Abhängigkeiten nur in eine Richtung (wetter/__init__.py)."""

    PAKET = WORKFLOWS / "wetter"

    # Modul -> Module des Pakets, die es benutzen darf
    ERLAUBT = {
        "ort": set(), "wettercodes": set(), "farben": set(), "format": set(), "zeitrechnung": set(),
        "sonne": {"ort"},
        "modell": {"sonne", "wettercodes", "zeitrechnung"},
        "bewoelkung": {"modell", "sonne", "wettercodes", "zeitrechnung"},
        # Quellen: wissen nichts von Ablage und Anzeige
        "quellen/__init__": {"modell", "quellen/dwd", "quellen/geosphere", "quellen/metno", "quellen/nowcast"},
        "quellen/abruf": set(),
        "quellen/datahub": {"modell", "quellen/abruf"},
        "quellen/geosphere": {"modell", "sonne", "ort", "quellen/datahub"},
        "quellen/nowcast": {"modell", "sonne", "ort", "quellen/datahub"},
        "quellen/station": {"modell", "quellen/datahub"},
        "quellen/beobachter": {"modell", "wettercodes", "quellen/abruf"},
        "quellen/dwd": {"modell", "sonne", "quellen/abruf"},
        "quellen/metno": {"modell", "sonne", "ort", "wettercodes", "zeitrechnung", "quellen/abruf"},
        # Quellen → Ablage
        "ablage": {"modell", "sonne", "quellen/abruf"},
        "archiv": {"modell", "zeitrechnung", "quellen/abruf"},
        "tagesarchiv": set(),  # nur Standardbibliothek (siehe dort)
        "vergleich": {"modell", "uv"},
        "sammeln": {"modell", "ablage", "quellen/__init__", "quellen/station", "quellen/beobachter"},
        # Ablage → Anzeige: kennt keine Quelle, nur deren Namen (modell)
        "auswahl": {"modell", "ablage", "abgleich", "himmel", "uv", "zeitrechnung"},
        "abgleich": {"modell", "bewoelkung", "wettercodes", "zeitrechnung"},
        "himmel": {"modell", "sonne", "wettercodes", "zeitrechnung"},
        "uv": {"modell", "sonne", "zeitrechnung"},
        "symbole": {"farben"},
        "layout": {"modell", "farben", "format"},
        "seiten/teile": {"modell", "format", "layout", "symbole", "wettercodes"},
        **{f"seiten/{s}": {"modell", "format", "layout", "symbole", "wettercodes", "seiten/teile"} for s in SEITEN},
        "seiten/__init__": {f"seiten/{s}" for s in SEITEN},
    }

    def benutzt(self, name: str) -> set[str]:
        ordner = Path(name).parent
        module = set()
        for knoten in ast.walk(ast.parse((self.PAKET / f"{name}.py").read_text(encoding="utf-8"))):
            if not isinstance(knoten, ast.ImportFrom) or not knoten.level:
                continue
            basis = ordner if knoten.level == 1 else ordner.parent
            if knoten.module:
                basis = basis / knoten.module.replace(".", "/")
            if (self.PAKET / f"{basis}.py").exists():
                module.add(str(basis))
                continue
            for alias in knoten.names:  # from . import modell; from .quellen import VORHERSAGEN
                pfad = basis / alias.name
                module.add(str(pfad if (self.PAKET / f"{pfad}.py").exists() else basis / "__init__"))
        return module

    def test_jedes_modul_ist_erfasst(self):
        dateien = {str(p.relative_to(self.PAKET).with_suffix("")) for p in self.PAKET.rglob("*.py")}
        self.assertEqual(dateien - {"__init__"}, set(self.ERLAUBT))

    def test_abhaengigkeiten_laufen_nur_in_eine_richtung(self):
        for name, erlaubt in self.ERLAUBT.items():
            benutzt = self.benutzt(name)
            self.assertLessEqual(benutzt, erlaubt, f"{name}.py benutzt {sorted(benutzt - erlaubt)}")

    def test_jede_quelle_passt_ins_schema(self):
        self.assertEqual(tuple(VORHERSAGEN), modell.ABGELEGT)
        for quelle in (*VORHERSAGEN.values(), station, beobachter):
            self.assertTrue(quelle.DATEI)
            self.assertTrue(callable(quelle.lade))

    def test_alle_quellen_werden_gleichzeitig_geholt(self):
        # Jede wartet, bis alle sechs unterwegs sind: Nacheinander liefe die Sperre in ihr Zeitlimit
        sperre = threading.Barrier(6, timeout=5)

        def rohdaten(_quelle):
            sperre.wait()
            raise abruf.AbrufFehler("aus")

        with contextlib.redirect_stderr(io.StringIO()):
            neu, ausfaelle = sammeln.sammeln(rohdaten, ablage.Ablage(), JETZT)
        self.assertEqual(set(ausfaelle), {*modell.ABGELEGT, modell.STATION, modell.BEOBACHTER})
        self.assertEqual(neu.staende, {})


class VergleichTest(unittest.TestCase):
    """Archiv der Vorhersagen (archiv.py) und Vergleich mit den Messwerten (vergleich.py)."""

    BEGINN = datetime(2026, 12, 29, 12, 20, tzinfo=WIEN)

    def stand(self, abgerufen: datetime, temperatur: float, stunden: int = 60, **mehr) -> modell.Stand:
        erste = abgerufen.replace(minute=0)
        return modell.Stand(abgerufen, tuple(
            modell.Stunde(erste + timedelta(hours=i), temperatur, 1, True, 0.0, 10.0, **mehr) for i in range(stunden)))

    def ergaenzen(self, alt: dict, staende: dict, jetzt: datetime = BEGINN, gezeigt=None, messung=None) -> dict:
        """gezeigt: die Temperatur auf den Seiten (ohne Angabe: 4 °C)."""
        stunden = self.stand(jetzt, 4.0 if gezeigt is None else gezeigt).stunden
        a = modell.Aktuell(jetzt, 4.5, None, 1, True, None, None, None, gemessen=messung is not False)
        tage = tuple(modell.Tag(jetzt.date() + timedelta(days=i), 8, 10.04 + i, -1.26, 0.3, modell.DWD) for i in range(10))
        return archiv.ergaenzen(alt, staende, modell.Wetter(a, stunden, tage, jetzt, quelle=modell.DWD), jetzt)

    def test_eintrag_alle_drei_stunden_und_einen_monat_lang(self):
        a: dict = {}
        sonst = (60, {"sonne": 0.55})
        umfang = {modell.NOWCAST: (3, {"feuchte": 71.8}),
                  modell.DWD: (240, {"sonne": 0.55, "regenchance": 0.35, "strahlung": 412.3, "feuchte": 71.8}),
                  modell.GEOSPHERE: (60, {"sonne": 0.55, "strahlung": 412.3, "feuchte": 71.8}),
                  modell.METNO: (60, {"sonne": 0.55, "uv_klar": 6.5, "feuchte": 71.8})}
        for i in range(0, 34 * 24):  # 34 Tage lang jede Stunde ein Lauf
            jetzt = self.BEGINN + timedelta(hours=i)
            a = self.ergaenzen(a, {n: self.stand(jetzt, 5.0, stunden, **mehr)
                                   for n in modell.ABGELEGT for stunden, mehr in [umfang.get(n, sonst)]}, jetzt)
        for name in modell.ARCHIVIERT:
            zeiten = [datetime.fromisoformat(z) for z in a[name]]
            self.assertEqual(len(zeiten), 31 * 8)
            self.assertEqual({b - a for a, b in zip(zeiten, zeiten[1:])}, {timedelta(hours=3)})
        # Obere Grenze: Die Sonne scheint hier auch nachts, in Wirklichkeit sind es etwa 2 MB
        self.assertLess(len(json.dumps(a, separators=(",", ":"))), 2_500_000)

    def test_alle_quellen_zugleich(self):
        # Die GeoSphere fehlt im ersten Lauf: Sie bekommt keinen eigenen Zeitpunkt, sonst ließe sich nicht nachrechnen,
        # was mit denselben Vorhersagen anders herausgekommen wäre
        a = self.ergaenzen({}, {modell.DWD: self.stand(self.BEGINN, 5.0)})
        spaeter = self.BEGINN + timedelta(hours=1)
        beide = {n: self.stand(spaeter, 5.0) for n in (modell.GEOSPHERE, modell.DWD)}
        self.assertEqual(self.ergaenzen(a, beide, spaeter), a)
        self.assertEqual(a[modell.GEOSPHERE], {})

    def test_nur_was_gerade_abgerufen_wurde(self):
        alt = self.stand(self.BEGINN - timedelta(hours=6), 5.0)
        a = self.ergaenzen({}, {modell.GEOSPHERE: alt, modell.DWD: self.stand(self.BEGINN, 5.0)})
        self.assertEqual({n: len(e) for n, e in a.items() if e}, {modell.DWD: 1, modell.ANGEZEIGT: 1})

    def test_inhalt(self):
        a = self.ergaenzen({}, {modell.DWD: self.stand(self.BEGINN, 5.04, stunden=3)})
        eintrag = a[modell.DWD]["2026-12-29T12:20+01:00"]
        self.assertEqual(eintrag["ab"], "2026-12-29T13:00+01:00")  # die laufende Stunde ist keine Vorhersage
        self.assertEqual(eintrag["temperatur"], [5.0, 5.0])  # nicht aufgefüllt
        self.assertEqual(set(eintrag), {"ab", "temperatur", "niederschlag", "code", "wind"})
        mit = self.ergaenzen({}, {modell.DWD: self.stand(self.BEGINN, 5.0, stunden=3, sonne=0.456, regenchance=0.35)})
        eintrag = mit[modell.DWD]["2026-12-29T12:20+01:00"]
        self.assertEqual((eintrag["sonne"], eintrag["regenchance"]), ([0.46, 0.46], [0.35, 0.35]))
        self.assertNotIn("feuchte", eintrag)
        gezeigt = a[modell.ANGEZEIGT]["2026-12-29T12:20+01:00"]
        self.assertEqual(gezeigt["temperatur"], [4.0] * 48)
        self.assertNotIn("sonne", gezeigt)
        self.assertEqual((gezeigt["vorhersage"], gezeigt["messung"]), (modell.DWD, ["2026-12-29T12:20+01:00", 4.5, None, None, None]))
        # Die Woche, wie sie zu sehen war: Datum, Code, Höchst- und Tiefstwert, Niederschlag
        self.assertEqual(gezeigt["tage"][:2], [["2026-12-29", 8, 10.0, -1.3, 0.3], ["2026-12-30", 8, 11.0, -1.3, 0.3]])
        self.assertEqual(len(gezeigt["tage"]), 7)
        ohne = self.ergaenzen({}, {}, messung=False)[modell.ANGEZEIGT]["2026-12-29T12:20+01:00"]
        self.assertIsNone(ohne["messung"])

    def test_luftfeuchte_bei_den_quellen_und_gemessen(self):
        staende = {n: self.stand(self.BEGINN, 5.0, feuchte=60.6 + i) for i, n in enumerate(modell.ABGELEGT)}
        w = modell.Wetter(modell.Aktuell(self.BEGINN, 4.5, None, 1, True, 12.34, None, 66.0, gemessen=True, uv=0.4),
                          staende[modell.GEOSPHERE].stunden, (), self.BEGINN, quelle=modell.GEOSPHERE)
        a = {n: next(iter(e.values())) for n, e in archiv.ergaenzen({}, staende, w, self.BEGINN).items()}
        self.assertEqual([set(a[n]["feuchte"]) for n in modell.ABGELEGT], [{61}, {62}, {63}, {64}])
        # Gezeigt wird nur die gemessene, auch wenn in den Stunden noch die der GeoSphere steht
        self.assertNotIn("feuchte", a[modell.ANGEZEIGT])
        self.assertEqual(a[modell.ANGEZEIGT]["messung"], ["2026-12-29T12:20+01:00", 4.5, 12.3, 0.4, 66.0])

    def test_vom_deutschen_wetterdienst_eine_ganze_woche(self):
        # Seine alten Vorhersagen gibt es sonst nirgends
        a = self.ergaenzen({}, {n: self.stand(self.BEGINN, 5.0, stunden=240) for n in modell.QUELLEN})
        laengen = {n: len(next(iter(a[n].values()))["niederschlag"]) for n in modell.QUELLEN}
        self.assertEqual(laengen, {modell.GEOSPHERE: 48, modell.DWD: 168, modell.METNO: 48})

    def test_unlesbares_faellt_weg(self):
        leer = self.ergaenzen({}, {})
        for alt in ({modell.DWD: {"x": {}}}, {modell.DWD: []}, {"fremd": {}}):
            self.assertEqual(self.ergaenzen(alt, {}), leer)

    def test_nicht_abrufbares_archiv_beginnt_neu_mit_hinweis(self):
        def fehlt():
            raise abruf.AbrufFehler("geheim")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(archiv.voriges(fehlt), {})
        self.assertEqual(out.getvalue(), "::notice::Wetter: Archiv der Vorhersagen nicht verfügbar (AbrufFehler) – "
                                         "es beginnt neu.\n")
        with mock.patch.object(abruf.requests, "get", return_value=mock.Mock(**{"json.return_value": {"a": 1}})) as get:
            self.assertEqual(archiv.lade("https://beispiel.invalid/snapshots"), {"a": 1})
        self.assertEqual(get.call_args.args[0], "https://beispiel.invalid/snapshots/wetter/archiv.json")

    def test_vergleich(self):
        a = self.ergaenzen({}, {modell.GEOSPHERE: self.stand(self.BEGINN, 3.0, stunden=20),
                                modell.DWD: self.stand(self.BEGINN, 6.0)})
        gemessen = {self.BEGINN.replace(minute=0) + timedelta(hours=i): 5.0 for i in range(-5, 40)}
        ergebnis = vergleich.vergleichen(a, gemessen)
        for bereich in ((1, 3), (4, 6)):
            self.assertEqual(ergebnis[bereich][modell.GEOSPHERE], vergleich.Treffer(3, 2.0, -2.0))
            self.assertEqual(ergebnis[bereich][modell.DWD], vergleich.Treffer(3, 1.0, 1.0))
            self.assertEqual(ergebnis[bereich][modell.ANGEZEIGT], vergleich.Treffer(3, 1.0, -1.0))
        # Ab 19 Stunden hat nur noch der DWD Werte: Die zählen nicht, sonst wäre der Vergleich ungerecht
        self.assertEqual(ergebnis[(13, 24)][modell.DWD].anzahl, 7)
        self.assertNotIn((25, 48), ergebnis)
        self.assertEqual(vergleich.vergleichen({}, gemessen), {})

    def test_nowcast_zaehlt_nur_fuer_die_ersten_stunden(self):
        # Sonst gäbe es für alle späteren Stunden keinen Vergleich mehr
        a = self.ergaenzen({}, {modell.DWD: self.stand(self.BEGINN, 6.0),
                                modell.NOWCAST: self.stand(self.BEGINN, 5.5, stunden=5)})
        gemessen = {self.BEGINN.replace(minute=0) + timedelta(hours=i): 5.0 for i in range(60)}
        ergebnis = vergleich.vergleichen(a, gemessen)
        self.assertEqual({b: set(q) for b, q in ergebnis.items()}, {
            (1, 3): {modell.DWD, modell.NOWCAST, modell.ANGEZEIGT},
            **{b: {modell.DWD, modell.ANGEZEIGT} for b in ((4, 6), (7, 12), (13, 24), (25, 48))}})
        self.assertEqual(ergebnis[(1, 3)][modell.NOWCAST], vergleich.Treffer(3, 0.5, 0.5))

    def test_messreihe_und_bericht(self):
        zeiten = [f"2026-12-29T{h:02}:{m:02}+00:00" for h in (11, 12, 13) for m in range(0, 60, 10)]
        daten = {"timestamps": zeiten, "features": [{"properties": {"parameters": {
            "tl": {"data": [5.0] * 18}, "rr": {"data": [None] + [0.1] * 17}, "ff": {"data": [10 / 3.6] * 18},
            "cglo": {"data": [100.0] * 12 + [0.0] * 6}, "rf": {"data": [60.0] * 12 + [None] * 6}}}}]}
        with mock.patch.object(abruf.requests, "get", return_value=mock.Mock(**{"json.return_value": daten})) as get:
            reihen = station.reihe_einlesen(station.lade_reihe(self.BEGINN, self.BEGINN))
        self.assertEqual(get.call_args.kwargs["params"]["start"], "2026-12-29T11:20")
        eins = datetime(2026, 12, 29, 13, 0, tzinfo=WIEN)
        self.assertEqual(len(reihen["temperatur"]), 3)
        self.assertEqual(reihen["niederschlag"], {eins: 0.6, eins + timedelta(hours=1): 0.6})
        self.assertEqual({z: round(w, 1) for z, w in reihen["strahlung"].items()}, {eins: 100.0, eins + timedelta(hours=1): 83.3})
        self.assertEqual(reihen["feuchte"], {eins - timedelta(hours=1): 60.0, eins: 60.0})
        a = self.ergaenzen({}, {modell.DWD: self.stand(self.BEGINN, 6.0, feuchte=63.0)})
        text = vergleiche_wetter.bericht(a, reihen)
        self.assertRegex(text, r"1– 3 h voraus  Deutscher Wetterdienst +2 Stunden  Fehler  1.00  Verzerrung  \+1.00")
        # „Angezeigt“ nennt keine Luftfeuchte: Der Vergleich geht ohne
        self.assertRegex(text, r"Luftfeuchte .*\n   1– 3 h voraus  Deutscher Wetterdienst +1 Stunden  Fehler  3.00  Verzerrung  \+3.00$")
        # Aus Dateien: Beginnt das Archiv einmal neu, legt der Vergleich den gesicherten Stand davor dazu
        spaeter = self.BEGINN + timedelta(hours=12)
        with tempfile.TemporaryDirectory() as ordner:
            dateien = [Path(ordner) / n for n in ("alt.json", "neu.json")]
            dateien[0].write_text(json.dumps(a), encoding="utf-8")
            dateien[1].write_text(json.dumps(self.ergaenzen({}, {modell.DWD: self.stand(spaeter, 6.0)}, spaeter)), encoding="utf-8")
            with mock.patch.object(station, "lade_reihe", return_value=[daten]) as lade, \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(vergleiche_wetter.main(["--datei", *map(str, dateien)]), 0)
        self.assertEqual(lade.call_args.args[0], self.BEGINN)
        self.assertEqual(out.getvalue(), text + "\n")
        self.assertEqual({n: len(e) for n, e in vergleiche_wetter.zusammenlegen([a, a]).items() if e},
                         {modell.DWD: 1, modell.ANGEZEIGT: 1})

    def test_messreihe_ueber_mehrere_jahre(self):
        # Die API gibt höchstens eine Million Werte auf einmal her; aus dem Datensatz der aktuellen Werte nur drei Monate
        def antwort(url, params, **_):
            von, bis = (datetime.fromisoformat(params[k] + "+00:00") for k in ("start", "end"))
            erste = von + timedelta(minutes=-von.minute % 10)
            zeiten = [erste + timedelta(minutes=10 * i) for i in range((bis - erste) // timedelta(minutes=10) + 1)]
            return mock.Mock(**{"json.return_value": {"timestamps": [z.isoformat() for z in zeiten], "features": [
                {"properties": {"parameters": {p: {"data": [0.1] * len(zeiten)} for p in ("tl", "rr", "ff", "cglo", "rf")}}}]}})

        tage = 800
        with mock.patch.object(abruf.requests, "get", side_effect=antwort) as get:
            reihen = station.reihe_einlesen(station.lade_reihe(self.BEGINN, self.BEGINN + timedelta(days=tage)))
        self.assertEqual(get.call_count, 3)
        self.assertTrue(get.call_args.args[0].endswith("/station/historical/klima-v2-10min"))
        # Von 13 Uhr am ersten Tag (Regen: 14 Uhr, die Stunde davor ist nicht ganz dabei) bis 12 Uhr am letzten: ohne Lücke,
        # wo zwei Antworten aneinanderstoßen, und am Ende der Sommerzeit mit beiden Stunden ab 2 Uhr
        self.assertEqual({groesse: len(r) for groesse, r in reihen.items()},
                         {"temperatur": tage * 24, "niederschlag": tage * 24 - 1, "wind": tage * 24,
                          "strahlung": tage * 24 - 1, "feuchte": tage * 24})


class FarbenTest(unittest.TestCase):
    """Firmenfarben: Kopfzeile in Vanguard, Fläche und Symbole aus dem aktiven Schema."""

    def test_seiten_in_firmenfarben(self):
        w = wetter()
        for name, modul in SEITEN.items():
            seite = modul.html(w)
            self.assertIn(f"background: {farben.VANGUARD}", seite, name)
            self.assertIn(f"background: {farben.AKTIV.hintergrund}", seite, name)
            self.assertNotIn("#2C4159", seite, name)  # alte Widget-Farbe

    def test_schemata_vollstaendig(self):
        for schema in (farben.HELL, farben.DUNKEL):
            for wert in vars(schema).values():
                self.assertRegex(wert, r"^(#[0-9A-Fa-f]{6}|rgba\(.+\))$")
        self.assertIn(farben.AKTIV, (farben.HELL, farben.DUNKEL))


class AbrufTest(unittest.TestCase):
    def _antwort(self, daten):
        r = mock.Mock()
        r.raise_for_status.return_value = None
        r.json.return_value = daten
        return r

    def test_parameter_und_kennung(self):
        with mock.patch.object(abruf.requests, "get", return_value=self._antwort({"a": 1})) as get:
            self.assertEqual(geosphere.lade(), {"a": 1})
            metno.lade()
        url, = get.call_args_list[0].args
        self.assertEqual(url, "https://dataset.api.hub.geosphere.at/v1/timeseries/forecast/nwp-v2-1h-1km")
        self.assertIn("sy", get.call_args_list[0].kwargs["params"]["parameters"])
        self.assertEqual(get.call_args_list[1].args[0], metno.URL)
        self.assertIn("github.com/workplaceat/snapshots", get.call_args.kwargs["headers"]["User-Agent"])
        # Vorhersagepunkt Hauptbahnhof für alle Quellen
        self.assertEqual(get.call_args_list[0].kwargs["params"]["lat_lon"], "48.1851,16.376")
        self.assertEqual(get.call_args_list[1].kwargs["params"]["lat"], "48.1851")

    def test_ablaufzeit_von_met_norway(self):
        jetzt = datetime(2026, 12, 30, 10, 32, tzinfo=WIEN)
        for kopfzeile, erwartet in (("Wed, 30 Dec 2026 10:02:06 GMT", datetime(2026, 12, 30, 11, 2, 6, tzinfo=WIEN)),
                                    ("Wed, 30 Dec 2026 09:32:00 GMT", None),  # schon vorbei
                                    ("Thu, 31 Dec 2026 10:02:06 GMT", jetzt + metno.MAX_GUELTIG),
                                    ("0", None), (None, None)):
            antwort = self._antwort(json.loads((AUSFALL / "metno.json").read_text(encoding="utf-8")))
            antwort.headers = {} if kopfzeile is None else {"Expires": kopfzeile}
            with self.subTest(expires=kopfzeile), mock.patch.object(abruf.requests, "get", return_value=antwort):
                self.assertEqual(metno.stand(metno.lade(), jetzt).gueltig_bis, erwartet)

    def test_bewoelkung_und_messwerte(self):
        antwort = mock.Mock(content=b"abc", **{"json.return_value": {}})
        with mock.patch.object(abruf.requests, "get", return_value=antwort) as get:
            self.assertEqual(beobachter.lade(), b"abc")
            station.lade()
        self.assertEqual(get.call_args_list[0].args[0],
                         "https://opendata.dwd.de/weather/weather_reports/poi/11035-BEOB.csv")
        # Regen und Sonnenschein kommen mit den übrigen Messwerten, ohne weitere Anfrage
        self.assertEqual(get.call_args_list[1].kwargs["params"]["parameters"], "TL,RF,FF,FFX,RR,RRM,SO,GLOW")
        self.assertEqual(get.call_count, 2)
        with mock.patch.object(abruf.requests, "get", side_effect=abruf.requests.ConnectionError()) as get, \
                mock.patch.object(abruf.time, "sleep"), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(abruf.AbrufFehler):
                beobachter.lade()
        self.assertEqual(get.call_count, 2)  # wie beim Nowcast

    def test_nowcast_mit_weniger_versuchen(self):
        # Von ihm hängt keine Seite ab: Er soll den Lauf nicht so lange aufhalten wie eine Vorhersage
        with mock.patch.object(abruf.requests, "get", side_effect=abruf.requests.ConnectionError()) as get, \
                mock.patch.object(abruf.time, "sleep"), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(abruf.AbrufFehler):
                nowcast.lade()
        self.assertEqual(get.call_count, 2)
        self.assertTrue(get.call_args.args[0].endswith("/timeseries/forecast/nowcast-v1-15min-1km"))
        self.assertEqual(get.call_args.kwargs["params"],
                         {"lat_lon": "48.1851,16.376", "parameters": "t2m,rr,ff,fx,rh2m", "output_format": "geojson"})

    def test_fehler_nur_mit_typ(self):
        fehler = abruf.requests.ConnectionError("https://example.invalid/?geheim=1")
        err = io.StringIO()
        with mock.patch.object(abruf.requests, "get", side_effect=fehler), \
                mock.patch.object(abruf.time, "sleep"), contextlib.redirect_stderr(err):
            with self.assertRaises(abruf.AbrufFehler):
                station.lade()
        self.assertNotIn("geheim", err.getvalue())
        self.assertEqual(err.getvalue().count("ConnectionError"), 3)

    def test_noch_nicht_veroeffentlicht(self):
        # Beim ersten Lauf gibt es die Datei nicht; bei einem Serverfehler oder einem Wetterdienst lohnt ein weiterer Versuch
        for status, lade, versuche in ((404, archiv.lade, 1), (503, archiv.lade, 4), (404, lambda _: dwd.lade(), 2)):
            antwort = mock.Mock()
            antwort.raise_for_status.side_effect = abruf.requests.HTTPError(response=mock.Mock(status_code=status))
            with self.subTest(status=status), mock.patch.object(abruf.requests, "get", return_value=antwort) as get, \
                    mock.patch.object(abruf.time, "sleep"), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(abruf.AbrufFehler):
                    lade("https://beispiel.invalid/snapshots")
                self.assertEqual(get.call_count, versuche)

    def test_main_meldet_abruffehler(self):
        with mock.patch.object(abruf.requests, "get", side_effect=abruf.requests.Timeout()), \
                mock.patch.object(abruf.time, "sleep"), tempfile.TemporaryDirectory() as tmp:
            code, _, err = ausfuehren("--ziel", tmp)
        self.assertEqual(code, 2)
        self.assertIn("Timeout", err)



class Sonne(unittest.TestCase):
    """Tag/Nacht nach Sonnenstand am Hauptbahnhof (Vergleichswerte: Paket astral, Dezember 2026)."""

    def _wechsel(self, tag: date) -> tuple[datetime, datetime]:
        auf = unter = None
        vorher = False
        zeit = datetime(tag.year, tag.month, tag.day, tzinfo=WIEN)
        for _ in range(24 * 60):
            jetzt = sonne.ist_tag(zeit)
            if jetzt and not vorher:
                auf = zeit
            if vorher and not jetzt:
                unter = zeit
            vorher = jetzt
            zeit += timedelta(minutes=1)
        return auf, unter

    def test_auf_und_untergang(self):
        # (Tag, Sonnenaufgang, Sonnenuntergang) laut astral, auf die Minute gerundet
        for tag, auf, unter in (
            (date(2026, 12, 7), (7, 31), (16, 1)),     # astral 07:31:05 / 16:00:33
            (date(2026, 6, 21), (4, 54), (20, 58)),    # astral 04:54:20 / 20:58:16 (Sommerzeit)
            (date(2026, 3, 20), (5, 58), (18, 7)),     # astral 05:57:59 / 18:06:46
        ):
            with self.subTest(tag=tag):
                a, u = self._wechsel(tag)
                self.assertLessEqual(abs((a - a.replace(hour=auf[0], minute=auf[1])).total_seconds()), 60)
                self.assertLessEqual(abs((u - u.replace(hour=unter[0], minute=unter[1])).total_seconds()), 60)

    def test_volle_stunden(self):
        tag = datetime(2026, 6, 21, tzinfo=WIEN)
        # 21 Uhr ist Nacht (Sonnenuntergang 20:58; früher Strahlung der Stunde davor → Sonne)
        self.assertEqual([h for h in range(24) if sonne.ist_tag(tag.replace(hour=h))], list(range(5, 21)))

    def test_ab_wann_sie_hoch_steht(self):
        tag = datetime(2026, 12, 29, tzinfo=WIEN)  # 6° um 8:39 und um 15:14 Uhr
        zeiten = ((8, 38), (8, 40), (12, 0), (15, 13), (15, 16))
        self.assertEqual([sonne.steht_hoch(tag.replace(hour=h, minute=m)) for h, m in zeiten], [False, True, True, True, False])


if __name__ == "__main__":
    unittest.main()
