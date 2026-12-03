#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die Schritte in .github/workflows/snapshots.yml rund um die Snapshots: Installation der Pakete,
Render-Schritt, Aufruf von safe_fetch.sh und die Verteilung der Secrets auf die Schritte. Dazu der Testlauf
selbst (.github/workflows/tests.yml): Er darf nicht grün enden, wenn Tests scheitern oder übersprungen werden.

Die run-Blöcke werden aus dem Workflow ausgeschnitten und so gestartet, wie es der Runner tut; an die
Stelle der echten Programme (pip, timeout) treten Ersatz-Skripte. Benötigt bash.

Ausführen (aus dem Repo-Wurzelverzeichnis):
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # die Hilfsmodule liegen neben den Tests
from hilfen import KENNUNGEN, WORKFLOW, WURZEL


def schritt_run_block(name: str, datei: Path = WORKFLOW) -> str:
    """Schneidet den run-Block des benannten Schritts aus dem Workflow aus."""
    zeilen = datei.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if z.strip() == f"- name: {name}")
    ende = next((i for i in range(start + 1, len(zeilen)) if zeilen[i].lstrip().startswith("- name: ")), len(zeilen))
    run = next(i for i in range(start, ende) if zeilen[i].strip() == "run: |")
    einzug = len(zeilen[run]) - len(zeilen[run].lstrip())
    block = []
    for z in zeilen[run + 1:ende]:
        if z.strip() and len(z) - len(z.lstrip()) <= einzug:
            break
        block.append(z)
    return textwrap.dedent("\n".join(block)) + "\n"


MIT_SHELL_BASH = ("--noprofile", "--norc", "-eo", "pipefail")
OHNE_SHELL_ANGABE = ("-e",)


def runner_bash(block: str, ordner: Path, env: dict[str, str],
                schalter: tuple[str, ...] = MIT_SHELL_BASH) -> subprocess.CompletedProcess:
    """
    Startet einen run-Block so, wie es der Runner bei „shell: bash“ tut (mit -e und pipefail). Ohne diese
    Schalter bliebe unbemerkt, wenn eine harmlos wirkende Änderung den Schritt – und damit den Lauf vor
    Kalender und Deploy – scheitern ließe. Ohne „shell:“ startet der Runner nur „bash -e“
    (OHNE_SHELL_ANGABE).
    """
    datei = ordner / "schritt.sh"
    datei.write_text(block, encoding="utf-8")
    return subprocess.run(["bash", *schalter, str(datei)], cwd=ordner, env=env,
                          capture_output=True, text=True, timeout=60)


RENDER_SCHRITT = "6. Snapshots direkt auf dem Runner rendern (Chrome)"
TESTS_WORKFLOW = WORKFLOW.parent / "tests.yml"


@unittest.skipUnless(shutil.which("bash"), "bash benötigt")
class WorkflowSchritt(unittest.TestCase):
    """Der Render-Schritt darf den Lauf nie scheitern lassen und muss zu den Snapshot-Schritten passen."""

    def schritt(self, timeout_code: int) -> tuple[int, str, list[str]]:
        """
        Führt den run-Block aus. Statt des echten Aufrufs steht ein Ersatz-„timeout“ im PATH,
        der seine Argumente festhält und mit timeout_code endet.
        """
        arbeit = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, arbeit, True)
        ersatz = arbeit / "bin"
        ersatz.mkdir()
        (ersatz / "timeout").write_text(
            f'#!/usr/bin/env bash\nprintf \'%s\\n\' "$@" > "{arbeit}/argumente"\nexit {timeout_code}\n', encoding="utf-8")
        (ersatz / "timeout").chmod(0o755)
        env = dict(os.environ, PATH=f"{ersatz}{os.pathsep}{os.environ['PATH']}", RUNNER_TEMP=str(arbeit / "tmp"))
        p = runner_bash(schritt_run_block(RENDER_SCHRITT), arbeit, env)
        argumente = (arbeit / "argumente").read_text(encoding="utf-8").splitlines()
        return p.returncode, p.stdout + p.stderr, argumente

    def test_schritt_scheitert_nie(self):
        for code in (0, 1, 2, 3, 124, 137):
            with self.subTest(code=code):
                ergebnis, ausgabe, _ = self.schritt(code)
                self.assertEqual(ergebnis, 0, ausgabe)
                if code > 1:
                    self.assertIn(f"::warning::Snapshots: Rendern abgebrochen (Code {code})", ausgabe)
                else:
                    self.assertNotIn("::warning::", ausgabe)

    def test_aufruf_des_skripts(self):
        _, _, argumente = self.schritt(0)
        self.assertIn("python", argumente)
        self.assertIn(".github/workflows/erstelle_snapshot.py", argumente)
        ziel = argumente[argumente.index("--ziel") + 1]
        self.assertTrue(ziel.endswith("/tmp/snapshots"), ziel)
        paare = [a for a in argumente if re.fullmatch(r"[0-9-]+=SNAPSHOT_URL_\d+", a)]
        self.assertEqual(sorted(p.split("=")[0] for p in paare), sorted(KENNUNGEN))
        for paar in paare:
            kennung, name = paar.split("=")
            self.assertEqual(name, f"SNAPSHOT_URL_{kennung[:3]}")

    def test_snapshot_schritte_nehmen_das_gerenderte_bild(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        aufrufe = re.findall(
            r'run: bash \.github/workflows/safe_fetch\.sh "([0-9-]+)" "\$URL_(\d+)" "\$BASE_URL" "\$TS" '
            r'"\$\{RUNNER_TEMP\}/snapshots/([0-9-]+)\.png"',
            text)
        self.assertEqual(sorted(a[0] for a in aufrufe), sorted(KENNUNGEN))
        for kennung, nummer, datei in aufrufe:
            self.assertEqual(kennung, datei)
            self.assertEqual(nummer, kennung[:3])
        # Kein Aufruf ohne das fünfte Argument, und keiner in anderer Form
        self.assertEqual(len(re.findall(r"^\s*run:.*safe_fetch\.sh", text, flags=re.M)), len(aufrufe))

    def test_adressen_stehen_nur_dem_render_schritt_zur_verfuegung(self):
        zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
        start = next(i for i, z in enumerate(zeilen) if z.strip() == f"- name: {RENDER_SCHRITT}")
        ende = next(i for i in range(start + 1, len(zeilen)) if zeilen[i].lstrip().startswith("- name: "))
        treffer = [i for i, z in enumerate(zeilen) if "secrets.SNAPSHOT_URL_" in z]
        self.assertEqual(len(treffer), len(KENNUNGEN))
        for i in treffer:
            self.assertTrue(start < i < ende, f"Zeile {i + 1}: Adresse außerhalb des Render-Schritts")
        for kennung in KENNUNGEN:
            self.assertIn(f"SNAPSHOT_URL_{kennung[:3]}: ${{{{ secrets.SNAPSHOT_URL_{kennung[:3]} }}}}",
                          "\n".join(zeilen[start:ende]))

    def test_checkout_hinterlegt_kein_zugangstoken(self):
        # Der Render-Schritt startet einen Browser, der den Code der Quellseiten ausführt. Im
        # Arbeitsverzeichnis liegt deshalb kein Zugangstoken (der Lauf braucht es auch nicht).
        zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
        orte = [i for i, z in enumerate(zeilen) if "uses: actions/checkout@" in z]
        self.assertEqual(len(orte), 1)
        ende = next(i for i in range(orte[0] + 1, len(zeilen)) if zeilen[i].lstrip().startswith("- name: "))
        self.assertIn("persist-credentials: false", [z.strip() for z in zeilen[orte[0]:ende]])

    def installation(self, modus: str) -> tuple[int, str, list[str]]:
        """
        Führt Schritt 3 mit einem Ersatz-„pip“ aus. modus: „ok“, „immer“ (scheitert stets) oder „playwright“
        (scheitert, solange Playwright in der Liste steht). Liefert (Exit-Code, Ausgabe, Paketlisten der Aufrufe).
        """
        arbeit = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, arbeit, True)
        shutil.copy(WURZEL / "requirements.txt", arbeit / "requirements.txt")
        (arbeit / "tmp").mkdir()
        ersatz = arbeit / "bin"
        ersatz.mkdir()
        (ersatz / "pip").write_text(textwrap.dedent(f"""\
            #!/usr/bin/env bash
            DATEI="${{!#}}"
            N=$(( $(ls "{arbeit}"/aufruf-* 2>/dev/null | wc -l) + 1 ))
            cp "${{DATEI}}" "{arbeit}/aufruf-${{N}}"
            case "{modus}" in
              ok) exit 0 ;;
              immer) exit 1 ;;
              *) if grep -qi '^playwright==' "${{DATEI}}"; then exit 1; fi; exit 0 ;;
            esac
        """), encoding="utf-8")
        (ersatz / "pip").chmod(0o755)
        env = dict(os.environ, PATH=f"{ersatz}{os.pathsep}{os.environ['PATH']}", RUNNER_TEMP=str(arbeit / "tmp"))
        p = runner_bash(schritt_run_block("3. Python-Abhängigkeiten installieren"), arbeit, env)
        listen = [d.read_text(encoding="utf-8") for d in sorted(arbeit.glob("aufruf-*"))]
        return p.returncode, p.stdout + p.stderr, listen

    def test_installation_im_normalfall(self):
        code, ausgabe, listen = self.installation("ok")
        self.assertEqual(code, 0, ausgabe)
        self.assertEqual(listen, [(WURZEL / "requirements.txt").read_text(encoding="utf-8")])
        self.assertNotIn("::warning::", ausgabe)

    def test_playwright_nicht_installierbar_reisst_den_kalender_nicht_mit(self):
        code, ausgabe, listen = self.installation("playwright")
        self.assertEqual(code, 0, ausgabe)
        self.assertIn("::warning::Paketinstallation fehlgeschlagen", ausgabe)
        self.assertEqual(len(listen), 2)
        pakete = [z.split("==")[0] for z in listen[1].splitlines() if z.strip() and not z.startswith("#")]
        self.assertEqual(pakete, ["requests", "icalendar", "python-dateutil"])

    def test_installation_scheitert_ganz(self):
        # Ohne die Kalender-Pakete geht nichts: Der Lauf bricht hier ab, die veröffentlichte Seite bleibt
        code, _, listen = self.installation("immer")
        self.assertNotEqual(code, 0)
        self.assertEqual(len(listen), 2)

    def test_jedes_secret_steht_nur_an_seinem_schritt(self):
        # Der Browser im Render-Schritt führt den Code der Quellseiten aus und erbt die Umgebung seines
        # Schritts. Deshalb gilt kein Secret für den ganzen Job: Jedes steht nur dort, wo es gebraucht wird.
        erwartet = {"ICS_CALENDAR_URL": "5. Kalender-HTML erstellen"}
        for nummer, kennung in zip((7, 8, 9), KENNUNGEN):
            erwartet[f"SNAPSHOT_URL_{kennung[:3]}"] = RENDER_SCHRITT
            erwartet[f"PHANTOMJS_URL_{kennung[:3]}"] = f"{nummer}. Snapshot {kennung} aktualisieren"
        text = WORKFLOW.read_text(encoding="utf-8")
        gefunden = self.secrets_je_schritt(text)
        # Jede Nennung hat die Form secrets.NAME. Eine andere (etwa toJSON(secrets)) entginge der Auswertung.
        self.assertEqual(len(re.findall(r"\bsecrets\b", text)), sum(len(orte) for orte in gefunden.values()))
        for name, ort in erwartet.items():
            self.assertEqual(gefunden.get(name), [ort], f"{name} steht nicht (nur) an seinem Schritt")
        # Dasselbe gilt für jedes weitere Secret, etwa das eines neuen Schritts: ein Schritt, nie der Job
        for name, orte in gefunden.items():
            self.assertEqual(len(orte), 1, f"{name} steht an mehreren Stellen")
            self.assertIsNotNone(orte[0], f"{name} gilt für den ganzen Job")
        # Am Render-Schritt stehen nur die Adressen der Quellseiten, kein anderes Secret
        am_render_schritt = sorted(name for name, orte in gefunden.items() if RENDER_SCHRITT in orte)
        self.assertEqual(am_render_schritt, sorted(f"SNAPSHOT_URL_{kennung[:3]}" for kennung in KENNUNGEN))

    def test_kein_anderer_workflow_bekommt_ein_secret(self):
        # Die Prüfung oben gilt nur für snapshots.yml. Ein zweiter Workflow mit den Adressen (etwa ein
        # vergessener Probelauf) fiele ihr nicht auf – deshalb darf kein anderer überhaupt ein Secret nennen.
        andere = [datei for datei in sorted(WORKFLOW.parent.glob("*.y*ml")) if datei != WORKFLOW]
        self.assertIn(TESTS_WORKFLOW, andere)
        for datei in andere:
            self.assertNotRegex(datei.read_text(encoding="utf-8"), r"\bsecrets\b",
                                f"{datei.name} nennt ein Secret – das darf nur snapshots.yml")

    @staticmethod
    def secrets_je_schritt(workflow: str) -> dict[str, list[str | None]]:
        """Zu jedem Secret die Schritte, an denen es steht; None: außerhalb der Schritte (Job oder Workflow)."""
        gefunden: dict[str, list[str | None]] = {}
        schritt, einzug = None, None
        for z in workflow.splitlines():
            if z.lstrip().startswith("- name: "):
                schritt, einzug = z.split("- name: ", 1)[1].strip(), len(z) - len(z.lstrip())
            elif z.strip() and einzug is not None and len(z) - len(z.lstrip()) <= einzug and not z.lstrip().startswith("- "):
                schritt = None   # weniger eingerückt als die Schritte: wieder auf der Ebene des Jobs
            for name in re.findall(r"secrets\.([A-Za-z0-9_]+)", z):
                gefunden.setdefault(name, []).append(schritt)
        return gefunden

    def test_secret_am_job_oder_an_zwei_schritten_faellt_auf(self):
        # Gegenprobe für die Auswertung oben
        workflow = textwrap.dedent("""\
            env:
              OBEN: ${{ secrets.GANZ_OBEN }}
            jobs:
              bauen:
                steps:
                  - name: eins
                    env:
                      A: ${{ secrets.NUR_EINS }}
                      B: ${{ secrets.DOPPELT }}
                  - name: zwei
                    run: echo "${{ secrets.DOPPELT }}"
                env:
                  C: ${{ secrets.AM_JOB }}
            """)
        self.assertEqual(self.secrets_je_schritt(workflow), {
            "GANZ_OBEN": [None], "NUR_EINS": ["eins"], "DOPPELT": ["eins", "zwei"], "AM_JOB": [None]})


@unittest.skipUnless(shutil.which("bash"), "bash benötigt")
class TestSchritt(unittest.TestCase):
    """
    Der Testlauf auf GitHub (tests.yml). Fehlt dem Runner eine Voraussetzung (Chrome, bash, curl, file, cmp),
    überspringen sich die betroffenen Tests – ohne die Prüfung im Schritt bliebe der Lauf dann grün, obwohl
    nichts geprüft wurde.
    """

    def lauf(self, ergebnis: str, code: int, **wie) -> tuple[int, str]:
        """Führt den Schritt mit einem Ersatz-„python“ aus, das wie unittest auf stderr berichtet."""
        arbeit = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, arbeit, True)
        (arbeit / "tmp").mkdir()
        ersatz = arbeit / "bin"
        ersatz.mkdir()
        (ersatz / "python").write_text(
            "#!/usr/bin/env bash\n"
            f"printf '%s\\n' 'test_a (modul.Klasse.test_a) ... ok' '' 'Ran 3 tests in 0.1s' '' '{ergebnis}' >&2\n"
            f"exit {code}\n", encoding="utf-8")
        (ersatz / "python").chmod(0o755)
        env = dict(os.environ, PATH=f"{ersatz}{os.pathsep}{os.environ['PATH']}", RUNNER_TEMP=str(arbeit / "tmp"))
        p = runner_bash(schritt_run_block("Regressionstests", TESTS_WORKFLOW), arbeit, env, **wie)
        return p.returncode, p.stdout + p.stderr

    def test_alles_gruen(self):
        for ergebnis in ("OK", "OK (expected failures=1)"):
            with self.subTest(ergebnis=ergebnis):
                code, ausgabe = self.lauf(ergebnis, 0)
                self.assertEqual(code, 0, ausgabe)
                self.assertNotIn("::error::", ausgabe)
                self.assertIn("Ran 3 tests", ausgabe)   # der Bericht bleibt im Log lesbar

    def test_uebersprungene_tests_lassen_den_lauf_scheitern(self):
        code, ausgabe = self.lauf("OK (skipped=2)", 0)
        self.assertNotEqual(code, 0, ausgabe)
        self.assertIn("::error::Tests wurden übersprungen", ausgabe)

    def test_gescheiterte_tests_lassen_den_lauf_scheitern(self):
        # Die Ausgabe läuft durch „tee“: Ohne pipefail zählte nur dessen Ergebnis, und der Lauf wäre grün.
        # Der Schritt schaltet pipefail deshalb selbst ein und verlässt sich nicht auf die Shell-Angabe.
        for ergebnis in ("FAILED (failures=1)", "FAILED (errors=1, skipped=2)"):
            with self.subTest(ergebnis=ergebnis):
                code, ausgabe = self.lauf(ergebnis, 1)
                self.assertNotEqual(code, 0, ausgabe)
                code, ausgabe = self.lauf(ergebnis, 1, schalter=OHNE_SHELL_ANGABE)
                self.assertNotEqual(code, 0, ausgabe)


if __name__ == "__main__":
    unittest.main()
