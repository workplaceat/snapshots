#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nachgebaute Quellseite für die Tests des Render-Skripts.

Ein lokaler HTTP-Server spielt eine Quellseite nach – nur ihr Verhalten, nicht ihre echten
Adressen: Die Seite ist zunächst leer, holt ihre Daten per JavaScript, blendet Text und Foto
0,5 s lang ein und kann je nach Adresse verschiedene Störungen zeigen (Bot-Abfrage, Fehler,
Umleitung, fehlendes oder hängendes Foto, zweiter verborgener Beitrag, Fortschrittsbalken, Seite
ohne Beitrag, blockiertes Skript (auch mitten in einer Prüfung), Absturz des Browsers …).

Jede Adresse enthält das Wort GEHEIM. Es darf – wie Rechnername und Port – in keiner Ausgabe
des Skripts auftauchen (die Action-Logs sind öffentlich); MitServer.sauber() prüft das.
"""

from __future__ import annotations

import http.server
import json
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path

from hilfen import freier_geschlossener_port, png_aus_zeilen

FOTO_FARBE = (200, 40, 40)     # oberer Streifen des Fotos (einfarbig, damit exakt prüfbar)
BLOCK_FARBE = (10, 120, 200)   # Farbfläche im Textbereich – nur bei voller Deckkraft exakt
WEISS = (255, 255, 255)
PUNKT_FOTO = (400, 60)         # liegt im einfarbigen Streifen des Fotos (linke Bildhälfte)
PUNKT_BLOCK = (1100, 60)       # liegt in der Farbfläche (rechte Bildhälfte)



def foto() -> bytes:
    """96×108 (gleiches Seitenverhältnis wie die Bildfläche): oben einfarbig, darunter Rauschen."""
    zufall = random.Random(20261203)
    zeilen = [bytes(FOTO_FARBE) * 96 for _ in range(20)]
    zeilen += [bytes(zufall.randrange(256) for _ in range(96 * 3)) for _ in range(88)]
    return png_aus_zeilen(96, zeilen)


SEITE = """<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Seite</title>
<style>
html,body{margin:0;height:100%;background:#fff;font-family:sans-serif}
#wurzel{display:flex;height:100vh;position:relative;overflow:hidden}
aside{position:relative;width:50vw;height:100%;overflow:hidden}
aside div{position:absolute;inset:0;opacity:0;transition:opacity .5s;background-size:cover;background-position:center}
section{width:50vw;box-sizing:border-box;padding:20px 40px;opacity:0;transition:opacity .5s}
.block{width:300px;height:120px;background:rgb(10,120,200)}
h1{font-size:48px}p{font-size:32px;white-space:pre-line}
.laeufer{position:absolute;left:0;bottom:0;width:60px;height:20px;background:#000;animation:lauf 1s linear infinite alternate}
@keyframes lauf{to{transform:translateX(600px)}}
.balken{position:absolute;left:0;top:0;height:6px;width:0;background:#000;animation:fuellen 30s linear forwards}
@keyframes fuellen{to{width:100%}}
.verborgen{position:absolute;inset:0;display:flex;opacity:0}
.voll{position:absolute;inset:0;width:100%;height:100%;opacity:0;transition:opacity .5s}
#wach{position:fixed;top:0;left:0;width:100%;height:100%;opacity:.01;pointer-events:none}
</style>
<script>/* Mancher Bot-Schutz bindet auch in normale Seiten ein Skript ein: /cdn-cgi/challenge-platform/scripts/jsd/main.js */</script>
</head><body><video id="wach" muted playsinline></video><div id="wurzel"></div>
SKRIPT_HIER</body></html>"""

# Das Skript der Seite: steht normalerweise im Dokument selbst, bei der Seite mit strenger
# Content-Security-Policy (Modus „csp“) in einer eigenen Datei.
SEITEN_SKRIPT = """
const basis = location.pathname.replace(/\\/$/, '');
const laden = () => fetch(basis + '/daten').then(r => { if (!r.ok) throw new Error('daten'); return r.json(); }).then(d => {
  // Skript der Seite hängt in einer Endlosschleife: Die Seite antwortet dann auf nichts mehr
  if (d.blockiertNachMs) setTimeout(() => { for (;;) {} }, d.blockiertNachMs);
  if (d.weiteresBild) { new Image().src = d.weiteresBild; }
  if (d.leer) return;
  if (d.schriftKaputt) {
    // Eine Schrift für den Titel, deren Datei zwar ankommt, aber unbrauchbar ist
    const stil = document.createElement('style');
    stil.textContent = '@font-face{font-family:Hausschrift;src:url(' + basis + '/schrift.woff2) format("woff2")}' +
      'h1{font-family:Hausschrift,sans-serif}';
    document.head.appendChild(stil);
  }
  const w = document.getElementById('wurzel');
  const einblenden = el => requestAnimationFrame(() => requestAnimationFrame(() => { el.style.opacity = 1; }));
  if (d.artikelSpaeterMs) {
    // Foto sofort da, der Beitrag kommt erst später ins Dokument – ohne dass dazwischen etwas geladen wird
    w.innerHTML = '<aside id="a1"><div class="foto" style="opacity:1;background-image:url(' + basis + '/foto.png)"></div></aside>';
    setTimeout(() => {
      w.insertAdjacentHTML('beforeend', '<section id="s1" style="opacity:1"><article><div class="block"></div><h1></h1><p></p></article></section>');
      w.querySelector('#s1 h1').textContent = d.titel;
      w.querySelector('#s1 p').textContent = d.text;
    }, d.artikelSpaeterMs);
    return;
  }
  if (d.bildfolie) {
    // Folie ohne Text: nur ein bildschirmfüllendes Bild
    w.innerHTML = '<img class="voll" alt="">';
    const voll = w.querySelector('img');
    voll.onload = () => einblenden(voll);
    voll.src = basis + '/foto.png';
    return;
  }
  // Ein zweiter Beitrag, der gerade nicht dran ist: steht vor dem sichtbaren im Dokument und bleibt verborgen. Eines seiner
  // Bilder bekommt seine Adresse erst, wenn er dran ist; Platz belegt es schon jetzt.
  const verborgen = '<div class="verborgen"><aside><div style="background-image:url(' + basis + '/foto.png)"></div></aside>' +
    '<section><article><h1>Zweiter Beitrag</h1></article>' +
    '<img loading="lazy" style="display:none" src="' + basis + '/logo.png" alt="">' +
    '<img width="40" height="40" alt=""></section></div>';
  w.innerHTML = (d.zweiter ? verborgen : '') +
    '<aside id="a1"><div class="foto"></div></aside>' +
    '<section id="s1"><article><div class="block"></div><h1></h1><p></p></article>' +
    '<img src="' + basis + '/logo.png" width="40" height="40" alt=""></section>' +
    (d.bewegt ? '<div class="laeufer"></div>' : '') +
    (d.balken ? '<div class="balken"></div>' : '');
  w.querySelector('#s1 h1').textContent = d.titel;
  w.querySelector('#s1 p').textContent = d.text;
  const bild = new Image();
  const fotoZeigen = () => {
    const f = w.querySelector('#a1 .foto');
    f.style.backgroundImage = 'url(' + bild.src + ')';
    einblenden(f);
  };
  if (d.fotoDirekt) {
    // Wie die echte Seite: Text sofort, das Foto ohne Vorladen direkt als Hintergrund. Ob es schon
    // geladen ist, sieht man dem Dokument nicht an – nur dem Netzwerk.
    einblenden(w.querySelector('#s1'));
    const f = w.querySelector('#a1 .foto');
    f.style.backgroundImage = 'url(' + basis + '/foto.png)';
    einblenden(f);
  } else if (d.textSpaeterMs) {
    // Foto sofort, der Text wird erst später eingeblendet
    bild.onload = () => { fotoZeigen(); setTimeout(() => einblenden(w.querySelector('#s1')), d.textSpaeterMs); };
    bild.src = basis + '/foto.png';
  } else if (d.fotoSpaeterMs) {
    // Text sofort, das Foto wird erst später angefordert
    einblenden(w.querySelector('#s1'));
    bild.onload = fotoZeigen;
    setTimeout(() => { bild.src = basis + '/foto.png'; }, d.fotoSpaeterMs);
  } else if (d.fotoVerzoegertMs) {
    // Text sofort; das Foto ist geladen, wird aber erst nach einer Pause eingeblendet (CSS-Verzögerung).
    // Bis dahin steht das Bild still und nichts wird geladen.
    bild.onload = () => {
      w.querySelector('#a1 .foto').style.transitionDelay = d.fotoVerzoegertMs + 'ms';
      fotoZeigen(); einblenden(w.querySelector('#s1'));
    };
    bild.src = basis + '/foto.png';
  } else {
    // Text und Foto gemeinsam, sobald das Foto da ist; scheitert es, nur der Text
    bild.onload = () => { fotoZeigen(); einblenden(w.querySelector('#s1')); };
    bild.onerror = () => { einblenden(w.querySelector('#s1')); };
    bild.src = basis + '/foto.png';
  }
}).catch(() => {});
// Manche Seite lässt sich Zeit, bevor sie überhaupt ihre Daten holt: Bis dahin ist das Netz schon einmal ruhig
if (basis.endsWith('/pause-foto')) setTimeout(laden, 800); else laden();
"""

SEITE_NORMAL = SEITE.replace("SKRIPT_HIER", "<script>" + SEITEN_SKRIPT + "</script>")

# Eine Seite, die hängen bleibt, während eine Prüfung des Render-Skripts in ihr schon läuft – der Fall, in
# dem Playwrights eigenes Zeitlimit versagt. Die erste Frage nach dem Beitragstitel beantwortet sie noch,
# gleich danach gerät ihr Skript in eine Endlosschleife. Der Titel wird hier nie voll sichtbar: Die Antwort
# lautet also sicher Nein, und die Prüfung wartet noch, wenn die Seite hängen bleibt. (Bliebe die Seite
# schon in der Frage selbst hängen, käme die Prüfung gar nicht erst zustande – das bemerkt Playwright.)
BLOCKADE = """<style>article h1{opacity:.5}</style>
<script>
(() => {
  const echt = Document.prototype.querySelectorAll;
  let gefragt = false;
  document.querySelectorAll = function (auswahl) {
    if (auswahl === 'article h1' && !gefragt) {
      gefragt = true;
      setTimeout(() => { for (;;) {} }, 0);
    }
    return echt.call(document, auswahl);
  };
})();
</script>"""
SEITE_BLOCKADE = SEITE_NORMAL.replace("</head>", BLOCKADE + "</head>")

ABFRAGE = """<!doctype html><html><head><title>Just a moment...</title></head>
<body><div id="challenge-form">Checking your browser. /cdn-cgi/challenge-platform/</div></body></html>"""

# Keine Fehlermeldung, keine Umleitung, ein großes Bild – aber kein Beitrag: eine Anmeldeseite
ANMELDUNG = """<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Anmelden</title>
<style>html,body{margin:0;height:100%}body{background:url(/GEHEIM/anmeldung/foto.png) center/cover}
form{position:absolute;left:40%;top:35%;background:#fff;padding:40px;font:32px sans-serif}</style></head>
<body><form><h1>Anmelden</h1><input type="text"><input type="password"><button>Weiter</button></form></body></html>"""

FOTO = foto()
LOGO = png_aus_zeilen(8, [bytes((255, 255, 255)) * 8 for _ in range(8)])


class Quellseite(http.server.BaseHTTPRequestHandler):
    """Adressen: /GEHEIM/<modus>[/daten|/foto.png|/logo.png] – der Modus bestimmt das Verhalten."""

    abrufe: dict[str, int] = {}          # Zähler je Adresse (für „beim ersten Mal ein Fehler“)
    absturz_datei: Path | None = None    # wird beim Abruf der Daten im Modus „absturz“ angelegt

    def log_message(self, *args):  # Testausgabe ruhig halten
        pass

    def senden(self, code: int, typ: str, daten: bytes, kopf: dict | None = None) -> None:
        try:
            self.send_response(code)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(daten)))
            self.send_header("Cache-Control", "no-store")
            for name, wert in (kopf or {}).items():
                self.send_header(name, wert)
            self.end_headers()
            self.wfile.write(daten)
        except (BrokenPipeError, ConnectionResetError):
            pass  # Browser hat die Verbindung schon geschlossen

    def do_GET(self):  # noqa: N802
        teile = self.path.split("?")[0].strip("/").split("/")
        if len(teile) < 2 or teile[0] != "GEHEIM":
            return self.senden(404, "text/plain", b"nicht da")
        modus = teile[1]
        rest = teile[2] if len(teile) > 2 else ""
        nummer = self.abrufe[self.path] = self.abrufe.get(self.path, 0) + 1
        if rest == "":
            if modus == "abfrage":
                return self.senden(403, "text/html", ABFRAGE.encode(), {"cf-mitigated": "challenge"})
            if modus == "abfrage-ohne-kopf":
                return self.senden(403, "text/html", ABFRAGE.encode())
            if modus == "nicht-da":
                return self.senden(404, "text/html", b"<h1>404</h1>")
            if modus == "anmeldung":
                return self.senden(200, "text/html; charset=utf-8", ANMELDUNG.encode())
            if modus == "csp":
                # Die Seite verbietet eval() und Skripte im Dokument; ihr eigenes Skript kommt als Datei
                seite = SEITE.replace("SKRIPT_HIER", '<script src="/GEHEIM/csp/seite.js"></script>')
                return self.senden(200, "text/html; charset=utf-8", seite.encode(),
                                   {"Content-Security-Policy": "script-src 'self'"})
            if modus == "pruefung-blockiert":
                return self.senden(200, "text/html; charset=utf-8", SEITE_BLOCKADE.encode())
            if modus == "umleitung":
                # anderer Rechnername (localhost statt 127.0.0.1), z. B. eine Anmeldeseite
                port = self.server.server_address[1]
                return self.senden(302, "text/plain", b"", {"Location": f"http://localhost:{port}/GEHEIM/ok"})
            return self.senden(200, "text/html; charset=utf-8", SEITE_NORMAL.encode())
        if rest == "seite.js":
            return self.senden(200, "text/javascript; charset=utf-8", SEITEN_SKRIPT.encode())
        if rest == "daten":
            if modus == "daten500" or (modus == "erst-fehler" and nummer == 1):
                return self.senden(500, "application/json", b"{}")
            if modus == "daten-abfrage":
                # Der Bot-Schutz beantwortet nicht die Seite, sondern erst ihren Datenabruf mit einer Abfrage
                return self.senden(403, "text/html", ABFRAGE.encode(), {"cf-mitigated": "challenge"})
            if modus == "absturz" and self.absturz_datei is not None:
                self.absturz_datei.touch()
            port = self.server.server_address[1]
            daten = {
                "titel": "Testbeitrag mit Umlauten äöü",
                "text": "Liebe Kolleg*innen,\n\ndas ist ein Testtext.",
                "leer": modus == "leer",
                "bewegt": modus == "bewegt",
                "zweiter": modus == "zwei-beitraege",
                "balken": modus == "balken",
                "bildfolie": modus == "bildfolie",
                "fotoSpaeterMs": 900 if modus == "spaet" else 0,
                "textSpaeterMs": 2000 if modus == "text-spaeter" else 0,
                "fotoVerzoegertMs": 2400 if modus == "foto-verzoegert" else 0,
                "artikelSpaeterMs": 2500 if modus == "artikel-spaeter" else 0,
                "fotoDirekt": modus in ("foto-direkt", "foto-haengt", "pause-foto"),
                "schriftKaputt": modus == "schrift-kaputt",
                "blockiertNachMs": 300 if modus == "blockiert" else 0,
                # anderer Rechnername (localhost statt 127.0.0.1), dort gibt es die Datei nicht
                "weiteresBild": f"http://localhost:{port}/GEHEIM/ok/gibt-es-nicht.png" if modus == "fremd404" else "",
            }
            if modus == "bild-verweigert":
                # derselbe Rechner, aber ein Port, auf dem niemand lauscht: Die Verbindung wird abgelehnt
                daten["weiteresBild"] = f"http://127.0.0.1:{freier_geschlossener_port()}/GEHEIM/ok/foto.png"
            return self.senden(200, "application/json; charset=utf-8", json.dumps(daten).encode())
        if rest == "foto.png":
            if modus == "foto404":
                return self.senden(404, "text/plain", b"nicht da")
            if modus == "langsam":
                time.sleep(1.5)
            if modus in ("foto-direkt", "pause-foto"):
                time.sleep(2.5)
            if modus == "foto-haengt":
                time.sleep(8)    # länger als jedes Zeitlimit der Tests
            if modus == "foto-umweg":
                # Das Foto liegt woanders (z. B. bei einem Bilderdienst): Umleitung auf die eigentliche Datei
                return self.senden(302, "text/plain", b"", {"Location": "/GEHEIM/ok/foto.png"})
            return self.senden(200, "image/png", FOTO)
        if rest == "logo.png":
            return self.senden(200, "image/png", LOGO)
        if rest == "schrift.woff2":
            # Status 200 und der richtige Dateianfang – aber abgeschnitten, also unbrauchbar
            return self.senden(200, "font/woff2", b"wOF2" + bytes(60))
        return self.senden(404, "text/plain", b"nicht da")


class MitServer(unittest.TestCase):
    """Startet die nachgebaute Quellseite einmal je Testklasse."""

    @classmethod
    def setUpClass(cls):
        cls._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quellseite)
        cls._server.daemon_threads = True
        threading.Thread(target=cls._server.serve_forever, daemon=True).start()
        cls.port = cls._server.server_address[1]
        cls.basis = f"http://127.0.0.1:{cls.port}/GEHEIM"
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.addClassCleanup(cls._server.server_close)
        cls.addClassCleanup(cls._server.shutdown)

    def sauber(self, ausgabe: str, mit_masken: bool = False) -> None:
        """Keine Adresse, kein Rechnername, kein Port, kein Traceback in der Ausgabe."""
        zeilen = ausgabe.splitlines()
        if mit_masken:  # die Anmeldung beim Runner enthält den Wert zwangsläufig; er zeigt sie nicht an
            zeilen = [z for z in zeilen if not z.startswith("::add-mask::")]
        text = "\n".join(zeilen)
        for verboten in ("GEHEIM", "127.0.0.1", "localhost", str(self.port), "://", "Traceback", "/daten", "foto.png"):
            self.assertNotIn(verboten, text, f"„{verboten}“ in der Ausgabe")
