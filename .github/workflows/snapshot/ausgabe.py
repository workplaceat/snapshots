# -*- coding: utf-8 -*-
"""
Ausgabe: der einzige Weg des Skripts ins Log – ohne Geheimnisse.

Repo, Pages und Action-Logs sind öffentlich, die Adressen der Quellseiten nicht. Jede Ausgabe läuft
deshalb durch sag(): Angemeldete Werte (verbergen()) und alles, was wie eine Adresse aussieht, werden
ersetzt. Geschrieben wird ungepuffert auf eine eigene Dateinummer; nach
abschottung.kanaele_abschotten() kennt nur noch dieses Modul den Weg ins Log.
"""

from __future__ import annotations

import os
import re

IN_ACTIONS = os.environ.get("GITHUB_ACTIONS") == "true"
_GEHEIM: list[str] = []
_ADRESSE = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s\"'<>)]+")
_kanal = 1  # Dateinummer, über die dieses Skript schreibt (anfangs stdout)


def kanal_setzen(dateinummer: int) -> None:
    """Legt die Dateinummer fest, über die ab jetzt geschrieben wird (siehe abschottung.py)."""
    global _kanal
    _kanal = dateinummer


def _schreiben(zeile: str) -> None:
    """Schreibt eine Zeile ins Log – am Puffer von sys.stdout vorbei, direkt auf die eigene Dateinummer."""
    daten = (zeile + "\n").encode("utf-8", "replace")
    while daten:
        daten = daten[os.write(_kanal, daten):]


def verbergen(wert: str | None) -> None:
    """
    Merkt einen Wert als geheim vor: sag() ersetzt ihn, und der Runner maskiert ihn im Log.
    Muss vor jeder anderen Ausgabe passieren, die den Wert enthalten könnte.
    """
    if not wert or len(wert) < 4 or wert in _GEHEIM:
        return
    _GEHEIM.append(wert)
    _GEHEIM.sort(key=len, reverse=True)
    if IN_ACTIONS and not re.search(r"\s", wert):
        # Workflow-Kommando: Der Runner zeigt die Zeile nicht an und maskiert den Wert ab jetzt.
        daten = wert.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        _schreiben(f"::add-mask::{daten}")


def sag(text: str) -> None:
    """Einzige Ausgabe des Skripts. Geheime Werte und alles, was wie eine Adresse aussieht, werden ersetzt."""
    for wert in _GEHEIM:
        text = text.replace(wert, "‹verborgen›")
    text = _ADRESSE.sub("‹adresse›", text)
    _schreiben(text.replace("\r", " ").replace("\n", " "))


def melde(stufe: str, text: str) -> None:
    """Workflow-Kommando (notice/warning): erscheint in der Lauf-Übersicht."""
    sag(f"::{stufe}::{text}")
