#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für den Workflow-Schritt „5. Küchendienst-Seite erstellen“ in snapshots.yml (kalender_schritt.sh).

Das Skript läuft so, wie der Workflow es aufruft, in einem eigenen Arbeitsverzeichnis. Ein lokaler
HTTP-Server spielt die veröffentlichte Seite (BASE_URL) und die ICS-Quelle. Geprüft wird zweierlei:

- das Fehlerverhalten, wenn sich die Seite nicht neu erstellen lässt (ohne ICS_URL): aus dem veröffentlichten Plan
  der nächsten Wochen (kuechendienst/plan.json), sonst veröffentlichten Stand übernehmen (nur mit class="kuechendienst"),
  beim echten Erstlauf (404) ein Platzhalter, sonst Abbruch des Laufs; ebenso Abbruch, wenn der Plan verloren ginge;
- was nach außen gelangt: Die ICS-Adresse und fremde Termine stehen weder im Log noch in den veröffentlichten
  Dateien, auch wenn das Kalender-Skript sie einmal ausgäbe.

Benötigt bash und curl.
"""

from __future__ import annotations

import contextlib
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "snapshots.yml"
SCHRITT = WORKFLOW.parent / "kalender_schritt.sh"
# Das Merkmal steht wie in der echten Seite vorn: Auch eine abgeschnittene Seite enthält es.
GUELTIG = '<!DOCTYPE html><html><body class="kuechendienst">alter Stand' + "x" * 4000 + "</body></html>"
# Eine ICS-Datei mit einem Küchendienst jede Woche, seit jeher
KALENDER = "\r\n".join((
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//snapshots//test//DE", "BEGIN:VEVENT", "UID:quelle@test",
    "DTSTART;VALUE=DATE:20260105", "DTEND;VALUE=DATE:20260110", "RRULE:FREQ=WEEKLY",
    "SUMMARY:Küchendienst Nord- Team aus der Quelle", "END:VEVENT", "END:VCALENDAR", ""))


def schritt_aus_workflow() -> tuple[list[str], dict[str, str]]:
    """Der Aufruf im Schritt 5 (eine Zeile „run: bash …“) und die Namen seiner env-Einträge."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if z.strip() == "- name: 5. Küchendienst-Seite erstellen")
    ende = next(i for i in range(start + 1, len(zeilen)) if zeilen[i].strip().startswith("- name:"))
    block = [z.strip() for z in zeilen[start:ende]]
    run = next(z for z in block if z.startswith("run: "))
    env = dict(z.split(": ", 1) for z in block if z.startswith(("ICS_URL:", "KALENDER_NEU:")))
    return run[len("run: "):].split(), env


class _Handler(http.server.SimpleHTTPRequestHandler):
    # Was beim Abruf einer Datei noch der Reihe nach schiefgeht (Dateiname → Störungen), danach kommt sie richtig an:
    # „500“ (Serverfehler), „halb“ (die Übertragung bricht mittendrin ab) oder „tröpfelt“ (sie dauert 20 Sekunden)
    stoerungen: dict[str, list[str]] = {}
    abrufe: list[str] = []

    def do_GET(self):  # noqa: N802
        _Handler.abrufe.append(self.path)
        offen = _Handler.stoerungen.get(self.path.rsplit("/", 1)[-1])
        stoerung = offen.pop(0) if offen else ""
        if not stoerung:
            super().do_GET()
        elif stoerung == "500":
            self.send_error(500)
        else:
            # Status 200 und die volle Länge im Kopf, dann nur die halbe Datei oder alles in kleinen Stücken
            inhalt = Path(self.translate_path(self.path)).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(inhalt)))
            self.end_headers()
            if stoerung == "halb":
                self.wfile.write(inhalt[:len(inhalt) // 2])
                return
            stueck = len(inhalt) // 100 + 1
            with contextlib.suppress(OSError):   # die Gegenseite hat aufgelegt
                for i in range(0, len(inhalt), stueck):
                    self.wfile.write(inhalt[i:i + stueck])
                    time.sleep(0.2)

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
        _Handler.stoerungen, _Handler.abrufe = {}, []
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

    def ausfuehren(self, ics_url: str | None = None, zurueckgehalten: int = 0, neu: str = "",
                   **umgebung: str) -> subprocess.CompletedProcess:
        """
        Führt den Schritt aus. Ohne ics_url kann das Skript den Kalender nicht abrufen. neu: Schalter „kalender_neu“ (leer,
        wenn GitHub den Lauf nach Zeitplan startet).
        zurueckgehalten: so viele Zeilen darf die Sperre vor dem Log zurückhalten (0: Jede ist eine feste Meldung).
        """
        befehl, _ = schritt_aus_workflow()
        env = {k: v for k, v in os.environ.items() if k not in ("ICS_URL", "KALENDER_ZEITLIMIT")}
        # no_proxy: Der lokale Server ist auch hinter einem Proxy direkt zu erreichen
        env.update(BASE_URL=self.base, KALENDER_NEU=neu, PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                   no_proxy="127.0.0.1", NO_PROXY="127.0.0.1")
        env.update(umgebung)
        if ics_url is not None:
            env["ICS_URL"] = ics_url
        r = subprocess.run(befehl, cwd=self.arbeit, env=env, capture_output=True, text=True, timeout=120)
        hinweise = [z for z in r.stdout.splitlines() if "Ausgabe des Skripts zurückgehalten" in z]
        self.assertEqual(hinweise, [f"::warning::Kalender: Ausgabe des Skripts zurückgehalten (keine feste Meldung, "
                                    f"Zeilen: {zurueckgehalten})."] if zurueckgehalten else [])
        return r

    def skript_ersetzen(self, code: str) -> Path:
        ersatz = self.arbeit / ".github" / "workflows" / "erstelle_kalender.py"
        ersatz.write_text(textwrap.dedent(code), encoding="utf-8")
        return ersatz

    def ics_quelle(self, inhalt: str) -> str:
        """Legt die Datei unter einem geheimen Pfad auf den lokalen Server; liefert ihre Adresse."""
        pfad = self.web / "GEHEIM" / "kalender.ics"
        pfad.parent.mkdir()
        pfad.write_text(inhalt, encoding="utf-8")
        return f"{self.base.removesuffix('/base')}/GEHEIM/kalender.ics"

    def seite(self) -> Path:
        return self.arbeit / "public" / "kuechendienst" / "index.html"

    def dateien(self) -> list[str]:
        """Alles, was der Schritt unter public/ hinterlässt (und damit veröffentlicht würde)."""
        public = self.arbeit / "public"
        return sorted(p.relative_to(public).as_posix() for p in public.rglob("*") if p.is_file())

    def test_aufruf_im_workflow(self):
        befehl, env = schritt_aus_workflow()
        self.assertEqual(befehl, ["bash", ".github/workflows/kalender_schritt.sh"])
        self.assertEqual(env, {"ICS_URL": "${{ secrets.ICS_CALENDAR_URL }}", "KALENDER_NEU": "${{ inputs.kalender_neu }}"})
        # Den Schalter gibt es beim Start von Hand; der externe Auslöser schickt ihn nicht mit, dann gilt „false“
        self.assertRegex(WORKFLOW.read_text(encoding="utf-8"),
                         r"\n    inputs:\n      kalender_neu:\n        description: .+\n        type: boolean\n        default: false\n")

    def test_veroeffentlichter_stand_wird_uebernommen(self):
        self.veroeffentlichen(GUELTIG)
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)
        self.assertIn("::warning::Küchendienst-Seite konnte nicht neu erstellt werden", r.stdout)
        # Nur diese Seite: Den früheren Kalender holt der Schritt auch im Fehlerfall nicht zurück
        self.assertEqual(self.dateien(), ["kuechendienst/index.html"])
        self.assertEqual(_Handler.abrufe, ["/base/kuechendienst/plan.json", "/base/kuechendienst/index.html"])

    def test_abgebrochene_uebertragung_wird_wiederholt(self):
        # Früher kein zweiter Versuch: Der Lauf brach ab, obwohl die Seite beim nächsten Abruf ganz kam
        self.veroeffentlichen(GUELTIG)
        _Handler.stoerungen = {"index.html": ["halb"]}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)
        self.assertEqual(_Handler.abrufe.count("/base/kuechendienst/index.html"), 2)

    def test_dauerhaft_abgebrochene_uebertragung_bricht_ab(self):
        self.veroeffentlichen(GUELTIG)
        _Handler.stoerungen = {"index.html": ["halb"] * 9}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::Küchendienst-Seite weder neu erstellt", r.stdout)
        self.assertEqual(self.dateien(), [])
        self.assertEqual(_Handler.abrufe.count("/base/kuechendienst/index.html"), 3)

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
                _Handler.stoerungen = {"index.html": ["500"] * 9 if fall == "serverfehler" else []}
                self.veroeffentlichen("<html><body>Irgendetwas</body></html>")
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 1)
                self.assertIn("::error::Küchendienst-Seite weder neu erstellt", r.stdout)
                self.assertEqual(self.dateien(), [])

    def test_erfolg_braucht_keinen_ersatz(self):
        # Gegenprobe: Lässt sich die Seite erstellen, wird die veröffentlichte nicht abgerufen
        self.skript_ersetzen("""
            import os
            os.makedirs('public/kuechendienst', exist_ok=True)
            open('public/kuechendienst/index.html', 'w').write('neu')
        """)
        _Handler.stoerungen = {"plan.json": ["500"] * 9}   # auch der alte Plan ist dann nicht nötig
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), "neu")
        self.assertNotIn("::warning::", r.stdout)
        self.assertEqual(set(_Handler.abrufe), {"/base/kuechendienst/plan.json"})

    # ---- der Plan der nächsten Wochen (kuechendienst/plan.json) ----

    def plan_veroeffentlichen(self, wochen_alt: int, abgerufen: str = "") -> str:
        """Ein Plan, der vor wochen_alt Wochen entstand (oder zur Zeit abgerufen): jede Woche ein anderes Team."""
        montag = date.today() - timedelta(days=date.today().weekday(), weeks=wochen_alt)
        # Mehr Wochen als nötig, damit der Test auch um Mitternacht von Sonntag auf Montag stimmt
        wochen = {(montag + timedelta(weeks=w)).isoformat(): [
            {"kueche": "Falco", "wer": f"Team {w}", "tage": [(montag + timedelta(weeks=w, days=t)).isoformat() for t in range(5)]}
        ] for w in range(6)}
        inhalt = json.dumps({"abgerufen": abgerufen or f"{montag}T08:15:00+01:00", "wochen": wochen})
        pfad = self.web / "base" / "kuechendienst" / "plan.json"
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")
        return inhalt

    def plan(self) -> Path:
        return self.arbeit / "public" / "kuechendienst" / "plan.json"

    def test_plan_ersetzt_die_seite_der_vorwoche(self):
        self.veroeffentlichen(GUELTIG)
        inhalt = self.plan_veroeffentlichen(wochen_alt=1)
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"Küchendienst-Seite aus dem Plan vom \d\d\.\d\d\.\d{4}, 08:15 Uhr erstellt\.")
        self.assertIn("::warning::Küchendienst-Seite: Quelle nicht verfügbar", r.stdout)
        self.assertNotIn("vorheriger Stand", r.stdout)
        self.assertRegex(self.seite().read_text(encoding="utf-8"), "Team [12]<")
        # Der Plan geht unverändert wieder in den Deploy, sonst fehlte er beim nächsten Lauf
        self.assertEqual(self.plan().read_text(encoding="utf-8"), inhalt)

    def kalender_abrufe(self) -> int:
        return sum("GEHEIM" in pfad for pfad in _Handler.abrufe)

    def test_zwischen_den_abrufen_genuegt_der_plan(self):
        # Zweimal täglich reicht (Nutzer, 29.12.2026). Eine Stunde voraus, damit der Test zu jeder Uhrzeit stimmt
        gerade = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds")
        inhalt = self.plan_veroeffentlichen(wochen_alt=0, abgerufen=gerade)
        adresse = self.ics_quelle(KALENDER)
        r = self.ausfuehren(ics_url=adresse, neu="false")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.kalender_abrufe(), 0)
        self.assertRegex(r.stdout, r"\AKalender zuletzt am [\d., :]+ Uhr abgerufen, neuer Abruf noch nicht fällig\.\nFertig! .+\n\Z")
        self.assertRegex(self.seite().read_text(encoding="utf-8"), "Team [01]<")
        self.assertEqual(self.plan().read_text(encoding="utf-8"), inhalt)
        # Wer den Lauf mit dem Schalter startet, bekommt den Kalender sofort
        r = self.ausfuehren(ics_url=adresse, neu="true")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.kalender_abrufe(), 1)
        self.assertIn("Team aus der Quelle<", self.seite().read_text(encoding="utf-8"))
        self.assertNotEqual(self.plan().read_text(encoding="utf-8"), inhalt)

    def test_alter_plan_wird_erneuert(self):
        inhalt = self.plan_veroeffentlichen(wochen_alt=1)
        r = self.ausfuehren(ics_url=self.ics_quelle(KALENDER))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.kalender_abrufe(), 1)
        self.assertNotEqual(self.plan().read_text(encoding="utf-8"), inhalt)

    def test_zu_alter_plan_aendert_nichts(self):
        self.veroeffentlichen(GUELTIG)
        inhalt = self.plan_veroeffentlichen(wochen_alt=9)
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Küchendienst-Seite konnte nicht erstellt werden (PlanFehler)", r.stdout)
        self.assertIn("vorheriger Stand wird beibehalten", r.stdout)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)
        self.assertEqual(self.plan().read_text(encoding="utf-8"), inhalt)

    def test_kalender_ohne_kuechendienst_laesst_den_plan_stehen(self):
        # Eine leere oder falsch kodierte Quelle ist ein Ausfall, kein Jahr ohne Dienst: Der Abruf bleibt fällig
        inhalt = self.plan_veroeffentlichen(wochen_alt=1)
        r = self.ausfuehren(ics_url=self.ics_quelle(KALENDER.replace("Küchendienst", "Gebucht")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("kein einziger Küchendienst im Kalender", r.stdout)
        self.assertIn("::warning::Küchendienst-Seite: Quelle nicht verfügbar", r.stdout)
        self.assertRegex(self.seite().read_text(encoding="utf-8"), "Team [12]<")
        self.assertEqual(self.plan().read_text(encoding="utf-8"), inhalt)

    def test_unklarer_plan_bricht_ab_wenn_auch_die_quelle_fehlt(self):
        # Ein Deploy ohne plan.json löschte den Plan für das ganze Jahr. Die Seite allein ersetzt ihn nicht.
        self.veroeffentlichen(GUELTIG)
        self.plan_veroeffentlichen(wochen_alt=0)
        for stoerung in ("500", "halb"):
            with self.subTest(stoerung=stoerung):
                _Handler.stoerungen, _Handler.abrufe = {"plan.json": [stoerung] * 9}, []
                r = self.ausfuehren()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertEqual([z for z in r.stdout.splitlines() if z.startswith("::")],
                                 ["::error::Küchendienst-Seite: Quelle nicht verfügbar und veröffentlichter Plan nicht abrufbar – "
                                  "Lauf abgebrochen, veröffentlichte Seite und Plan bleiben unverändert."])
                self.assertEqual(self.dateien(), [])
                self.assertEqual(_Handler.abrufe, ["/base/kuechendienst/plan.json"] * 4)   # zweimal geholt, je zwei Versuche

    def test_plan_kommt_erst_beim_zweiten_holen(self):
        self.veroeffentlichen(GUELTIG)
        inhalt = self.plan_veroeffentlichen(wochen_alt=0)
        _Handler.stoerungen = {"plan.json": ["500", "halb"]}
        r = self.ausfuehren()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(self.seite().read_text(encoding="utf-8"), "Team [01]<")
        self.assertEqual(self.plan().read_text(encoding="utf-8"), inhalt)

    def test_unklarer_plan_stoert_nicht_wenn_die_quelle_da_ist(self):
        self.plan_veroeffentlichen(wochen_alt=0)
        _Handler.stoerungen = {"plan.json": ["500"] * 9}
        r = self.ausfuehren(ics_url=self.ics_quelle(KALENDER))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("::", r.stdout)
        self.assertIn("Team aus der Quelle<", self.seite().read_text(encoding="utf-8"))
        self.assertIn("Team aus der Quelle", self.plan().read_text(encoding="utf-8"))

    def test_troepfelnde_quelle_haelt_den_lauf_nicht_auf(self):
        # Die Zeitlimits von requests gelten je Lesevorgang: Kommt immer wieder ein bisschen, greift keines davon
        inhalt = self.plan_veroeffentlichen(wochen_alt=1)
        _Handler.stoerungen = {"kalender.ics": ["tröpfelt"]}
        r = self.ausfuehren(ics_url=self.ics_quelle(KALENDER), KALENDER_ZEITLIMIT="6")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("::warning::Kalender: Skript nach 6 Sekunden beendet (Zeitlimit).", r.stdout)
        self.assertIn("::warning::Küchendienst-Seite: Quelle nicht verfügbar", r.stdout)
        self.assertRegex(self.seite().read_text(encoding="utf-8"), "Team [12]<")
        self.assertEqual(self.plan().read_text(encoding="utf-8"), inhalt)
        self.assertEqual(self.kalender_abrufe(), 1)

    def test_zeitlimit_laesst_drei_versuche_zu(self):
        # Vorgabe ohne die Variable der Tests: mehr als drei Versuche ohne Antwort brauchen (je 10 + 30 s, Pausen 5 + 10 s)
        (sekunden,) = re.findall(r'^ZEITLIMIT="\$\{KALENDER_ZEITLIMIT:-(\d+)\}"', SCHRITT.read_text(encoding="utf-8"), re.M)
        self.assertGreater(int(sekunden), 3 * (10 + 30) + 5 + 10)
        self.assertLessEqual(int(sekunden), 300)
        self.assertNotIn("KALENDER_ZEITLIMIT", WORKFLOW.read_text(encoding="utf-8"))

    # ---- Was nach außen gelangt ----

    def test_adresse_und_fremde_termine_bleiben_geheim(self):
        # Der ganze Schritt mit dem echten Skript: Aus der ICS-Datei gelangen nur Küche und Team nach außen
        montag = date.today() - timedelta(days=date.today().weekday())
        # Zwei Wochen lang, damit der Test auch um Mitternacht von Sonntag auf Montag stimmt
        zeit = [f"DTSTART;VALUE=DATE:{montag:%Y%m%d}", f"DTEND;VALUE=DATE:{montag + timedelta(days=14):%Y%m%d}"]
        zeilen = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//snapshots//test//DE", "X-WR-CALNAME:GEHEIMER Kalender"]
        for nummer, titel in enumerate(("Küchendienst Falco- Team A", "GEHEIMES Gespräch", "GEHEIM: Küchendienst Falco")):
            zeilen += ["BEGIN:VEVENT", f"UID:{nummer}@GEHEIM", *zeit, f"SUMMARY:{titel}", "LOCATION:GEHEIMER Raum",
                       "DESCRIPTION:GEHEIME Notiz", "ATTENDEE;CN=GEHEIM:mailto:geheim@geheim.invalid", "END:VEVENT"]
        adresse = self.ics_quelle("\r\n".join([*zeilen, "END:VCALENDAR", ""]))
        r = self.ausfuehren(ics_url=adresse)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.splitlines(), [
            "Lade Kalender von der bereitgestellten URL...",
            "Fertig! Küchendienst-Seite wurde in 'public/kuechendienst/index.html' erstellt.",
        ])
        self.assertEqual(r.stderr, "")
        self.assertEqual(self.dateien(), ["kuechendienst/index.html", "kuechendienst/plan.json"])
        for datei in self.dateien():
            inhalt = (self.arbeit / "public" / datei).read_text(encoding="utf-8")
            self.assertIn("Team A", inhalt)
            self.assertNotIn("geheim", inhalt.lower())
            self.assertNotIn("127.0.0.1", inhalt)

    def test_unbrauchbare_antwort_steht_nicht_im_log(self):
        # z. B. eine Fehler- oder Anmeldeseite statt der ICS-Datei
        self.veroeffentlichen(GUELTIG)
        r = self.ausfuehren(ics_url=self.ics_quelle("<html>GEHEIMER Hinweis</html>"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.seite().read_text(encoding="utf-8"), GUELTIG)
        self.assertIn("Fehler beim Parsen der ICS-Datei (ValueError)", r.stdout)
        self.assertNotIn("geheim", (r.stdout + r.stderr).lower())

    def test_sperre_haelt_alles_ausser_festen_meldungen_zurueck(self):
        # Ein Skript, das alles ausplaudert, wie es nach einer unachtsamen Änderung vorkommen könnte. Durch kommt nur
        # die feste Meldung; ob der Lauf die neue Seite nimmt, hängt weiter allein am Ergebnis des Skripts.
        geschwaetzig = """
            import os, sys, warnings
            adresse = os.environ["ICS_URL"]
            print("Lade Kalender von der bereitgestellten URL...")
            print("Lade Kalender von der bereitgestellten URL...", adresse)
            print(f"{adresse} Fehler: ICS-Datei konnte nicht geladen werden.", file=sys.stderr)
            print("Versuch 1: ICS-Download fehlgeschlagen (HTTPSConnectionPool(host='geheim.invalid', port=443): "
                  "Max retries exceeded with url: /GEHEIM/kalender.ics)", file=sys.stderr)
            print("Fehler beim Verarbeiten von Termin Nr. 1 (GEHEIMES Gespräch)", file=sys.stderr)
            warnings.warn("GEHEIMES Gespräch")
            os.makedirs("public/kuechendienst", exist_ok=True)
            open("public/kuechendienst/index.html", "w").write("neu")
        """
        adresse = "https://geheim.invalid/GEHEIM/kalender.ics"
        self.veroeffentlichen(GUELTIG)
        for ende, erwartet in (("", "neu"), ("raise ValueError(adresse)", GUELTIG)):   # dazu noch ein Traceback
            with self.subTest(ende=ende):
                skript = self.skript_ersetzen(textwrap.dedent(geschwaetzig) + ende + "\n")
                # Ohne die Sperre: So viele Zeilen gibt das Skript wirklich aus, durchkommen darf nur eine
                direkt = subprocess.run([sys.executable, str(skript)], cwd=self.tmp.name, capture_output=True, text=True,
                                        env={**os.environ, "ICS_URL": adresse}, timeout=60)
                zeilen = (direkt.stdout + direkt.stderr).splitlines()
                self.assertGreaterEqual(sum("geheim" in z.lower() for z in zeilen), 5)
                r = self.ausfuehren(ics_url=adresse, zurueckgehalten=len(zeilen) - 1)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(r.stdout.splitlines()[0], "Lade Kalender von der bereitgestellten URL...")
                self.assertNotIn("geheim", (r.stdout + r.stderr).lower())
                self.assertEqual(self.seite().read_text(encoding="utf-8"), erwartet)

    def test_kein_aufruf_an_der_sperre_vorbei(self):
        # Auch der Aufruf für den Platzhalter läuft durch skript(): Nur dort startet Python
        aufrufe = [z.strip() for z in SCHRITT.read_text(encoding="utf-8").splitlines()
                   if "python" in z and not z.startswith("#")]
        self.assertEqual(aufrufe, ['ausgabe="$(timeout "${ZEITLIMIT}" python "${SKRIPT}" "$@" 2>&1)" || code=$?'])


if __name__ == "__main__":
    unittest.main()
