#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für .github/workflows/safe_fetch.sh (aktualisiert Bild und Seite eines Snapshots).

Das Skript läuft gegen einen lokalen HTTP-Server, der sowohl die "veröffentlichte Seite" (BASE)
als auch die Snapshot-Quelle (den Screenshot-Dienst) spielt. Das auf dem Runner selbst gerenderte
Bild (5. Argument) ist eine lokale Datei. Benötigt bash, curl, file und cmp (auf ubuntu-latest vorhanden).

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


ALTES_BILD = png(100, 100, 10)   # "veröffentlicht"
NEUES_BILD = png(120, 120, 200)  # "Quelle" (Screenshot-Dienst)
ZU_KLEIN = png(10, 10, 50)       # gültiges PNG unter 20 KB
LOKALES_BILD = png(130, 130, 90)  # auf dem Runner selbst gerendert


class _Handler(http.server.SimpleHTTPRequestHandler):
    abrufe: list[str] = []  # alle angefragten Pfade (um zu prüfen, ob der Dienst kontaktiert wurde)

    def do_GET(self):  # noqa: N802
        _Handler.abrufe.append(self.path)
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
        if self.path.startswith("/ohne-laenge/"):
            # Die Antwort nennt keine Länge, und die Verbindung endet nach dem halben Bild: Für curl ist das
            # eine vollständige Antwort (Exit-Code 0).
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.end_headers()
            self.wfile.write(NEUES_BILD[:len(NEUES_BILD) // 2])
            return
        super().do_GET()

    def log_message(self, *args):  # Testausgabe ruhig halten
        pass


@unittest.skipUnless(all(shutil.which(p) for p in ("bash", "curl", "file", "cmp")), "bash, curl, file und cmp benötigt")
class SafeFetch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._srv_dir = tempfile.TemporaryDirectory()
        wurzel = Path(cls._srv_dir.name)
        (wurzel / "seite" / ID).mkdir(parents=True)
        (wurzel / "seite" / ID / "image.png").write_bytes(ALTES_BILD)
        (wurzel / "leer").mkdir()
        (wurzel / "quelle").mkdir()
        (wurzel / "quelle" / "GEHEIM-neu.png").write_bytes(NEUES_BILD)
        (wurzel / "quelle" / "GEHEIM-klein.png").write_bytes(ZU_KLEIN)
        (wurzel / "quelle" / "GEHEIM-gleich.png").write_bytes(LOKALES_BILD)   # Dienst liefert dasselbe Bild
        (wurzel / "quelle" / "GEHEIM-halb.png").write_bytes(NEUES_BILD[:len(NEUES_BILD) // 2])
        (wurzel / "quelle" / "GEHEIM-ohne-ende.png").write_bytes(NEUES_BILD[:-len(PNG_ENDE)])
        handler = functools.partial(_Handler, directory=str(wurzel))
        cls._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls._server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls._server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls._server.shutdown()
        cls._server.server_close()
        cls._srv_dir.cleanup()

    def lauf(self, base: str, remote: str, lokal: str | None = None) -> tuple[int, str, Path]:
        """
        Führt safe_fetch.sh aus; liefert (Exit-Code, Ausgabe, Ausgabeverzeichnis).
        lokal: Pfad des selbst gerenderten Bildes (5. Argument); None = Aufruf wie früher mit 4 Argumenten.
        """
        arbeit = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, arbeit, True)
        _Handler.abrufe.clear()
        p = subprocess.run(
            ["bash", str(SAFE_FETCH), ID, remote, base, TS] + ([lokal] if lokal is not None else []),
            cwd=arbeit, capture_output=True, text=True, timeout=120,
        )
        ausgabe = p.stdout + p.stderr
        self.assertNotIn("GEHEIM", ausgabe, "Teile der Quell-URL im Log")
        return p.returncode, ausgabe, arbeit / "public" / ID

    def bild(self, outdir: Path) -> bytes:
        return (outdir / "image.png").read_bytes()

    def lokale_datei(self, inhalt: bytes, name: str = "gerendert.png") -> str:
        """Legt eine Datei an, wie sie erstelle_snapshot.py hinterlässt; liefert ihren Pfad."""
        ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, ordner, True)
        datei = ordner / name
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_bytes(inhalt)
        return str(datei)

    def dienst_abrufe(self) -> int:
        return sum(1 for pfad in _Handler.abrufe
                   if pfad.startswith(("/quelle/", "/fehler500/quelle/", "/ohne-laenge/quelle/")))

    def dienst_kontaktiert(self) -> bool:
        return self.dienst_abrufe() > 0

    # ---- bisheriges Verhalten ----

    def test_neues_bild_ersetzt_altes(self):
        code, _, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png")
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), NEUES_BILD)

    def test_quelle_fehlt_altes_bild_bleibt(self):
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-fehlt.png")
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertIn("::warning::", log)

    def test_zu_kleines_bild_altes_bleibt(self):
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-klein.png")
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertIn(f"::warning::Snapshot 470-842-351: ungültiges Bild erhalten (image/png, {len(ZU_KLEIN)} Bytes) "
                      "– vorheriges Bild bleibt.", log)

    def test_erstlauf_platzhalter(self):
        # Noch nichts veröffentlicht (404) und Quelle fehlt → schwarzes Platzhalterbild
        code, log, out = self.lauf(f"{self.url}/leer", f"{self.url}/quelle/GEHEIM-fehlt.png")
        self.assertEqual(code, 0)
        self.assertTrue(self.bild(out).startswith(b"\x89PNG"))
        self.assertLess(len(self.bild(out)), 100)
        self.assertIn("Platzhalterbild", log)

    def test_index_html_byte_identisch(self):
        code, _, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png")
        self.assertEqual(code, 0)
        self.assertEqual((out / "index.html").read_bytes(), ERWARTETE_INDEX.encode("utf-8"))

    # ---- neu: kein Platzhalter, wenn unklar ist, ob ein Bild veröffentlicht ist ----

    def test_seite_nicht_erreichbar_und_quelle_fehlt_bricht_ab(self):
        # Früher: Platzhalterbild ersetzte das veröffentlichte Bild dauerhaft
        base = f"http://127.0.0.1:{freier_geschlossener_port()}"
        code, log, out = self.lauf(base, f"{self.url}/quelle/GEHEIM-fehlt.png")
        self.assertNotEqual(code, 0)
        self.assertIn("::error::", log)
        self.assertFalse((out / "image.png").exists())

    def test_seite_meldet_500_und_quelle_fehlt_bricht_ab(self):
        code, log, out = self.lauf(f"{self.url}/fehler500", f"{self.url}/quelle/GEHEIM-fehlt.png")
        self.assertNotEqual(code, 0)
        self.assertIn("::error::", log)
        self.assertFalse((out / "image.png").exists())

    def test_seite_nicht_erreichbar_aber_quelle_ok(self):
        base = f"http://127.0.0.1:{freier_geschlossener_port()}"
        code, _, out = self.lauf(base, f"{self.url}/quelle/GEHEIM-neu.png")
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), NEUES_BILD)

    # ---- selbst gerendertes Bild (5. Argument), Screenshot-Dienst nur noch als Ersatz ----

    def test_selbst_gerendertes_bild_hat_vorrang(self):
        lokal = self.lokale_datei(LOKALES_BILD)
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
        self.assertEqual(code, 0)
        # Veröffentlicht wird das eigene Bild, nie das des Dienstes – auch wenn der ein anderes liefert
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertIn("selbst gerendertes Bild übernommen", log)
        # Die Quelldatei bleibt liegen (wird kopiert, nicht verschoben)
        self.assertEqual(Path(lokal).read_bytes(), LOKALES_BILD)

    # ---- Probezeit: Bild des Dienstes nur zum Vergleich ----

    def test_vergleich_identisch(self):
        lokal = self.lokale_datei(LOKALES_BILD)
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-gleich.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertIn("Snapshot 470-842-351: Vergleich mit dem Screenshot-Dienst: identisch.", log)
        self.assertNotIn("::warning::", log)
        self.assertNotIn("::notice::", log)
        self.assertEqual(self.dienst_abrufe(), 1, "genau ein Abruf des Dienstes je Lauf")
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_vergleich_abweichend_wird_gemeldet_aber_nie_veroeffentlicht(self):
        lokal = self.lokale_datei(LOKALES_BILD)
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertIn(
            f"::warning::Snapshot 470-842-351: Vergleich mit dem Screenshot-Dienst: abweichend "
            f"(selbst {len(LOKALES_BILD)} Bytes, Dienst {len(NEUES_BILD)} Bytes).", log)
        self.assertEqual(self.dienst_abrufe(), 1)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_vergleich_dienst_nicht_erreichbar(self):
        # Der Vergleich darf nichts kaputt machen und den Dienst nicht mehrfach abrufen (Kontingent)
        lokal = self.lokale_datei(LOKALES_BILD)
        for adresse in (f"{self.url}/fehler500/quelle/GEHEIM.png",
                        f"http://127.0.0.1:{freier_geschlossener_port()}/quelle/GEHEIM.png"):
            with self.subTest(adresse=adresse.split("/")[3]):
                code, log, out = self.lauf(f"{self.url}/seite", adresse, lokal)
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), LOKALES_BILD)
                self.assertIn("::notice::Snapshot 470-842-351: Vergleich mit dem Screenshot-Dienst nicht möglich "
                              "(Dienst nicht erreichbar).", log)
                self.assertNotIn("::warning::", log)
                self.assertLessEqual(self.dienst_abrufe(), 1)
                self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_vergleich_dienst_liefert_ungueltiges_bild(self):
        lokal = self.lokale_datei(LOKALES_BILD)
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-klein.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertIn("::notice::Snapshot 470-842-351: Vergleich mit dem Screenshot-Dienst nicht möglich "
                      "(ungültiges Bild erhalten).", log)
        self.assertNotIn("::warning::", log)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def abgeschnitten_vom_dienst(self) -> dict[str, tuple[str, int]]:
        """
        Der Dienst liefert nur einen Teil des Bildes, ohne dass curl es bemerkt: Fall → (Adresse, Bytes).
        Nennt eine Antwort ihre Länge und bricht dann ab, scheitert schon curl (Dienst „nicht erreichbar“).
        """
        self.assertTrue(NEUES_BILD.endswith(PNG_ENDE))
        faelle = {
            "halbe Datei": (f"{self.url}/quelle/GEHEIM-halb.png", len(NEUES_BILD) // 2),
            "Schlussabschnitt fehlt": (f"{self.url}/quelle/GEHEIM-ohne-ende.png", len(NEUES_BILD) - len(PNG_ENDE)),
            "keine Länge, Ende nach der Hälfte": (f"{self.url}/ohne-laenge/quelle/GEHEIM.png", len(NEUES_BILD) // 2),
        }
        for _adresse, laenge in faelle.values():
            self.assertGreaterEqual(laenge, 20000,
                                    "der Fall soll an der Vollständigkeit scheitern, nicht an der Größe")
        return faelle

    def test_vergleich_dienst_liefert_abgeschnittenes_bild(self):
        # Ein halbes Bild vom Dienst ist kein Befund über das eigene Bild: „nicht möglich“ statt „abweichend“
        lokal = self.lokale_datei(LOKALES_BILD)
        for fall, (adresse, _laenge) in self.abgeschnitten_vom_dienst().items():
            with self.subTest(fall=fall):
                code, log, out = self.lauf(f"{self.url}/seite", adresse, lokal)
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), LOKALES_BILD)
                self.assertIn("::notice::Snapshot 470-842-351: Vergleich mit dem Screenshot-Dienst nicht möglich "
                              "(unvollständiges Bild erhalten).", log)
                self.assertNotIn("::warning::", log)
                self.assertEqual(self.dienst_abrufe(), 1)
                self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_kein_vergleich_ohne_eigenes_bild(self):
        # Verglichen wird nur ein übernommenes eigenes Bild. Kommt das Bild vom Dienst (Ersatz), gibt es nichts
        # zu vergleichen: kein zweiter Abruf (Kontingent) und keine Meldung, die ein eigenes Bild vortäuscht.
        faelle = {
            "Aufruf wie früher": None,
            "leeres Argument": "",
            "Datei fehlt": str(Path(tempfile.gettempdir()) / "gibt-es-nicht" / "bild.png"),
            "Bild zu klein": self.lokale_datei(ZU_KLEIN),
        }
        for fall, lokal in faelle.items():
            with self.subTest(fall=fall):
                code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), NEUES_BILD)
                self.assertNotIn("Vergleich", log)
                self.assertEqual(self.dienst_abrufe(), 1, "als Ersatz wird der Dienst genau einmal abgerufen")

    def test_selbst_gerendertes_bild_fehlt_dienst_als_ersatz(self):
        lokal = str(Path(tempfile.gettempdir()) / "gibt-es-nicht" / "bild.png")
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), NEUES_BILD)
        self.assertTrue(self.dienst_kontaktiert())
        self.assertIn("Ersatz über den Screenshot-Dienst", log)
        # Keine zweite Warnung: Das gescheiterte Rendern hat erstelle_snapshot.py schon gemeldet
        self.assertNotIn("::warning::", log)

    def test_selbst_gerendertes_bild_zu_klein_dienst_als_ersatz(self):
        lokal = self.lokale_datei(ZU_KLEIN)
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), NEUES_BILD)
        self.assertIn("::warning::Snapshot 470-842-351: selbst gerendertes Bild ungültig", log)

    def test_selbst_gerendertes_bild_kein_png_dienst_als_ersatz(self):
        lokal = self.lokale_datei(b"<html>Fehlerseite</html>" * 2000)
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), NEUES_BILD)
        self.assertIn("::warning::Snapshot 470-842-351: selbst gerendertes Bild ungültig", log)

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
                code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png",
                                           self.lokale_datei(inhalt))
                self.assertEqual(code, 0)
                self.assertEqual(self.bild(out), NEUES_BILD)
                self.assertIn(f"::warning::Snapshot 470-842-351: selbst gerendertes Bild unvollständig "
                              f"(image/png, {len(inhalt)} Bytes) – Ersatz über den Screenshot-Dienst.", log)
                self.assertNotIn("Vergleich", log)
                self.assertEqual(self.dienst_abrufe(), 1)
                self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_abgeschnittenes_eigenes_bild_ohne_dienst_altes_bild_bleibt(self):
        lokal = self.lokale_datei(LOKALES_BILD[:-1])
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-fehlt.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertIn("selbst gerendertes Bild unvollständig", log)
        self.assertIn("vorheriges Bild bleibt", log)

    def test_abgeschnittenes_bild_vom_dienst_wird_nicht_uebernommen(self):
        # Auch der Ersatzweg darf kein halbes Bild veröffentlichen: Dateityp und Größe stimmen, das Ende fehlt.
        for fall, (adresse, laenge) in self.abgeschnitten_vom_dienst().items():
            for eigenes in (None, self.lokale_datei(LOKALES_BILD[:-1])):
                with self.subTest(fall=fall, eigenes_bild="ohne" if eigenes is None else "abgeschnitten"):
                    code, log, out = self.lauf(f"{self.url}/seite", adresse, eigenes)
                    self.assertEqual(code, 0)
                    self.assertEqual(self.bild(out), ALTES_BILD)
                    self.assertIn(f"::warning::Snapshot 470-842-351: unvollständiges Bild erhalten "
                                  f"(image/png, {laenge} Bytes) – vorheriges Bild bleibt.", log)
                    self.assertNotIn("Vergleich", log)
                    self.assertEqual(self.dienst_abrufe(), 1)
                    self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_abgeschnittenes_bild_vom_dienst_beim_erstlauf_gibt_den_platzhalter(self):
        adresse, _laenge = self.abgeschnitten_vom_dienst()["halbe Datei"]
        code, log, out = self.lauf(f"{self.url}/leer", adresse)
        self.assertEqual(code, 0)
        self.assertLess(len(self.bild(out)), 100)
        self.assertIn("unvollständiges Bild erhalten", log)
        self.assertIn("Platzhalterbild", log)

    # ---- das veröffentlichte Bild kommt nur zum Teil an ----

    def veroeffentlicht_abrufe(self) -> int:
        return sum(1 for pfad in _Handler.abrufe if pfad.endswith(f"/{ID}/image.png"))

    def test_veroeffentlichtes_bild_kommt_erst_beim_zweiten_versuch_ganz_an(self):
        # Bricht die Übertragung ab, meldet curl trotzdem den Status 200. Die halbe Datei darf nicht als
        # „vorheriges Bild“ wieder veröffentlicht werden: Der zweite Versuch holt das ganze Bild.
        code, log, out = self.lauf(f"{self.url}/ersthalb", f"{self.url}/quelle/GEHEIM-fehlt.png")
        self.assertEqual(code, 0, log)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertEqual(self.veroeffentlicht_abrufe(), 2)
        self.assertIn("vorheriges Bild bleibt", log)

    def test_veroeffentlichtes_bild_kommt_nie_ganz_an_und_nichts_neues_bricht_ab(self):
        # Wie bei einer nicht erreichbaren Seite: lieber kein Deploy als ein halbes Bild auf dem TV
        code, log, out = self.lauf(f"{self.url}/halb", f"{self.url}/quelle/GEHEIM-fehlt.png")
        self.assertNotEqual(code, 0)
        self.assertIn("::error::Snapshot 470-842-351: weder neues noch veröffentlichtes Bild verfügbar", log)
        self.assertFalse((out / "image.png").exists())
        self.assertEqual(self.veroeffentlicht_abrufe(), 2)

    def test_veroeffentlichtes_bild_kommt_nie_ganz_an_aber_es_gibt_ein_neues(self):
        lokal = self.lokale_datei(LOKALES_BILD)
        for fall, dienst, eigenes, erwartet in (
                ("eigenes Bild", f"{self.url}/quelle/GEHEIM-fehlt.png", lokal, LOKALES_BILD),
                ("Bild vom Dienst", f"{self.url}/quelle/GEHEIM-neu.png", None, NEUES_BILD)):
            with self.subTest(fall=fall):
                code, log, out = self.lauf(f"{self.url}/halb", dienst, eigenes)
                self.assertEqual(code, 0, log)
                self.assertEqual(self.bild(out), erwartet)
                self.assertNotIn("::error::", log)
                self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_leeres_fuenftes_argument_verhaelt_sich_wie_frueher(self):
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", "")
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), NEUES_BILD)
        self.assertNotIn("Ersatz", log)

    def test_eigenes_bild_und_dienst_scheitern_altes_bild_bleibt(self):
        lokal = self.lokale_datei(ZU_KLEIN)
        code, log, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-fehlt.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertIn("vorheriges Bild bleibt", log)

    def test_eigenes_bild_ohne_dienst(self):
        # Ohne Dienst-Adresse (Secret fehlt oder wurde entfernt): kein Vergleich, kein Aufruf von curl
        lokal = self.lokale_datei(LOKALES_BILD)
        code, log, out = self.lauf(f"{self.url}/seite", "", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)
        self.assertNotIn("::warning::", log)
        self.assertNotIn("::notice::", log)
        self.assertNotIn("Vergleich", log)
        self.assertNotIn("curl:", log)

    def test_ohne_dienst_und_ohne_eigenes_bild_bleibt_das_alte(self):
        lokal = str(Path(tempfile.gettempdir()) / "gibt-es-nicht" / "bild.png")
        code, log, out = self.lauf(f"{self.url}/seite", "", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertIn("::warning::Snapshot 470-842-351: neues Bild konnte nicht geladen werden", log)
        # Ohne Adresse wird curl nicht aufgerufen (sonst stünde dessen Aufrufhilfe im Log)
        self.assertNotIn("curl:", log)

    def test_leere_dienst_adresse_beim_aufruf_wie_frueher(self):
        # Secret des Dienstes fehlt, kein selbst gerendertes Bild übergeben
        code, log, out = self.lauf(f"{self.url}/seite", "")
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), ALTES_BILD)
        self.assertIn("::warning::Snapshot 470-842-351: neues Bild konnte nicht geladen werden", log)
        self.assertNotIn("curl:", log)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])

    def test_eigenes_bild_rettet_lauf_wenn_seite_nicht_erreichbar(self):
        base = f"http://127.0.0.1:{freier_geschlossener_port()}"
        lokal = self.lokale_datei(LOKALES_BILD)
        code, _, out = self.lauf(base, f"{self.url}/quelle/GEHEIM-fehlt.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)

    def test_pfad_mit_leerzeichen(self):
        lokal = self.lokale_datei(LOKALES_BILD, name="ordner mit leerzeichen/mein bild.png")
        code, _, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), LOKALES_BILD)

    def test_index_html_byte_identisch_mit_eigenem_bild(self):
        lokal = self.lokale_datei(LOKALES_BILD)
        code, _, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-neu.png", lokal)
        self.assertEqual(code, 0)
        self.assertEqual((out / "index.html").read_bytes(), ERWARTETE_INDEX.encode("utf-8"))
        # Im Ausgabeordner liegen nur Bild und Seite (keine Zwischendateien, die mit veröffentlicht würden)
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["image.png", "index.html"])


if __name__ == "__main__":
    unittest.main()
