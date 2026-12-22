# -*- coding: utf-8 -*-
"""
Maße: wie groß Linienkacheln und Schrift sein dürfen, damit jede Meldung ins Bild passt.

Ohne JavaScript kann die Seite nicht nachmessen. Die Größen werden deshalb hier aus der Länge der Texte geschätzt:
so groß wie möglich (gelesen wird aus der Entfernung), aber lieber etwas zu klein als abgeschnitten. Die Schrift
des TVs ist nicht genau bekannt, die angenommenen Zeichenbreiten sind daher großzügig.
"""

from __future__ import annotations

import re
from typing import NamedTuple

BREITE, HOEHE = 1920, 1080
STREIFEN, LEISTE = 9, 65           # grüne Leisten oben und unten wie auf der Küchendienst-Seite
LINKS_BREITE = 560                 # graue Fläche mit den Linien
RAND_LINKS, RAND_RECHTS = 90, 70   # rund um den Text auf der weißen Fläche
RAND_OBEN, RAND_UNTEN = 56, 72     # unten steht die Quellenangabe
ABSTAND_TEXT, ABSTAND_ZEIT = 36, 48
ZEIT_HOEHE = 88

ZEILENHOEHE_TITEL, ZEILENHOEHE_TEXT = 1.12, 1.36

# Mittlere Breite eines Zeichens als Anteil der Schriftgröße (mit Reserve)
_BREITE_FETT, _BREITE_NORMAL, _BREITE_KACHEL, _BREITE_WORT = 0.60, 0.54, 0.70, 0.61
# Bricht der Titel in einer noch breiteren Schrift einmal öfter um als gedacht, muss die Meldung trotzdem passen. Dafür
# dürfen die Ränder oben und unten zusammen um so viel schmaler werden
_BREITE_FETT_HOECHSTENS, _RAND_RESERVE = 0.70, 32

_TITEL_GROESSEN = ((2, range(100, 71, -4)), (3, range(84, 47, -4)))   # (Zeilen höchstens, Größen)
_TEXT_GROESSEN = range(60, 31, -2)

PFEILE = "→↔"


class Kachel(NamedTuple):
    breite: int
    hoehe: int
    schrift: int


class Satz(NamedTuple):
    """Größen einer Meldung und der Titel in Stücken, die nicht umbrechen sollen."""
    titel_px: int
    titel_stuecke: tuple[str, ...]
    text_px: int


# ---- Linienkacheln links -------------------------------------------------------------------------------------------

MAX_LINIEN = 36
KACHEL_ABSTAND = 10   # ringsum
_KACHEL_LUFT = 0.86   # so viel der Breite darf das Kürzel einnehmen
_WORT = (480, 200, 130)   # Breite, Höhe und größte Schrift, wenn statt der Linien ein Wort dasteht („Baustelle“)
_KACHEL_BREITEN = {1: 400, 2: 236, 3: 156, 4: 114}
# (Linien höchstens, Spalten, Höhe der Kachel, Schriftgröße höchstens)
_KACHEL_STUFEN = ((1, 1, 280, 200), (2, 1, 230, 150), (3, 1, 200, 130), (6, 2, 180, 110), (8, 2, 160, 100),
                  (12, 3, 136, 72), (18, 3, 116, 64), (MAX_LINIEN, 4, 80, 44))


def kachel(kennzeichen: tuple[str, ...]) -> Kachel:
    """Größe der Kacheln (alle gleich groß): je weniger Linien, desto größer; das längste Kürzel passt hinein."""
    if any(zeichen.islower() for zeichen in kennzeichen[0]):   # Linien haben nur Großbuchstaben und Ziffern
        (breite, hoehe, schrift), breite_zeichen = _WORT, _BREITE_WORT
    else:
        _, spalten, hoehe, schrift = next(stufe for stufe in _KACHEL_STUFEN if len(kennzeichen) <= stufe[0])
        breite, breite_zeichen = _KACHEL_BREITEN[spalten], _BREITE_KACHEL
    laengstes = max(len(k) for k in kennzeichen)
    return Kachel(breite, hoehe, min(schrift, int(breite * _KACHEL_LUFT / (laengstes * breite_zeichen))))


# ---- Titel und Text ------------------------------------------------------------------------------------------------


def _zeichen(platz: int, px: int, breite: float) -> int:
    """So viele Zeichen passen in eine Zeile."""
    return max(1, int(platz / (px * breite)))


def _zeilen(stuecke: tuple[str, ...], zeichen: int) -> int:
    """Zahl der Zeilen, wenn nur zwischen den Stücken umgebrochen wird, in einem Stück nur, wenn es zu lang ist."""
    zeilen, laenge = 1, 0
    for stueck in stuecke:
        if laenge and laenge + 1 + len(stueck) > zeichen:
            zeilen, laenge = zeilen + 1, 0
        laenge += len(stueck) + (1 if laenge else 0)
        if laenge > zeichen:
            zeilen, laenge = zeilen + 1, zeichen
    return zeilen


def stuecke(titel: str, zeichen: int) -> tuple[str, ...]:
    """
    Zerlegt einen Titel in Stücke, zwischen denen umgebrochen werden darf: Wörter, bei einer Strecke
    („Wien Hütteldorf ↔ Wien Meidling“) ganze Stationen, soweit sie in eine Zeile passen. Ein Pfeil oder
    Schrägstrich bleibt immer beim Stück davor.
    """
    if not any(pfeil in titel for pfeil in PFEILE):
        return tuple(titel.split(" "))
    ergebnis: list[str] = []
    for station in re.split(rf"(?<=[{PFEILE}/]) ", titel):
        ergebnis.extend([station] if len(station) <= zeichen else re.split(rf" (?![{PFEILE}/])", station))
    return tuple(ergebnis)


def _titel_px(titel: str, platz: int) -> int:
    for zeilen, groessen in _TITEL_GROESSEN:
        for px in groessen:
            zeichen = _zeichen(platz, px, _BREITE_FETT)
            teile = stuecke(titel, zeichen)
            if max(len(teil) for teil in teile) <= zeichen and _zeilen(teile, zeichen) <= zeilen:
                return px
    return _TITEL_GROESSEN[-1][1][-1]


def satz(titel: str, text: str, mit_zeit: bool, mit_linien: bool) -> Satz:
    """Größen für eine Meldung: erst der Titel, dann der Text so groß, wie der übrige Platz erlaubt."""
    platz = BREITE - (LINKS_BREITE if mit_linien else 0) - RAND_LINKS - RAND_RECHTS
    titel_px = _titel_px(titel, platz)
    zeichen = _zeichen(platz, titel_px, _BREITE_FETT)
    teile = stuecke(titel, zeichen)
    zeilen, zeile = _zeilen(teile, zeichen), titel_px * ZEILENHOEHE_TITEL
    frei = HOEHE - STREIFEN - LEISTE - RAND_OBEN - RAND_UNTEN - ABSTAND_TEXT - zeilen * zeile
    if _zeilen(teile, _zeichen(platz, titel_px, _BREITE_FETT_HOECHSTENS)) > zeilen:
        frei -= max(0, zeile - _RAND_RESERVE)
    frei -= ABSTAND_ZEIT + ZEIT_HOEHE if mit_zeit else 0
    woerter = tuple(text.split(" "))
    text_px = next(
        (px for px in _TEXT_GROESSEN
         if _zeilen(woerter, _zeichen(platz, px, _BREITE_NORMAL)) * px * ZEILENHOEHE_TEXT <= frei),
        _TEXT_GROESSEN[-1],
    )
    return Satz(titel_px, teile, text_px)
