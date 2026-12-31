#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für den Workflow-Schritt „5b. Wetterseiten erstellen“ in snapshots.yml (wetter_schritt.sh).

Das Skript läuft so, wie der Workflow es aufruft, in einem Arbeitsverzeichnis, in dem der
Abruf bei GeoSphere, Deutschem Wetterdienst und MET Norway immer scheitert.
Ein lokaler HTTP-Server spielt die veröffentlichte Seite (BASE_URL). Geprüft wird
das Fehlerverhalten: abgelegte Vorhersage verwenden, sonst veröffentlichten Stand samt Ablagen übernehmen (nur vollständig
angekommen), Platzhalter nur beim Erstlauf (404), sonst Abbruch. Benötigt bash und curl.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "snapshots.yml"
SEITEN = ("jetzt", "stunden", "woche", "uebersicht")
GUELTIG = '<!DOCTYPE html><html><body class="wetter">alt {name}</body></html>'


def schritt_aus_workflow() -> list[str]:
    """Der Aufruf im Schritt 5b (eine Zeile „run: bash …“), als Befehl."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if "name: 5b. Wetterseiten erstellen" in z)
    ende = next(i for i in range(start + 1, len(zeilen)) if zeilen[i].strip().startswith("- name:"))
    run = next(z.strip() for z in zeilen[start:ende] if z.strip().startswith("run: "))
    return run[len("run: "):].split()


class _Handler(http.server.SimpleHTTPRequestHandler):
    fehler: set[str] = set()
    halb: dict[str, int] = {}   # Pfadteil → wie oft die Übertragung dort noch mittendrin abbricht
    abrufe: list[str] = []      # alle angefragten Pfade

    def do_GET(self):  # noqa: N802
        _Handler.abrufe.append(self.path)
        if any(f in self.path for f in self.fehler):
            self.send_error(500)
            return
        teil = next((t for t, rest in self.halb.items() if t in self.path and rest > 0), None)
        if teil:
            # Die Übertragung bricht mittendrin ab: Status 200 und die volle Länge im Kopf, dann nur die
            # halbe Seite.
            _Handler.halb[teil] -= 1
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
class WetterSchrittTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        # Arbeitsverzeichnis mit Kopie der Skripte; der Abruf scheitert immer
        self.arbeit = tmp / "arbeit"
        ziel = self.arbeit / ".github" / "workflows"
        shutil.copytree(REPO / ".github" / "workflows", ziel,
                        ignore=shutil.ignore_patterns("__pycache__", "*.yml"))
        self.quellen = [p for p in sorted((ziel / "wetter" / "quellen").glob("*.py"))
                        if "\ndef lade()" in p.read_text(encoding="utf-8")]
        for quelle in self.quellen:
            self.anhaengen(quelle, "from .abruf import AbrufFehler\n\n"
                                   "def lade():\n    raise AbrufFehler('Test: kein Netz')\n")
        # Zwischen den Versuchen warten die Skripte einige Sekunden; hier kostete das nur Zeit
        self.anhaengen(ziel / "wetter" / "quellen" / "abruf.py", "time = type('', (), {'sleep': lambda sekunden: None})\n")
        # "Veröffentlichte Seite"
        self.web = tmp / "web"
        (self.web / "base").mkdir(parents=True)
        _Handler.fehler, _Handler.halb, _Handler.abrufe = set(), {}, []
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

    @staticmethod
    def anhaengen(modul: Path, code: str) -> None:
        with open(modul, "a", encoding="utf-8") as f:
            f.write("\n\n" + code)

    def veroeffentlichen(self, name: str, inhalt: str) -> None:
        pfad = self.web / "base" / "wetter" / name / "index.html"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")

    def ausfuehren(self, **umgebung: str) -> subprocess.CompletedProcess:
        env = dict(os.environ, BASE_URL=self.base,
                   PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}", **umgebung)
        return subprocess.run(schritt_aus_workflow(), cwd=self.arbeit, env=env,
                              capture_output=True, text=True, timeout=120)

    def seite(self, name: str) -> str:
        return (self.arbeit / "public" / "wetter" / name / "index.html").read_text(encoding="utf-8")

    def test_kein_abruf_bei_einem_wetterdienst(self):
        """Jede Quelle ist oben abgeschaltet: Sonst hinge der Test am Netz und fragte bei jedem Lauf echte Server."""
        self.assertGreaterEqual({p.stem for p in self.quellen},
                                {"geosphere", "dwd", "metno", "nowcast", "station", "beobachter"})
        r = self.ausfuehren()
        gemeldet = [z for z in r.stderr.splitlines() if "nicht verwendbar (AbrufFehler)" in z]
        self.assertEqual(len(gemeldet), len(self.quellen), r.stderr)

    def test_haengende_quelle_haelt_den_lauf_nicht_auf(self):
        # Kommt die Antwort nur tröpfelnd an, greift keines der Zeitlimits beim Abruf
        self.anhaengen(next(p for p in self.quellen if p.stem == "geosphere"),
                       "def lade():\n    import time\n    time.sleep(60)\n")
        for name in SEITEN:
            self.veroeffentlichen(name, GUELTIG.format(name=name))
        beginn = time.monotonic()
        r = self.ausfuehren(WETTER_ZEITLIMIT="3")
        self.assertLess(time.monotonic() - beginn, 30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("vorheriger Stand wird beibehalten", r.stdout)
        self.assertEqual(self.seite("jetzt"), GUELTIG.format(name="jetzt"))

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

    # ---- die abgelegte Vorhersage (wetter/vorhersage.json) ----

    def vorhersage_veroeffentlichen(self, beginn: datetime) -> str:
        """Legt eine Vorhersage der GeoSphere ab, die zur vollen Stunde `beginn` anfängt und 75 Stunden reicht."""
        beginn = beginn.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        stunden = [[(beginn + timedelta(hours=i)).isoformat(), 3.5, 3, 0.0, 10.0, 20.0] for i in range(75)]
        inhalt = json.dumps({"quellen": {"GeoSphere Austria": {"abgerufen": beginn.isoformat(), "stunden": stunden,
                                                               "tage": []}}})
        pfad = self.web / "base" / "wetter" / "vorhersage.json"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")
        return inhalt

    def abgelegt(self) -> Path:
        return self.arbeit / "public" / "wetter" / "vorhersage.json"

    def test_abgelegte_vorhersage_haelt_die_seiten_aktuell(self):
        for name in SEITEN:
            self.veroeffentlichen(name, GUELTIG.format(name=name))
        inhalt = self.vorhersage_veroeffentlichen(datetime.now(timezone.utc) - timedelta(hours=1))
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("::warning::Wetter: keine Quelle verfügbar – letzte Vorhersage", r.stdout)
        self.assertNotIn("vorheriger Stand wird beibehalten", r.stdout)
        for name in SEITEN:
            self.assertIn("Vorhersage vom", self.seite(name))
        neu, alt = (json.loads(t)["quellen"]["GeoSphere Austria"] for t in (self.abgelegt().read_text("utf-8"), inhalt))
        self.assertEqual(datetime.fromisoformat(neu["abgerufen"]), datetime.fromisoformat(alt["abgerufen"]))
        self.assertEqual(len(neu["stunden"]), 75)

    def test_ablage_bleibt_neben_dem_vorherigen_stand_erhalten(self):
        # Zu alt für neue Seiten: Es gilt der vorherige Stand, die Datei bleibt trotzdem im Deploy
        for name in SEITEN:
            self.veroeffentlichen(name, GUELTIG.format(name=name))
        inhalt = self.vorhersage_veroeffentlichen(datetime.now(timezone.utc) - timedelta(days=5))
        (self.web / "base" / "wetter" / "archiv.json").write_text('{"Archiv": {}}', encoding="utf-8")
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite("jetzt"), GUELTIG.format(name="jetzt"))
        self.assertEqual(self.abgelegt().read_text(encoding="utf-8"), inhalt)
        self.assertEqual(self.abgelegt().with_name("archiv.json").read_text(encoding="utf-8"), '{"Archiv": {}}')

    def test_nicht_abrufbare_ablage_bricht_ab(self):
        # Ein Deploy ohne sie löschte die Vorhersagen für den nächsten Ausfall und das Archiv eines Monats
        for name in SEITEN:
            self.veroeffentlichen(name, GUELTIG.format(name=name))
        self.vorhersage_veroeffentlichen(datetime.now(timezone.utc) - timedelta(days=5))
        archiv = self.abgelegt().with_name("archiv.json")
        (self.web / "base" / "wetter" / "archiv.json").write_text('{"Archiv": {}}', encoding="utf-8")
        for datei, fehler, halb in (("vorhersage.json", {"vorhersage.json"}, {}), ("archiv.json", {"archiv.json"}, {}),
                                    ("archiv.json", set(), {"archiv.json": 99})):
            with self.subTest(datei=datei, halb=halb):
                _Handler.fehler, _Handler.halb, _Handler.abrufe = fehler, halb, []
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(f"::error::Wetter: {datei} ", r.stdout)
                self.assertFalse(self.abgelegt().with_name(datei).exists())
                versuche = sum(p.endswith(datei) for p in _Handler.abrufe)
                self.assertEqual(versuche, {"vorhersage.json": 3, "archiv.json": 4}[datei] + 3)  # erst das Skript, dann curl
        # Kurz gestört: Der nächste Versuch holt die ganze Datei
        _Handler.fehler, _Handler.halb = set(), {"archiv.json": 5}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(archiv.read_text(encoding="utf-8"), '{"Archiv": {}}')

    # ---- die veröffentlichte Seite kommt nur zum Teil an ----

    def lange_seiten_veroeffentlichen(self) -> str:
        """Alle Seiten so lang, dass auch die erste Hälfte das Merkmal einer Wetterseite trägt."""
        for name in SEITEN:
            self.veroeffentlichen(name, GUELTIG.format(name=name) + "<!-- " + "x" * 2000 + " -->")
        woche = (self.web / "base" / "wetter" / "woche" / "index.html").read_text(encoding="utf-8")
        self.assertIn('class="wetter"', woche[:len(woche) // 2])
        return woche

    def abrufe(self, name: str) -> int:
        return sum(1 for pfad in _Handler.abrufe if f"/wetter/{name}/" in pfad)

    def test_abgebrochene_uebertragung_wird_wiederholt(self):
        # Bricht die Übertragung ab, meldet curl trotzdem den Status 200. Die halbe Seite darf nicht als
        # „vorheriger Stand“ wieder veröffentlicht werden: Der nächste Versuch holt die ganze.
        woche = self.lange_seiten_veroeffentlichen()
        _Handler.halb = {"/wetter/woche/": 1}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite("woche"), woche)
        self.assertEqual(self.abrufe("woche"), 2)

    def test_dauerhaft_abgebrochene_uebertragung_bricht_ab(self):
        # Wie bei einem Serverfehler: lieber kein Deploy als eine halbe Seite auf dem TV
        self.lange_seiten_veroeffentlichen()
        _Handler.halb = {"/wetter/woche/": 99}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Wetterseite woche", r.stdout)
        self.assertFalse((self.arbeit / "public" / "wetter" / "woche" / "index.html").exists())
        self.assertFalse((self.arbeit / "public" / "wetter" / ".alt.html").exists())
        self.assertEqual(self.abrufe("woche"), 3)


if __name__ == "__main__":
    unittest.main()
