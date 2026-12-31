# -*- coding: utf-8 -*-
"""
Ablauf: vom Aufruf bis zum Exit-Code.

Liest den Aufruf, meldet die Adressen als geheim an, schottet Log und Umgebung ab, startet den Browser
und rendert eine Seite nach der anderen (mit Wiederholung). Alles Weitere steckt in den anderen Modulen.
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

from .abschottung import kanaele_abschotten, umgebung_bereinigen
from .adresse import adresse_pruefen, adresse_verbergen
from .aufnahme import seite_aufnehmen
from .ausgabe import melde, sag
from .browser import Chrome, startgrund
from .einstellungen import VERSUCHE_JE_SEITE, ZEIT_GESAMT_S
from .kurzcode import Fehlschlag, typname

KENNUNG_MUSTER = re.compile(r"^[0-9A-Za-z][0-9A-Za-z_-]{0,63}$")
VARIABLE_MUSTER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


def aufruf_lesen(argumente: list[str]) -> tuple[Path, list[tuple[str, str]]] | None:
    """Liest --ziel und die Paare ID=VARIABLE. None bei falschem Aufruf."""
    ziel: Path | None = None
    paare: list[tuple[str, str]] = []
    i = 0
    while i < len(argumente):
        arg = argumente[i]
        if arg == "--ziel" and i + 1 < len(argumente):
            ziel = Path(argumente[i + 1])
            i += 2
            continue
        kennung, trenner, variable = arg.partition("=")
        if not trenner or not KENNUNG_MUSTER.match(kennung) or not VARIABLE_MUSTER.match(variable):
            return None
        if any(k == kennung for k, _ in paare):
            return None
        paare.append((kennung, variable))
        i += 1
    if ziel is None or not paare:
        return None
    return ziel, paare


def seite_rendern(chrome: Chrome, kennung: str, adresse: str, host: str, ziel: Path, frist: float) -> bool:
    """Rendert eine Seite (mit Wiederholung, höchstens bis frist) und speichert das Bild. Liefert True bei Erfolg."""
    gruende: list[str] = []
    for versuch in range(1, VERSUCHE_JE_SEITE + 1):
        try:
            bild, zahlen = seite_aufnehmen(chrome.holen(), adresse, host, frist)
        except Fehlschlag as f:
            gruende.append(f.grund)
            if not f.wiederholen or time.monotonic() >= frist:
                break
            continue
        datei = ziel / f"{kennung}.png"
        zwischen = ziel / f".{kennung}.png.teil"
        zwischen.write_bytes(bild)
        os.replace(zwischen, datei)
        if gruende:
            melde("notice", f"Snapshot {kennung}: Versuch 1 gescheitert ({gruende[0]}), Versuch {versuch} erfolgreich.")
        if not zahlen["ruhig"]:
            melde("notice", f"Snapshot {kennung}: Die Seite bewegt sich dauerhaft – letzte Aufnahme übernommen.")
        sag(
            f"Snapshot {kennung}: selbst gerendert ({len(bild)} Bytes, bereit nach {zahlen['bereit_ms']} ms, "
            f"gesamt {zahlen['gesamt_ms']} ms, {zahlen['aufnahmen']} Aufnahmen, Versuch {versuch})."
        )
        return True
    melde("warning", f"Snapshot {kennung}: Rendern fehlgeschlagen ({gruende[-1] if gruende else 'unbekannt'}).")
    return False


def alle_rendern(chrome: Chrome, auftraege: list[tuple[str, str, str]], ziel: Path) -> int:
    """
    Rendert eine Seite nach der anderen; liefert, wie viele gescheitert sind. Jede bekommt höchstens ihren Anteil an der noch
    übrigen Zeit, damit langsame Seiten den gesunden danach keine nehmen. Was eine nicht braucht, kommt den nächsten zugute.
    """
    ende = time.monotonic() + ZEIT_GESAMT_S
    gescheitert = 0
    for nummer, (kennung, adresse, host) in enumerate(auftraege):
        jetzt = time.monotonic()
        anteil = (ende - jetzt) / (len(auftraege) - nummer)
        if not seite_rendern(chrome, kennung, adresse, host, ziel, jetzt + anteil):
            gescheitert += 1
    return gescheitert


def ausfuehren(argumente: list[str]) -> int:
    """Der ganze Ablauf; liefert den Exit-Code (siehe erstelle_snapshot.py)."""
    aufruf = aufruf_lesen(argumente)
    if aufruf is None:
        sag("Aufruf: erstelle_snapshot.py --ziel VERZEICHNIS ID=VARIABLE [ID=VARIABLE ...]")
        return 2
    ziel, paare = aufruf

    # Zuerst alle Adressen als geheim anmelden – vor jeder weiteren Ausgabe.
    roh = {variable: os.environ.get(variable, "") for _, variable in paare}
    for wert in roh.values():
        if wert.strip():
            adresse_verbergen(wert)

    ziel.mkdir(parents=True, exist_ok=True)
    auftraege: list[tuple[str, str, str]] = []
    gescheitert = 0
    for kennung, variable in paare:
        # Reste eines früheren Aufrufs entfernen: Ohne neues Bild darf keine Datei da sein.
        (ziel / f"{kennung}.png").unlink(missing_ok=True)
        (ziel / f".{kennung}.png.teil").unlink(missing_ok=True)
        if not roh[variable].strip():
            melde("notice", f"Snapshot {kennung}: {variable} ist nicht gesetzt – die Seite wird nicht selbst gerendert.")
            continue
        geprueft = adresse_pruefen(roh[variable])
        if geprueft is None:
            melde("warning", f"Snapshot {kennung}: Rendern fehlgeschlagen (adresse_ungueltig) – {variable} prüfen.")
            gescheitert += 1
            continue
        auftraege.append((kennung, geprueft[0], geprueft[1]))
    if not auftraege:
        return 1 if gescheitert else 0

    # Ab hier kann nur noch dieses Skript ins Log schreiben, und der Browser erbt weder Adressen noch
    # Zugangsdaten (siehe abschottung.py). Playwright wird erst danach geladen.
    umgebung_bereinigen([variable for _, variable in paare])
    if not kanaele_abschotten():
        melde("warning", "Snapshots: Ausgaben ließen sich nicht abschotten – keine Seite selbst gerendert.")
        return 1

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        melde("warning", f"Snapshots: Playwright ist nicht verfügbar ({typname(exc)}) – keine Seite selbst gerendert.")
        return 1

    with sync_playwright() as playwright:
        start = time.monotonic()
        chrome = Chrome(playwright)
        try:
            chrome.starten()
        except Exception as exc:  # noqa: BLE001 – Meldung kann Pfade und Parameter enthalten
            melde("warning", f"Snapshots: Chrome konnte nicht gestartet werden ({startgrund(exc)}) – keine Seite selbst gerendert.")
            return 1
        try:
            sag(chrome.zeile(int((time.monotonic() - start) * 1000)))
            gescheitert += alle_rendern(chrome, auftraege, ziel)
        finally:
            chrome.beenden()
    return 1 if gescheitert else 0


def main() -> None:
    """
    Einstieg für den Workflow. Unerwartete Fehler werden abgefangen und nur mit ihrem Typ gemeldet:
    Ein Traceback enthielte den Fehlertext und damit womöglich die geheime Adresse.
    """
    try:
        code = ausfuehren(sys.argv[1:])
    except BaseException as exc:  # noqa: BLE001 – auch KeyboardInterrupt/SystemExit ohne Traceback beenden
        try:
            melde("warning", f"Snapshots: Rendern abgebrochen ({typname(exc)}).")
        except Exception:  # noqa: BLE001
            pass
        code = 3
    # os._exit: kein weiterer Python-Code (und damit keine weitere Ausgabe) nach dem Aufräumen.
    # Nichts zu leeren: ausgabe._schreiben() puffert nicht.
    os._exit(code)
