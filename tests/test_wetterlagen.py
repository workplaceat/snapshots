"""
Jede Wetterseite mit jeder Wetterlage: alle 32 Wettercodes, Nacht, Extremwerte,
Starkregen, Ausfälle (siehe tests/wetterlagen.py): was auf den Seiten steht, und im Browser
nachgemessen, ob alles hineinpasst.
"""

from __future__ import annotations

import re
import sys
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "workflows"))

import wetterlagen  # noqa: E402
from hilfen import fenster_oeffnen, mit_breiterer_schrift  # noqa: E402
from wetter import format as fmt  # noqa: E402
from wetter import layout, modell, symbole, wettercodes  # noqa: E402
from wetter.modell import WIEN, Messung, Stunde, Tag  # noqa: E402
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
        self.assertIn("Messstation ausgefallen:<br>Werte aus der Vorhersage", ohne_station)
        self.assertNotIn("Luftfeuchte", ohne_station)
        self.assertIn("Wind 14 km/h", ohne_station)  # vorhergesagt, ebenso der Wert dahinter
        self.assertIn("Gefühlt 0°C", ohne_station)
        for name in SEITEN:
            self.assertNotIn("Gefühlt", self.seiten[("ohne-wind", name)], name)  # bei 3 °C ohne Wind nicht zu sagen
        ohne_wind = self.seiten[("ohne-wind", "jetzt")]
        self.assertNotIn("Wind", ohne_wind)
        self.assertNotIn("Böen", ohne_wind)
        self.assertNotIn(fmt.STRICH + " ·", ohne_wind)
        self.assertNotIn("UV-Index", self.seiten[("ohne-uv", "jetzt")])
        drei_tage = self.seiten[("nur-3-tage", "woche")]
        self.assertEqual(drei_tage.count('<div class="tag">'), 3)

    def test_nacht_zeigt_mond(self):
        inhalt = self.seiten[("nacht-klar", "jetzt")]
        self.assertIn(symbole.MOND, inhalt)
        self.assertIn(">Klar<", inhalt)

    def test_kein_minus_null(self):
        for name in SEITEN:
            self.assertNotIn("−0°", self.seiten[("null-grad", name)], name)

    def test_nur_css_das_der_tv_kann(self):
        """Chromium 56, ohne JavaScript und ohne weitere Abrufe (siehe „Anzeigegerät“ in CLAUDE.md)."""
        for (lage, name), inhalt in {**self.seiten, ("ohne Daten", "platzhalter"): layout.platzhalter("Test")}.items():
            for verboten in ("<script", "gap:", "grid", "min(", "max(", "clamp(", "aspect-ratio", "inset:", "align-content",
                             "src=", "href=", "url(", "@import"):
                if verboten in inhalt:
                    self.fail(f"{lage}/{name}: {verboten}")


class SichtbareWerteTest(unittest.TestCase):
    """Jeder Wert steht dort, wo er hingehört: Am Abend des 3.12.2026 unterscheiden sich alle, keine zwei sind vertauschbar."""

    @classmethod
    def setUpClass(cls):
        beginn = datetime(2026, 12, 3, 22, 0, tzinfo=WIEN)
        # 22 Uhr −5°, dann stündlich ein Grad kälter; in den ersten Stunden Niederschlag für jede Höhe des Balkens
        mengen = (0.0, 0.04, 0.25, 1.0, 2.0, 5.0)
        stunden = tuple(
            Stunde(beginn + timedelta(hours=i), -5.0 - i, 1 if i < 2 else 14 if i < 6 else 2, i >= 7,
                   mengen[i] if i < 6 else 0.0, None if i == 7 else 20.4 - i,
                   uv=None if i == 6 else 1.6 * i + 0.6) for i in range(24))
        tage = tuple(Tag(date(2026, 12, 3) + timedelta(days=i), code, 9.0 - i, -11.0 - i, menge, "MET Norway")
                     for i, (code, menge) in enumerate(((1, 0.3), (14, 8.3), (2, 0.0), (3, 0.0), (9, 12.4), (4, 0.0), (5, 0.0))))
        messung = Messung(datetime(2026, 12, 3, 21, 40, tzinfo=WIEN), -4.3, 78.4, 14.2, 31.0)
        w = replace(modell.zusammenfuehren(messung, stunden, tage, messung.zeit, uv=3.2), tage=tage)
        cls.seiten = {name: modul.html(w) for name, modul in SEITEN.items()}

    def texte(self, seite: str, klasse: str) -> list[str]:
        """Der Text jedes Elements mit dieser Klasse, ohne Symbole und Tags."""
        teile = re.findall(rf'<(\w+) class="(?:[\w-]+ )*{klasse}(?: [\w-]+)*">(.*?)</\1>', self.seiten[seite])
        return [re.sub(r"<[^>]+>", "", t).replace("&nbsp;", "") for _, t in teile]

    def symbole(self, seite: str, klasse: str) -> list[str]:
        """Die Art jedes Symbols, mit dem ein Element dieser Klasse beginnt."""
        svgs = re.findall(rf'class="{klasse}">(<svg class="sym" width="(\d+)".*?</svg>)', self.seiten[seite])
        return [next(art for art in symbole.ARTEN if symbole.svg(art, int(px), layout.HINTERGRUND) == svg) for svg, px in svgs]

    def test_kopf(self):
        for name in SEITEN:
            self.assertEqual(self.texte(name, "datum"), ["Donnerstag, 3. Dezember 2026"], name)
            self.assertEqual(self.texte(name, "stand"), ["Stand 21:40 Uhr"], name)

    def test_jetzt(self):
        self.assertEqual(self.texte("jetzt", "j-gefuehlt"), ["Gefühlt −10°C"])
        self.assertIn('class="j-wert">−4<span class="einheit">°C</span>', self.seiten["jetzt"])
        self.assertEqual(self.texte("jetzt", "j-text"), ["Klar"])
        self.assertEqual(self.symbole("jetzt", "j-lage"), ["nacht"])
        self.assertIn(">Luftfeuchte 78 %<br>Niederschlag bis 24 Uhr 0,3 mm<br>"
                      "Wind 14 km/h · Böen 31 km/h<br>UV-Index 3<", self.seiten["jetzt"])
        self.assertEqual(self.texte("jetzt", "balken"), ["Morgen", "Samstag", "Sonntag", "Montag"])
        self.assertEqual(self.texte("jetzt", "tmax"), ["8°", "7°", "6°", "5°"])
        self.assertEqual(self.texte("jetzt", "tmin"), ["−12°", "−13°", "−14°", "−15°"])
        self.assertEqual(self.texte("jetzt", "menge"), ["8,3 mm", "0 mm", "0 mm", "12 mm"])
        self.assertEqual(self.symbole("jetzt", "j-tag-rechts"), ["schnee_leicht", "heiter", "teilweise_bewoelkt", "regen"])

    def test_stunden(self):
        self.assertEqual(self.texte("stunden", "std-zeit"), [f"{h} Uhr" for h in (22, 23, *range(6))])
        self.assertEqual(self.texte("stunden", "std-temp"), [f"−{5 + i}°" for i in range(8)])
        self.assertEqual(self.texte("stunden", "std-regen"),
                         ["0 mm", "0 mm", "0,3 mm", "1,0 mm", "2,0 mm", "5,0 mm", "0 mm", "0 mm"])
        # Gerundet; fehlt der Wind einer Stunde, steht dort ein Strich
        self.assertEqual(self.texte("stunden", "std-wind"), [f"{w} km/h" for w in range(20, 13, -1)] + ["–"])
        self.assertEqual(self.texte("stunden", "std-uv"), ["1", "2", "4", "5", "7", "9", "–", "12"])
        # Was die Zahl bedeutet, sagt allein das Symbol davor
        self.assertEqual(self.seiten["stunden"].count(f'class="std-uv">{layout.uv_symbol(48)}<'), 8)
        self.assertEqual(re.findall(r'class="fuell" style="height:(\d+)px"', self.seiten["stunden"]),
                         ["0", "0", "14", "55", "110", "220", "0", "0"])
        self.assertEqual(self.symbole("stunden", "std-sym"),
                         ["nacht"] * 2 + ["schnee_leicht"] * 4 + ["nacht_wolke", "heiter"])
        # Der neue Tag beginnt bei 0 Uhr, mit Strich und Namen
        self.assertEqual(self.texte("stunden", "std-tag"), ["", "", "Morgen"] + [""] * 5)
        self.assertEqual(re.findall(r'class="std( neuer-tag)?"', self.seiten["stunden"]), ["", "", " neuer-tag"] + [""] * 5)

    def test_woche_und_uebersicht(self):
        for name, anzahl in (("woche", 7), ("uebersicht", 5)):
            with self.subTest(seite=name):
                self.assertEqual(self.texte(name, "tag-name"),
                                 ["Heute 3.12.", "Fr 4.12.", "Sa 5.12.", "So 6.12.", "Mo 7.12.", "Di 8.12.", "Mi 9.12."][:anzahl])
                self.assertEqual(self.texte(name, "tmax"), [f"{9 - i}°" for i in range(anzahl)])
                self.assertEqual(self.texte(name, "tmin"), [f"−{11 + i}°" for i in range(anzahl)])
                self.assertEqual(self.texte(name, "tag-regen"),
                                 ["0,3 mm", "8,3 mm", "0 mm", "0 mm", "12 mm", "0 mm", "0 mm"][:anzahl])
                self.assertEqual(self.symbole(name, "tag-sym"), ["sonnig", "schnee_leicht", "heiter", "teilweise_bewoelkt",
                                                                 "regen", "bedeckt", "bedeckt"][:anzahl])
        self.assertEqual(self.texte("woche", "gefuehlt"), ["Gefühlt −10°C"])
        self.assertEqual(self.texte("woche", "wert"), ["−4°C"])
        self.assertEqual(self.texte("woche", "w-text"), ["Klar"])
        self.assertEqual(self.symbole("woche", "w-sym"), ["nacht"])
        self.assertEqual(self.texte("uebersicht", "u-gefuehlt"), ["Gefühlt −10°C"])
        self.assertEqual(self.texte("uebersicht", "u-wert"), ["−4°C"])
        self.assertEqual(self.texte("uebersicht", "u-lage"), ["Klar"])
        self.assertEqual(self.symbole("uebersicht", "u-jetzt"), ["nacht"])
        self.assertEqual(self.texte("uebersicht", "std-zeit"), ["22 Uhr", "23 Uhr", "0 Uhr", "1 Uhr", "2 Uhr", "3 Uhr"])
        self.assertEqual(self.texte("uebersicht", "std-temp"), [f"−{5 + i}°" for i in range(6)])
        self.assertEqual(self.texte("uebersicht", "std-regen"), ["0 mm", "0 mm", "0,3 mm", "1,0 mm", "2,0 mm", "5,0 mm"])


# Läuft in der Seite und nennt alles, was nicht passt
_NACHMESSEN = """() => {
  const fehler = [], fuss = document.querySelector('.fuss'), knoten = document.createTreeWalker(document.body, 4);
  const teile = [...document.querySelectorAll('svg')].map(e => ({name: 'Symbol', eltern: e, k: e.getBoundingClientRect()}));
  while (knoten.nextNode()) {
    const n = knoten.currentNode, r = document.createRange();
    r.selectNodeContents(n);
    // Der Text selbst, nicht das Element: Ein Element kann mit zu breitem Text mitwachsen. Oben und unten ist im Kasten
    // einer Zeile etwas Luft; die darf sich mit der nächsten überschneiden
    if (n.data.trim()) for (const z of r.getClientRects()) {
      const luft = 0.15 * z.height;
      teile.push({name: n.data.trim(), eltern: n.parentNode,
                  k: {left: z.left, right: z.right, top: z.top + luft, bottom: z.bottom - luft}});
    }
  }
  const unten = fuss.getBoundingClientRect();
  if (Math.abs(unten.bottom - 1080) > 0.5) fehler.push('Fußzeile nicht am unteren Rand');
  teile.forEach(({name, eltern, k}, i) => {
    if (k.left < 0 || k.right > 1920 || k.top < 0 || k.bottom > 1080) fehler.push('außerhalb: ' + name);
    if (eltern !== fuss && k.bottom > unten.top) fehler.push('in der Fußzeile: ' + name);
    if (eltern === fuss && k.top < unten.top) fehler.push('Fußzeile zu hoch');
    if (eltern === fuss && Math.abs(k.right - (1920 - 32)) > 8) fehler.push('Fußzeile nicht rechtsbündig');
    const balken = eltern.closest('.balken');
    if (balken) {
      const b = balken.getBoundingClientRect();
      if (k.left < b.left || k.right > b.right || k.bottom > b.bottom) fehler.push('breiter als der Balken: ' + name);
    }
    for (const anderes of teile.slice(i + 1)) {
      const a = anderes.k;
      if (Math.min(k.right, a.right) - Math.max(k.left, a.left) > 0.5
          && Math.min(k.bottom, a.bottom) - Math.max(k.top, a.top) > 0.5) fehler.push(name + ' überdeckt ' + anderes.name);
    }
  });
  return fehler;
}"""


class PasstInsBild(unittest.TestCase):
    """Zeigt jede Seite mit jeder Wetterlage in echtem Chrome und misst nach (ohne Chrome übersprungen, siehe hilfen.py)."""

    @classmethod
    def setUpClass(cls):
        cls.fenster = fenster_oeffnen(cls)

    def maengel(self, seite_html: str) -> list[str]:
        self.fenster.set_content(seite_html)
        return self.fenster.evaluate(_NACHMESSEN)

    def test_jede_seite_mit_jeder_wetterlage(self):
        for lage, w in wetterlagen.alle().items():
            for name, modul in SEITEN.items():
                inhalt = modul.html(w)
                for schrift, fassung in (("üblich", inhalt), ("breiter", mit_breiterer_schrift(inhalt))):
                    with self.subTest(lage=lage, seite=name, schrift=schrift):
                        self.assertEqual(self.maengel(fassung), [])

    def test_nachmessen_bemerkt_was_nicht_passt(self):
        # Gegenprobe: Mit zu großer Schrift schlägt jede der Prüfungen an
        w = wetterlagen.WETTERLAGEN["alles-ausgefallen"]()
        for name, css, mangel in (
                ("woche", ".tag-temp .tmax { font-size: 300px; }", " überdeckt "),
                ("woche", ".tag .balken { font-size: 70px; }", "breiter als der Balken: "),
                ("woche", ".w-tage { padding-top: 260px; }", "Fußzeile nicht am unteren Rand"),
                ("jetzt", "main { min-height: 0; } .j-tag { height: 270px; flex: none; }", "in der Fußzeile: "),
                ("jetzt", ".j-text { font-size: 200px; }", "außerhalb: "),
                ("stunden", ".fuss { font-size: 26px; }", "Fußzeile zu hoch")):
            with self.subTest(mangel=mangel):
                gefunden = self.maengel(SEITEN[name].html(w).replace("</style>", css + "</style>"))
                self.assertTrue(any(mangel in m for m in gefunden), gefunden)


if __name__ == "__main__":
    unittest.main()
