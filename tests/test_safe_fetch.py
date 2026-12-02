#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tests für safe_fetch.sh (wird in .github/workflows/snapshots.yml per Heredoc erzeugt).

Das Skript wird aus dem Workflow extrahiert und gegen einen lokalen HTTP-Server
ausgeführt, der sowohl die "veröffentlichte Seite" (BASE) als auch die Snapshot-Quelle
spielt. Benötigt bash, curl und file (auf ubuntu-latest vorhanden).

Ausführen (aus dem Repo-Wurzelverzeichnis):
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import functools
import http.server
import shutil
import socket
import struct
import subprocess
import tempfile
import textwrap
import threading
import unittest
import zlib
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "snapshots.yml"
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


def safe_fetch_aus_workflow() -> str:
    """Schneidet den Heredoc-Inhalt von safe_fetch.sh aus dem Workflow aus."""
    zeilen = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen) if "cat > safe_fetch.sh << 'SH'" in z) + 1
    ende = next(i for i in range(start, len(zeilen)) if zeilen[i].strip() == "SH")
    return textwrap.dedent("\n".join(zeilen[start:ende])) + "\n"


def png(breite: int, hoehe: int, farbe: int) -> bytes:
    """Unkomprimiertes RGB-PNG (groß genug für die 20-KB-Grenze)."""
    roh = b"".join(b"\x00" + bytes([farbe]) * (breite * 3) for _ in range(hoehe))

    def chunk(typ: bytes, daten: bytes) -> bytes:
        return struct.pack(">I", len(daten)) + typ + daten + struct.pack(">I", zlib.crc32(typ + daten))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", breite, hoehe, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(roh, 0))
        + chunk(b"IEND", b"")
    )


ALTES_BILD = png(100, 100, 10)   # "veröffentlicht"
NEUES_BILD = png(120, 120, 200)  # "Quelle"
ZU_KLEIN = png(10, 10, 50)       # gültiges PNG unter 20 KB


class _Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path.startswith("/fehler500/"):
            self.send_error(500)
            return
        super().do_GET()

    def log_message(self, *args):  # Testausgabe ruhig halten
        pass


def freier_geschlossener_port() -> int:
    """Port, auf dem niemand lauscht (Verbindung wird abgelehnt)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(all(shutil.which(p) for p in ("bash", "curl", "file")), "bash, curl und file benötigt")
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
        handler = functools.partial(_Handler, directory=str(wurzel))
        cls._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls._server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls._server.server_address[1]}"
        cls.skript = safe_fetch_aus_workflow()

    @classmethod
    def tearDownClass(cls):
        cls._server.shutdown()
        cls._server.server_close()
        cls._srv_dir.cleanup()

    def lauf(self, base: str, remote: str) -> tuple[int, str, Path]:
        """Führt safe_fetch.sh aus; liefert (Exit-Code, Ausgabe, Ausgabeverzeichnis)."""
        arbeit = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, arbeit, True)
        (arbeit / "safe_fetch.sh").write_text(self.skript, encoding="utf-8")
        p = subprocess.run(
            ["bash", "safe_fetch.sh", ID, remote, base, TS],
            cwd=arbeit, capture_output=True, text=True, timeout=120,
        )
        ausgabe = p.stdout + p.stderr
        self.assertNotIn("GEHEIM", ausgabe, "Teile der Quell-URL im Log")
        return p.returncode, ausgabe, arbeit / "public" / ID

    def bild(self, outdir: Path) -> bytes:
        return (outdir / "image.png").read_bytes()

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
        code, _, out = self.lauf(f"{self.url}/seite", f"{self.url}/quelle/GEHEIM-klein.png")
        self.assertEqual(code, 0)
        self.assertEqual(self.bild(out), ALTES_BILD)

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


if __name__ == "__main__":
    unittest.main()
