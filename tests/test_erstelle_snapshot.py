#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für das Render-Skript (.github/workflows/erstelle_snapshot.py mit dem Paket snapshot/):
Snapshots direkt auf dem Runner rendern.

Das Skript läuft als eigener Prozess gegen die nachgebaute Quellseite (tests/quellseite.py), mit dem
Chrome, den auch der Workflow nimmt (auf ubuntu-latest vorinstalliert). Geprüft wird bei jedem Fall
auch, dass keine Adresse in der Ausgabe steht. Nur die Klasse Bereit stellt eine Prüfung einzeln an Chrome.

Ausführen (aus dem Repo-Wurzelverzeichnis):
    python -m unittest discover -s tests -v

Ohne startbaren Chrome werden die Browser-Tests lokal übersprungen; auf GitHub schlagen sie fehl.
Lokal kann SNAPSHOT_CHROME_PFAD auf eine Chrome-/Chromium-Datei zeigen.
"""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # die Hilfsmodule liegen neben den Tests
import quellseite
from hilfen import (
    PNG_ENDE, SKRIPT, WORKFLOWS, WURZEL, freier_geschlossener_port, png_groesse, png_pixel, skript_lauf, skript_umgebung,
)
from quellseite import BLOCK_FARBE, FOTO_FARBE, LOGO, PUNKT_BLOCK, PUNKT_FOTO

sys.path.insert(0, str(WORKFLOWS))
from snapshot import browser, pruefungen  # noqa: E402

# ---------------------------------------------------------------------------
# Rendern mit echtem Browser
# ---------------------------------------------------------------------------

# Kennung -> Modus der nachgebauten Seite (None: besondere Adresse, siehe setUpClass)
SZENARIEN = {
    "s-ok": "ok",
    "s-nochmal": "ok",
    "s-langsam": "langsam",
    "s-spaet": "spaet",
    "s-umweg": "foto-umweg",
    "s-direkt": "foto-direkt",
    "s-pause": "pause-foto",
    "s-csp": "csp",
    "s-text-spaeter": "text-spaeter",
    "s-verzoegert": "foto-verzoegert",
    "s-artikel-spaeter": "artikel-spaeter",
    "s-zwei": "zwei-beitraege",
    "s-balken": "balken",
    "s-bewegt": "bewegt",
    "s-erst-fehler": "erst-fehler",
    "s-abfrage": "abfrage",
    "s-abfrage2": "abfrage-ohne-kopf",
    "s-abfrage3": "daten-abfrage",
    "s-schrift": "schrift-kaputt",
    "s-daten500": "daten500",
    "s-foto404": "foto404",
    "s-fremd404": "fremd404",
    "s-verweigert": "bild-verweigert",
    "s-umleitung": "umleitung",
    "s-nicht-da": "nicht-da",
    "s-zu": None,        # Port, auf dem niemand lauscht
    "s-fehlt": None,     # Variable nicht gesetzt
}


def variable(kennung: str) -> str:
    return "T_" + kennung.upper().replace("-", "_")


class Rendern(quellseite.MitServer):
    """
    Ein einziger Skriptlauf über alle Szenarien (ein Browserstart, wie im Workflow mit mehreren
    Seiten) – die einzelnen Tests prüfen dessen Ergebnis.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ziel = Path(cls._tmp.name) / "bilder"
        cls.ziel.mkdir()
        # Rest eines früheren Laufs: darf nach einem gescheiterten Rendern nicht liegen bleiben
        (cls.ziel / "s-abfrage.png").write_bytes(b"alt" * 10000)
        umgebung = {
            "SNAPSHOT_ZEIT_BEREIT_S": "8",   # reichlich über den 3 s des langsamsten Szenarios (träge Runner)
            "SNAPSHOT_ZEIT_LADEN_S": "20",
            "SNAPSHOT_ZEIT_GESAMT_S": "200",
        }
        for kennung, modus in SZENARIEN.items():
            if modus is not None:
                umgebung[variable(kennung)] = f"{cls.basis}/{modus}"
        umgebung[variable("s-zu")] = f"http://127.0.0.1:{freier_geschlossener_port()}/GEHEIM/ok"
        argumente = ["--ziel", str(cls.ziel)] + [f"{k}={variable(k)}" for k in SZENARIEN]
        cls.code, cls.ausgabe = skript_lauf(argumente, umgebung)
        if "Chrome konnte nicht gestartet werden" in cls.ausgabe or "Playwright ist nicht verfügbar" in cls.ausgabe:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                raise AssertionError("Chrome/Playwright fehlt auf dem Runner – die Snapshots könnten nicht gerendert werden")
            raise unittest.SkipTest("Chrome/Playwright nicht verfügbar (SNAPSHOT_CHROME_PFAD setzen)")

    def bild(self, kennung: str) -> bytes:
        datei = self.ziel / f"{kennung}.png"
        self.assertTrue(datei.is_file(), f"kein Bild für {kennung}\n{self.ausgabe}")
        return datei.read_bytes()

    def gescheitert(self, kennung: str, grund: str) -> None:
        self.assertFalse((self.ziel / f"{kennung}.png").exists(), f"Bild für {kennung} trotz Fehler")
        self.assertIn(f"::warning::Snapshot {kennung}: Rendern fehlgeschlagen ({grund}).", self.ausgabe)

    def vollstaendig(self, kennung: str) -> None:
        """Bild 1920×1080, Foto da und Text voll eingeblendet (kein blasses oder halbes Bild)."""
        daten = self.bild(kennung)
        self.assertEqual(png_groesse(daten), (1920, 1080))
        self.assertGreaterEqual(len(daten), 20000)
        # safe_fetch.sh übernimmt nur ein Bild, das so endet (sonst gälte es als abgeschnitten)
        self.assertTrue(daten.endswith(PNG_ENDE), "das Bild endet nicht mit dem Schlussabschnitt eines PNG")
        foto_pixel, block_pixel = png_pixel(daten, [PUNKT_FOTO, PUNKT_BLOCK])
        self.assertEqual(foto_pixel, FOTO_FARBE, "Foto fehlt oder ist nicht voll eingeblendet")
        self.assertEqual(block_pixel, BLOCK_FARBE, "Text ist nicht voll eingeblendet")
        self.assertIn(f"Snapshot {kennung}: selbst gerendert", self.ausgabe)

    # ---- Erfolg ----

    def test_seite_wird_vollstaendig_gerendert(self):
        self.vollstaendig("s-ok")

    def test_gleiches_bild_bei_wiederholung(self):
        self.assertEqual(self.bild("s-ok"), self.bild("s-nochmal"))

    def test_langsames_foto_wird_abgewartet(self):
        self.vollstaendig("s-langsam")
        self.assertEqual(self.bild("s-langsam"), self.bild("s-ok"))

    def test_spaet_nachgeladenes_foto_ist_im_bild(self):
        # Die Seite zeigt zuerst nur den Text. Die Kontrollaufnahme bemerkt das nachkommende Foto.
        self.vollstaendig("s-spaet")
        self.assertEqual(self.bild("s-spaet"), self.bild("s-ok"))

    def test_direkt_gesetztes_foto_wird_abgewartet(self):
        # Der Text steht sofort, das Foto (CSS-Hintergrund, nicht vorgeladen) braucht 2,5 s. Dem Dokument
        # sieht man das nicht an: Nur die Prüfung „keine Anfrage mehr unterwegs“ verhindert ein Bild ohne Foto.
        self.vollstaendig("s-direkt")
        self.assertEqual(self.bild("s-direkt"), self.bild("s-ok"))

    def test_spaeter_datenabruf_und_langsames_foto(self):
        # Die Seite holt ihre Daten erst nach 0,8 s; bis dahin war das Netz schon einmal ruhig. Danach
        # braucht das Foto 2,5 s. Es zählt nicht die erste ruhige Phase, sondern die Ruhe vor der Aufnahme.
        self.vollstaendig("s-pause")
        self.assertEqual(self.bild("s-pause"), self.bild("s-ok"))

    def test_seite_mit_strenger_csp_wird_gerendert(self):
        # Verbietet die Seite eval(), müssen die Prüfungen in der Seite trotzdem laufen (als Funktionen)
        self.vollstaendig("s-csp")
        self.assertEqual(self.bild("s-csp"), self.bild("s-ok"))

    def test_spaet_eingefuegter_beitrag_ist_im_bild(self):
        # Das Foto steht schon 2,5 s lang still und nichts wird mehr geladen, bevor der Beitrag überhaupt
        # ins Dokument kommt: Ein großes Bild allein gilt nie als fertige Seite.
        self.vollstaendig("s-artikel-spaeter")

    def test_spaet_eingeblendeter_text_ist_im_bild(self):
        # Das Foto steht schon 2 s lang still, bevor der Text kommt: Ein sichtbares Foto allein
        # genügt nicht, solange es einen Beitragstitel gibt, der noch nicht zu sehen ist.
        self.vollstaendig("s-text-spaeter")
        self.assertEqual(self.bild("s-text-spaeter"), self.bild("s-ok"))

    def test_verzoegerte_einblendung_wird_abgewartet(self):
        # Das Foto ist geladen, wird aber erst 2,4 s später eingeblendet (CSS-Verzögerung). Bis dahin steht das
        # Bild still und nichts wird geladen: Nur die Prüfung „kein Ablauf endet demnächst“ wartet das ab.
        self.vollstaendig("s-verzoegert")
        self.assertEqual(self.bild("s-verzoegert"), self.bild("s-ok"))

    def test_foto_ueber_eine_umleitung_ist_im_bild(self):
        # Umgeleitete Anfragen dürfen weder als Fehler zählen noch als „noch unterwegs“ hängen bleiben
        self.vollstaendig("s-umweg")
        self.assertEqual(self.bild("s-umweg"), self.bild("s-ok"))

    def test_dauerhaft_bewegte_seite_wird_trotzdem_uebernommen(self):
        self.vollstaendig("s-bewegt")
        self.assertIn("::notice::Snapshot s-bewegt: Die Seite bewegt sich dauerhaft", self.ausgabe)

    def test_verborgener_zweiter_beitrag_haelt_die_aufnahme_nicht_auf(self):
        # Seiten mit mehreren Beiträgen im Wechsel: Der gerade verborgene Beitrag (nicht eingeblendet,
        # mit eigenem Foto, einem nie geladenen <img> und einem noch ohne Adresse) darf nicht als „noch nicht
        # fertig“ zählen.
        self.vollstaendig("s-zwei")
        self.assertEqual(self.bild("s-zwei"), self.bild("s-ok"))

    def test_langer_ablauf_wird_nicht_abgewartet(self):
        # Ein Fortschrittsbalken über 30 s ist Dauerbewegung, keine Einblendung
        self.vollstaendig("s-balken")
        self.assertIn("::notice::Snapshot s-balken: Die Seite bewegt sich dauerhaft", self.ausgabe)

    def test_zweiter_versuch_wird_gemeldet(self):
        # Beim ersten Versuch scheitert die Datenabfrage, beim zweiten klappt alles
        self.vollstaendig("s-erst-fehler")
        self.assertIn("::notice::Snapshot s-erst-fehler: Versuch 1 gescheitert (ressource_fetch_500_eigen), "
                      "Versuch 2 erfolgreich.", self.ausgabe)
        self.assertNotIn("::warning::Snapshot s-erst-fehler", self.ausgabe)

    # ---- kein Bild, wenn nicht wirklich der Beitrag zu sehen ist ----

    def test_bot_abfrage_wird_nicht_fotografiert(self):
        self.gescheitert("s-abfrage", "bot_schutz")

    def test_bot_abfrage_ohne_kopfzeile_wird_erkannt(self):
        self.gescheitert("s-abfrage2", "bot_schutz")

    def test_bot_abfrage_der_seite_wird_nicht_wiederholt(self):
        for modus in ("abfrage", "abfrage-ohne-kopf"):
            self.assertEqual(quellseite.Quellseite.abrufe.get(f"/GEHEIM/{modus}"), 1, modus)

    def test_bot_abfrage_beim_datenabruf_wird_erkannt_und_nicht_wiederholt(self):
        # Nicht die Seite, erst ihr Datenabruf wird mit einer Abfrage beantwortet: kein zweiter Versuch
        self.gescheitert("s-abfrage3", "bot_schutz")
        self.assertEqual(quellseite.Quellseite.abrufe.get("/GEHEIM/daten-abfrage/daten"), 1)

    def test_unbrauchbare_schrift_ergibt_kein_bild(self):
        # Die Schriftdatei kommt mit Status 200 an, ist aber abgeschnitten: Die Seite zeigte den Titel in
        # einer Ersatzschrift, und kein Fehler im Netz verriete es.
        self.gescheitert("s-schrift", "schrift_fehler")

    def test_altes_bild_im_zielordner_wird_entfernt(self):
        # Sonst würde safe_fetch.sh ein Bild aus einem früheren Lauf für neu halten
        self.assertFalse((self.ziel / "s-abfrage.png").exists())

    def test_fehler_der_datenabfrage(self):
        self.gescheitert("s-daten500", "ressource_fetch_500_eigen")

    def test_fehlendes_foto(self):
        # Die Seite zeigt dann nur den Text – das wäre ein Bild ohne Foto
        self.gescheitert("s-foto404", "ressource_image_404_eigen")

    def test_fehler_auf_fremdem_rechner_wird_als_fremd_gemeldet(self):
        self.gescheitert("s-fremd404", "ressource_image_404_fremd")

    def test_gescheiterte_anfrage_nennt_den_fehlercode_von_chrome(self):
        # So meldet Chrome eine Anfrage, die nicht ankommt („net::ERR_…“). Nur dieser Code steht im Kurzcode.
        self.gescheitert("s-verweigert", "ressource_image_ERR_CONNECTION_REFUSED_eigen")

    def test_umleitung_auf_anderen_rechner(self):
        self.gescheitert("s-umleitung", "umleitung")

    def test_seite_nicht_gefunden(self):
        self.gescheitert("s-nicht-da", "http_404")
        self.assertEqual(quellseite.Quellseite.abrufe.get("/GEHEIM/nicht-da"), 1, "kein zweiter Versuch")

    def test_quelle_nicht_erreichbar(self):
        self.assertFalse((self.ziel / "s-zu.png").exists())
        self.assertIn("::warning::Snapshot s-zu: Rendern fehlgeschlagen (laden_ERR_CONNECTION_REFUSED).", self.ausgabe)

    def test_fehlende_variable_ist_kein_fehler(self):
        self.assertFalse((self.ziel / "s-fehlt.png").exists())
        self.assertIn("::notice::Snapshot s-fehlt: T_S_FEHLT ist nicht gesetzt", self.ausgabe)
        self.assertNotIn("::warning::Snapshot s-fehlt", self.ausgabe)

    # ---- Gesamtbild ----

    def test_exit_code_meldet_gescheiterte_seiten(self):
        self.assertEqual(self.code, 1, self.ausgabe)

    def test_nur_erfolgreiche_seiten_haben_ein_bild(self):
        bilder = sorted(p.name for p in self.ziel.iterdir())
        self.assertEqual(bilder, ["s-artikel-spaeter.png", "s-balken.png", "s-bewegt.png", "s-csp.png", "s-direkt.png",
                                  "s-erst-fehler.png", "s-langsam.png", "s-nochmal.png", "s-ok.png", "s-pause.png",
                                  "s-spaet.png", "s-text-spaeter.png", "s-umweg.png", "s-verzoegert.png", "s-zwei.png"])

    def test_keine_adresse_in_der_ausgabe(self):
        self.sauber(self.ausgabe)

    def test_waechter_kennt_den_gestarteten_chrome(self):
        # Sonst könnte er ein hängendes Chrome nicht beenden (die Zeile nennte dann „ohne Wächter“)
        self.assertRegex(self.ausgabe, r"(?m)^Chrome [0-9.]+, Playwright [0-9.]+, Start \d+ ms(, Abbild [A-Za-z0-9._ -]+)?\.$")


class Bereit(unittest.TestCase):
    """Die Frage „Ist der Beitrag fertig zu sehen?“ (BEREIT_JS), gestellt an kleine Dokumente in echtem Chrome."""

    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright nicht installiert") from None
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        try:
            chrome = browser.browser_starten(playwright)
        except Error:
            raise unittest.SkipTest("Chrome nicht verfügbar (SNAPSHOT_CHROME_PFAD setzen)") from None
        cls.addClassCleanup(chrome.close)
        cls.seite = chrome.new_page(viewport={"width": 1920, "height": 1080})

    def pruefe(self, erwartet: bool, faelle: dict[str, str]) -> None:
        for name, rumpf in faelle.items():
            with self.subTest(name):
                self.seite.set_content(f"<!doctype html><body>{rumpf}</body>")
                self.assertEqual(self.seite.evaluate(pruefungen.BEREIT_JS), erwartet)

    def test_titel(self):
        self.pruefe(True, {"sichtbar": "<article><h1>Titel</h1></article>",
                           "ein verborgener davor": "<article hidden><h1>Eins</h1></article><article><h1>Zwei</h1></article>"})
        self.pruefe(False, {
            "keiner": "<article><p>Text</p></article>",
            "außerhalb eines Beitrags": "<h1>Anmelden</h1><article><p>Text</p></article>",
            "leer": "<article><h1> <br></h1></article>",
            "halb eingeblendet": '<article style="opacity:.5"><h1>Titel</h1></article>',
            "visibility:hidden": '<article style="visibility:hidden"><h1>Titel</h1></article>',
            "display:none": '<article style="display:none"><h1>Titel</h1></article>',
            "unter dem Fenster": '<article style="position:absolute;top:1080px"><h1>Titel</h1></article>',
            "links vom Fenster": '<article style="position:absolute;left:-500px;width:500px"><h1>Titel</h1></article>',
        })

    def test_bilder(self):
        gut = f'src="data:image/png;base64,{base64.b64encode(LOGO).decode()}"'
        def mit(bild: str) -> str:
            return f'<article><h1>Titel</h1></article>{bild}'
        self.pruefe(True, {
            "geladen": mit(f'<img {gut} width="40" height="40">'),
            # Ohne Adresse oder unbrauchbar, aber nicht zu sehen
            "opacity:0": mit('<img width="40" height="40" style="opacity:0">'),
            "visibility:hidden": mit('<img src="data:image/png;base64,AAAA" width="40" height="40" style="visibility:hidden">'),
            "in einem verborgenen Teil": mit('<div style="opacity:0"><img width="40" height="40"></div>'),
            "display:none": mit('<img width="40" height="40" style="display:none">'),
            "außerhalb des Fensters": mit('<img width="40" height="40" style="position:absolute;top:1080px">'),
        })
        self.pruefe(False, {
            "sichtbar ohne Adresse": mit('<img width="40" height="40">'),
            "sichtbar und unbrauchbar": mit('<img src="data:image/png;base64,AAAA" width="40" height="40">'),
        })


class RendernGrenzen(quellseite.MitServer):
    """Einzelläufe für Zeitbudget und die Anmeldung der geheimen Werte beim Runner."""

    def lauf(self, umgebung: dict[str, str], *paare: str) -> tuple[int, str, Path]:
        ziel = Path(tempfile.mkdtemp(dir=self._tmp.name))
        code, ausgabe = skript_lauf(["--ziel", str(ziel), *paare], umgebung)
        if "Chrome konnte nicht gestartet werden" in ausgabe and "SNAPSHOT_CHROME_PFAD" not in umgebung:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                self.fail("Chrome fehlt auf dem Runner")
            self.skipTest("Chrome nicht verfügbar")
        if "Playwright ist nicht verfügbar" in ausgabe:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                self.fail("Playwright fehlt auf dem Runner")
            self.skipTest("Playwright nicht installiert")
        return code, ausgabe, ziel

    def test_zeitbudget_aufgebraucht(self):
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/ok", "SNAPSHOT_ZEIT_GESAMT_S": "0.1"}, "s-a=T_A")
        self.assertEqual(code, 1)
        self.assertIn("::warning::Snapshot s-a: Rendern fehlgeschlagen (zeitbudget).", ausgabe)
        self.assertEqual(list(ziel.iterdir()), [])
        self.sauber(ausgabe)

    def test_chrome_startet_nicht(self):
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/ok", "SNAPSHOT_CHROME_PFAD": "/nicht/vorhanden/chrome"}, "s-a=T_A")
        self.assertEqual(code, 1)
        self.assertIn("::warning::Snapshots: Chrome konnte nicht gestartet werden (nicht_gefunden)", ausgabe)
        self.assertEqual(list(ziel.iterdir()), [])
        self.sauber(ausgabe)

    def test_seite_ohne_beitrag_wird_nie_uebernommen(self):
        # Antwort 200 vom richtigen Rechner, aber kein Beitrag: nur der Rahmen der Seite (samt durchsichtigem
        # Video), eine Folie nur aus einem großen Bild, eine Anmeldeseite über einem großen Bild.
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/leer", "T_B": f"{self.basis}/bildfolie", "T_C": f"{self.basis}/anmeldung",
             "SNAPSHOT_ZEIT_BEREIT_S": "2"}, "s-a=T_A", "s-b=T_B", "s-c=T_C")
        self.assertEqual(code, 1, ausgabe)
        for kennung in ("s-a", "s-b", "s-c"):
            self.assertIn(f"::warning::Snapshot {kennung}: Rendern fehlgeschlagen (kein_beitrag).", ausgabe)
        self.assertEqual(list(ziel.iterdir()), [])
        self.sauber(ausgabe)
        # Die Seite war in Ordnung, nur ohne Beitrag: Ein zweiter Versuch änderte nichts und unterbleibt
        self.assertEqual(quellseite.Quellseite.abrufe.get("/GEHEIM/leer/daten"), 1)

    def test_haengendes_foto_ergibt_kein_bild(self):
        # Der Beitrag ist zu sehen, aber das Foto kommt nicht: kein Bild ohne Foto. Und keine falsche
        # Diagnose „Bot-Schutz“, nur weil die Seite ein Skript des Schutzes nennt.
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/foto-haengt", "SNAPSHOT_ZEIT_BEREIT_S": "2"}, "s-a=T_A")
        self.assertEqual(code, 1, ausgabe)
        self.assertIn("::warning::Snapshot s-a: Rendern fehlgeschlagen (netz_unruhig).", ausgabe)
        self.assertEqual(list(ziel.iterdir()), [])
        self.sauber(ausgabe)

    def test_blockierte_seite_kostet_nicht_die_uebrigen_bilder(self):
        # Das Skript der ersten Seite hängt in einer Endlosschleife. Die Seite scheitert in ihrer eigenen
        # Zeit, die nächste wird normal gerendert (früher hing der ganze Aufruf bis zum äußeren timeout).
        # Je nachdem, ob die Seite vor oder während einer Prüfung blockiert, bemerkt es die Prüfung selbst
        # oder der Wächter – das Ergebnis ist dasselbe.
        beginn = time.monotonic()
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/blockiert", "T_B": f"{self.basis}/ok", "SNAPSHOT_ZEIT_BEREIT_S": "2",
             "SNAPSHOT_KULANZ_S": "2"},
            "s-a=T_A", "s-b=T_B")
        dauer = time.monotonic() - beginn
        self.assertEqual(code, 1, ausgabe)
        self.assertIn("::warning::Snapshot s-a: Rendern fehlgeschlagen (seite_haengt).", ausgabe)
        self.assertEqual([p.name for p in ziel.iterdir()], ["s-b.png"])
        self.assertLess(dauer, 40, "die blockierte Seite hat den Aufruf aufgehalten")
        self.assertEqual(quellseite.Quellseite.abrufe.get("/GEHEIM/blockiert/daten"), 1, "kein zweiter Versuch")
        self.sauber(ausgabe)

    def test_seite_blockiert_mitten_in_einer_pruefung(self):
        # Die Seite bleibt hängen, während eine Prüfung in ihr schon läuft. Playwrights eigenes Zeitlimit
        # greift dann nicht mehr: Der Aufruf käme nie zurück. Der Wächter beendet Chrome, die Seite
        # scheitert, und die nächste bekommt ein frisch gestartetes Chrome.
        # Die Prüfung bekommt hier 5 s statt 0,25 s: So läuft sie auch auf einem ausgelasteten Rechner
        # sicher schon, wenn die Seite hängen bleibt (sonst käme sie gar nicht erst zustande).
        beginn = time.monotonic()
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/pruefung-blockiert", "T_B": f"{self.basis}/ok", "SNAPSHOT_ZEIT_BEREIT_S": "60",
             "SNAPSHOT_ZEIT_PRUEFEN_S": "5", "SNAPSHOT_KULANZ_S": "2"},
            "s-a=T_A", "s-b=T_B")
        dauer = time.monotonic() - beginn
        self.assertEqual(code, 1, ausgabe)
        self.assertIn("::warning::Snapshot s-a: Rendern fehlgeschlagen (seite_haengt).", ausgabe)
        self.assertIn("Chrome lief nicht mehr und wurde neu gestartet.", ausgabe)
        self.assertEqual([p.name for p in ziel.iterdir()], ["s-b.png"])
        self.assertNotIn("::notice::", ausgabe, "die nächste Seite brauchte einen zweiten Versuch")
        # Ohne Wächter endete die Seite frühestens nach den 60 s, die sie zum Fertigwerden hat
        self.assertLess(dauer, 45, "der hängende Aufruf wurde nicht beendet")
        self.assertEqual(quellseite.Quellseite.abrufe.get("/GEHEIM/pruefung-blockiert/daten"), 1, "kein zweiter Versuch")
        self.sauber(ausgabe)

    @unittest.skipUnless(shutil.which("bash"), "bash benötigt")
    def test_absturz_von_chrome_kostet_nicht_die_uebrigen_bilder(self):
        # Chrome stirbt mitten in der ersten Seite. Es wird neu gestartet, beide Seiten bekommen ihr Bild.
        echt = os.environ.get("SNAPSHOT_CHROME_PFAD") or "/opt/google/chrome/chrome"
        if not Path(echt).exists():
            self.skipTest("Chrome nicht verfügbar")
        ordner = Path(tempfile.mkdtemp(dir=self._tmp.name))
        quellseite.Quellseite.absturz_datei = ordner / "absturz"
        self.addCleanup(setattr, quellseite.Quellseite, "absturz_datei", None)
        # Ersatz-„Chrome“: startet das echte und beendet es beim ersten Mal hart, sobald die Seite ihre
        # Daten abruft (dann legt der Server die Datei „absturz“ an). Der Wächter gibt nach 60 s auf.
        ersatz = ordner / "chrome"
        ersatz.write_text(textwrap.dedent(f"""\
            #!/usr/bin/env bash
            HIER="$(dirname "$0")"
            if [ ! -e "${{HIER}}/schon-gestartet" ]; then
              : > "${{HIER}}/schon-gestartet"
              ( for _ in $(seq 1200); do
                  if [ -e "${{HIER}}/absturz" ]; then kill -9 $$; exit 0; fi
                  kill -0 $$ 2>/dev/null || exit 0
                  sleep 0.05
                done ) </dev/null >/dev/null 2>&1 3<&- 4>&- &
            fi
            exec "{echt}" "$@"
        """), encoding="utf-8")
        ersatz.chmod(0o755)
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/absturz", "T_B": f"{self.basis}/ok", "SNAPSHOT_CHROME_PFAD": str(ersatz)},
            "s-a=T_A", "s-b=T_B")
        self.assertEqual(code, 0, ausgabe)
        self.assertIn("Chrome lief nicht mehr und wurde neu gestartet.", ausgabe)
        # Je nachdem, wie weit die Seite beim Absturz war, heißt der Grund „fehler_…“ oder „laden_…“
        self.assertRegex(
            ausgabe, r"::notice::Snapshot s-a: Versuch 1 gescheitert \((fehler|laden)_[A-Za-z]+\), Versuch 2 erfolgreich\.")
        self.assertEqual(sorted(p.name for p in ziel.iterdir()), ["s-a.png", "s-b.png"])
        self.sauber(ausgabe)

    def test_ausgaben_des_browsers_gelangen_nicht_ins_log(self):
        # Ein „Chrome“, das beim Start seine Parameter ausgibt und dann abbricht
        falsch = Path(tempfile.mkdtemp(dir=self._tmp.name)) / "chrome"
        falsch.write_text(
            '#!/usr/bin/env bash\necho "GEHEIM-AUS-DEM-BROWSER $*"\necho "GEHEIM-AUS-DEM-BROWSER $*" >&2\nexit 3\n',
            encoding="utf-8")
        falsch.chmod(0o755)
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/ok", "SNAPSHOT_CHROME_PFAD": str(falsch), "SNAPSHOT_ZEIT_BROWSERSTART_S": "20"},
            "s-a=T_A")
        self.assertEqual(code, 1)
        self.assertIn("::warning::Snapshots: Chrome konnte nicht gestartet werden", ausgabe)
        self.assertEqual(list(ziel.iterdir()), [])
        self.sauber(ausgabe)

    def test_diagnose_schalter_von_playwright_bleibt_wirkungslos(self):
        # DEBUG=pw:… schreibt jede Adresse auf stderr des Treibers, DEBUGP das ganze Protokoll (samt
        # Adresse) auf stdout des Skripts selbst
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/ok", "DEBUG": "pw:api,pw:browser*,pw:protocol", "DEBUGP": "1", "PWDEBUG": "console"},
            "s-a=T_A")
        self.assertEqual(code, 0, ausgabe)
        self.assertTrue((ziel / "s-a.png").is_file())
        self.sauber(ausgabe)
        self.assertNotIn("SEND>", ausgabe)
        # Dass nur die eigenen Zeilen des Skripts erscheinen, prüft schon self.lauf() (hilfen.EIGENE_ZEILE):
        # Eine Zeile des Treibers oder des Browsers ließe den Aufruf scheitern.

    def treiber_ersatz(self, weiter: bool = True) -> Path:
        """
        Ersatz für das Node von Playwright (PLAYWRIGHT_NODEJS_PATH), also für den ersten Prozess, den das
        Skript startet. Er hält neben sich fest, dass er lief und was er von der Umgebung sieht, schreibt
        ein Kennwort auf alle Kanäle außer stdin/stdout (die gehören dem Protokoll) und übergibt dann an
        das echte Node (weiter=True) oder bricht ab.
        """
        ordner = Path(tempfile.mkdtemp(dir=self._tmp.name))
        ersatz = ordner / "node"
        ersatz.write_text(textwrap.dedent("""\
            #!/usr/bin/env bash
            HIER="$(dirname "$0")"
            : > "${HIER}/gestartet"
            compgen -e > "${HIER}/namen"
            env | grep -c GEHEIM > "${HIER}/treffer"
            echo "GEHEIM-AUS-DEM-TREIBER" >&2
            for FD in 3 4 5 6 7 8 9 10 11 12; do
              { echo "GEHEIM-AUS-DEM-TREIBER" >&"${FD}"; } 2>/dev/null
            done
            WEITER
        """).replace("WEITER", 'exec "$(dirname "$(dirname "$1")")/node" "$@"' if weiter else "exit 1"),
            encoding="utf-8")
        ersatz.chmod(0o755)
        return ersatz

    @unittest.skipUnless(shutil.which("bash"), "bash benötigt")
    def test_treiber_und_browser_erben_weder_log_noch_adressen(self):
        # Der Browser führt den Code der Quellseite aus. Er (und Playwrights Treiber davor) darf weder ins
        # Log schreiben können noch die Adressen oder Zugangsdaten des Laufs in seiner Umgebung finden.
        ersatz = self.treiber_ersatz()
        spur = ersatz.parent / "debug-GEHEIM.log"
        entfernt = {
            "GITHUB_TOKEN": "GEHEIM-zugang", "GH_TOKEN": "GEHEIM-zugang",
            "ACTIONS_RUNTIME_TOKEN": "GEHEIM-zugang", "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "GEHEIM-zugang",
            "ACTIONS_ID_TOKEN_REQUEST_URL": "https://GEHEIM.invalid/token",
            "SELENIUM_REMOTE_URL": "http://127.0.0.1:9/GEHEIM",       # würde den Browserstart umlenken
            "NODE_OPTIONS": "--require=/nicht/vorhanden/GEHEIM.js",   # der Treiber würde damit nicht starten
            "DEBUG_FILE": str(spur),                                  # Diagnose-Ausgaben in eine Datei
            "PWDEBUG": "1",
        }
        code, ausgabe, ziel = self.lauf(
            {"T_A": f"{self.basis}/ok", "T_B": f"{self.basis}/ok", "PLAYWRIGHT_NODEJS_PATH": str(ersatz),
             "DEBUG": "pw:api,pw:browser*,pw:protocol", **entfernt},
            "s-a=T_A", "s-b=T_B")
        self.assertEqual(code, 0, ausgabe)
        self.assertTrue((ersatz.parent / "gestartet").is_file(), "der Ersatz-Treiber wurde nicht benutzt")
        self.assertTrue((ziel / "s-a.png").is_file())
        self.assertTrue((ziel / "s-b.png").is_file())
        self.sauber(ausgabe)   # eine fremde Zeile (das Kennwort des Ersatz-Treibers) ließe schon self.lauf() scheitern
        namen = (ersatz.parent / "namen").read_text(encoding="utf-8").split()
        self.assertIn("PLAYWRIGHT_NODEJS_PATH", namen)   # die Aufzeichnung selbst funktioniert
        for name in ("T_A", "T_B", *entfernt):
            self.assertNotIn(name, namen, f"{name} wird an Treiber und Browser vererbt")
        self.assertEqual((ersatz.parent / "treffer").read_text(encoding="utf-8").strip(), "0",
                         "ein geheimer Wert steht in der Umgebung von Treiber und Browser")
        self.assertFalse(spur.exists(), "Diagnose-Datei wurde geschrieben")

    @unittest.skipUnless(shutil.which("bash"), "bash benötigt")
    def test_ohne_abgeschottete_ausgaben_startet_kein_browser(self):
        # Lässt sich der Weg ins Log nicht abschotten, darf weder Treiber noch Browser starten.
        for stelle in ("dup", "dup2"):
            with self.subTest(stelle=stelle):
                ersatz = self.treiber_ersatz()
                vorab = f"import os\ndef kaputt(*a, **k):\n    raise OSError(9, 'nachgestellt')\nos.{stelle} = kaputt\n"
                ziel = Path(tempfile.mkdtemp(dir=self._tmp.name))
                code, ausgabe = skript_lauf(
                    ["--ziel", str(ziel), "s-a=T_A"],
                    {"T_A": f"{self.basis}/ok", "PLAYWRIGHT_NODEJS_PATH": str(ersatz)}, vorab=vorab)
                self.assertEqual(code, 1, ausgabe)
                self.assertEqual(
                    ausgabe.splitlines(),
                    ["::warning::Snapshots: Ausgaben ließen sich nicht abschotten – keine Seite selbst gerendert."])
                self.assertFalse((ersatz.parent / "gestartet").exists(), "Treiber trotzdem gestartet")
                self.assertEqual(list(ziel.iterdir()), [])

    @unittest.skipUnless(shutil.which("bash"), "bash benötigt")
    def test_ohne_stdout_kein_browser_und_kein_traceback(self):
        ersatz = self.treiber_ersatz()
        ziel = Path(tempfile.mkdtemp(dir=self._tmp.name))
        env = skript_umgebung({"T_A": f"{self.basis}/ok", "PLAYWRIGHT_NODEJS_PATH": str(ersatz)})
        p = subprocess.run(
            ["bash", "-c", 'exec "$@" >&-', "bash", sys.executable, str(SKRIPT), "--ziel", str(ziel), "s-a=T_A"],
            cwd=WURZEL, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertIn(p.returncode, (1, 3), p.stderr)
        self.assertEqual(p.stdout + p.stderr, "")
        self.assertFalse((ersatz.parent / "gestartet").exists(), "Treiber trotzdem gestartet")
        self.assertEqual(list(ziel.iterdir()), [])

    def test_auf_github_werden_adresse_und_rechnername_zuerst_maskiert(self):
        adresse = "https://intern.beispiel.invalid/GEHEIM/seite-1"
        code, ausgabe, _ = self.lauf(
            {"T_A": adresse, "GITHUB_ACTIONS": "true", "SNAPSHOT_CHROME_PFAD": "/nicht/vorhanden/chrome"},
            "s-a=T_A")
        self.assertEqual(code, 1)
        zeilen = ausgabe.splitlines()
        masken = [z[len("::add-mask::"):] for z in zeilen if z.startswith("::add-mask::")]
        for wert in (adresse, "https://intern.beispiel.invalid", "intern.beispiel.invalid"):
            self.assertIn(wert, masken)
        erste_andere = next(i for i, z in enumerate(zeilen) if not z.startswith("::add-mask::"))
        self.assertTrue(all(not z.startswith("::add-mask::") for z in zeilen[erste_andere:]),
                        "Maskierung muss vor jeder anderen Ausgabe stehen")
        rest = "\n".join(zeilen[erste_andere:])
        self.assertNotIn("beispiel", rest)
        self.assertNotIn("GEHEIM", rest)


# ---------------------------------------------------------------------------
# Verhalten ohne Browser
# ---------------------------------------------------------------------------


class OhneBrowser(unittest.TestCase):
    def lauf(self, umgebung: dict[str, str], *argumente: str) -> tuple[int, str]:
        return skript_lauf(list(argumente), umgebung, timeout=60)

    def setUp(self):
        self.ziel = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ziel, True)

    def test_keine_variable_gesetzt(self):
        # Zustand vor dem Anlegen der Secrets: nichts zu tun, kein Fehler, kein Browser nötig
        code, ausgabe = self.lauf({}, "--ziel", str(self.ziel), "a-1=T_A", "b-2=T_B")
        self.assertEqual(code, 0, ausgabe)
        self.assertIn("::notice::Snapshot a-1: T_A ist nicht gesetzt", ausgabe)
        self.assertIn("::notice::Snapshot b-2: T_B ist nicht gesetzt", ausgabe)
        self.assertNotIn("::warning::", ausgabe)
        self.assertEqual(list(self.ziel.iterdir()), [])

    def test_leere_variable_gilt_als_nicht_gesetzt(self):
        code, ausgabe = self.lauf({"T_A": "  \n"}, "--ziel", str(self.ziel), "a-1=T_A")
        self.assertEqual(code, 0, ausgabe)
        self.assertIn("::notice::Snapshot a-1: T_A ist nicht gesetzt", ausgabe)

    def test_ungueltige_adressen_werden_abgelehnt_und_nicht_ausgegeben(self):
        faelle = {
            "T_A": "GEHEIM-ohne-schema.invalid/seite",
            "T_B": "ftp://GEHEIM.invalid/seite",
            "T_C": "http://GEHEIM.invalid/seite",          # http nur für den eigenen Rechner
            "T_D": "https://GEHEIM.invalid/zwei teile",
            "T_E": "https:///GEHEIM-ohne-rechner",
            "T_F": "https://GEHEIM.invalid:abc/seite",
            "T_G": "https://GEHEIM-bücher.invalid/seite",  # Umlaut im Rechnernamen: nur als „xn--…“ erlaubt
        }
        paare = [f"s-{name[-1].lower()}={name}" for name in faelle]
        code, ausgabe = self.lauf(faelle, "--ziel", str(self.ziel), *paare)
        self.assertEqual(code, 1, ausgabe)
        for name in faelle:
            self.assertIn(f"Rendern fehlgeschlagen (adresse_ungueltig) – {name} prüfen.", ausgabe)
        self.assertNotIn("GEHEIM", ausgabe)
        self.assertNotIn("invalid", ausgabe)
        self.assertEqual(list(self.ziel.iterdir()), [])

    def test_falscher_aufruf(self):
        for argumente in ([], ["--ziel", str(self.ziel)], ["a-1=T_A"], ["--ziel", str(self.ziel), "ohne-variable"],
                          ["--ziel", str(self.ziel), "../x=T_A"], ["--ziel", str(self.ziel), "a-1=T_A", "a-1=T_B"],
                          ["--ziel", str(self.ziel), "a-1=1UNGUELTIG"]):
            with self.subTest(argumente=argumente):
                code, ausgabe = self.lauf({"T_A": "https://GEHEIM.invalid/x"}, *argumente)
                self.assertEqual(code, 2, ausgabe)
                self.assertNotIn("GEHEIM", ausgabe)

    def test_einstieg_ohne_paket_meldet_sich_ohne_traceback(self):
        # Fehlt das Paket snapshot/ neben dem Einstieg (oder lässt es sich nicht laden), gibt es wie bei
        # jedem unerwarteten Fehler eine Warnung und Code 3 – der Workflow-Schritt meldet das dann.
        allein = self.ziel / "erstelle_snapshot.py"
        shutil.copy(SKRIPT, allein)
        p = subprocess.run(
            [sys.executable, str(allein), "--ziel", str(self.ziel / "bilder"), "a-1=T_A"],
            cwd=self.ziel, env=skript_umgebung({"T_A": "https://GEHEIM.invalid/x"}),
            capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertEqual(p.stdout + p.stderr, "::warning::Snapshots: Rendern abgebrochen (ModuleNotFoundError).\n")
        self.assertFalse((self.ziel / "bilder").exists())

    def test_unerwarteter_fehler_ohne_traceback(self):
        # Zielordner lässt sich nicht anlegen (dort liegt eine Datei)
        datei = self.ziel / "datei"
        datei.write_text("x", encoding="utf-8")
        code, ausgabe = self.lauf({"T_A": "https://GEHEIM.invalid/x"}, "--ziel", str(datei), "a-1=T_A")
        self.assertEqual(code, 3, ausgabe)
        self.assertRegex(ausgabe, r"::warning::Snapshots: Rendern abgebrochen \([A-Za-z]+\)\.")
        self.assertNotIn("Traceback", ausgabe)
        self.assertNotIn("GEHEIM", ausgabe)


if __name__ == "__main__":
    unittest.main()
