#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für den Workflow-Schritt „5b. Wetterseiten erstellen“ in snapshots.yml.

Der Bash-Teil des Schritts wird aus dem Workflow ausgeschnitten und in einem
Arbeitsverzeichnis ausgeführt, in dem der Abruf bei Open-Meteo immer scheitert.
Ein lokaler HTTP-Server spielt die veröffentlichte Seite (BASE_URL). Geprüft wird
das Fehlerverhalten: veröffentlichten Stand übernehmen, Platzhalter nur beim
Erstlauf (404), sonst Abbruch. Benötigt bash und curl.
"""

from __future__ import annotations

import functools
import http.server
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "snapshots.yml"
SEITEN = ("jetzt", "stunden", "woche", "uebersicht")
GUELTIG = '<!DOCTYPE html><html><body class="wetter">alt {name}</body></html>'


def schritt_aus_workflow() -> str:
    """Der run:-Block des Schritts 5b (eingerückter Text bis zum nächsten Schritt)."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if "name: 5b. Wetterseiten erstellen" in z)
    run = next(i for i in range(start, len(zeilen)) if zeilen[i].strip() == "run: |") + 1
    ende = next(i for i in range(run, len(zeilen)) if zeilen[i].strip().startswith("- name:"))
    return textwrap.dedent("\n".join(zeilen[run:ende])) + "\n"


class _Handler(http.server.SimpleHTTPRequestHandler):
    fehler: set[str] = set()

    def do_GET(self):  # noqa: N802
        if any(f in self.path for f in self.fehler):
            self.send_error(500)
            return
        super().do_GET()

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("bash") and shutil.which("curl"), "bash und curl nötig")
class WetterSchrittTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        # Arbeitsverzeichnis mit Kopie der Skripte; der Abruf scheitert immer
        self.arbeit = tmp / "arbeit"
        ziel = self.arbeit / ".github" / "workflows"
        shutil.copytree(REPO / ".github" / "workflows", ziel,
                        ignore=shutil.ignore_patterns("__pycache__", "*.yml"))
        with open(ziel / "wetter" / "quellen" / "geosphere.py", "a", encoding="utf-8") as f:
            f.write("\n\nfrom .abruf import AbrufFehler\n\n"
                    "def lade_vorhersage(*args, **kwargs):\n    raise AbrufFehler('Test: kein Netz')\n")
        # "Veröffentlichte Seite"
        self.web = tmp / "web"
        (self.web / "base").mkdir(parents=True)
        _Handler.fehler = set()
        handler = functools.partial(_Handler, directory=str(self.web))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/base"
        # "python" im Schritt = derselbe Interpreter wie die Tests. Kleines Startskript statt Symlink:
        # Ein Symlink auf den Python einer venv verliert deren Pakete (pyvenv.cfg liegt neben dem Original).
        self.bin = tmp / "bin"
        self.bin.mkdir()
        starter = self.bin / "python"
        starter.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        starter.chmod(0o755)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def veroeffentlichen(self, name: str, inhalt: str) -> None:
        pfad = self.web / "base" / "wetter" / name / "index.html"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")

    def ausfuehren(self) -> subprocess.CompletedProcess:
        env = dict(os.environ, BASE_URL=self.base,
                   PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        return subprocess.run(["bash", "-c", schritt_aus_workflow()], cwd=self.arbeit, env=env,
                              capture_output=True, text=True, timeout=120)

    def seite(self, name: str) -> str:
        return (self.arbeit / "public" / "wetter" / name / "index.html").read_text(encoding="utf-8")

    def test_veroeffentlichter_stand_wird_uebernommen(self):
        for name in SEITEN:
            self.veroeffentlichen(name, GUELTIG.format(name=name))
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for name in SEITEN:
            self.assertEqual(self.seite(name), GUELTIG.format(name=name))
        self.assertIn("vorheriger Stand wird beibehalten", r.stdout)
        self.assertFalse((self.arbeit / "public" / "wetter" / ".alt.html").exists())

    def test_erstlauf_platzhalter(self):
        self.veroeffentlichen("jetzt", GUELTIG.format(name="jetzt"))  # nur eine Seite schon online
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite("jetzt"), GUELTIG.format(name="jetzt"))
        for name in ("stunden", "woche", "uebersicht"):
            self.assertIn("nicht verfügbar", self.seite(name))
        self.assertTrue((self.arbeit / "public" / "wetter" / "index.html").exists())

    def test_serverfehler_bricht_ab(self):
        for name in SEITEN:
            self.veroeffentlichen(name, GUELTIG.format(name=name))
        _Handler.fehler = {"/wetter/woche/"}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Wetterseite woche", r.stdout)

    def test_fremde_seite_wird_nicht_uebernommen(self):
        for name in SEITEN:
            self.veroeffentlichen(name, "<html><body>Irgendetwas</body></html>")
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::", r.stdout)


if __name__ == "__main__":
    unittest.main()
