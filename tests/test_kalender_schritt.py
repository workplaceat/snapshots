#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für den Workflow-Schritt „5. Kalender-HTML erstellen“ in snapshots.yml (kalender_schritt.sh).

Das Skript läuft so, wie der Workflow es aufruft, in einem Arbeitsverzeichnis, in dem der Kalender
nie neu erstellt werden kann (ICS-Abruf scheitert). Ein lokaler HTTP-Server spielt die veröffentlichte
Seite (BASE_URL). Geprüft wird das Fehlerverhalten: veröffentlichten Stand übernehmen (nur mit
class="grid"), sonst Abbruch des Laufs. Ebenso für die Küchendienst-Seite (class="kuechendienst"), die beim
echten Erstlauf (404) einen Platzhalter bekommt. Benötigt bash und curl.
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

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "snapshots.yml"
GUELTIG = '<!DOCTYPE html><html><body><section class="grid">alter Kalender</section></body></html>'
DIENST_GUELTIG = '<!DOCTYPE html><html><body class="kuechendienst">alter Küchendienst</body></html>'


def schritt_aus_workflow() -> tuple[list[str], dict[str, str]]:
    """Der Aufruf im Schritt 5 (eine Zeile „run: bash …“) und die Namen seiner env-Einträge."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if z.strip() == "- name: 5. Kalender-HTML erstellen")
    ende = next(i for i in range(start + 1, len(zeilen)) if zeilen[i].strip().startswith("- name:"))
    block = [z.strip() for z in zeilen[start:ende]]
    run = next(z for z in block if z.startswith("run: "))
    env = dict(z.split(": ", 1) for z in block if z.startswith("ICS_URL:"))
    return run[len("run: "):].split(), env


class _Handler(http.server.SimpleHTTPRequestHandler):
    fehler = False
    fehler_dienst = False   # Serverfehler nur für die Küchendienst-Seite
    halb = 0          # so oft bricht die Übertragung noch mittendrin ab
    abrufe = 0        # Abrufe der Kalenderseite
    dienst_abrufe = 0

    def do_GET(self):  # noqa: N802
        if "/kuechendienst/" in self.path:
            _Handler.dienst_abrufe += 1
            if self.fehler or self.fehler_dienst:
                self.send_error(500)
                return
            super().do_GET()
            return
        _Handler.abrufe += 1
        if self.fehler:
            self.send_error(500)
            return
        if _Handler.halb > 0:
            # Status 200 und die volle Länge im Kopf, dann nur die halbe Seite
            _Handler.halb -= 1
            inhalt = Path(self.translate_path(self.path)).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(inhalt)))
            self.end_headers()
            self.wfile.write(inhalt[:len(inhalt) // 2])
            return
        super().do_GET()

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("bash") and shutil.which("curl"), "bash und curl nötig")
class KalenderSchrittTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.arbeit = tmp / "arbeit"
        shutil.copytree(REPO / ".github" / "workflows", self.arbeit / ".github" / "workflows",
                        ignore=shutil.ignore_patterns("__pycache__", "*.yml"))
        shutil.copytree(REPO / "assets", self.arbeit / "assets")
        self.web = tmp / "web"
        (self.web / "base").mkdir(parents=True)
        _Handler.fehler, _Handler.halb, _Handler.abrufe = False, 0, 0
        _Handler.fehler_dienst, _Handler.dienst_abrufe = False, 0
        handler = functools.partial(_Handler, directory=str(self.web))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/base"
        self.bin = tmp / "bin"
        self.bin.mkdir()
        starter = self.bin / "python"
        starter.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        starter.chmod(0o755)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def veroeffentlichen(self, inhalt: str) -> None:
        pfad = self.web / "base" / "calendar" / "index.html"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")

    def dienst_veroeffentlichen(self, inhalt: str) -> None:
        pfad = self.web / "base" / "kuechendienst" / "index.html"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")

    def dienstseite(self) -> Path:
        return self.arbeit / "public" / "kuechendienst" / "index.html"

    def ausfuehren(self) -> subprocess.CompletedProcess:
        befehl, _ = schritt_aus_workflow()
        # ICS_URL fehlt: Das Skript kann den Kalender nicht neu erstellen
        env = {k: v for k, v in os.environ.items() if k != "ICS_URL"}
        env.update(BASE_URL=self.base, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        return subprocess.run(befehl, cwd=self.arbeit, env=env, capture_output=True, text=True, timeout=120)

    def seite(self) -> Path:
        return self.arbeit / "public" / "calendar" / "index.html"

    def test_aufruf_im_workflow(self):
        befehl, env = schritt_aus_workflow()
        self.assertEqual(befehl, ["bash", ".github/workflows/kalender_schritt.sh"])
        self.assertEqual(env, {"ICS_URL": "${{ secrets.ICS_CALENDAR_URL }}"})

    def test_veroeffentlichter_stand_wird_uebernommen(self):
        self.veroeffentlichen(GUELTIG)
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)
        self.assertIn("::warning::Kalender konnte nicht neu erstellt werden", r.stdout)
        self.assertFalse((self.arbeit / "public" / "calendar" / ".alt.html").exists())

    def test_abgebrochene_uebertragung_wird_wiederholt(self):
        # Früher kein zweiter Versuch: Der Lauf brach ab, obwohl die Seite beim nächsten Abruf ganz kam.
        # Das Merkmal steht hinten, damit die halbe Seite es nicht enthält.
        gueltig = "<!DOCTYPE html><html><body>" + "x" * 4000 + '<section class="grid">alt</section></body></html>'
        self.veroeffentlichen(gueltig)
        _Handler.halb = 1
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), gueltig)
        self.assertEqual(_Handler.abrufe, 2)

    def test_dauerhaft_abgebrochene_uebertragung_bricht_ab(self):
        self.veroeffentlichen("<!DOCTYPE html><html><body>" + "x" * 4000 + '<section class="grid">alt</section></body></html>')
        _Handler.halb = 99
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Kalender weder neu erstellt", r.stdout)
        self.assertFalse(self.seite().exists())
        self.assertEqual(_Handler.abrufe, 3)

    def test_fremde_seite_wird_nicht_uebernommen(self):
        self.veroeffentlichen("<html><body>Irgendetwas</body></html>")
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Kalender weder neu erstellt", r.stdout)
        self.assertFalse(self.seite().exists())

    def test_nicht_abrufbar_bricht_ab(self):
        # Erstlauf (404) oder Serverfehler: Ein Deploy ohne Kalender ersetzte die Seite durch einen 404
        for fehler in (False, True):
            with self.subTest(serverfehler=fehler):
                _Handler.fehler = fehler
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 1)
                self.assertIn("::error::", r.stdout)
                self.assertFalse(self.seite().exists())

    def test_dienstseite_wird_uebernommen(self):
        self.veroeffentlichen(GUELTIG)
        self.dienst_veroeffentlichen(DIENST_GUELTIG)
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.dienstseite().read_text(encoding="utf-8"), DIENST_GUELTIG)
        self.assertFalse((self.arbeit / "public" / "kuechendienst" / ".alt.html").exists())

    def test_dienstseite_erstlauf_bekommt_platzhalter(self):
        # Kalender veröffentlicht, Küchendienst-Seite noch nie (404): Platzhalter statt Abbruch
        self.veroeffentlichen(GUELTIG)
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        seite = self.dienstseite().read_text(encoding="utf-8")
        self.assertIn('class="kuechendienst"', seite)
        self.assertIn("derzeit nicht verfügbar", seite)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)

    def test_dienstseite_unklar_bricht_ab(self):
        # Serverfehler oder fremder Inhalt: nicht durch einen Platzhalter ersetzen
        for fall in ("serverfehler", "fremd"):
            with self.subTest(fall=fall):
                self.veroeffentlichen(GUELTIG)
                _Handler.fehler_dienst = fall == "serverfehler"
                self.dienst_veroeffentlichen("<html><body>Irgendetwas</body></html>")
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 1)
                self.assertIn("::error::Küchendienst-Seite weder neu erstellt", r.stdout)
                self.assertFalse(self.dienstseite().exists())

    def test_erfolg_braucht_keinen_ersatz(self):
        # Gegenprobe: Lässt sich der Kalender erstellen, wird nichts abgerufen
        ersatz = self.arbeit / ".github" / "workflows" / "erstelle_kalender.py"
        ersatz.write_text("import os\nos.makedirs('public/calendar', exist_ok=True)\n"
                          "open('public/calendar/index.html', 'w').write('neu')\n", encoding="utf-8")
        _Handler.fehler = True
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), "neu")
        self.assertNotIn("::warning::", r.stdout)
        self.assertEqual(_Handler.abrufe + _Handler.dienst_abrufe, 0)


if __name__ == "__main__":
    unittest.main()
