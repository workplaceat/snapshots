#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erzeugt die Snapshot-Bilder direkt auf dem GitHub-Runner – ohne externen Screenshot-Dienst.

Jede Quellseite wird im vorinstallierten Chrome geöffnet (über Playwright). Sobald der Beitrag
vollständig zu sehen ist (Text, Schrift und Bild fertig eingeblendet, Netzwerk ruhig), wird ein
Bild in 1920×1080 gespeichert. Übernommen wird es nur, wenn wirklich der Beitrag gerendert wurde:
keine Fehlerseite, keine Umleitung, keine Bot-Abfrage, keine gescheiterte Anfrage nach einem Bild
oder einer Schrift.

Aufruf:
    python .github/workflows/erstelle_snapshot.py --ziel VERZEICHNIS ID=VARIABLE [ID=VARIABLE ...]

    ID        öffentliche Kennung der Seite (Verzeichnisname unter public/)
    VARIABLE  Name der Environment-Variable, in der die geheime Adresse der Quellseite steht

Ausgabe: VERZEICHNIS/<ID>.png – nur bei Erfolg. Scheitert eine Seite, gibt es für sie keine Datei
(und eine Warnung); safe_fetch.sh nimmt dann den Ersatz bzw. behält das alte Bild.
Ist eine Variable nicht gesetzt, wird die Seite übersprungen (kein Fehler).

Exit-Code: 0 = keine Seite gescheitert, 1 = mindestens eine Seite gescheitert, 2 = falscher Aufruf,
3 = unerwarteter Fehler. Der Workflow lässt den Lauf in keinem dieser Fälle abbrechen.

Diese Datei ist nur der Einstieg. Die Arbeit steckt im Paket snapshot/ daneben: ein Modul je Aufgabe,
Übersicht und die Regeln zur Geheimhaltung der Adressen in snapshot/__init__.py.
"""

from __future__ import annotations

import os
import sys


def main() -> None:
    """
    Startet den Ablauf aus dem Paket snapshot/. Lässt sich das Paket nicht laden, gibt es wie bei jedem
    anderen unerwarteten Fehler nur eine Warnung mit dem Typ der Ausnahme und Exit-Code 3 – keinen Traceback.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from snapshot.ablauf import main as ablauf_starten
    except BaseException as exc:  # noqa: BLE001
        name = "".join(z for z in type(exc).__name__ if z.isascii() and (z.isalnum() or z == "_")) or "Fehler"
        try:
            os.write(1, f"::warning::Snapshots: Rendern abgebrochen ({name}).\n".encode("utf-8"))
        except OSError:
            pass
        os._exit(3)
    ablauf_starten()


if __name__ == "__main__":
    main()
