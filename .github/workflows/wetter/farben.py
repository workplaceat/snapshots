"""
Farben der Wetterseiten in den Firmenfarben (Riverty).

Grundfarben: Vanguard #527A42 (Grün, wie die Leisten der Küchendienst-Seite),
Charcoal #282828, Haze #E7E4E2, Ember #EF706B (Akzent), dazu ihre Abstufungen.
Regen (Blau) und Sonne (Gelb/Orange) bleiben in den üblichen Wetterfarben,
damit die Symbole auf einen Blick lesbar sind.

Zwei Schemata: DUNKEL (Charcoal-Fläche) und HELL (Haze-Fläche). Welches gilt,
legt AKTIV fest.
"""

from __future__ import annotations

from dataclasses import dataclass

VANGUARD = "#527A42"
VANGUARD_70 = "#86A27B"
VANGUARD_30 = "#CBD7C6"
CHARCOAL = "#282828"
CHARCOAL_70 = "#686868"
CHARCOAL_25 = "#C9C9C9"
HAZE = "#E7E4E2"
HAZE_50 = "#F3F1F0"
EMBER = "#EF706B"


@dataclass(frozen=True)
class Farbschema:
    hintergrund: str    # Fläche der Seite (auch Füllung der Wolken)
    text: str
    gedaempft: str      # Nebentexte, Tiefstwerte
    kopf: str           # Kopfzeile
    kopf_text: str
    kopf_titel: str     # Seitentitel neben „Wien“
    balken: str         # Beschriftungsbalken (Tagesnamen)
    balken_text: str
    leer: str           # leerer Teil der Niederschlagsbalken
    trenner: str        # Trennlinie beim Tageswechsel
    regen: str
    # Symbole
    sonne: str
    mond: str
    wolke: str
    wolke_hinten: str
    schnee: str
    blitz: str
    nebel: str


DUNKEL = Farbschema(
    hintergrund=CHARCOAL,
    text=HAZE,
    gedaempft=CHARCOAL_25,
    kopf=VANGUARD,
    kopf_text=HAZE,
    kopf_titel=VANGUARD_30,
    balken=VANGUARD,
    balken_text=HAZE,
    leer="rgba(231,228,226,.08)",
    trenner="rgba(231,228,226,.35)",
    regen="#6EC1FF",
    sonne="#F7A21B",
    mond="#F4E3A1",
    wolke=HAZE,
    wolke_hinten="#8E8E8E",
    schnee=HAZE,
    blitz="#FFD43B",
    nebel=CHARCOAL_25,
)

HELL = Farbschema(
    hintergrund=HAZE,
    text=CHARCOAL,
    gedaempft=CHARCOAL_70,
    kopf=VANGUARD,
    kopf_text=HAZE,
    kopf_titel=VANGUARD_30,
    balken=VANGUARD,
    balken_text=HAZE,
    leer="rgba(40,40,40,.07)",
    trenner="rgba(40,40,40,.35)",
    regen="#2F7DC0",
    sonne="#E88A0C",
    mond="#A88A1E",
    wolke=CHARCOAL,
    wolke_hinten="#9A9A9A",
    schnee="#2F7DC0",
    blitz="#E8A400",
    nebel=CHARCOAL_70,
)

AKTIV = HELL
