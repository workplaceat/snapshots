#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für den Workflow-Schritt „5. Küchendienst-Seite erstellen“ in snapshots.yml (kalender_schritt.sh).

Das Skript läuft so, wie der Workflow es aufruft, in einem Arbeitsverzeichnis, in dem die Seite
nie neu erstellt werden kann (ICS-Abruf scheitert). Ein lokaler HTTP-Server spielt die veröffentlichte
Seite (BASE_URL). Geprüft wird das Fehlerverhalten: veröffentlichten Stand übernehmen (nur mit
class="kuechendienst"), beim echten Erstlauf (404) ein Platzhalter, sonst Abbruch des Laufs.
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

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "snapshots.yml"
# Das Merkmal steht wie in der echten Seite vorn: Auch eine abgeschnittene Seite enthält es.
GUELTIG = '<!DOCTYPE html><html><body class="kuechendienst">alter Stand' + "x" * 4000 + "</body></html>"


def schritt_aus_workflow() -> tuple[list[str], dict[str, str]]:
    """Der Aufruf im Schritt 5 (eine Zeile „run: bash …“) und die Namen seiner env-Einträge."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if z.strip() == "- name: 5. Küchendienst-Seite erstellen")
    ende = next(i for i in range(start + 1, len(zeilen)) if zeilen[i].strip().startswith("- name:"))
    block = [z.strip() for z in zeilen[start:ende]]
    run = next(z for z in block if z.startswith("run: "))
    env = dict(z.split(": ", 1) for z in block if z.startswith("ICS_URL:"))
    return run[len("run: "):].split(), env


class _Handler(http.server.SimpleHTTPRequestHandler):
    fehler = False
    halb = 0      # so oft bricht die Übertragung noch mittendrin ab
    abrufe: list[str] = []

    def do_GET(self):  # noqa: N802
        _Handler.abrufe.append(self.path)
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
        _Handler.fehler, _Handler.halb, _Handler.abrufe = False, 0, []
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
        pfad = self.web / "base" / "kuechendienst" / "index.html"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")

    def ausfuehren(self) -> subprocess.CompletedProcess:
        befehl, _ = schritt_aus_workflow()
        # ICS_URL fehlt: Das Skript kann die Seite nicht neu erstellen
        env = {k: v for k, v in os.environ.items() if k != "ICS_URL"}
        env.update(BASE_URL=self.base, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        return subprocess.run(befehl, cwd=self.arbeit, env=env, capture_output=True, text=True, timeout=120)

    def seite(self) -> Path:
        return self.arbeit / "public" / "kuechendienst" / "index.html"

    def dateien(self) -> list[str]:
        """Alles, was der Schritt unter public/ hinterlässt (und damit veröffentlicht würde)."""
        public = self.arbeit / "public"
        return sorted(p.relative_to(public).as_posix() for p in public.rglob("*") if p.is_file())

    def test_aufruf_im_workflow(self):
        befehl, env = schritt_aus_workflow()
        self.assertEqual(befehl, ["bash", ".github/workflows/kalender_schritt.sh"])
        self.assertEqual(env, {"ICS_URL": "${{ secrets.ICS_CALENDAR_URL }}"})

    def test_veroeffentlichter_stand_wird_uebernommen(self):
        self.veroeffentlichen(GUELTIG)
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)
        self.assertIn("::warning::Küchendienst-Seite konnte nicht neu erstellt werden", r.stdout)
        # Nur diese Seite: Den früheren Kalender holt der Schritt auch im Fehlerfall nicht zurück
        self.assertEqual(self.dateien(), ["kuechendienst/index.html"])
        self.assertEqual(_Handler.abrufe, ["/base/kuechendienst/index.html"])

    def test_abgebrochene_uebertragung_wird_wiederholt(self):
        # Früher kein zweiter Versuch: Der Lauf brach ab, obwohl die Seite beim nächsten Abruf ganz kam
        self.veroeffentlichen(GUELTIG)
        _Handler.halb = 1
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)
        self.assertEqual(len(_Handler.abrufe), 2)

    def test_dauerhaft_abgebrochene_uebertragung_bricht_ab(self):
        self.veroeffentlichen(GUELTIG)
        _Handler.halb = 99
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Küchendienst-Seite weder neu erstellt", r.stdout)
        self.assertEqual(self.dateien(), [])
        self.assertEqual(len(_Handler.abrufe), 3)

    def test_erstlauf_bekommt_platzhalter(self):
        # Noch nie veröffentlicht (404): Platzhalter statt Abbruch
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        seite = self.seite().read_text(encoding="utf-8")
        self.assertIn('class="kuechendienst"', seite)
        self.assertIn("derzeit nicht verfügbar", seite)
        self.assertEqual(self.dateien(), ["kuechendienst/index.html"])

    def test_unklarer_stand_bricht_ab(self):
        # Serverfehler oder fremder Inhalt: Ein Deploy ohne die Seite ersetzte sie durch einen 404, und ein
        # Platzhalter wäre schlechter als die veröffentlichte Seite
        for fall in ("serverfehler", "fremd"):
            with self.subTest(fall=fall):
                _Handler.fehler = fall == "serverfehler"
                self.veroeffentlichen("<html><body>Irgendetwas</body></html>")
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 1)
                self.assertIn("::error::Küchendienst-Seite weder neu erstellt", r.stdout)
                self.assertEqual(self.dateien(), [])

    def test_erfolg_braucht_keinen_ersatz(self):
        # Gegenprobe: Lässt sich die Seite erstellen, wird nichts abgerufen
        ersatz = self.arbeit / ".github" / "workflows" / "erstelle_kalender.py"
        ersatz.write_text("import os\nos.makedirs('public/kuechendienst', exist_ok=True)\n"
                          "open('public/kuechendienst/index.html', 'w').write('neu')\n", encoding="utf-8")
        _Handler.fehler = True
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), "neu")
        self.assertNotIn("::warning::", r.stdout)
        self.assertEqual(_Handler.abrufe, [])


if __name__ == "__main__":
    unittest.main()
