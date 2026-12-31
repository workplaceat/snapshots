# -*- coding: utf-8 -*-
"""
Einstellungen: Aussehen des Bildes, Zeitlimits, Grenzwerte. Kein Verhalten.

Aussehen: Browser (siehe browser.py), Fenstergröße, Sprache und Zeitzone sind so gewählt, dass das Bild
Pixel für Pixel dem des früheren Screenshot-Dienstes entspricht (auf den Runnern gemessen).
Nicht ohne erneuten Bildvergleich ändern.
"""

from __future__ import annotations

import os

BREITE, HOEHE = 1920, 1080
SPRACHE = "de-AT"
ZEITZONE = "Europe/Vienna"

# Gleiche Untergrenze wie in safe_fetch.sh: Ein fast leeres Bild ist deutlich kleiner.
MIN_BYTES = 20_000

VERSUCHE_JE_SEITE = 2


def _sekunden(name: str, standard: float) -> float:
    """Zeitlimit aus der Umgebung (nur für die Tests gedacht), sonst der Standardwert."""
    try:
        wert = float(os.environ.get(name, ""))
    except ValueError:
        return standard
    return wert if wert > 0 else standard


ZEIT_BROWSERSTART_S = _sekunden("SNAPSHOT_ZEIT_BROWSERSTART_S", 60)
ZEIT_LADEN_S = _sekunden("SNAPSHOT_ZEIT_LADEN_S", 30)      # bis das Dokument geladen ist
ZEIT_BEREIT_S = _sekunden("SNAPSHOT_ZEIT_BEREIT_S", 25)    # danach, bis der Beitrag fertig zu sehen ist
ZEIT_GESAMT_S = _sekunden("SNAPSHOT_ZEIT_GESAMT_S", 150)   # für alle Seiten zusammen (Verteilung: ablauf.alle_rendern)
# Zeitlimit für eine einzelne Prüfung in der Seite (siehe pruefungen.trifft_zu)
PRUEFEN_MS = int(_sekunden("SNAPSHOT_ZEIT_PRUEFEN_S", 0.25) * 1000)

NETZ_RUHE_S = 0.5      # so lange darf keine Anfrage mehr unterwegs gewesen sein
SETZEN_S = 0.3         # kurze Pause vor der ersten Aufnahme
KONTROLLE_S = 0.7      # Abstand zur Kontrollaufnahme (das Bild muss stillstehen)
MAX_AUFNAHMEN = 6      # danach gilt die Seite als dauerhaft bewegt (z. B. Video)
ZEIT_AUFNAHME_S = 15   # Zeitlimit für eine einzelne Aufnahme
ZEIT_AUFRUF_S = 15     # für Aufrufe an den Browser ohne eigenes Zeitlimit (Seite anlegen, schließen)
ANTWORT_MS = 1000      # antwortet eine Seite so lange gar nicht, gilt sie als hängend (seite_haengt)
MAX_NEUSTARTS = 3      # so oft wird ein abgestürztes oder beendetes Chrome innerhalb eines Aufrufs neu gestartet

# So lange darf ein Aufruf an den Browser sein eigenes Zeitlimit überziehen, bevor der Wächter Chrome
# beendet (siehe waechter.py). Großzügig: Auf einem trägen Runner kommt die Antwort auch einmal spät.
KULANZ_S = _sekunden("SNAPSHOT_KULANZ_S", 5)

# Abläufe (Einblendungen), die höchstens noch so lange dauern, werden abgewartet. Längere gelten als
# Dauerbewegung, z. B. ein Fortschrittsbalken über die Anzeigedauer.
ANIMATION_ABWARTEN_MS = 3000

# Anfragen dieser Arten müssen gelingen und abgeschlossen sein, bevor fotografiert wird.
# Nie „image“ streichen: Das ist der Schutz vor Bildern ohne Foto (siehe netz.py).
WICHTIGE_ARTEN = frozenset({"document", "stylesheet", "script", "font", "image", "xhr", "fetch"})
