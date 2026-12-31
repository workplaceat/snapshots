#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gemeinsame Hilfen der Tests: Pfade im Repo, PNG-Bilder bauen und lesen (nur Standardbibliothek),
das Render-Skript als eigenen Prozess starten, fertige Seiten in echtem Chrome nachmessen.
"""

from __future__ import annotations

import os
import re
import socket
import struct
import subprocess
import sys
import unittest
import zlib
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
WORKFLOWS = WURZEL / ".github" / "workflows"
SKRIPT = WORKFLOWS / "erstelle_snapshot.py"      # Einstieg des Render-Skripts (Paket snapshot/ daneben)
SAFE_FETCH = WORKFLOWS / "safe_fetch.sh"
WORKFLOW = WORKFLOWS / "snapshots.yml"
KENNUNGEN = ("470-842-351", "287-953-334", "166-544-332", "715-733-686")


# ---------------------------------------------------------------------------
# PNG
# ---------------------------------------------------------------------------


def _chunk(typ: bytes, daten: bytes) -> bytes:
    return struct.pack(">I", len(daten)) + typ + daten + struct.pack(">I", zlib.crc32(typ + daten))


# So endet jedes vollständige PNG (Abschnitt IEND). safe_fetch.sh übernimmt ein Bild nur mit diesem Ende.
PNG_ENDE = _chunk(b"IEND", b"")


def png_aus_zeilen(breite: int, zeilen: list[bytes], stufe: int = 6) -> bytes:
    """RGB-PNG aus fertigen Pixelzeilen (je breite*3 Bytes). stufe: Kompression (0 = keine, große Datei)."""
    roh = b"".join(b"\x00" + z for z in zeilen)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", breite, len(zeilen), 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(roh, stufe))
        + PNG_ENDE
    )


def png_einfarbig(breite: int, hoehe: int, farbe: int) -> bytes:
    """Unkomprimiertes, einfarbiges RGB-PNG (ab etwa 82×82 groß genug für die 20-KB-Grenze)."""
    return png_aus_zeilen(breite, [bytes([farbe]) * (breite * 3)] * hoehe, stufe=0)


def png_groesse(daten: bytes) -> tuple[int, int]:
    assert daten.startswith(b"\x89PNG\r\n\x1a\n") and daten[12:16] == b"IHDR"
    return struct.unpack(">II", daten[16:24])


def png_pixel(daten: bytes, punkte: list[tuple[int, int]]) -> list[tuple[int, int, int]]:
    """Liest einzelne Pixel (RGB) aus einem 8-Bit-PNG; entpackt nur die nötigen Zeilen."""
    pos, idat, kopf = 8, [], None
    while pos < len(daten):
        laenge, typ = struct.unpack(">I4s", daten[pos:pos + 8])
        inhalt = daten[pos + 8:pos + 8 + laenge]
        if typ == b"IHDR":
            kopf = struct.unpack(">IIBBBBB", inhalt)
        elif typ == b"IDAT":
            idat.append(inhalt)
        elif typ == b"IEND":
            break
        pos += 12 + laenge
    breite, _hoehe, tiefe, farbtyp, _, _, verschachtelt = kopf
    assert tiefe == 8 and farbtyp in (2, 6) and verschachtelt == 0, "unerwartetes PNG-Format"
    kanaele = 3 if farbtyp == 2 else 4
    schritt = breite * kanaele
    letzte = max(y for _, y in punkte)
    roh = zlib.decompressobj().decompress(b"".join(idat), (letzte + 1) * (schritt + 1))
    vorher = bytearray(schritt)
    zeilen: dict[int, bytearray] = {}
    for y in range(letzte + 1):
        anfang = y * (schritt + 1)
        art = roh[anfang]
        z = bytearray(roh[anfang + 1:anfang + 1 + schritt])
        for i in range(schritt):
            links = z[i - kanaele] if i >= kanaele else 0
            oben = vorher[i]
            if art == 1:
                z[i] = (z[i] + links) & 255
            elif art == 2:
                z[i] = (z[i] + oben) & 255
            elif art == 3:
                z[i] = (z[i] + ((links + oben) >> 1)) & 255
            elif art == 4:
                oben_links = vorher[i - kanaele] if i >= kanaele else 0
                p = links + oben - oben_links
                pa, pb, pc = abs(p - links), abs(p - oben), abs(p - oben_links)
                z[i] = (z[i] + (links if pa <= pb and pa <= pc else oben if pb <= pc else oben_links)) & 255
        zeilen[y] = z
        vorher = z
    return [tuple(zeilen[y][x * kanaele:x * kanaele + 3]) for x, y in punkte]


# ---------------------------------------------------------------------------
# Netz und Prozesse
# ---------------------------------------------------------------------------


def freier_geschlossener_port() -> int:
    """Port, auf dem niemand lauscht (Verbindung wird abgelehnt)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def skript_umgebung(umgebung: dict[str, str]) -> dict[str, str]:
    """Umgebung für einen Lauf des Render-Skripts: ohne Reste früherer Tests, ohne GITHUB_ACTIONS."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SNAPSHOT_", "T_"))}
    env.pop("GITHUB_ACTIONS", None)
    if os.environ.get("SNAPSHOT_CHROME_PFAD"):
        env["SNAPSHOT_CHROME_PFAD"] = os.environ["SNAPSHOT_CHROME_PFAD"]
    env.update(umgebung)
    return env


# Jede Zeile, die das Render-Skript ausgeben darf, als festes Muster. Alles andere wäre fremder Text im
# öffentlichen Log (ein Fehlertext, ein Traceback, eine Ausgabe von Playwright oder Chrome) und lässt jeden
# Test scheitern, der das Skript startet. Wer dem Skript eine Meldung hinzufügt, trägt sie hier bewusst ein.
_KENNUNG = r"[0-9A-Za-z][0-9A-Za-z_-]{0,63}"
_VARIABLE = r"[A-Za-z_][A-Za-z0-9_]{0,127}"
_CODE = r"[A-Za-z0-9_]{1,80}"
EIGENE_ZEILE = re.compile("^(?:" + "|".join([
    r"Chrome [0-9.]+(, Playwright [0-9A-Za-z.+-]{1,30})?, Start \d+ ms"
    r"(, Abbild [A-Za-z0-9._-]{1,40}( [A-Za-z0-9._-]{1,40})?)?(, ohne Wächter)?\.",
    r"Chrome lief nicht mehr und wurde neu gestartet\.",
    rf"Snapshot {_KENNUNG}: selbst gerendert "
    r"\(\d+ Bytes, bereit nach \d+ ms, gesamt \d+ ms, \d+ Aufnahmen, Versuch \d\)\.",
    rf"::notice::Snapshot {_KENNUNG}: Versuch 1 gescheitert \({_CODE}\), Versuch \d erfolgreich\.",
    rf"::notice::Snapshot {_KENNUNG}: Die Seite bewegt sich dauerhaft – letzte Aufnahme übernommen\.",
    rf"::notice::Snapshot {_KENNUNG}: {_VARIABLE} ist nicht gesetzt – die Seite wird nicht selbst gerendert\.",
    rf"::warning::Snapshot {_KENNUNG}: Rendern fehlgeschlagen \({_CODE}\)\.",
    rf"::warning::Snapshot {_KENNUNG}: Rendern fehlgeschlagen \(adresse_ungueltig\) – {_VARIABLE} prüfen\.",
    r"::warning::Snapshots: Ausgaben ließen sich nicht abschotten – keine Seite selbst gerendert\.",
    rf"::warning::Snapshots: (Playwright ist nicht verfügbar|Chrome konnte nicht gestartet werden) \({_CODE}\)"
    r" – keine Seite selbst gerendert\.",
    rf"::warning::Snapshots: Rendern abgebrochen \({_CODE}\)\.",
    r"Aufruf: erstelle_snapshot\.py --ziel VERZEICHNIS ID=VARIABLE \[ID=VARIABLE \.\.\.\]",
]) + ")$")


def fremde_zeilen(ausgabe: str) -> list[str]:
    """
    Zeilen der Ausgabe, die auf kein Muster in EIGENE_ZEILE passen. Die Anmeldungen geheimer Werte
    (::add-mask::) dürfen nur als Block am Anfang stehen, vor jeder anderen Ausgabe.
    """
    zeilen = ausgabe.splitlines()
    while zeilen and zeilen[0].startswith("::add-mask::"):
        zeilen.pop(0)
    return [z for z in zeilen if not EIGENE_ZEILE.match(z)]


def skript_lauf(argumente: list[str], umgebung: dict[str, str], timeout: int = 240,
                vorab: str | None = None) -> tuple[int, str]:
    """
    Startet das Render-Skript als eigenen Prozess; liefert (Exit-Code, Ausgabe aus stdout und stderr).
    vorab: Python-Code, der im selben Prozess vor dem Skript läuft (um einen Fehler nachzustellen).
    Jede Zeile der Ausgabe muss eine der festen Meldungen des Skripts sein (siehe EIGENE_ZEILE).
    """
    aufruf = [sys.executable, str(SKRIPT)]
    if vorab is not None:
        start = f"import runpy, sys\nsys.argv[0] = {str(SKRIPT)!r}\nrunpy.run_path({str(SKRIPT)!r}, run_name='__main__')\n"
        aufruf = [sys.executable, "-c", vorab.rstrip("\n") + "\n" + start]
    p = subprocess.run(
        [*aufruf, *argumente],
        cwd=WURZEL, env=skript_umgebung(umgebung), capture_output=True, text=True, encoding="utf-8", timeout=timeout,
    )
    ausgabe = p.stdout + p.stderr
    fremd = fremde_zeilen(ausgabe)
    if fremd:
        raise AssertionError(f"{len(fremd)} Zeile(n) der Ausgabe passen auf keine feste Meldung, z. B.: {fremd[0][:120]!r}")
    return p.returncode, ausgabe


# ---------------------------------------------------------------------------
# Seiten in echtem Chrome nachmessen
# ---------------------------------------------------------------------------


def fenster_oeffnen(testklasse: type[unittest.TestCase]):
    """
    Ein Fenster so groß wie der TV, für setUpClass(); es schließt sich nach der Testklasse. Ohne Chrome wird sie
    übersprungen (lokal kann SNAPSHOT_CHROME_PFAD auf eine Chrome- oder Chromium-Datei zeigen); auf GitHub lässt
    tests.yml übersprungene Tests nicht durchgehen.
    """
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise unittest.SkipTest("Playwright nicht installiert") from None
    playwright = sync_playwright().start()
    testklasse.addClassCleanup(playwright.stop)
    pfad = os.environ.get("SNAPSHOT_CHROME_PFAD")
    try:
        browser = playwright.chromium.launch(**({"executable_path": pfad} if pfad else {"channel": "chrome"}))
    except Error:
        raise unittest.SkipTest("Chrome nicht verfügbar (SNAPSHOT_CHROME_PFAD setzen)") from None
    testklasse.addClassCleanup(browser.close)
    return browser.new_page(viewport={"width": 1920, "height": 1080})


def mit_breiterer_schrift(seite_html: str) -> str:
    """Dieselbe Seite in einer deutlich breiteren Schrift: Welche der TV nimmt, ist nicht genau bekannt."""
    breiter = re.sub(r"font-family: [^;]+", "font-family: 'DejaVu Sans', Verdana", seite_html)
    assert breiter != seite_html, "Die Seite nennt keine Schrift"
    return breiter
