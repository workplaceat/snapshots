# -*- coding: utf-8 -*-
"""
Abschottung: Was Playwright, sein Treiber und Chrome nicht bekommen.

Der Browser führt den Code der Quellseiten aus, und seine Meldungen und Diagnose-Ausgaben enthalten
deren Adressen. Vor dem Start von Playwright wird deshalb zweierlei abgeschottet:

- der Weg ins Log (kanaele_abschotten): Nur das Skript selbst kann danach noch ins Log schreiben.
- die Umgebung (umgebung_bereinigen): Der Browser erbt weder die Adressen noch die Zugangsdaten des Laufs.
"""

from __future__ import annotations

import os
import sys

from . import ausgabe

# Wird vor dem Browserstart aus der Umgebung entfernt (zusätzlich zu den Adressen selbst): Zugangsdaten
# des Laufs und Schalter, die Daten nach außen leiten, Dateien schreiben oder den Start verändern.
# DEBUG und DEBUGP (reine Diagnose-Ausgaben) bleiben bewusst stehen: Ihre Ausgaben enden im Leeren,
# und genau das prüfen die Tests.
UMGEBUNG_ENTFERNEN = (
    "PWDEBUG", "DEBUG_FILE", "NODE_OPTIONS",
    "SELENIUM_REMOTE_URL", "SELENIUM_REMOTE_HEADERS", "SELENIUM_REMOTE_CAPABILITIES",
    "GITHUB_TOKEN", "GH_TOKEN",
    "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_URL",
    "ACTIONS_RUNTIME_TOKEN", "ACTIONS_RUNTIME_URL", "ACTIONS_RESULTS_URL", "ACTIONS_CACHE_URL",
)


def kanaele_abschotten() -> bool:
    """
    Sorgt dafür, dass nur noch dieses Skript ins Log schreiben kann: Es behält eine eigene Kopie von
    stdout (wird nicht vererbt), stdout und stderr des Prozesses führen danach ins Leere. Damit landen
    Ausgaben von Playwright, seinem Treiber und Chrome – sie enthielten die Adressen – nie im Log,
    gleich über welchen Diagnose-Schalter oder Fehler sie entstehen.
    Liefert False, wenn das nicht gelingt; dann darf kein Browser gestartet werden.
    """
    for strom in (sys.stdout, sys.stderr):
        try:
            strom.flush()
        except Exception:  # noqa: BLE001 – auch None (kein stdout) oder schon geschlossen
            pass
    try:
        eigene = os.dup(1)  # os.dup: nicht vererbbar
    except OSError:
        return False
    ausgabe.kanal_setzen(eigene)
    try:
        leere = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(leere, 1)
            os.dup2(leere, 2)
        finally:
            os.close(leere)
    except OSError:
        return False
    return True


def umgebung_bereinigen(variablen: list[str]) -> None:
    """Entfernt die Adressen und die Zugangsdaten des Laufs aus der Umgebung, die der Browser erbt."""
    for name in (*variablen, *UMGEBUNG_ENTFERNEN):
        os.environ.pop(name, None)
