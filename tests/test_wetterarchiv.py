#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für das dauerhafte Archiv der Wettervorhersagen: wetter-archiv.yml, wetterarchiv_schritt.sh, sichere_wetterarchiv.py und
wetter/tagesarchiv.py.

Die Schritte laufen so, wie der Workflow sie aufruft, gegen einen lokalen Server (veröffentlichte Seiten) und ein lokales Repo
an Stelle von GitHub. Benötigt bash, curl und git.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hilfen import WORKFLOWS, WURZEL  # noqa: E402

sys.path.insert(0, str(WORKFLOWS))
import vergleiche_wetter  # noqa: E402
from wetter import modell, tagesarchiv  # noqa: E402

DATEI = WORKFLOWS / "wetter-archiv.yml"
TOKEN = "geheimes-token"


def eintraege(*zeiten: str) -> dict:
    return {z: {"ab": z, "temperatur": [1.0, None]} for z in zeiten}


class Tage(unittest.TestCase):
    HEUTE = date(2027, 1, 1)

    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ordner, True)

    def dateien(self) -> dict[str, dict]:
        return {str(p.relative_to(self.ordner)): json.loads(p.read_text(encoding="utf-8"))
                for p in sorted(self.ordner.rglob("*.json"))}

    def test_je_abgeschlossenem_tag_eine_datei(self):
        # Es zählt der Wiener Tag, so wie die Zeiten im Archiv stehen: 00:16 Uhr gehört zum neuen, auch wenn es in UTC noch der
        # alte ist
        archiv = {modell.DWD: eintraege("2026-12-30T22:16+01:00", "2026-12-31T00:16+01:00", "2027-01-01T00:16+01:00"),
                  modell.ANGEZEIGT: eintraege("2026-12-31T00:16+01:00"), modell.METNO: {}}
        self.assertEqual(tagesarchiv.sichern(archiv, self.ordner, self.HEUTE), [date(2026, 12, 30), date(2026, 12, 31)])
        self.assertEqual(self.dateien(), {
            "2026/2026-12-30.json": {modell.DWD: eintraege("2026-12-30T22:16+01:00")},
            "2026/2026-12-31.json": {modell.DWD: eintraege("2026-12-31T00:16+01:00"),
                                     modell.ANGEZEIGT: eintraege("2026-12-31T00:16+01:00")}})
        self.assertIn("CC BY 4.0", (self.ordner / "README.md").read_text(encoding="utf-8"))

    def test_was_da_ist_bleibt_unveraendert(self):
        # Das veröffentlichte Archiv begann neu: Vom 30. ist darin nur noch der Abend da
        tagesarchiv.sichern({modell.DWD: eintraege("2026-12-30T07:16+01:00", "2026-12-30T22:16+01:00")}, self.ordner, self.HEUTE)
        vorher = self.dateien()
        neu = {modell.DWD: eintraege("2026-12-30T22:16+01:00", "2027-01-01T01:16+01:00")}
        self.assertEqual(tagesarchiv.sichern(neu, self.ordner, date(2027, 1, 2)), [date(2027, 1, 1)])
        self.assertEqual({**vorher, "2027/2027-01-01.json": {modell.DWD: eintraege("2027-01-01T01:16+01:00")}}, self.dateien())

    def test_die_tage_ergeben_zusammen_wieder_das_archiv(self):
        zeiten = [(datetime(2026, 12, 20, 1, 16, tzinfo=modell.WIEN) + timedelta(hours=3 * i)).isoformat(timespec="minutes")
                  for i in range(8 * 11)]
        archiv = {name: eintraege(*zeiten[i::2]) for i, name in enumerate(modell.ARCHIVIERT)}
        self.assertEqual(len(tagesarchiv.sichern(archiv, self.ordner, self.HEUTE)), 11)
        self.assertEqual(vergleiche_wetter.zusammenlegen(list(self.dateien().values())), archiv)


@unittest.skipUnless(all(map(shutil.which, ("bash", "curl", "git"))), "bash, curl und git nötig")
class Schritte(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.archiv = self.tmp / "web/wetter/archiv.json"
        self.archiv.parent.mkdir(parents=True)

        class Dienst(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Dienst, directory=str(self.tmp / "web")))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.basis = f"http://127.0.0.1:{server.server_port}"
        # An Stelle von GitHub, mit einem Branch main
        self.github = self.tmp / "github.git"
        self.git("init", "--quiet", "--bare", "--initial-branch", "main", str(self.github))
        code = self.tmp / "code"
        self.git("clone", "--quiet", str(self.github), str(code))
        self.git("-C", str(code), "-c", "user.name=x", "-c", "user.email=x@example.org", "commit", "--quiet", "--allow-empty",
                 "-m", "Code")
        self.git("-C", str(code), "push", "--quiet", "origin", "HEAD:main")
        # Weit genug weg von Mitternacht: Der jüngste Tag ist nie abgeschlossen, der älteste immer
        heute = datetime.now(modell.WIEN).replace(hour=12, minute=0, second=0, microsecond=0)
        self.tage = [heute + timedelta(days=i) for i in (-4, -3, -2, 1)]

    def git(self, *befehl: str) -> str:
        return subprocess.run(["git", *befehl], check=True, capture_output=True, text=True,
                              env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull}).stdout

    def veroeffentlichen(self, *tage: datetime) -> None:
        self.archiv.write_text(json.dumps({modell.DWD: eintraege(*(t.isoformat(timespec="minutes") for t in tage))}),
                               encoding="utf-8")

    def lauf(self, **env) -> tuple[int, str]:
        """Ein Lauf des Workflows: die beiden Aufrufe aus wetter-archiv.yml, jeder nur mit seiner Umgebung."""
        rest = self.tmp / "runner"
        shutil.rmtree(rest, ignore_errors=True)
        rest.mkdir()
        ausgabe = ""
        for zugang in ({}, {"GH_TOKEN": TOKEN}):
            p = subprocess.run(["bash", str(WORKFLOWS / "wetterarchiv_schritt.sh"), "hochladen" if zugang else "sichern"],
                               cwd=WURZEL, capture_output=True, text=True, timeout=60,
                               env={"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": os.devnull, "RUNNER_TEMP": str(rest),
                                    "GITHUB_REPOSITORY": "Konto/snapshots", "GITHUB_REPOSITORY_OWNER": "Konto",
                                    "GITHUB_SERVER_URL": "https://github.invalid", "BASE_URL": self.basis,
                                    "REPO_URL": self.github.as_uri(), **zugang, **env})
            ausgabe += p.stdout + p.stderr
            if p.returncode:
                return p.returncode, ausgabe
        self.assertNotIn(TOKEN, ausgabe + "".join(p.read_text("utf-8", "replace") for p in rest.rglob("*") if p.is_file()))
        return 0, ausgabe

    def dateien(self) -> set[str]:
        return set(self.git("-C", str(self.github), "ls-tree", "-r", "--name-only", "wetter-archiv").split())

    def commits(self) -> int:
        return int(self.git("-C", str(self.github), "rev-list", "--count", "wetter-archiv"))

    def test_erster_lauf_und_die_naechsten(self):
        a, b, c, morgen = self.tage
        namen = [f"{t:%Y}/{t:%Y-%m-%d}.json" for t in (a, b, c)]
        self.veroeffentlichen(a, b, morgen)
        code, ausgabe = self.lauf()
        self.assertEqual((code, ausgabe), (0, f"Wetter-Archiv: {a:%d.%m.%Y}, {b:%d.%m.%Y}.\n"))
        self.assertEqual(self.dateien(), {"README.md", *namen[:2]})
        self.assertEqual(self.commits(), 1)  # ohne die Vorgeschichte von main
        # Nichts Neues: kein Commit
        self.assertEqual(self.lauf(), (0, "Wetter-Archiv: nichts Neues.\n"))
        self.assertEqual(self.commits(), 1)
        # Der älteste Tag ist nicht mehr veröffentlicht, im Branch bleibt er
        self.veroeffentlichen(b, c, morgen)
        self.assertEqual(self.lauf(), (0, f"Wetter-Archiv: {c:%d.%m.%Y}.\n"))
        self.assertEqual(self.dateien(), {"README.md", *namen})
        self.assertEqual(self.commits(), 2)
        self.assertEqual(self.git("-C", str(self.github), "log", "-1", "--format=%an|%s", "wetter-archiv").strip(),
                         f"github-actions[bot]|Wetter-Archiv: {c:%d.%m.%Y}.")
        self.assertEqual(self.git("-C", str(self.github), "rev-list", "--count", "main").strip(), "1")

    def test_stoerung_aendert_nichts(self):
        self.veroeffentlichen(*self.tage[:2])
        self.assertEqual(self.lauf()[0], 0)
        # Archiv unbrauchbar
        for inhalt in ("{", "[]", '{"x": {"keine Zeit": {}}}', '{"x": 1}'):
            self.archiv.write_text(inhalt, encoding="utf-8")
            code, ausgabe = self.lauf()
            self.assertEqual(code, 1, inhalt)
            self.assertRegex(ausgabe, r"^::error::Wetter-Archiv: veröffentlichtes Archiv unbrauchbar \(\w+\)\.\n$")
        # Repo nicht erreichbar: Das heißt nicht, dass es den Branch nicht gibt
        self.veroeffentlichen(*self.tage)
        code, ausgabe = self.lauf(REPO_URL=(self.tmp / "gibt-es-nicht.git").as_uri())
        self.assertEqual(code, 1)
        self.assertIn("::error::Wetter-Archiv: Branch wetter-archiv nicht abrufbar.", ausgabe)
        # Seiten nicht erreichbar
        self.archiv.unlink()
        self.assertNotEqual(self.lauf(BASE_URL=f"{self.basis}/weg")[0], 0)
        self.assertEqual(self.commits(), 1)
        # Der nächste Lauf holt es nach
        self.veroeffentlichen(*self.tage)
        self.assertEqual(self.lauf()[0], 0)
        self.assertEqual(self.commits(), 2)

    def test_adressen_und_zugang(self):
        # Ein Ersatz-„git“ und ein Ersatz-„curl“ zeigen, womit die Schritte sie auf GitHub aufrufen
        ersatz = self.tmp / "bin"
        ersatz.mkdir()
        for name in ("git", "curl"):
            (ersatz / name).write_text(f'#!/bin/sh\necho {name} "$@"\n', encoding="utf-8")
            (ersatz / name).chmod(0o755)
        self.veroeffentlichen(*self.tage)
        umgebung = {"PATH": f"{ersatz}{os.pathsep}{os.environ['PATH']}", "RUNNER_TEMP": str(self.tmp / "web/wetter"),
                    "GITHUB_REPOSITORY": "Konto/snapshots", "GITHUB_REPOSITORY_OWNER": "Konto",
                    "GITHUB_SERVER_URL": "https://github.example"}
        (self.tmp / "web/wetter/wetter-archiv").mkdir()
        ausgabe = subprocess.run(["bash", str(WORKFLOWS / "wetterarchiv_schritt.sh"), "sichern"], cwd=WURZEL, env=umgebung,
                                 capture_output=True, text=True, timeout=60).stdout
        self.assertIn(" https://konto.github.io/snapshots/wetter/archiv.json ", ausgabe)
        self.assertIn(" --branch wetter-archiv https://github.example/Konto/snapshots ", ausgabe)
        # Der Zugang, den git beim Hochladen abfragt
        helfer = re.search(r"credential\.helper='!(.+)' \\\n", (WORKFLOWS / "wetterarchiv_schritt.sh").read_text(encoding="utf-8"))
        zugang = subprocess.run(["git", "-c", "credential.helper=", "-c", f"credential.helper=!{helfer[1]}", "credential", "fill"],
                                input="protocol=https\nhost=github.com\n\n", env={**os.environ, "GH_TOKEN": TOKEN},
                                capture_output=True, text=True, timeout=30).stdout
        self.assertIn("username=x-access-token\n", zugang)
        self.assertIn(f"password={TOKEN}\n", zugang)

    def test_falscher_aufruf(self):
        p = subprocess.run(["bash", str(WORKFLOWS / "wetterarchiv_schritt.sh")], capture_output=True, text=True,
                           env={"PATH": os.environ["PATH"], "RUNNER_TEMP": "x", "GITHUB_REPOSITORY": "a/b",
                                "GITHUB_REPOSITORY_OWNER": "a", "GITHUB_SERVER_URL": "x"})
        self.assertEqual((p.returncode, p.stdout), (2, ""))


class Workflow(unittest.TestCase):
    TEXT = DATEI.read_text(encoding="utf-8")

    def test_schreiben_darf_nur_der_job_und_nur_ins_repo(self):
        self.assertIn("\npermissions: {}\n", self.TEXT)
        self.assertEqual(re.findall(r"^ +([a-z-]+): (?:write|read)\b", self.TEXT, flags=re.M), ["contents"])

    def test_das_token_bekommt_nur_das_hochladen(self):
        kopf, *schritte = re.split(r"^      - name: ", self.TEXT, flags=re.M)
        self.assertEqual([s.partition(".")[0] for s in schritte], ["A1", "A2", "A3"])
        self.assertEqual([i for i, s in enumerate([kopf, *schritte]) if "github.token" in s], [3])
        self.assertIn("persist-credentials: false", schritte[0])
        self.assertIn("run: bash .github/workflows/wetterarchiv_schritt.sh sichern\n", schritte[1])
        self.assertIn("run: bash .github/workflows/wetterarchiv_schritt.sh hochladen\n", schritte[2])

    def test_keine_fremden_pakete(self):
        # Der Job darf ins Repo schreiben: Außer dem gepinnten Checkout läuft darin nur eigener Code mit der Standardbibliothek
        actions = [re.sub(r"@[0-9a-f]{40} # v.*", "", u) for u in re.findall(r"uses: (.+)", self.TEXT)]
        self.assertEqual(actions, ["actions/checkout"])
        self.assertNotIn("pip", self.TEXT)
        laden = f"import sys; sys.path.insert(0, {str(WORKFLOWS)!r}); import sichere_wetterarchiv"
        p = subprocess.run([sys.executable, "-S", "-c", laden], capture_output=True, text=True)  # -S: ohne installierte Pakete
        self.assertEqual((p.returncode, p.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
