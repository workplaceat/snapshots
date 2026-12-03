"""
Die einzelnen Wetterseiten. Jede Seite ist ein eigenes Modul mit
  TITEL  – Untertitel im Kopf
  html(wetter) – erzeugt das vollständige HTML-Dokument

Pfad im Pages-Auftritt: wetter/<name>/  (z. B. wetter/jetzt/)
"""

from . import jetzt, stunden, uebersicht, woche

# Reihenfolge = Reihenfolge der Links auf wetter/index.html
SEITEN = {
    "jetzt": jetzt,
    "stunden": stunden,
    "woche": woche,
    "uebersicht": uebersicht,
}
