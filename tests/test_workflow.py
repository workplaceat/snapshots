#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die Schritte in .github/workflows/snapshots.yml rund um die Snapshots: Installation der Pakete,
Render-Schritt, Aufruf von safe_fetch.sh und die Verteilung der Secrets auf die Schritte. Dazu der Testlauf
selbst (.github/workflows/tests.yml): Er darf nicht grün enden, wenn Tests scheitern oder übersprungen werden. Und was für
alle Workflows gilt: gepinnte Actions, Zeitpläne, Rechte.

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
import time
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
    Küchendienst-Seite und Deploy – scheitern ließe. Ohne „shell:“ startet der Runner nur „bash -e“
    (OHNE_SHELL_ANGABE).
    """
    datei = ordner / "schritt.sh"
    datei.write_text(block, encoding="utf-8")
    return subprocess.run(["bash", *schalter, str(datei)], cwd=ordner, env=env,
                          capture_output=True, text=True, timeout=60)


RENDER_SCHRITT = "R4. Snapshots direkt auf dem Runner rendern (Chrome)"
TESTS_WORKFLOW = WORKFLOW.parent / "tests.yml"
BUILD_INSTALLATION = "3. Python-Abhängigkeiten installieren"
RENDER_INSTALLATION = "R3. Playwright installieren"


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
                    # Jedes Bild liegt da, sobald es fertig ist: Die Bilder der Seiten davor gehen auch nach einem Abbruch weiter
                    self.assertEqual(ausgabe, f"::warning::Snapshots: Rendern abgebrochen (Code {code}) – für noch nicht "
                                              "gerenderte Seiten bleibt das veröffentlichte Bild.\n")
                else:
                    self.assertEqual(ausgabe, "")

    def test_aufruf_des_skripts(self):
        _, _, argumente = self.schritt(0)
        # Das Zeitlimit: Ein hängendes Skript endet nach 300 s (und 15 s später endgültig), nicht erst mit dem Job
        self.assertEqual(argumente[:3], ["--kill-after=15", "300", "python"])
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
            r'run: bash \.github/workflows/safe_fetch\.sh "([0-9-]+)" "\$BASE_URL" "\$TS" '
            r'"\$\{RUNNER_TEMP\}/snapshots/([0-9-]+)\.png"\n',
            text)
        self.assertEqual(sorted(a[0] for a in aufrufe), sorted(KENNUNGEN))
        for kennung, datei in aufrufe:
            self.assertEqual(kennung, datei)
        # Kein Aufruf ohne das vierte Argument, und keiner in anderer Form
        self.assertEqual(len(re.findall(r"^\s*run:.*safe_fetch\.sh", text, flags=re.M)), len(aufrufe))

    def test_jede_seite_hat_ordner_und_link_auf_der_startseite(self):
        # Wer eine Seite ergänzt, braucht sie an mehreren Stellen im Workflow. Fehlt der Link, ist sie auf der
        # Startseite nicht zu finden; den Ordner legte safe_fetch.sh auch selbst an.
        # Die Secrets heißen nach den ersten drei Ziffern der Kennung: Die dürfen sich nicht wiederholen.
        self.assertEqual(len({kennung[:3] for kennung in KENNUNGEN}), len(KENNUNGEN))
        with tempfile.TemporaryDirectory() as tmp:
            ordner = Path(tmp)
            env = {**os.environ, "GITHUB_ENV": str(ordner / "github_env"), "GITHUB_REPOSITORY": "o/snapshots",
                   "PROJECT_NAME": "Website"}
            for name in ("4. Verzeichnisse vorbereiten und BASE_URL setzen", "11. Haupt-Indexseite erstellen"):
                # Den Ausdruck ersetzt sonst der Runner, bevor bash den Block sieht
                block = schritt_run_block(name).replace("${{ github.repository_owner }}", "o")
                p = runner_bash(block, ordner, env)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            startseite = (ordner / "public" / "index.html").read_text(encoding="utf-8")
            for kennung in KENNUNGEN:
                self.assertIn(f'<li><a href="./{kennung}/">Snapshot {kennung}</a></li>', startseite)
            self.assertIn('<li><a href="./kuechendienst/">Küchendienst</a></li>', startseite)
            # Dazu Küchendienst, Wetter und Störungen (deren Ordner legen die Schritte 5b und 5c an), sonst nichts:
            # Den öffentlichen Kalender gibt es seit 22.12.2026 nicht mehr
            angelegt = {p.name for p in (ordner / "public").iterdir() if p.is_dir()}
            self.assertEqual(angelegt, {*KENNUNGEN, "kuechendienst"})
            self.assertEqual(sorted(re.findall(r'href="([^"]*)"', startseite)),
                             sorted(f"./{ziel}/" for ziel in (*KENNUNGEN, "kuechendienst", "wetter", "stoerungen")))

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
        # Der Render-Job startet einen Browser, der den Code der Quellseiten ausführt. Im Arbeitsverzeichnis
        # liegt deshalb kein Zugangstoken – bei keinem Checkout (der Lauf braucht es auch nicht).
        zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
        orte = [i for i, z in enumerate(zeilen) if "uses: actions/checkout@" in z]
        self.assertEqual(len(orte), 3)   # je Job einer
        for ort in orte:
            ende = next(i for i in range(ort + 1, len(zeilen)) if zeilen[i].lstrip().startswith("- name: "))
            self.assertIn("persist-credentials: false", [z.strip() for z in zeilen[ort:ende]])

    def test_kein_checkout_in_anderen_workflows_hinterlegt_ein_zugangstoken(self):
        # Auch die Tests starten Chrome. Ausnahme: der Keepalive-Workflow, der sein Token zum Pushen braucht.
        ausnahmen = {"repo-keepalive.yml"}
        geprueft = 0
        for datei in sorted(WORKFLOW.parent.glob("*.yml")):
            if datei.name in ausnahmen:
                continue
            zeilen = datei.read_text(encoding="utf-8").splitlines()
            for ort in (i for i, z in enumerate(zeilen) if "uses: actions/checkout@" in z):
                ende = next((i for i in range(ort + 1, len(zeilen)) if zeilen[i].lstrip().startswith("- ")),
                            len(zeilen))
                with self.subTest(workflow=datei.name, zeile=ort + 1):
                    self.assertIn("persist-credentials: false", [z.strip() for z in zeilen[ort:ende]])
                geprueft += 1
        self.assertGreaterEqual(geprueft, 5)   # drei in snapshots.yml, je einer in tests.yml und wetter-archiv.yml

    def installation(self, schritt: str, modus: str) -> tuple[int, str, list[str]]:
        """
        Führt einen Installationsschritt mit einem Ersatz-„pip“ aus. modus: „ok“ oder „immer“ (scheitert stets).
        Liefert (Exit-Code, Ausgabe, Paketnamen je Aufruf).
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
            [ "{modus}" = "ok" ]
        """), encoding="utf-8")
        (ersatz / "pip").chmod(0o755)
        env = dict(os.environ, PATH=f"{ersatz}{os.pathsep}{os.environ['PATH']}", RUNNER_TEMP=str(arbeit / "tmp"))
        p = runner_bash(schritt_run_block(schritt), arbeit, env)
        listen = [[z.split("==")[0] for z in d.read_text(encoding="utf-8").splitlines() if z.strip() and not z.startswith("#")]
                  for d in sorted(arbeit.glob("aufruf-*"))]
        return p.returncode, p.stdout + p.stderr, listen

    def test_build_job_installiert_alles_ausser_playwright(self):
        code, ausgabe, listen = self.installation(BUILD_INSTALLATION, "ok")
        self.assertEqual(code, 0, ausgabe)
        self.assertEqual(listen, [["requests", "icalendar", "python-dateutil", "certifi", "charset-normalizer", "idna",
                                   "typing-extensions", "tzdata", "urllib3"]])

    def test_build_job_ohne_pakete_bricht_ab(self):
        # Ohne die Pakete für den Kalender (ICS) geht nichts: Der Lauf bricht hier ab, die veröffentlichte Seite bleibt
        code, _, listen = self.installation(BUILD_INSTALLATION, "immer")
        self.assertNotEqual(code, 0)
        self.assertEqual(len(listen), 1)

    def test_render_job_installiert_nur_playwright(self):
        code, ausgabe, listen = self.installation(RENDER_INSTALLATION, "ok")
        self.assertEqual(code, 0, ausgabe)
        self.assertEqual(listen, [["playwright", "greenlet"]])
        self.assertNotIn("::warning::", ausgabe)

    def test_playwright_nicht_installierbar_laesst_den_lauf_nicht_scheitern(self):
        code, ausgabe, _ = self.installation(RENDER_INSTALLATION, "immer")
        self.assertEqual(code, 0, ausgabe)
        self.assertIn("::warning::Playwright konnte nicht installiert werden", ausgabe)

    def test_installiert_wird_nur_was_mit_fester_version_in_der_liste_steht(self):
        # Ohne --no-deps holte pip für jede Abhängigkeit, die nicht in der Liste steht, die neueste Fassung:
        # ungeprüften Code in den Job, der die ICS-Adresse kennt und veröffentlichen darf. Fehlt in der Liste
        # etwas, scheitert „pip check“ im Testlauf.
        pakete = [z for z in (WURZEL / "requirements.txt").read_text(encoding="utf-8").splitlines()
                  if z.strip() and not z.startswith("#")]
        self.assertEqual([z for z in pakete if not re.fullmatch(r"[a-z0-9-]+==[0-9][0-9a-z.]*", z)], [])
        befehle = [z.strip() for datei in sorted(WORKFLOW.parent.glob("*.yml"))
                   for z in datei.read_text(encoding="utf-8").splitlines()
                   if re.search(r"\bpip3? install\b", z) and not z.lstrip().startswith("#")]
        self.assertEqual(len(befehle), 3, befehle)   # R3 und 3 in snapshots.yml, einer in tests.yml
        self.assertEqual([b for b in befehle if " --no-deps " not in b], [])
        self.assertIn("\npip check\n", schritt_run_block("Python-Abhängigkeiten installieren", TESTS_WORKFLOW))

    def test_jedes_secret_steht_nur_an_seinem_schritt(self):
        # Der Browser im Render-Schritt führt den Code der Quellseiten aus und erbt die Umgebung seines
        # Schritts. Deshalb gilt kein Secret für den ganzen Job: Jedes steht nur dort, wo es gebraucht wird.
        erwartet = {"ICS_CALENDAR_URL": "5. Küchendienst-Seite erstellen"}
        for kennung in KENNUNGEN:
            erwartet[f"SNAPSHOT_URL_{kennung[:3]}"] = RENDER_SCHRITT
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

    def test_jedes_secret_kommt_unter_dem_namen_an_den_der_schritt_liest(self):
        # Ein vertippter Name ließe keinen Lauf scheitern: Die Küchendienst-Seite bliebe (mit Warnung) auf dem
        # veröffentlichten Stand stehen, und ein Snapshot würde nicht mehr selbst gerendert (nur „::notice::“).
        text = WORKFLOW.read_text(encoding="utf-8")
        erwartet = {"ICS_URL": "ICS_CALENDAR_URL"}
        for kennung in KENNUNGEN:
            erwartet[f"SNAPSHOT_URL_{kennung[:3]}"] = f"SNAPSHOT_URL_{kennung[:3]}"
        zuweisungen = dict(re.findall(r"^\s+([A-Za-z0-9_]+): \$\{\{ secrets\.([A-Za-z0-9_]+) \}\}\s*$", text, flags=re.M))
        self.assertEqual(zuweisungen, erwartet)
        self.assertEqual(len(re.findall(r"\bsecrets\b", text)), len(erwartet))
        # Den Namen ICS_URL liest das Kalender-Skript; die Namen SNAPSHOT_URL_… prüft test_aufruf_des_skripts
        # am Aufruf.
        dateien = [WORKFLOW.parent / "erstelle_kalender.py", *sorted((WORKFLOW.parent / "kalender").glob("*.py"))]
        kalender = "".join(d.read_text(encoding="utf-8") for d in dateien)
        self.assertTrue(re.search(r"""(getenv\(|environ\.get\(|environ\[)["']ICS_URL["']""", kalender),
                        "das Kalender-Skript liest ICS_URL nicht mehr")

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


def ohne_kommentare(datei: Path) -> str:
    return re.sub(r"#.*", "", datei.read_text(encoding="utf-8"))


def job_text(name: str) -> str:
    """Der Text eines Jobs in snapshots.yml (von „  name:“ bis zum nächsten Job)."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = zeilen.index(f"  {name}:")
    ende = next((i for i in range(start + 1, len(zeilen)) if re.match(r"^  [A-Za-z0-9_-]+:\s*$", zeilen[i])), len(zeilen))
    return "\n".join(zeilen[start:ende])


def schritte(job: str) -> dict[str, str]:
    """Die Schritte eines Jobs in snapshots.yml: Name → Text des Schritts (bis zum nächsten Schritt)."""
    teile = re.split(r"^      - name: ", job_text(job), flags=re.M)[1:]
    return {teil.splitlines()[0].strip(): teil for teil in teile}


def zeitlimits(job: str) -> tuple[int, dict[str, int | None]]:
    """Zeitlimit eines Jobs und seiner Schritte in Minuten; None: Der Schritt hat keines."""
    grenze = re.search(r"^    timeout-minutes: (\d+)$", job_text(job).partition("\n    steps:\n")[0], flags=re.M)
    je_schritt = {name: re.search(r"^        timeout-minutes: ([1-9]\d*)$", text, flags=re.M)
                  for name, text in schritte(job).items()}
    return int(grenze[1]), {name: int(limit[1]) if limit else None for name, limit in je_schritt.items()}


class Jobs(unittest.TestCase):
    """
    Chrome läuft ohne Sandbox und führt den Code der Quellseiten aus. Deshalb rendert ein eigener Job ohne
    Deploy-Rechte und ohne andere Secrets; er gibt nur fertige PNGs weiter. Der Lauf darf am Rendern nie
    scheitern: Fehlen die Bilder, behalten die Schritte 7–10 die veröffentlichten Bilder.
    """

    def test_nur_der_build_job_darf_deployen(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        oben = text[:text.index("\njobs:")]
        self.assertRegex(oben, r"\npermissions:\n  contents: read\n")
        self.assertNotRegex(oben, r"pages:|id-token:")
        self.assertNotRegex(job_text("rendern"), r"permissions:|pages:|id-token:|environment:")
        build = job_text("build-and-publish")
        self.assertIn("      pages: write", build)
        self.assertIn("      id-token: write", build)

    def test_nur_der_job_melden_darf_in_issues_schreiben(self):
        # Er hat dafür keine Deploy-Rechte und bekommt kein Secret
        melden = job_text("melden")
        kopf = melden.partition("\n    steps:\n")[0]
        rechte = re.search(r"\n    permissions:\n((?:      .*\n)+)", kopf + "\n").group(1)
        self.assertEqual(rechte.split("\n")[:-1], ["      contents: read", "      actions: read", "      issues: write"])
        self.assertEqual(WORKFLOW.read_text(encoding="utf-8").count("issues: write"), 1)
        # Läuft auch, wenn der Build-Job scheitert, und erfährt sein Ergebnis
        self.assertIn("    needs: build-and-publish\n    if: ${{ !cancelled() }}\n", kopf)
        self.assertIn("ERGEBNIS: ${{ needs.build-and-publish.result }}", melden)
        self.assertIn("AUSFAELLE: ${{ needs.build-and-publish.outputs.ausfaelle }}", melden)
        self.assertIn("\n          ZUSTAENDIG: Origamihase\n", melden)   # wer die Mail bekommt
        self.assertIn("      ausfaelle: ${{ steps.ausfaelle.outputs.ausfaelle }}", job_text("build-and-publish"))
        self.assertIn("\n        id: ausfaelle\n", schritte("build-and-publish")["11b. Ausfälle festhalten"])

    def test_ausfaelle_werden_nach_den_seiten_und_vor_dem_deploy_festgehalten(self):
        namen = list(schritte("build-and-publish"))
        ort = namen.index("11b. Ausfälle festhalten")
        self.assertGreater(ort, max(namen.index(n) for n in namen if n.startswith(("5", "Snapshot", "7.", "8.", "9.", "10."))))
        self.assertLess(ort, namen.index("12. Artefakt hochladen"))

    def test_render_schritt_liegt_im_render_job(self):
        self.assertIn(f"- name: {RENDER_SCHRITT}", job_text("rendern"))
        self.assertIn("uses: actions/deploy-pages@", job_text("build-and-publish"))
        self.assertNotIn("deploy-pages", job_text("rendern"))
        self.assertNotIn("upload-pages-artifact", job_text("rendern"))

    def test_build_job_laeuft_auch_ohne_gerenderte_bilder(self):
        build = job_text("build-and-publish")
        self.assertIn("    needs: rendern", build)
        self.assertIn("    if: ${{ !cancelled() }}", build)
        # Der Download darf scheitern (kein Bild gerendert); dann bleiben die veröffentlichten Bilder. Auch ein
        # hängender Download hält den Lauf nicht auf: Nach dem Zeitlimit des Schritts geht es ohne Bilder weiter.
        download = schritte("build-and-publish")["6. Selbst gerenderte Bilder übernehmen"]
        self.assertIn("uses: actions/download-artifact@", download)
        self.assertIn("\n        continue-on-error: true\n", download)
        self.assertRegex(download, r"\n        timeout-minutes: [1-5]\n")
        self.assertIn("name: snapshots-bilder", download)
        self.assertIn("path: ${{ runner.temp }}/snapshots\n", download + "\n")

    def test_nur_entbehrliches_und_erster_deploy_duerfen_scheitern(self):
        # Küchendienst, Wetterseiten und Snapshots brechen den Lauf bewusst ab, wenn weder ein neuer noch der
        # veröffentlichte Stand zu haben ist: Ein Deploy ohne sie ersetzte die Seite auf dem TV durch einen 404
        # oder ein gutes Bild durch den Platzhalter. Ein „continue-on-error“ an einem dieser Schritte oder an
        # einem Job höbe das stillschweigend auf. Scheitern dürfen nur der Download der Bilder (dann bleibt
        # das veröffentlichte Bild), die Sicherung des Wetter-Archivs, das Festhalten der
        # Ausfälle (dann scheitert der Job „melden“ sichtbar) und der erste Deploy (Schritt 15 wiederholt ihn).
        duerfen = [name for job in ("rendern", "build-and-publish", "melden")
                   for name, text in schritte(job).items() if "continue-on-error" in re.sub(r"#.*", "", text)]
        self.assertEqual(duerfen, ["5d. Archiv der Wettervorhersagen sichern", "6. Selbst gerenderte Bilder übernehmen",
                                   "11b. Ausfälle festhalten", "13. Auf GitHub Pages deployen"])
        self.assertEqual(ohne_kommentare(WORKFLOW).count("continue-on-error"), len(duerfen))
        wiederholung = schritte("build-and-publish")["15. Deploy wiederholen"]
        self.assertIn("\n        if: steps.deployment.outcome == 'failure'\n", wiederholung)
        self.assertIn("uses: actions/deploy-pages@", wiederholung)

    def test_jeder_schritt_hat_ein_zeitlimit(self):
        # Ein Schritt am Limit scheitert: Nach einem gescheiterten Render-Job läuft der Build-Job weiter
        # (if: !cancelled()), und einen gescheiterten Build-Job meldet der Job „melden“. Ein Job am Limit gilt dagegen
        # als abgebrochen, und das meldet niemand. Deshalb bleiben die Schritte zusammen unter dem Limit ihres Jobs.
        for job in ("rendern", "build-and-publish", "melden"):
            with self.subTest(job=job):
                job_limit, limits = zeitlimits(job)
                # schritte() kennt nur Schritte mit Namen: Einer ohne Namen entginge der Prüfung
                rumpf = job_text(job).partition("\n    steps:\n")[2]
                self.assertEqual(len(re.findall(r"^      -(?: |$)", rumpf, flags=re.M)), len(limits),
                                 f"im Job „{job}“ hat ein Schritt keinen Namen")
                self.assertEqual([name for name, limit in limits.items() if not limit], [], "ohne Zeitlimit")
                self.assertLess(sum(limits.values()), job_limit)
        limits = zeitlimits("rendern")[1]
        self.assertEqual(len(limits), 5, "neuer Schritt im Job „rendern“? Dann die Zahl hier bewusst anpassen")
        # Der Render-Schritt endet durch „timeout --kill-after=15 300“ von selbst, bevor sein Limit greift
        self.assertGreater(limits[RENDER_SCHRITT] * 60, 300 + 15)

    def test_zeitlimits_lassen_platz_fuer_den_ersatz(self):
        # Hängt eine Quelle, beendet „timeout“ in den Schritten 5 bis 5c das Skript (ZEITLIMIT), und danach kommt der Ersatz
        # an die Reihe. Das Limit des Schritts darf ihn nicht abschneiden, auch nicht, wenn jeder Abruf dreimal 30 s braucht.
        abruf = 3 * 30 + 2 * 2
        limits = zeitlimits("build-and-publish")[1]
        for schritt, skript, aufrufe, abrufe in (
                ("5. Küchendienst-Seite erstellen", "kalender", 2, 2 + 1),  # auch „--aus-plan“; Plan zweimal, Seite
                ("5b. Wetterseiten erstellen", "wetter", 1, 4 + 2),         # vier Seiten, Vorhersage und Archiv
                ("5c. Störungsseiten erstellen", "stoerungen", 1, 1 + 10)):  # Ablage, zehn Seiten
            with self.subTest(schritt=schritt):
                text = (WORKFLOW.parent / f"{skript}_schritt.sh").read_text(encoding="utf-8")
                (sekunden,) = re.findall(rf'^ZEITLIMIT="\$\{{{skript.upper()}_ZEITLIMIT:-(\d+)\}}"', text, flags=re.M)
                self.assertGreater(limits[schritt] * 60, aufrufe * int(sekunden) + abrufe * abruf)
        for schritt in (name for name in limits if "Snapshot" in name):
            self.assertGreater(limits[schritt] * 60, abruf)
        self.assertNotIn("_ZEITLIMIT", WORKFLOW.read_text(encoding="utf-8"))   # kürzer setzen es nur die Tests
        # Einen hängenden Deploy bricht die Action nach 10 Minuten selbst ab und nimmt ihn auf GitHub zurück
        for schritt in ("13. Auf GitHub Pages deployen", "15. Deploy wiederholen"):
            self.assertGreater(limits[schritt], 10)
        self.assertGreater(limits["14. Kurz warten vor erneutem Deploy"] * 60, 60)

    def test_kein_workflow_nutzt_einen_cache(self):
        # Einen Cache darf jeder Job schreiben, auch der Render-Job, in dem Chrome den Code der Quellseiten
        # ausführt. Läse ihn später der Build-Job (mit Deploy-Rechten) oder ein anderer Workflow, wäre die
        # Trennung der Jobs umgangen. Deshalb gibt es in keinem Workflow einen Cache.
        for datei in sorted(WORKFLOW.parent.glob("*.y*ml")):
            self.assertNotRegex(ohne_kommentare(datei), r"(?i)cache", f"{datei.name} nutzt einen Cache")

    def test_weitergegeben_werden_nur_die_bilder(self):
        # Artefakte eines öffentlichen Repos kann jeder angemeldete Nutzer laden
        rendern = job_text("rendern")
        upload = rendern[rendern.index("uses: actions/upload-artifact@"):]
        self.assertIn("name: snapshots-bilder", upload)
        self.assertIn("path: ${{ runner.temp }}/snapshots/*.png", upload)
        self.assertIn("if-no-files-found: ignore", upload)
        self.assertIn("retention-days: 1", upload)
        self.assertEqual(rendern.count("uses: actions/upload-artifact@"), 1)
        # Sonst wird nur das Archiv der Wettervorhersagen gesichert (öffentliche Daten, liegt auch auf den Seiten).
        # Kein Workflow liest es wieder ein.
        self.assertEqual(WORKFLOW.read_text(encoding="utf-8").count("actions/upload-artifact@"), 2)
        sicherung = schritte("build-and-publish")["5d. Archiv der Wettervorhersagen sichern"]
        self.assertIn("\n        uses: actions/upload-artifact@", sicherung)
        self.assertIn("\n          path: public/wetter/archiv.json\n", sicherung)
        self.assertIn("\n          retention-days: 31\n", sicherung)
        self.assertRegex(sicherung, r"\n        timeout-minutes: [1-5]\n")
        self.assertEqual(WORKFLOW.read_text(encoding="utf-8").count("actions/download-artifact@"), 1)

    def test_schritte_5_bis_5c_rufen_ihre_skripte(self):
        # Die Logik steht in eigenen Skripten (modular), nicht als Bash im Workflow
        self.assertEqual(schritt_run_block_einzeilig("5. Küchendienst-Seite erstellen"),
                         "bash .github/workflows/kalender_schritt.sh")
        self.assertEqual(schritt_run_block_einzeilig("5b. Wetterseiten erstellen"),
                         "bash .github/workflows/wetter_schritt.sh")
        self.assertEqual(schritt_run_block_einzeilig("5c. Störungsseiten erstellen"),
                         "bash .github/workflows/stoerungen_schritt.sh")


def zeitplaene(datei: Path) -> list[list[str]]:
    """Die cron-Zeilen eines Workflows, zerlegt in ihre fünf Felder (Minute, Stunde, Tag, Monat, Wochentag; in UTC)."""
    return [zeile.split() for zeile in re.findall(r"""^ +- cron: ['"](.+?)['"]""", ohne_kommentare(datei), flags=re.M)]


class AlleWorkflows(unittest.TestCase):
    ARCHIV = WORKFLOW.parent / "wetter-archiv.yml"
    KEEPALIVE = WORKFLOW.parent / "repo-keepalive.yml"

    def test_actions_sind_per_commit_gepinnt(self):
        for datei in sorted(WORKFLOW.parent.glob("*.y*ml")):
            zeilen = [z for z in datei.read_text(encoding="utf-8").splitlines() if "uses:" in z]
            self.assertNotEqual(zeilen, [], datei.name)
            for zeile in zeilen:
                with self.subTest(workflow=datei.name, zeile=zeile.strip()):
                    self.assertRegex(zeile, r"uses: [\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d")

    def test_der_testlauf_darf_nur_lesen(self):
        # Er führt bei einem PR dessen Code aus, auch den eines Fremden. „pull_request_target“ gäbe ihm die Rechte des Repos.
        text = ohne_kommentare(TESTS_WORKFLOW)
        self.assertIn("\npermissions:\n  contents: read\n\n", text)
        self.assertEqual(text.count("permissions:"), 1)
        self.assertIn("\n  pull_request:\n", text)
        self.assertNotIn("pull_request_target", text)

    def test_laufende_laeufe_werden_nicht_abgebrochen(self):
        # Ein abgebrochener Deploy oder Push ließe etwas Halbes zurück. Nur den Testlauf darf ein neuerer ersetzen.
        for datei, gruppe in ((WORKFLOW, "pages"), (self.ARCHIV, "wetter-archiv"), (self.KEEPALIVE, "${{ github.workflow }}")):
            with self.subTest(workflow=datei.name):
                regel = re.findall(r"^concurrency:\n  group: (.+)\n\s*  cancel-in-progress: (.+)$", ohne_kommentare(datei),
                                   flags=re.M)
                self.assertEqual(regel, [(gruppe, "false")])

    def test_zeitplan_der_seiten(self):
        # Mehrmals je Stunde, aber abseits der vollen und halben Stunde: Dort verwirft GitHub geplante Läufe am häufigsten
        [(minuten, *uebrige)] = zeitplaene(WORKFLOW)
        self.assertEqual(uebrige, ["*"] * 4)
        minuten = [int(m) for m in minuten.split(",")]
        self.assertGreaterEqual(len(minuten), 2)
        for minute in minuten:
            self.assertTrue(5 <= minute % 30 <= 25, minute)

    def test_zeitplan_des_wetterarchivs(self):
        # Jede Nacht, und zwar nach Mitternacht in Wien (UTC+1 oder +2): Der Tag davor ist dann abgeschlossen
        [(minute, stunde, *uebrige)] = zeitplaene(self.ARCHIV)
        self.assertEqual(uebrige, ["*"] * 3)
        self.assertTrue(0 <= int(stunde) <= 4, stunde)
        self.assertTrue(5 <= int(minute) % 30 <= 25, minute)

    @unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "bash und git benötigt")
    def test_keepalive_nach_45_stillen_tagen(self):
        # GitHub schaltet Zeitpläne nach 60 Tagen ohne Commit ab; der Workflow läuft wöchentlich
        block = schritt_run_block("Create empty keepalive commit if repository is quiet", self.KEEPALIVE)
        for tage, commits in ((44, 1), (45, 2)):
            with self.subTest(tage=tage), tempfile.TemporaryDirectory() as tmp:
                ordner = Path(tmp)
                zeit = f"{int(time.time()) - tage * 86400 - 3600} +0000"
                env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "DEFAULT_BRANCH": "main", "DATE": "heute"}

                def git(*befehl: str) -> str:
                    return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.org", *befehl],
                                          cwd=ordner, env={**env, "GIT_COMMITTER_DATE": zeit}, check=True,
                                          capture_output=True, text=True).stdout

                git("init", "--quiet", "--bare", "--initial-branch", "main", "github.git")
                git("clone", "--quiet", "github.git", "repo")
                git("-C", "repo", "commit", "--quiet", "--allow-empty", "-m", "alt")
                git("-C", "repo", "push", "--quiet", "origin", "HEAD:main")
                p = runner_bash(block, ordner / "repo", env)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual(len(git("-C", "github.git", "log", "--format=%s", "main").splitlines()), commits)


def schritt_run_block_einzeilig(name: str) -> str:
    """Der einzeilige run-Eintrag des benannten Schritts."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = zeilen.index(f"      - name: {name}")
    ende = next((i for i in range(start + 1, len(zeilen)) if zeilen[i].lstrip().startswith("- name: ")), len(zeilen))
    return next(z.strip()[len("run: "):] for z in zeilen[start:ende] if z.strip().startswith("run: "))


@unittest.skipUnless(shutil.which("bash"), "bash benötigt")
class TestSchritt(unittest.TestCase):
    """
    Der Testlauf auf GitHub (tests.yml). Fehlt dem Runner eine Voraussetzung (Chrome, bash, curl, file),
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
