#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für das dauerhafte Archiv der Wettervorhersagen: wetter-archiv.yml, wetterarchiv_schritt.sh, sichere_wetterarchiv.py und
wetter/tagesarchiv.py.

Die Schritte laufen so, wie der Workflow sie aufruft, gegen einen lokalen Server (veröffentlichte Seiten) und ein lokales Repo
an Stelle von GitHub. Benötigt bash, curl und git.
"""

from __future__ import annotations

import contextlib
import functools
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hilfen import WORKFLOWS, WURZEL  # noqa: E402

sys.path.insert(0, str(WORKFLOWS))
import sichere_wetterarchiv  # noqa: E402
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
            "2026-12/2026-12-30.json": {modell.DWD: eintraege("2026-12-30T22:16+01:00")},
            "2026-12/2026-12-31.json": {modell.DWD: eintraege("2026-12-31T00:16+01:00"),
                                        modell.ANGEZEIGT: eintraege("2026-12-31T00:16+01:00")}})

    def test_abgeschlossen_ist_ein_tag_um_mitternacht_in_wien(self):
        # Der Runner rechnet in UTC, dort ist es dann noch 23 (im Sommer 22) Uhr am selben Tag
        quelle = self.ordner / "archiv.json"
        quelle.write_text(json.dumps({modell.DWD: eintraege("2026-12-31T22:16+01:00")}), encoding="utf-8")
        for utc, ausgabe in ((datetime(2026, 12, 31, 22, 59), "nichts Neues"), (datetime(2026, 12, 31, 23, 1), "31.12.2026")):
            with self.subTest(utc=utc), mock.patch.object(sichere_wetterarchiv, "datetime") as uhr, \
                    contextlib.redirect_stdout(io.StringIO()) as log:
                uhr.now = lambda zone=None, utc=utc: utc.replace(tzinfo=timezone.utc).astimezone(zone or timezone.utc)
                self.assertEqual(sichere_wetterarchiv.main([str(quelle), str(self.ordner)]), 0)
                self.assertEqual(log.getvalue(), f"Wetter-Archiv: {ausgabe}.\n")

    def test_was_da_ist_bleibt_unveraendert(self):
        # Das veröffentlichte Archiv begann neu: Vom 30. ist darin nur noch der Abend da
        tagesarchiv.sichern({modell.DWD: eintraege("2026-12-30T07:16+01:00", "2026-12-30T22:16+01:00")}, self.ordner, self.HEUTE)
        vorher = self.dateien()
        neu = {modell.DWD: eintraege("2026-12-30T22:16+01:00", "2027-01-01T01:16+01:00")}
        self.assertEqual(tagesarchiv.sichern(neu, self.ordner, date(2027, 1, 2)), [date(2027, 1, 1)])
        self.assertEqual({**vorher, "2027-01/2027-01-01.json": {modell.DWD: eintraege("2027-01-01T01:16+01:00")}}, self.dateien())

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
        # An Stelle von GitHub: ein Repo mit dem, was der Workflow braucht
        self.github = self.tmp / "github.git"
        self.git("init", "--quiet", "--bare", "--initial-branch", "main", str(self.github))
        self.git("clone", "--quiet", str(self.github), str(self.tmp / "code"))
        for name in (".github/workflows/wetterarchiv_schritt.sh", ".github/workflows/sichere_wetterarchiv.py",
                     ".github/workflows/wetter/__init__.py", ".github/workflows/wetter/tagesarchiv.py", "wetter-archiv/README.md"):
            (self.tmp / "code" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(WURZEL / name, self.tmp / "code" / name)
        self.aendern("Code")
        # Weit genug weg von Mitternacht: Der jüngste Tag ist nie abgeschlossen, der älteste immer
        heute = datetime.now(modell.WIEN).replace(hour=12, minute=0, second=0, microsecond=0)
        self.tage = [heute + timedelta(days=i) for i in (-4, -3, -2, 1)]
        self.namen = [f"wetter-archiv/{t:%Y-%m}/{t:%Y-%m-%d}.json" for t in self.tage]

    def git(self, *befehl: str) -> str:
        return subprocess.run(["git", *befehl], check=True, capture_output=True, text=True,
                              env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull}).stdout

    def aendern(self, meldung: str) -> None:
        """Jemand anderes ändert etwas auf main."""
        code = str(self.tmp / "code")
        self.git("-C", code, "add", "--all")
        self.git("-C", code, "-c", "user.name=x", "-c", "user.email=x@example.org", "commit", "--quiet", "--allow-empty",
                 "-m", meldung)
        self.git("-C", code, "push", "--quiet", "origin", "HEAD:main")

    def veroeffentlichen(self, *tage: datetime) -> None:
        self.archiv.write_text(json.dumps({modell.DWD: eintraege(*(t.isoformat(timespec="minutes") for t in tage))}),
                               encoding="utf-8")

    def lauf(self, dazwischen=lambda: None, **env) -> tuple[int, str]:
        """Ein Lauf des Workflows: auschecken, dann die beiden Aufrufe aus wetter-archiv.yml, jeder nur mit seiner Umgebung."""
        runner = self.tmp / "runner"
        shutil.rmtree(runner, ignore_errors=True)
        (runner / "temp").mkdir(parents=True)
        self.git("clone", "--quiet", "--depth", "1", self.github.as_uri(), str(runner / "repo"))
        ausgabe = ""
        for zugang in ({}, {"GH_TOKEN": TOKEN}):
            p = subprocess.run(["bash", ".github/workflows/wetterarchiv_schritt.sh", "hochladen" if zugang else "sichern"],
                               cwd=runner / "repo", capture_output=True, text=True, timeout=60,
                               env={"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": os.devnull, "RUNNER_TEMP": str(runner / "temp"),
                                    "GITHUB_REPOSITORY": "Konto/snapshots", "GITHUB_REPOSITORY_OWNER": "Konto",
                                    "GITHUB_REF": "refs/heads/main", "BASE_URL": self.basis, **zugang, **env})
            ausgabe += p.stdout + p.stderr
            if p.returncode:
                return p.returncode, ausgabe
            dazwischen()
        self.assertNotIn(TOKEN, ausgabe + "".join(p.read_text("utf-8", "replace") for p in runner.rglob("*") if p.is_file()))
        return 0, ausgabe

    def archiviert(self) -> list[str]:
        namen = self.git("-C", str(self.github), "ls-tree", "-r", "--name-only", "main", "wetter-archiv").split()
        return [n for n in namen if n != "wetter-archiv/README.md"]

    def commits(self) -> list[str]:
        return self.git("-C", str(self.github), "log", "--format=%an|%s", "main").splitlines()

    def test_erster_lauf_und_die_naechsten(self):
        a, b, c, morgen = self.tage
        self.veroeffentlichen(a, b, morgen)
        self.assertEqual(self.lauf(), (0, f"Wetter-Archiv: {a:%d.%m.%Y}, {b:%d.%m.%Y}.\n"))
        self.assertEqual(self.archiviert(), self.namen[:2])
        erster = f"github-actions[bot]|Wetter-Archiv: {a:%d.%m.%Y}, {b:%d.%m.%Y}."
        self.assertEqual(self.commits(), [erster, "x|Code"])
        # Nichts Neues: kein Commit
        self.assertEqual(self.lauf(), (0, "Wetter-Archiv: nichts Neues.\n"))
        self.assertEqual(self.commits(), [erster, "x|Code"])
        # Der älteste Tag ist nicht mehr veröffentlicht, im Ordner bleibt er
        self.veroeffentlichen(b, c, morgen)
        self.assertEqual(self.lauf(), (0, f"Wetter-Archiv: {c:%d.%m.%Y}.\n"))
        self.assertEqual(self.archiviert(), self.namen[:3])
        self.assertEqual(self.commits(), [f"github-actions[bot]|Wetter-Archiv: {c:%d.%m.%Y}.", erster, "x|Code"])
        # Geändert hat sich nur der Ordner
        geaendert = self.git("-C", str(self.github), "diff", "--name-status", "main~2", "main").split("\n")
        self.assertEqual(geaendert, [*(f"A\t{n}" for n in self.namen[:3]), ""])

    def test_stoerung_aendert_nichts(self):
        self.veroeffentlichen(*self.tage[:2])
        self.assertEqual(self.lauf()[0], 0)
        vorher = self.commits()
        # Archiv unbrauchbar
        for inhalt in ("{", "[]", '{"x": {"keine Zeit": {}}}', '{"x": 1}'):
            self.archiv.write_text(inhalt, encoding="utf-8")
            code, ausgabe = self.lauf()
            self.assertEqual(code, 1, inhalt)
            self.assertRegex(ausgabe, r"^::error::Wetter-Archiv: veröffentlichtes Archiv unbrauchbar \(\w+\)\.\n$")
        # Seiten nicht erreichbar
        self.archiv.unlink()
        self.assertNotEqual(self.lauf(BASE_URL=f"{self.basis}/weg")[0], 0)
        self.assertEqual(self.commits(), vorher)
        # Während des Laufs hat jemand etwas anderes auf main geändert: Das geht vor
        self.veroeffentlichen(*self.tage)
        self.assertNotEqual(self.lauf(dazwischen=lambda: self.aendern_nach_stand("Neuer Code"))[0], 0)
        self.assertEqual(self.commits(), ["x|Neuer Code", *vorher])
        # Der nächste Lauf holt alles nach
        self.assertEqual(self.lauf()[0], 0)
        self.assertEqual(self.archiviert(), self.namen[:3])

    def aendern_nach_stand(self, meldung: str) -> None:
        self.git("-C", str(self.tmp / "code"), "pull", "--quiet", "origin", "main")
        self.aendern(meldung)

    def test_adressen_und_zugang(self):
        # Ein Ersatz-„git“ und ein Ersatz-„curl“ zeigen, womit die Schritte sie auf GitHub aufrufen
        ersatz = self.tmp / "bin"
        ersatz.mkdir()
        for name in ("git", "curl"):
            (ersatz / name).write_text(f'#!/bin/sh\necho {name} "$@"\n', encoding="utf-8")
            (ersatz / name).chmod(0o755)
        self.veroeffentlichen(*self.tage)
        umgebung = {"PATH": f"{ersatz}{os.pathsep}{os.environ['PATH']}", "RUNNER_TEMP": str(self.tmp / "web/wetter"),
                    "GITHUB_REPOSITORY": "Konto/snapshots", "GITHUB_REPOSITORY_OWNER": "Konto", "GITHUB_REF": "refs/heads/main"}
        holen, hochladen = (
            subprocess.run(["bash", ".github/workflows/wetterarchiv_schritt.sh", schritt], cwd=self.tmp / "code", env=umgebung,
                           capture_output=True, text=True, timeout=60).stdout for schritt in ("sichern", "hochladen"))
        self.assertIn(" https://konto.github.io/snapshots/wetter/archiv.json ", holen)
        self.assertTrue(hochladen.endswith(" push --quiet origin HEAD:refs/heads/main\n"), hochladen)
        # Der Zugang, den git beim Hochladen abfragt
        helfer = re.search(r"credential\.helper='!(.+)' \\\n", (WORKFLOWS / "wetterarchiv_schritt.sh").read_text(encoding="utf-8"))
        zugang = subprocess.run(["git", "-c", "credential.helper=", "-c", f"credential.helper=!{helfer[1]}", "credential", "fill"],
                                input="protocol=https\nhost=github.com\n\n", env={**os.environ, "GH_TOKEN": TOKEN},
                                capture_output=True, text=True, timeout=30).stdout
        self.assertIn("username=x-access-token\n", zugang)
        self.assertIn(f"password={TOKEN}\n", zugang)

    def test_falscher_aufruf(self):
        p = subprocess.run(["bash", str(WORKFLOWS / "wetterarchiv_schritt.sh")], capture_output=True, text=True,
                           env={"PATH": os.environ["PATH"]})
        self.assertEqual((p.returncode, p.stdout), (2, ""))


class Workflow(unittest.TestCase):
    TEXT = DATEI.read_text(encoding="utf-8")

    def test_quellen_sind_genannt(self):
        # Die Lizenz aller drei Wetterdienste verlangt es
        text = (WURZEL / "wetter-archiv/README.md").read_text(encoding="utf-8").partition("Datenquellen:")[2]
        for angabe in (modell.GEOSPHERE, modell.DWD, modell.METNO, "CC BY 4.0", "bearbeitet"):
            self.assertIn(angabe, text)

    def test_schreiben_darf_nur_der_job_und_nur_ins_repo(self):
        self.assertIn("\npermissions: {}\n", self.TEXT)
        self.assertEqual(re.findall(r"^ +([a-z-]+): (?:write|read)\b", self.TEXT, flags=re.M), ["contents"])

    def test_das_token_bekommt_nur_das_hochladen(self):
        kopf, *schritte = re.split(r"^      - name: ", self.TEXT, flags=re.M)
        self.assertEqual([s.partition(".")[0] for s in schritte], ["A1", "A2", "A3"])
        self.assertEqual([i for i, s in enumerate([kopf, *schritte]) if "github.token" in s], [3])
        self.assertIn("persist-credentials: false", schritte[0])
        self.assertIn("ref: ${{ github.ref }}", schritte[0])  # der neueste Stand, sonst scheitert das Hochladen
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
