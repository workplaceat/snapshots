"""
Jede Wetterseite mit jeder Wetterlage: alle 32 Wettercodes, Nacht, Extremwerte,
Starkregen, Ausfälle (siehe tests/wetterlagen.py).

Die Darstellung selbst (kein Überlauf, keine Überlappung) wurde zusätzlich im Browser
geprüft; hier wird festgehalten, was ohne Browser prüfbar ist.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "workflows"))

import wetterlagen  # noqa: E402
from wetter import format as fmt  # noqa: E402
from wetter import layout, symbole, wettercodes  # noqa: E402
from wetter.seiten import SEITEN, stunden  # noqa: E402


class AlleWetterlagenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lagen = wetterlagen.alle()
        cls.seiten = {
            (lage, name): modul.html(w) for lage, w in cls.lagen.items() for name, modul in SEITEN.items()
        }

    def test_jede_seite_mit_jeder_wetterlage(self):
        self.assertEqual(len(self.seiten), len(wetterlagen.WETTERLAGEN) * len(SEITEN))
        for (lage, name), inhalt in self.seiten.items():
            with self.subTest(lage=lage, seite=name):
                self.assertIn(layout.MERKMAL, inhalt)
                self.assertNotIn("None", inhalt)
                self.assertNotRegex(inhalt, r"\bnan\b")
                self.assertEqual(inhalt.count("<svg"), inhalt.count("</svg>"))
                self.assertEqual(inhalt.count("<div"), inhalt.count("</div>"))

    def test_jeder_code_zeigt_text_und_symbol(self):
        for code in wettercodes.CODES:
            inhalt = self.seiten[(f"code-{code:02d}", "jetzt")]
            with self.subTest(code=code):
                self.assertIn(f'class="j-text">{wettercodes.text(code)}<', inhalt)

    def test_jedes_symbol_ist_gezeichnet(self):
        for code in wettercodes.CODES:
            for ist_tag in (True, False):
                art = wettercodes.symbol(code, ist_tag)
                with self.subTest(code=code, tag=ist_tag):
                    self.assertIn(art, symbole.ARTEN)
        for art in symbole.ARTEN:
            # jede Art hat eine eigene Zeichnung (nicht die Ersatz-Wolke)
            if art != "bedeckt":
                self.assertNotEqual(symbole.svg(art, 100, "#000"), symbole.svg("unbekannt", 100, "#000"), art)

    def test_niederschlag_im_symbol_sichtbar(self):
        # Gewitter zeigen Regen bzw. Schnee, Schneefall die Stärke
        self.assertIn(symbole.REGEN, symbole.svg(wettercodes.symbol(26), 100, "#000"))
        self.assertIn(symbole.SCHNEE, symbole.svg(wettercodes.symbol(31), 100, "#000"))
        flocken = [symbole.svg(wettercodes.symbol(c), 100, "#000").count("<line") for c in (14, 15, 16)]
        self.assertEqual(flocken, sorted(flocken))
        self.assertLess(flocken[0], flocken[2])

    def test_nachts_kein_sonnensymbol(self):
        for code in wettercodes.CODES:
            with self.subTest(code=code):
                self.assertNotIn(symbole.SONNE, symbole.svg(wettercodes.symbol(code, False), 100, "#000"))

    def test_dreistellige_temperatur_kleiner(self):
        self.assertIn('class="j-wert lang"', self.seiten[("kaelte", "jetzt")])
        self.assertIn('class="u-wert lang"', self.seiten[("kaelte", "uebersicht")])
        self.assertIn('class="j-wert"', self.seiten[("hitze", "jetzt")])

    def test_kein_balken_bei_null_mm(self):
        inhalt = self.seiten[("sturm-starkregen", "stunden")]
        hoehen = [int(h) for h in re.findall(r'class="fuell" style="height:(\d+)px"', inhalt)]
        self.assertIn(stunden.BALKEN_HOEHE, hoehen)          # 38,5 mm → voll, nicht darüber
        self.assertEqual(max(hoehen), stunden.BALKEN_HOEHE)
        self.assertIn(0, hoehen)                              # 0,04 mm → „0 mm“ und kein Balken
        self.assertIn(">0 mm<", inhalt)

    def test_ausfaelle(self):
        ohne_station = self.seiten[("station-ausgefallen", "jetzt")]
        self.assertIn("Messstation ausgefallen", ohne_station)
        self.assertNotIn("Luftfeuchte", ohne_station)
        self.assertNotIn("Gefühlt", ohne_station)
        ohne_wind = self.seiten[("ohne-wind", "jetzt")]
        self.assertNotIn("Wind", ohne_wind)
        self.assertNotIn("Böen", ohne_wind)
        self.assertNotIn(fmt.STRICH + " ·", ohne_wind)
        drei_tage = self.seiten[("nur-3-tage", "woche")]
        self.assertEqual(drei_tage.count('<div class="tag">'), 3)

    def test_nacht_zeigt_mond(self):
        inhalt = self.seiten[("nacht-klar", "jetzt")]
        self.assertIn(symbole.MOND, inhalt)
        self.assertIn(">Klar<", inhalt)

    def test_kein_minus_null(self):
        for name in SEITEN:
            self.assertNotIn("−0°", self.seiten[("null-grad", name)], name)


if __name__ == "__main__":
    unittest.main()
