#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für die Meldung von Ausfällen als GitHub-Issue (melde_ausfaelle.py, Paket ausfall/): Einzelteile, und beide Aufrufe
wie im Workflow gegen einen lokalen Server, der GitHub Pages und die GitHub-Schnittstelle spielt.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hilfen import KENNUNGEN, WORKFLOWS  # noqa: E402

sys.path.insert(0, str(WORKFLOWS))
from ausfall import bereiche, frische, github, meldung, verlauf  # noqa: E402
from ausfall.verlauf import Ausfall  # noqa: E402
from wetter import modell  # noqa: E402

JETZT = datetime(2026, 12, 29, 15, 45, tzinfo=timezone.utc)
STUNDE = timedelta(hours=1)
BOT = "github-actions[bot]"


def iso(zeit: datetime) -> str:
    return zeit.isoformat(timespec="seconds")


class Frische(unittest.TestCase):
    BEGINN = JETZT - timedelta(minutes=2)

    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.public, self.bilder = self.ordner / "public", self.ordner / "snapshots"
        self.wetter({n: self.BEGINN for n in modell.ABGELEGT})
        self.ablegen("kuechendienst/plan.json", {"abgerufen": iso(self.BEGINN)})
        self.ablegen("stoerungen/geplant.json", {"stand": iso(JETZT - timedelta(minutes=45))})
        for k in KENNUNGEN:
            for pfad in (self.bilder / f"{k}.png", self.public / k / "image.png"):
                pfad.parent.mkdir(parents=True, exist_ok=True)
                pfad.write_bytes(b"neu " + k.encode())

    def ablegen(self, datei: str, inhalt) -> None:
        pfad = self.public / datei
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(json.dumps(inhalt), encoding="utf-8")

    def wetter(self, abgerufen: dict, stunden: int = 48) -> None:
        self.ablegen("wetter/vorhersage.json", {"quellen": {
            n: {"abgerufen": iso(z), "stunden": [[]] * stunden, "tage": []} for n, z in abgerufen.items()}})

    def ohne(self) -> set[str]:
        return frische.nicht_frisch(self.public, self.bilder, self.BEGINN, JETZT)

    def test_alles_frisch(self):
        self.assertEqual(self.ohne(), set())

    def test_ersatz_beim_wetter_ist_frisch(self):
        alt = JETZT - 5 * STUNDE
        for quelle in modell.QUELLEN:
            with self.subTest(quelle=quelle):
                self.wetter({**{n: alt for n in modell.ABGELEGT}, quelle: self.BEGINN})
                self.assertEqual(self.ohne(), set())

    def test_wetter_nur_aus_der_ablage(self):
        # Der letzte Lauf ist erst eine halbe Stunde her: Die Ablage ist jung, aber nicht aus diesem Lauf
        self.wetter({**{n: JETZT - STUNDE / 2 for n in modell.QUELLEN}, modell.NOWCAST: self.BEGINN})
        self.assertEqual(self.ohne(), {"wetter"})
        self.wetter({modell.METNO: self.BEGINN}, stunden=3)   # nur die Tage, keine brauchbaren Stunden
        self.assertEqual(self.ohne(), {"wetter"})

    def test_namen_und_grenze_wie_im_paket_wetter(self):
        self.assertEqual(frische.VORHERSAGEN, modell.QUELLEN)
        self.assertEqual(frische.MIN_STUNDEN, modell.MIN_STUNDEN)
        self.assertEqual(set(bereiche.SNAPSHOTS), set(KENNUNGEN))

    def test_kuechendienst_aus_dem_plan(self):
        # Abgerufen wird zweimal täglich, zuletzt fällig war es um 13 Uhr (12 Uhr UTC): Nur wenn das scheiterte, ist er alt
        for abgerufen, erwartet in (("12:00:00", set()), ("11:59:59", {"kuechendienst"})):
            with self.subTest(abgerufen=abgerufen):
                self.ablegen("kuechendienst/plan.json", {"abgerufen": f"2026-12-29T{abgerufen}+00:00"})
                self.assertEqual(self.ohne(), erwartet)

    def test_feed_steht_still(self):
        for minuten, erwartet in ((90, set()), (91, {"stoerungen"})):
            with self.subTest(minuten=minuten):
                self.ablegen("stoerungen/geplant.json", {"stand": iso(JETZT - timedelta(minutes=minuten))})
                self.assertEqual(self.ohne(), erwartet)

    def test_fehlende_oder_unlesbare_ablage_ist_nicht_frisch(self):
        (self.public / "wetter/vorhersage.json").unlink()
        self.ablegen("kuechendienst/plan.json", [])
        self.ablegen("stoerungen/geplant.json", {"stand": "2026-12-29T15:30:00"})   # ohne Zeitzone
        self.assertEqual(self.ohne(), {"wetter", "kuechendienst", "stoerungen"})

    def test_snapshot_ohne_neues_bild(self):
        fehlt, verworfen = KENNUNGEN[:2]
        (self.bilder / f"{fehlt}.png").unlink()
        (self.public / verworfen / "image.png").write_bytes(b"alt")
        self.assertEqual(self.ohne(), {fehlt, verworfen})


class Verlauf(unittest.TestCase):
    def test_zaehlt_weiter_und_beginnt_nach_einem_erfolg_neu(self):
        v = verlauf.fortschreiben({}, {"wetter"}, JETZT)
        v = verlauf.fortschreiben(v, {"wetter", "stoerungen"}, JETZT + STUNDE)
        self.assertEqual(v, {"wetter": Ausfall(JETZT, 2), "stoerungen": Ausfall(JETZT + STUNDE, 1)})
        self.assertEqual(verlauf.fortschreiben(v, {"stoerungen"}, JETZT + 2 * STUNDE),
                         {"stoerungen": Ausfall(JETZT + STUNDE, 2)})

    def test_hin_und_zurueck(self):
        v = {"wetter": Ausfall(JETZT, 2)}
        self.assertEqual(verlauf.auspacken(verlauf.packen(v)), v)
        self.assertNotIn("\n", verlauf.packen(v))
        for kaputt in ("", "[]", '{"wetter": 1}', '{"wetter": {"seit": "2026-12-29T10:00:00", "laeufe": 1}}'):
            with self.subTest(kaputt=kaputt), self.assertRaises(ValueError):
                verlauf.auspacken(kaputt)

    def test_seltene_laeufe_allein_loesen_nichts_aus(self):
        # Abends gescheitert, der nächste Lauf erst in der Nacht: erst zwei Fehlschläge
        self.assertFalse(Ausfall(JETZT - 7 * STUNDE, 2).zu_melden(3 * STUNDE, JETZT))
        self.assertTrue(Ausfall(JETZT - 7 * STUNDE, 3).zu_melden(3 * STUNDE, JETZT))
        self.assertFalse(Ausfall(JETZT - 2 * STUNDE, 9).zu_melden(3 * STUNDE, JETZT))


class Dienst(BaseHTTPRequestHandler):
    """
    Spielt GitHub Pages (/seiten/…) und die GitHub-Schnittstelle (/api/…). Der Zustand liegt am Server. Listen kommen wie bei
    GitHub: das Neueste zuerst, gefiltert nach der Abfrage, ohne Angabe nur offene Issues und 30 Einträge.
    """

    def log_message(self, *a):
        pass

    def _antwort(self, code: int, daten) -> None:
        inhalt = json.dumps(daten).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Length", str(len(inhalt)))
        self.end_headers()
        self.wfile.write(inhalt)

    @staticmethod
    def _auswahl(eintraege: list[dict], frage: dict[str, str], **felder: str | None) -> list[dict]:
        """felder: Name in der Abfrage → Wert, der ohne Angabe gilt (None: jeder)"""
        for name, vorgabe in felder.items():
            wert = frage.get(name, vorgabe)
            eintraege = [e for e in eintraege if wert in (None, "all", e["filter"][name])]
        eintraege = sorted(eintraege, key=lambda e: datetime.fromisoformat(e["created_at"]), reverse=True)
        return eintraege[:min(int(frage.get("per_page", 30)), 100)]

    def _bearbeiten(self) -> None:
        s = self.server
        daten = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"null")
        pfad, _, abfrage = self.path.partition("?")
        frage = {name: werte[-1] for name, werte in parse_qs(abfrage).items()}
        if pfad == "/seiten/ausfaelle.json":
            return self._antwort(200, s.verlauf) if s.verlauf is not None else self._antwort(404, {})
        s.anfragen.append(self.command)
        if self.headers.get("Authorization") != "Bearer token" or s.stoerung:
            return self._antwort(s.stoerung or 401, {})
        if self.command != "GET":
            s.geschrieben.append((self.command, pfad, daten))
        rumpf = pfad.removeprefix("/api/repos/Konto/snapshots")
        if rumpf == "/issues" and self.command == "POST":
            neu = {"number": len(s.issues) + 1, "state": "open", "created_at": iso(datetime.now(timezone.utc)),
                   "user": {"login": BOT}, **daten}
            s.issues.append(neu)
            return self._antwort(201, neu)
        if rumpf == "/issues":
            issues = [{**i, "filter": {"state": i["state"], "creator": i["user"]["login"]}} for i in s.issues]
            return self._antwort(200, self._auswahl(issues, frage, state="open", creator=None))
        if m := re.fullmatch(r"/issues/(\d+)", rumpf):
            s.issues[int(m[1]) - 1].update(daten)
            return self._antwort(200, s.issues[int(m[1]) - 1])
        if rumpf == "/commits" and frage == {"path": "wetter-archiv", "per_page": "1"}:
            return self._antwort(200, [{"commit": {"committer": {"date": s.gesichert}}}])
        if rumpf == "/actions/workflows/snapshots.yml/runs":
            laeufe = [{**r, "filter": {"branch": r["head_branch"], "status": r["status"]}} for r in s.laeufe]
            return self._antwort(200, {"workflow_runs": self._auswahl(laeufe, frage, branch=None, status=None)})
        if m := re.fullmatch(r"/actions/runs/(\d+)/jobs", rumpf):
            return self._antwort(200, {"jobs": [{"name": n, "conclusion": e} for n, e in s.jobs[int(m[1])].items()]})
        return self._antwort(404, {})

    do_GET = do_POST = do_PATCH = _bearbeiten


class Aufruf(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Dienst)
        self.server.verlauf, self.server.stoerung = None, None
        self.server.gesichert = iso(datetime.now(timezone.utc))
        self.server.issues, self.server.geschrieben, self.server.anfragen = [], [], []
        self.server.laeufe, self.server.jobs = [], {}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.adresse = f"http://127.0.0.1:{self.server.server_port}"
        self.ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.jetzt = datetime.now(timezone.utc).replace(microsecond=0)
        self.lauf(0, 0, None, build="failure")   # der laufende: Der Build-Job ist fertig, der Job „melden“ fragt gerade

    def starte(self, aufruf: str, **env) -> tuple[int, str]:
        p = subprocess.run([sys.executable, str(WORKFLOWS / "melde_ausfaelle.py"), aufruf], cwd=self.ordner, env=env,
                           capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout + p.stderr

    def melde(self, ausfaelle: dict | None = None, ergebnis: str = "success") -> tuple[int, str]:
        """ausfaelle: Kennung → (Stunden seit dem ersten Lauf ohne frische Daten, Läufe)"""
        v = {k: Ausfall(self.jetzt - stunden * STUNDE, laeufe) for k, (stunden, laeufe) in (ausfaelle or {}).items()}
        return self.starte("melden", ERGEBNIS=ergebnis, AUSFAELLE=verlauf.packen(v) if ergebnis == "success" else "",
                           ZUSTAENDIG="jemand", GH_TOKEN="token", GITHUB_API_URL=f"{self.adresse}/api",
                           GITHUB_SERVER_URL="https://github.example", GITHUB_REPOSITORY="Konto/snapshots")

    def test_pruefen_schreibt_verlauf_und_ausgabe(self):
        (self.ordner / "public").mkdir()
        seit = iso(self.jetzt - STUNDE)
        self.server.verlauf = {"wetter": {"seit": seit, "laeufe": 2}}
        ausgabe = self.ordner / "ausgabe"
        code, log = self.starte("pruefen", BASE_URL=f"{self.adresse}/seiten", TS=f"{self.jetzt:%Y%m%d%H%M%S}",
                                RUNNER_TEMP=str(self.ordner), GITHUB_OUTPUT=str(ausgabe))
        self.assertEqual(code, 0, log)
        neu = json.loads((self.ordner / "public/ausfaelle.json").read_text(encoding="utf-8"))
        self.assertEqual(set(neu), {"wetter", "kuechendienst", "stoerungen", *KENNUNGEN})
        self.assertEqual(neu["wetter"], {"seit": seit, "laeufe": 3})
        self.assertEqual(neu["stoerungen"]["laeufe"], 1)
        self.assertEqual(json.loads(ausgabe.read_text(encoding="utf-8").removeprefix("ausfaelle=")), neu)

    def test_ausfall_von_anfang_bis_ende(self):
        self.assertEqual(self.melde({"wetter": (2, 5)})[0], 0)
        self.assertEqual(self.server.geschrieben, [])   # noch zu kurz
        code, log = self.melde({"wetter": (3.1, 7)})
        self.assertEqual(code, 0, log)
        [(methode, _, daten)] = self.server.geschrieben
        self.assertEqual((methode, daten["assignees"]), ("POST", ["jemand"]))
        self.assertIn("https://konto.github.io/snapshots/wetter/", daten["body"])
        self.assertIn("(https://github.example/Konto/snapshots/actions/workflows/snapshots.yml)", daten["body"])
        # So lange es offen ist, kommt nichts dazu; dass die Seiten wieder da sind, schließt es
        self.server.issues[0]["body"] = daten["body"].replace("\n", "\r\n").rstrip()
        self.melde({"wetter": (3.1, 8)})
        self.assertEqual(len(self.server.geschrieben), 1)
        self.melde({})
        self.assertEqual(self.server.geschrieben[-1][0], "PATCH")
        self.assertEqual(self.server.issues[0]["state"], "closed")
        self.assertIn("Behoben", self.server.issues[0]["body"])
        self.melde({})
        self.assertEqual(len(self.server.geschrieben), 2)

    def test_neuer_verlauf_schliesst_ein_offenes_issue_nicht(self):
        self.melde({"wetter": (4, 7)})
        self.melde({"wetter": (0, 1)})   # der frühere Verlauf war nicht zu holen
        self.assertEqual(len(self.server.geschrieben), 1)

    def test_von_hand_geschlossen_bleibt_geschlossen(self):
        self.melde({"wetter": (4, 7)})
        self.server.issues[0]["state"] = "closed"
        self.melde({"wetter": (4.5, 8)})
        self.assertEqual(len(self.server.geschrieben), 1)
        # Der nächste Ausfall wird wieder gemeldet
        self.server.issues[0]["created_at"] = iso(self.jetzt - 24 * STUNDE)
        self.melde({"wetter": (4, 7)})
        self.assertEqual(len(self.server.issues), 2)

    def test_von_hand_geschlossen_gilt_nur_fuer_die_seiten_darin(self):
        a, b = KENNUNGEN[:2]
        self.melde({a: (4, 7), b: (1, 2)})
        self.server.issues[0]["state"] = "closed"
        self.melde({a: (5, 9), b: (2, 4)})
        self.assertEqual(len(self.server.issues), 1)   # b noch zu kurz
        # Von b stand in dem geschlossenen Issue nichts, auch wenn der Ausfall damals schon lief
        self.melde({a: (7, 13), b: (4, 8)})
        self.assertEqual(len(self.server.issues), 2)
        self.assertIn(b, self.server.issues[1]["body"])
        self.server.issues[1]["state"] = "closed"
        self.melde({a: (8, 15), b: (5, 10)})
        self.assertEqual(len(self.server.issues), 2)

    def test_notiz_ueber_dem_text(self):
        a, b = KENNUNGEN[:2]
        self.melde({a: (4, 7)})
        self.server.issues[0]["body"] = "Ist gemeldet.\r\n\r\n" + self.server.issues[0]["body"]
        self.melde({a: (4, 8)})
        self.assertEqual([m for m, _, _ in self.server.geschrieben], ["POST"])
        self.melde({a: (4, 9), b: (4, 7)})
        self.assertEqual([m for m, _, _ in self.server.geschrieben], ["POST", "PATCH"])
        self.assertTrue(self.server.issues[0]["body"].startswith("Ist gemeldet."))
        self.assertIn(b, self.server.issues[0]["body"])
        self.assertEqual(self.server.issues[0]["body"].count(a), 2)   # Text und Adresse des Links: nicht doppelt angehängt
        self.melde({})
        self.assertEqual(self.server.issues[0]["state"], "closed")

    def test_kuechendienst_eilt_nicht(self):
        self.melde({"kuechendienst": (12, 20)})
        self.assertEqual(self.server.issues, [])
        self.melde({"kuechendienst": (25, 30)})
        self.assertEqual(len(self.server.issues), 1)

    def test_ein_issue_fuer_alle_snapshots(self):
        a, b, c = KENNUNGEN[:3]
        self.melde({a: (4, 7), b: (1, 2)})
        self.assertIn(a, self.server.issues[0]["body"])
        self.assertNotIn(b, self.server.issues[0]["body"])
        self.melde({b: (4, 7), c: (4, 7)})
        self.assertEqual(len(self.server.issues), 1)
        self.assertNotIn(a, self.server.issues[0]["body"])
        self.assertIn(b, self.server.issues[0]["body"])
        self.assertIn(c, self.server.issues[0]["body"])
        self.assertEqual(self.server.issues[0]["state"], "open")

    def test_fremde_issues_bleiben_unberuehrt(self):
        self.server.issues = [{"number": 1, "state": "open", "created_at": iso(self.jetzt), "user": {"login": "fremd"},
                               "body": "<!-- ausfall:wetter -->"}]
        self.melde({})
        self.assertEqual(self.server.geschrieben, [])
        self.melde({"wetter": (4, 7)})
        self.assertEqual([m for m, _, _ in self.server.geschrieben], ["POST"])

    def lauf(self, nummer: int, vor: float, ergebnis: str | None, build: str | None = None, zweig: str = "main") -> None:
        """Ein Lauf vor so vielen Stunden; ergebnis None: läuft noch. Ging nur das Rendern schief, ist build „success“."""
        self.server.laeufe.append({"id": nummer, "status": "completed" if ergebnis else "in_progress", "conclusion": ergebnis,
                                   "head_branch": zweig, "created_at": iso(self.jetzt - vor * STUNDE)})
        build = build or ergebnis
        self.server.jobs[nummer] = {"Snapshots rendern": ergebnis if build == "success" else "success",
                                    "build-and-publish": build, "Ausfälle melden": "success" if ergebnis else None}

    def test_lauf_bricht_immer_wieder_ab(self):
        self.lauf(6, 0.5, "success", zweig="arbeit")   # sagt nichts über die veröffentlichten Seiten
        self.lauf(5, 3.2, "failure")
        self.lauf(4, 3.5, "cancelled")                 # zählt nicht
        self.lauf(3, 4, "failure", build="success")    # nur das Rendern scheiterte
        self.lauf(2, 5, "failure")
        self.lauf(1, 6, "success")
        self.assertEqual(self.melde(ergebnis="failure"), (0, ""))
        self.assertEqual(self.server.issues, [])
        self.server.jobs[3]["build-and-publish"] = "failure"
        code, log = self.melde(ergebnis="failure")
        self.assertEqual(code, 0, log)
        self.assertIn("alle Seiten", self.server.issues[0]["title"])
        self.assertIn(f"seit dem Lauf vom {meldung._zeit(self.jetzt - 5 * STUNDE)}\n", self.server.issues[0]["body"])
        self.melde({})
        self.assertEqual(self.server.issues[0]["state"], "closed")
        # Das Issue eines früheren Ausfalls verhindert die nächste Meldung nicht
        self.server.issues[0]["created_at"] = iso(self.jetzt - 7 * STUNDE)
        self.melde(ergebnis="failure")
        self.assertEqual(len(self.server.issues), 2)

    def test_veroeffentlichung_scheitert_tagelang(self):
        # Alle halben Stunden ein Lauf; nach dem sechsten kam das Issue. GitHub nennt höchstens 100 Läufe auf einmal: Beim
        # dritten Fall ist der Beginn des Ausfalls nicht mehr dabei.
        for laeufe in (6, 90, 120):
            for zustand in ("open", "closed"):
                with self.subTest(laeufe=laeufe, zustand=zustand):
                    self.server.issues, self.server.geschrieben, self.server.laeufe = [], [], []
                    self.lauf(0, laeufe / 2 + 0.5, "success")
                    for i in range(laeufe, 0, -1):
                        self.lauf(i, i / 2, "failure")
                        if i == laeufe - 5:
                            self.melde(ergebnis="failure")
                            self.server.issues[0].update(state=zustand, created_at=iso(self.jetzt - i / 2 * STUNDE))
                    text = self.server.issues[0]["body"]
                    self.assertIn(f"seit dem Lauf vom {meldung._zeit(self.jetzt - laeufe / 2 * STUNDE)}\n", text)
                    self.assertEqual(self.melde(ergebnis="failure"), (0, ""))
                    self.assertEqual(len(self.server.geschrieben), 1)
                    self.assertEqual(self.server.issues[0]["body"], text)
            # Ließ sich das Issue nie anlegen, kommt es auch jetzt noch
            self.server.issues = []
            self.melde(ergebnis="failure")
            self.assertIn(meldung._zeit(self.jetzt - min(laeufe, 100) / 2 * STUNDE), self.server.issues[0]["body"])

    def test_abgebrochener_lauf_schliesst_kein_anderes_issue(self):
        self.melde({"wetter": (4, 7)})
        self.melde(ergebnis="failure")
        self.assertEqual(self.server.issues[0]["state"], "open")

    def gesichert_vor(self, tage: float) -> None:
        self.server.gesichert = f"{self.jetzt - timedelta(days=tage):%Y-%m-%dT%H:%M:%SZ}"

    def test_wetterarchiv_wird_nicht_mehr_gesichert(self):
        self.gesichert_vor(6.9)
        self.assertEqual(self.melde({})[0], 0)
        self.assertEqual(self.server.geschrieben, [])
        self.gesichert_vor(7.1)
        code, log = self.melde({})
        self.assertEqual(code, 0, log)
        self.assertIn("Wetter-Archiv", self.server.issues[0]["title"])
        self.assertIn("/snapshots/wetter/archiv.json", self.server.issues[0]["body"])
        self.gesichert_vor(8)
        self.melde({})
        self.assertEqual(len(self.server.issues), 1)
        # Bricht ein Lauf ab, sagt das darüber nichts; ist wieder gesichert, schließt es sich
        self.melde(ergebnis="failure")
        self.assertEqual(self.server.issues[0]["state"], "open")
        self.gesichert_vor(0.1)
        self.melde({})
        self.assertEqual(self.server.issues[0]["state"], "closed")

    def test_name_des_ordners(self):
        self.assertIn(f"\nORDNER={bereiche.ARCHIV}\n", (WORKFLOWS / "wetterarchiv_schritt.sh").read_text(encoding="utf-8"))
        self.assertTrue((WORKFLOWS.parent.parent / bereiche.ARCHIV).is_dir())

    def test_wiederholt_wird_alles_ausser_dem_anlegen(self):
        # Ein zweites Anlegen wäre ein zweites Issue samt Mail
        zugang = github.GitHub(f"{self.adresse}/api", "Konto/snapshots", "token")
        for stoerung, aufruf, erwartet in (
                (502, zugang.issues, ["GET"] * 3), (429, zugang.issues, ["GET"] * 3), (403, zugang.issues, ["GET"]),
                (502, lambda: zugang.aendern(1, "x"), ["PATCH"] * 3), (502, lambda: zugang.anlegen("x", "x", "x"), ["POST"])):
            with self.subTest(stoerung=stoerung, erwartet=erwartet), mock.patch.object(github.time, "sleep"):
                self.server.stoerung, self.server.anfragen = stoerung, []
                with self.assertRaises(urllib.error.HTTPError):
                    aufruf()
                self.assertEqual(self.server.anfragen, erwartet)

    def test_stoerung_ist_sichtbar_und_verraet_nichts(self):
        self.server.stoerung = 403
        code, log = self.melde({})
        self.assertEqual(code, 1)
        self.assertEqual(log.strip(), "::error::Ausfälle: „melden“ gescheitert (HTTP 403).")
        # Schritt 11b gescheitert: keine Ausgabe
        self.server.stoerung = None
        self.assertEqual(self.starte("melden", ERGEBNIS="success", AUSFAELLE="", ZUSTAENDIG="x", GH_TOKEN="token",
                                     GITHUB_API_URL=f"{self.adresse}/api", GITHUB_SERVER_URL="x",
                                     GITHUB_REPOSITORY="Konto/snapshots")[0], 1)


class Aufbau(unittest.TestCase):
    """Ein Modul je Aufgabe; Abhängigkeiten nur in eine Richtung (siehe ausfall/__init__.py)."""

    PAKET = WORKFLOWS / "ausfall"
    ERLAUBT = {
        "bereiche": set(),
        "github": set(),
        "frische": {"bereiche"},
        "verlauf": {"bereiche"},
        "meldung": {"bereiche", "github", "verlauf"},
        "ablauf": {"bereiche", "github", "frische", "verlauf", "meldung"},
    }

    def test_module_und_abhaengigkeiten(self):
        self.assertEqual({p.stem for p in self.PAKET.glob("*.py")} - {"__init__"}, set(self.ERLAUBT))
        for name, erlaubt in self.ERLAUBT.items():
            benutzt = set()
            for knoten in ast.walk(ast.parse((self.PAKET / f"{name}.py").read_text(encoding="utf-8"))):
                if isinstance(knoten, ast.ImportFrom) and knoten.level == 1:
                    benutzt.update([knoten.module] if knoten.module else [alias.name for alias in knoten.names])
            self.assertLessEqual(benutzt, erlaubt, name)


if __name__ == "__main__":
    unittest.main()
