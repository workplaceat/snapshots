#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für .github/workflows/safe_fetch.sh (aktualisiert Bild und Seite eines Snapshots).

Das Skript läuft gegen einen lokalen HTTP-Server, der die "veröffentlichte Seite" (BASE) spielt. Das auf
dem Runner selbst gerenderte Bild (4. Argument) ist eine lokale Datei. Benötigt bash, curl und file
(auf ubuntu-latest vorhanden).

Ausführen (aus dem Repo-Wurzelverzeichnis):
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import functools
import http.server
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # die Hilfsmodule liegen neben den Tests
from hilfen import PNG_ENDE, SAFE_FETCH, freier_geschlossener_port, png_einfarbig as png

ID = "470-842-351"
TS = "20261202120000"

# Erwartete index.html – muss byte-identisch bleiben (Aussehen auf dem TV, siehe CLAUDE.md).
# Das "100%%" ist Absicht (CLAUDE.md).
ERWARTETE_INDEX = (
    '<!doctype html><html lang="de"><head>\n'
    '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
    f'<title>Snapshot {ID}</title>\n'
    '<meta http-equiv="refresh" content="1800">\n'
    '<style>html,body{height:100%%;margin:0;background:#111;color:#eee;font-family:Arial,Helvetica,sans-serif}'
    'img{width:100%%;height:100%%;object-fit:contain;background:#000}</style>\n'
    '</head><body>\n'
    f'  <img src="image.png?v={TS}" alt="Snapshot {ID}">\n'
    '</body></html>\n'
)


ALTES_BILD = png(100, 100, 10)    # "veröffentlicht"
LOKALES_BILD = png(130, 130, 90)  # auf dem Runner selbst gerendert
ZU_KLEIN = png(10, 10, 50)        # gültiges PNG unter 20 KB


class _Handler(http.server.SimpleHTTPRequestHandler):
    abrufe: list[str] = []  # alle angefragten Pfade
    testende = threading.Event()   # gibt hängende Antworten wieder frei

    def do_GET(self):  # noqa: N802
        _Handler.abrufe.append(self.path)
        if self.path.startswith("/haengt/"):
            # Die Antwort beginnt und kommt dann nicht weiter
            self.send_response(200)
            self.send_header("Content-Length", str(len(ALTES_BILD)))
            self.end_headers()
            self.wfile.write(ALTES_BILD[:100])
            self.wfile.flush()
            _Handler.testende.wait(60)
            return
        if self.path.startswith("/fehler500/"):
            self.send_error(500)
            return
        erster_abruf = _Handler.abrufe.count(self.path) == 1
        if self.path.startswith("/halb/") or (self.path.startswith("/ersthalb/") and erster_abruf):
            # Die Übertragung bricht mittendrin ab: Status 200 und die volle Länge im Kopf, dann nur das halbe
            # Bild. Unter /halb/ jedes Mal, unter /ersthalb/ nur beim ersten Abruf.
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(ALTES_BILD)))
            self.end_headers()
            self.wfile.write(ALTES_BILD[:len(ALTES_BILD) // 2])
            return
        if self.path.startswith("/ersthalb/"):
            self.path = "/seite/" + self.path.split("/", 2)[2]
        super().do_GET()

    def log_message(self, *args):  # Testausgabe ruhig halten
        pass


@unittest.skipUnless(all(shutil.which(p) for p in ("bash", "curl", "file")), "bash, curl und file benötigt")
class SafeFetch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._srv_dir = tempfile.TemporaryDirectory()
        wurzel = Path(cls._srv_dir.name)
        (wurzel / "seite" / ID).mkdir(parents=True)
        (wurzel / "seite" / ID / "image.png").write_bytes(ALTES_BILD)
        (wurzel / "leer").mkdir()
        # Status 200, aber statt des Bildes kommt eine Webseite
        (wurzel / "webseite" / ID).mkdir(parents=True)
        (wurzel / "webseite" / ID / "image.png").write_bytes(b"<!doctype html><title>Wartung</title>" * 1000)
        handler = functools.partial(_Handler, directory=str(wurzel))
        cls._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls._server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls._server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        _Handler.testende.set()
        cls._server.shutdown()
        cls._server.server_close()
        cls._srv_dir.cleanup()

    def lauf(self, base: str, lokal: str | None = None, skript: Path = SAFE_FETCH) -> tuple[int, str, Path]:
        """
        Führt safe_fetch.sh aus; liefert (Exit-Code, Ausgabe, Ausgabeverzeichnis).
        lokal: Pfad des selbst gerenderten Bildes (4. Argument); None = Aufruf mit nur 3 Argumenten.
        """
        arbeit = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, arbeit, True)
        _Handler.abrufe.clear()
        p = subprocess.run(
            ["bash", str(skript), ID, base, TS] + ([lokal] if lokal is not None else []),
            cwd=arbeit, capture_output=True, text=True, timeout=120,
        )
        ausgabe = p.stdout + p.stderr
        # Es gibt keinen Screenshot-Dienst mehr: Weder Meldung noch Abruf darf auf ihn verweisen.
        self.assertNotIn("Dienst", ausgabe)
        self.assertTrue(all(pfad.endswith(f"/{ID}/image.png") for pfad in _Handler.abrufe), _Handler.abrufe)
        return p.returncode, ausgabe, arbeit / "public" / ID

    def bild(self, outdir: Path) -> bytes:
        return (outdir / "image.png").read_bytes()

    def nur_bild_und_seite(self, outdir: Path):
        # Im Ausgabeordner liegen nur Bild und Seite (keine Zwischendateien, die mit veröffentlicht würden)
        self.assertEqual(sorted(p.name for p in outdir.iterdir()), ["image.png", "index.html"])

    def lokale_datei(self, inhalt: bytes, name: str = "gerendert.png") -> str:
        """Legt eine Datei an, wie sie erstelle_snapshot.py hinterlässt; liefert ihren Pfad."""
        ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, ordner, True)
        datei = ordner / name
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_bytes(inhalt)
        return str(datei)

    def fehlende_datei(self) -> str:
        return str(Path(tempfile.gettempdir()) / "gibt-es-nicht" / "bild.png")

    # ---- das selbst gerenderte Bild ----

    def test_selbst_gerendertes_bild_wird_uebernommen(self):
        lokal = self.lokale_datei(LOKALES_BILD)
        code, log, out = self.lauf(f"{self.url}/seite", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertIn("Snapshot 470-842-351: selbst gerendertes Bild übernommen.", log)
        self.assertNotIn("::", log)
        # Die Quelldatei bleibt liegen (wird kopiert, nicht verschoben)
        self.assertEqual(Path(lokal).read_bytes(), LOKALES_BILD)
        self.nur_bild_und_seite(out)

    def test_ohne_eigenes_bild_bleibt_das_alte(self):
        # Das gescheiterte Rendern hat erstelle_snapshot.py schon gemeldet: hier keine zweite Warnung
        for fall, lokal in (("Datei fehlt", self.fehlende_datei()), ("leeres Argument", ""),
                            ("Argument fehlt", None)):
            with self.subTest(fall=fall):
                code, log, out = self.lauf(f"{self.url}/seite", lokal)
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), ALTES_BILD)
                self.assertIn("Snapshot 470-842-351: kein selbst gerendertes Bild vorhanden – vorheriges Bild bleibt.",
                              log)
                self.assertNotIn("::", log)
                self.nur_bild_und_seite(out)

    def test_ungueltiges_eigenes_bild_wird_nicht_uebernommen(self):
        for fall, inhalt in (("zu klein", ZU_KLEIN), ("kein PNG", b"<html>Fehlerseite</html>" * 2000)):
            with self.subTest(fall=fall):
                code, log, out = self.lauf(f"{self.url}/seite", self.lokale_datei(inhalt))
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), ALTES_BILD)
                self.assertIn("::warning::Snapshot 470-842-351: selbst gerendertes Bild ungültig (", log)
                self.assertIn(f", {len(inhalt)} Bytes) – vorheriges Bild bleibt.", log)
                self.nur_bild_und_seite(out)

    def test_abgeschnittenes_eigenes_bild_wird_nicht_uebernommen(self):
        # Bricht die Übergabe der Bilder aus dem Job „rendern“ mittendrin ab, liegt ein Teil der Datei da:
        # Dateityp und Größe stimmen, auf dem TV stünde aber ein halbes Bild.
        self.assertTrue(LOKALES_BILD.endswith(PNG_ENDE))
        faelle = {
            "ein Byte fehlt": LOKALES_BILD[:-1],
            "Schlussabschnitt fehlt": LOKALES_BILD[:-len(PNG_ENDE)],
            "halbe Datei": LOKALES_BILD[:len(LOKALES_BILD) // 2],
            "Anhang hinter dem Ende": LOKALES_BILD + b"\x00" * 16,
        }
        for fall, inhalt in faelle.items():
            with self.subTest(fall=fall):
                self.assertGreaterEqual(len(inhalt), 20000,
                                        "der Fall soll an der Vollständigkeit scheitern, nicht an der Größe")
                code, log, out = self.lauf(f"{self.url}/seite", self.lokale_datei(inhalt))
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), ALTES_BILD)
                self.assertIn(f"::warning::Snapshot 470-842-351: selbst gerendertes Bild unvollständig "
                              f"(image/png, {len(inhalt)} Bytes) – vorheriges Bild bleibt.", log)
                self.nur_bild_und_seite(out)

    def test_pfad_mit_leerzeichen(self):
        lokal = self.lokale_datei(LOKALES_BILD, name="ordner mit leerzeichen/mein bild.png")
        code, _, out = self.lauf(f"{self.url}/seite", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)

    # ---- die Seite für den TV ----

    def test_index_html_byte_identisch(self):
        for fall, lokal in (("eigenes Bild", self.lokale_datei(LOKALES_BILD)), ("ohne eigenes Bild", None)):
            with self.subTest(fall=fall):
                code, _, out = self.lauf(f"{self.url}/seite", lokal)
                self.assertEqual(code, 0)
                self.assertEqual((out / "index.html").read_bytes(), ERWARTETE_INDEX.encode("utf-8"))
                self.nur_bild_und_seite(out)

    # ---- Erstlauf: Platzhalter nur, wenn sicher noch nichts veröffentlicht ist (404) ----

    def test_erstlauf_platzhalter(self):
        code, log, out = self.lauf(f"{self.url}/leer", self.fehlende_datei())
        self.assertEqual(code, 0)
        self.assertTrue(self.bild(out).startswith(b"\x89PNG"))
        self.assertLess(len(self.bild(out)), 100)
        self.assertIn("::warning::Snapshot 470-842-351: noch kein Bild veröffentlicht – Platzhalterbild wird verwendet.",
                      log)

    def test_erstlauf_mit_eigenem_bild(self):
        code, log, out = self.lauf(f"{self.url}/leer", self.lokale_datei(LOKALES_BILD))
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertNotIn("Platzhalterbild", log)

    def test_erstlauf_mit_abgeschnittenem_eigenem_bild_gibt_den_platzhalter(self):
        code, log, out = self.lauf(f"{self.url}/leer", self.lokale_datei(LOKALES_BILD[:-1]))
        self.assertEqual(code, 0)
        self.assertLess(len(self.bild(out)), 100)
        self.assertIn("selbst gerendertes Bild unvollständig", log)
        self.assertIn("Platzhalterbild", log)

    # ---- kein Platzhalter, wenn unklar ist, ob ein Bild veröffentlicht ist ----

    def test_seite_nicht_erreichbar_ohne_eigenes_bild_bricht_ab(self):
        # Sonst ersetzte das Platzhalterbild das veröffentlichte Bild dauerhaft
        for fall, base in (("nicht erreichbar", f"http://127.0.0.1:{freier_geschlossener_port()}"),
                           ("Status 500", f"{self.url}/fehler500"),
                           ("Webseite statt Bild", f"{self.url}/webseite")):
            with self.subTest(fall=fall):
                code, log, out = self.lauf(base, self.fehlende_datei())
                self.assertNotEqual(code, 0)
                self.assertIn("::error::Snapshot 470-842-351: weder neues noch veröffentlichtes Bild verfügbar", log)
                self.assertFalse((out / "image.png").exists())

    def test_eigenes_bild_rettet_lauf_wenn_seite_nicht_erreichbar(self):
        for base in (f"http://127.0.0.1:{freier_geschlossener_port()}", f"{self.url}/webseite"):
            with self.subTest(base=base):
                code, log, out = self.lauf(base, self.lokale_datei(LOKALES_BILD))
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), LOKALES_BILD)
                self.assertNotIn("::error::", log)
                self.nur_bild_und_seite(out)

    def test_haengende_uebertragung_endet_am_zeitlimit(self):
        # Ohne Zeitlimit hinge der Lauf hier bis zum Limit des Jobs. Hier 1 s statt 30.
        text = SAFE_FETCH.read_text(encoding="utf-8")
        self.assertEqual(text.count("--max-time 30"), 1)
        skript = Path(self.lokale_datei(text.replace("--max-time 30", "--max-time 1").encode("utf-8"), "safe_fetch.sh"))
        code, log, out = self.lauf(f"{self.url}/haengt", self.fehlende_datei(), skript)
        self.assertNotEqual(code, 0)
        self.assertIn("::error::Snapshot 470-842-351: weder neues noch veröffentlichtes Bild verfügbar", log)
        self.assertFalse((out / "image.png").exists())

    # ---- das veröffentlichte Bild kommt nur zum Teil an ----

    def veroeffentlicht_abrufe(self) -> int:
        return sum(1 for pfad in _Handler.abrufe if pfad.endswith(f"/{ID}/image.png"))

    def test_veroeffentlichtes_bild_kommt_erst_beim_zweiten_versuch_ganz_an(self):
        # Bricht die Übertragung ab, meldet curl trotzdem den Status 200. Die halbe Datei darf nicht als
        # „vorheriges Bild“ wieder veröffentlicht werden: Der zweite Versuch holt das ganze Bild.
        code, log, out = self.lauf(f"{self.url}/ersthalb", self.fehlende_datei())
        self.assertEqual(code, 0, log)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertEqual(self.veroeffentlicht_abrufe(), 2)
        self.assertIn("vorheriges Bild bleibt", log)

    def test_veroeffentlichtes_bild_kommt_nie_ganz_an_und_nichts_neues_bricht_ab(self):
        # Wie bei einer nicht erreichbaren Seite: lieber kein Deploy als ein halbes Bild auf dem TV
        code, log, out = self.lauf(f"{self.url}/halb", self.fehlende_datei())
        self.assertNotEqual(code, 0)
        self.assertIn("::error::Snapshot 470-842-351: weder neues noch veröffentlichtes Bild verfügbar", log)
        self.assertFalse((out / "image.png").exists())
        self.assertEqual(self.veroeffentlicht_abrufe(), 2)

    def test_veroeffentlichtes_bild_kommt_nie_ganz_an_aber_es_gibt_ein_eigenes(self):
        code, log, out = self.lauf(f"{self.url}/halb", self.lokale_datei(LOKALES_BILD))
        self.assertEqual(code, 0, log)
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertNotIn("::error::", log)
        self.nur_bild_und_seite(out)


if __name__ == "__main__":
    unittest.main()
