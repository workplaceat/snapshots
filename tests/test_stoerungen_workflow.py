#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für den Workflow-Schritt „5c. Störungsseiten erstellen“ in snapshots.yml (stoerungen_schritt.sh).

Das Skript läuft so, wie der Workflow es aufruft. Ein lokaler HTTP-Server spielt sowohl den RSS-Feed als auch die
veröffentlichten Seiten (BASE_URL). Geprüft wird der ganze Weg vom Feed bis zu den Dateien und das Fehlerverhalten:
nur noch die geplanten Meldungen zeigen (stoerungen/geplant.json), sonst
veröffentlichten Stand übernehmen (nur vollständig angekommen), Platzhalter nur beim Erstlauf (404), sonst Abbruch.
Benötigt bash und curl.
"""

from __future__ import annotations

import functools
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # die Hilfsmodule liegen neben den Tests
from hilfen import WORKFLOW, WORKFLOWS  # noqa: E402
from stoerungsfeed import AKTUELLE, GEPLANTE, feed_xml, zehn  # noqa: E402

# Die beiden Adressen des Feeds und die Pfade, unter denen der lokale Server sie spielt
ADRESSEN = {
    "https://raw.githubusercontent.com/Origamihase/wien-oepnv/main/docs/feed.xml": "/repo/feed.xml",
    "https://origamihase.github.io/wien-oepnv/feed.xml": "/pages/feed.xml",
}
GUELTIG = '<!DOCTYPE html><html><body class="stoerung">alt {nummer}</body></html>'
NUMMERN = range(1, 11)


def schritt_aus_workflow() -> list[str]:
    """Der Aufruf im Schritt 5c (eine Zeile „run: bash …“), als Befehl."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if "name: 5c. Störungsseiten erstellen" in z)
    ende = next(i for i in range(start + 1, len(zeilen)) if zeilen[i].strip().startswith("- name:"))
    run = next(z.strip() for z in zeilen[start:ende] if z.strip().startswith("run: "))
    return run[len("run: "):].split()


class _Handler(http.server.SimpleHTTPRequestHandler):
    fehler: set[str] = set()    # Pfadteile, die mit HTTP 500 antworten
    halb: dict[str, int] = {}   # Pfadteil → wie oft die Übertragung dort noch mittendrin abbricht
    abrufe: list[str] = []      # alle angefragten Pfade

    def do_GET(self):  # noqa: N802
        _Handler.abrufe.append(self.path)
        if any(teil in self.path for teil in self.fehler):
            self.send_error(500)
            return
        teil = next((t for t, rest in self.halb.items() if t in self.path and rest > 0), None)
        if teil:
            # Status 200 und die volle Länge im Kopf, dann nur die halbe Datei
            _Handler.halb[teil] -= 1
            inhalt = Path(self.translate_path(self.path)).read_bytes()
            self.send_response(200)
            self.send_header("Content-Length", str(len(inhalt)))
            self.end_headers()
            self.wfile.write(inhalt[:len(inhalt) // 2])
            return
        super().do_GET()

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("bash") and shutil.which("curl"), "bash und curl nötig")
class StoerungenSchrittTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ordner = Path(tmp.name)
        self.web = ordner / "web"
        self.web.mkdir()
        _Handler.fehler, _Handler.halb, _Handler.abrufe = set(), {}, []
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Handler, directory=str(self.web)))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
        # Arbeitsverzeichnis mit einer Kopie der Skripte, die den Feed vom lokalen Server holt (ohne Wartezeiten)
        self.arbeit = ordner / "arbeit"
        ziel = self.arbeit / ".github" / "workflows"
        shutil.copytree(WORKFLOWS, ziel, ignore=shutil.ignore_patterns("__pycache__", "*.yml"))
        quelle = ziel / "stoerungen" / "quelle.py"
        text = quelle.read_text(encoding="utf-8")
        for alt, neu in (*((adresse, self.base + pfad) for adresse, pfad in ADRESSEN.items()),
                         ("pause: float = 5.0", "pause: float = 0.0")):
            self.assertEqual(text.count(alt), 1, alt)
            text = text.replace(alt, neu)
        quelle.write_text(text, encoding="utf-8")
        # "python" im Schritt = derselbe Interpreter wie die Tests (kleines Startskript, siehe test_wetter_workflow.py)
        self.bin = ordner / "bin"
        self.bin.mkdir()
        starter = self.bin / "python"
        starter.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        starter.chmod(0o755)

    def feed(self, inhalt: bytes, pfade=tuple(ADRESSEN.values())) -> None:
        for pfad in pfade:
            datei = self.web / pfad.lstrip("/")
            datei.parent.mkdir(exist_ok=True)
            datei.write_bytes(inhalt)

    def veroeffentlichen(self, vorlage: str = GUELTIG, nummern=NUMMERN) -> None:
        for nummer in nummern:
            pfad = self.web / "stoerungen" / str(nummer) / "index.html"
            pfad.parent.mkdir(parents=True, exist_ok=True)
            pfad.write_text(vorlage.format(nummer=nummer), encoding="utf-8")

    def ausfuehren(self) -> subprocess.CompletedProcess:
        # no_proxy: Der lokale Server ist auch hinter einem Proxy direkt zu erreichen
        env = dict(os.environ, BASE_URL=self.base, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                   no_proxy="127.0.0.1", NO_PROXY="127.0.0.1")
        return subprocess.run(schritt_aus_workflow(), cwd=self.arbeit, env=env,
                              capture_output=True, text=True, timeout=120)

    def seite(self, nummer: int) -> str:
        return (self.arbeit / "public" / "stoerungen" / str(nummer) / "index.html").read_text(encoding="utf-8")

    def abrufe(self, teil: str) -> int:
        return sum(1 for pfad in _Handler.abrufe if teil in pfad)

    # ---- der Feed ist da ----

    def test_neu_erstellt(self):
        self.feed(feed_xml(*zehn()))
        self.veroeffentlichen()
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for nummer in NUMMERN:
            self.assertIn(f">Meldung Nummer {nummer}</h1>", self.seite(nummer))
            self.assertIn(f"Meldung {nummer} von 10", self.seite(nummer))
        self.assertTrue((self.arbeit / "public" / "stoerungen" / "index.html").exists())
        self.assertIn("Fertig! 10 Störungsseiten aus 10 Meldungen erstellt", r.stdout)
        self.assertNotIn("vorheriger Stand", r.stdout)
        self.assertEqual(self.abrufe("/stoerungen/"), 0)   # der veröffentlichte Stand ist dann nicht gefragt

    def test_neuere_fassung_aus_dem_repo(self):
        # GitHub Pages hinkt hinterher (so am 22.12.2026 um 12:46): Es zählt, was schon im Repo des Feeds liegt
        self.feed(feed_xml(*zehn(), stand="Tue, 22 Dec 2026 12:32:17 +0100"), ["/repo/feed.xml"])
        self.feed(feed_xml(("U6: Alte Meldung", "[Heute]", ""), stand="Tue, 22 Dec 2026 12:00:53 +0100"), ["/pages/feed.xml"])
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Stand 22.12.2026, 12:32 Uhr", self.seite(1))
        self.assertIn("Meldung Nummer 1", self.seite(1))

    def test_ohne_repo_zaehlt_github_pages(self):
        self.feed(feed_xml(*zehn()), ["/pages/feed.xml"])
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Meldung 10 von 10", self.seite(10))
        self.assertIn("::notice::Störungen: Feed (Repo) nicht verwendbar (nicht abrufbar, HTTP 404).", r.stdout)

    def test_feed_kommt_erst_beim_zweiten_mal_ganz_an(self):
        self.feed(feed_xml(*zehn()), ["/repo/feed.xml"])
        _Handler.halb = {"/repo/feed.xml": 1}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.abrufe("/repo/feed.xml"), 2)
        self.assertIn("Meldung 10 von 10", self.seite(10))

    # ---- der Feed fehlt, die geplanten Meldungen sind abgelegt ----

    def ablage_veroeffentlichen(self) -> Path:
        """Ein guter Lauf, dessen Ergebnis veröffentlicht wird; danach ist der Feed nicht mehr da."""
        self.feed(feed_xml(*AKTUELLE, *GEPLANTE[:2]))   # deren Ende liegt nach 2026 oder ist offen
        self.assertEqual(self.ausfuehren().returncode, 0)
        shutil.copytree(self.arbeit / "public" / "stoerungen", self.web / "stoerungen", dirs_exist_ok=True)
        shutil.rmtree(self.arbeit / "public")
        for pfad in ADRESSEN.values():
            (self.web / pfad.lstrip("/")).unlink()
        _Handler.abrufe = []
        return self.web / "stoerungen" / "geplant.json"

    def test_ausfall_zeigt_nur_geplantes(self):
        ablage = self.ablage_veroeffentlichen()
        self.assertIn("Polizeieinsatz", (self.web / "stoerungen" / "1" / "index.html").read_text(encoding="utf-8"))
        # Ein Ende weit in der Zukunft, damit der Test nicht vom Datum abhängt
        ablage.write_text(ablage.read_text(encoding="utf-8").replace("2027-03-15", "2099-03-15"), encoding="utf-8")
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for nummer in NUMMERN:
            self.assertRegex(self.seite(nummer), r"Meldung [12] von 2 \(nur Geplantes\)")
            self.assertNotRegex(self.seite(nummer), "Polizeieinsatz|Gleisschaden")
        self.assertIn("::warning::Störungs-Feed nicht verfügbar", r.stdout)
        self.assertNotIn("vorheriger Stand", r.stdout)
        # Sie geht unverändert wieder in den Deploy, sonst fehlte sie beim nächsten Lauf
        self.assertEqual((self.arbeit / "public" / "stoerungen" / "geplant.json").read_bytes(), ablage.read_bytes())

    def test_ohne_brauchbare_ablage_gilt_der_vorherige_stand(self):
        ablage = self.ablage_veroeffentlichen()
        self.veroeffentlichen()
        for name in ("serverfehler", "halb", "unbrauchbar"):
            with self.subTest(name):
                shutil.rmtree(self.arbeit / "public", ignore_errors=True)
                _Handler.fehler = {"geplant.json"} if name == "serverfehler" else set()
                _Handler.halb = {"geplant.json": 99} if name == "halb" else {}
                if name == "unbrauchbar":
                    ablage.write_text("<html></html>", encoding="utf-8")
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.seite(1), GUELTIG.format(nummer=1))
                self.assertIn("vorheriger Stand wird beibehalten", r.stdout)
                if name != "unbrauchbar":   # weder eine Fehlerseite noch eine halbe Datei kommt in den Deploy
                    self.assertFalse((self.arbeit / "public" / "stoerungen" / "geplant.json").exists())

    # ---- der Feed fehlt oder ist unbrauchbar ----

    def test_veroeffentlichter_stand_wird_uebernommen(self):
        self.veroeffentlichen()
        for name, inhalt in (("kein Feed", None), ("Wartungsseite statt Feed", b"<!DOCTYPE html><html>Wartung</html>"),
                             ("halber Feed", feed_xml(*zehn())[:900])):
            with self.subTest(name):
                shutil.rmtree(self.arbeit / "public", ignore_errors=True)
                if inhalt is not None:
                    self.feed(inhalt)
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                for nummer in NUMMERN:
                    self.assertEqual(self.seite(nummer), GUELTIG.format(nummer=nummer))
                self.assertIn("::warning::Störungsseiten konnten nicht neu erstellt werden", r.stdout)
                # Die Linkliste gehört dazu, die Zwischendatei nicht
                self.assertTrue((self.arbeit / "public" / "stoerungen" / "index.html").exists())
                self.assertFalse((self.arbeit / "public" / "stoerungen" / ".alt.html").exists())

    def test_erstlauf_platzhalter(self):
        self.veroeffentlichen(nummern=(1, 2))   # nur zwei Seiten schon online
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite(2), GUELTIG.format(nummer=2))
        for nummer in range(3, 11):
            self.assertIn("derzeit nicht verfügbar", self.seite(nummer))
        self.assertIn("Platzhalter für 8 Seiten", r.stdout)

    def test_serverfehler_bricht_ab(self):
        self.veroeffentlichen()
        _Handler.fehler = {"/stoerungen/7/"}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Störungsseite 7 weder neu erstellt", r.stdout)

    def test_fremde_seite_wird_nicht_uebernommen(self):
        self.veroeffentlichen("<html><body>Irgendetwas</body></html>")
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Störungsseite 1 ", r.stdout)

    # ---- die veröffentlichte Seite kommt nur zum Teil an ----

    LANG = GUELTIG + "<!-- " + "x" * 2000 + " -->"   # auch die erste Hälfte trägt das Merkmal

    def test_abgebrochene_uebertragung_wird_wiederholt(self):
        self.veroeffentlichen(self.LANG)
        _Handler.halb = {"/stoerungen/3/": 1}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite(3), self.LANG.format(nummer=3))
        self.assertEqual(self.abrufe("/stoerungen/3/"), 2)

    def test_dauerhaft_abgebrochene_uebertragung_bricht_ab(self):
        # Wie bei einem Serverfehler: lieber kein Deploy als eine halbe Seite auf dem TV
        self.veroeffentlichen(self.LANG)
        _Handler.halb = {"/stoerungen/3/": 99}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Störungsseite 3 ", r.stdout)
        self.assertFalse((self.arbeit / "public" / "stoerungen" / "3" / "index.html").exists())
        self.assertFalse((self.arbeit / "public" / "stoerungen" / ".alt.html").exists())
        self.assertEqual(self.abrufe("/stoerungen/3/"), 3)


if __name__ == "__main__":
    unittest.main()
