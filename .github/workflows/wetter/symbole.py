"""
Wettersymbole als Inline-SVG (Linien-Stil wie beim bisherigen Widget).

Inline-SVG statt Bilddateien: keine zusätzlichen Abrufe, scharf in jeder Größe,
funktioniert im alten Chromium der TVs (Tizen 4.0) ohne JavaScript.
Alle Symbole sind in einem 100×100-Raster gezeichnet.
"""

from __future__ import annotations

import math

from .farben import AKTIV as _F

SONNE = _F.sonne
WOLKE = _F.wolke
WOLKE_HINTEN = _F.wolke_hinten
REGEN = _F.regen
SCHNEE = _F.schnee
BLITZ = _F.blitz
MOND = _F.mond
NEBEL = _F.nebel

# Wolke nach der Vorlage des Nutzers (30.12.2026): unten flach von x=20 bis 76, Gesamtbreite etwa 11–89, Höhe etwa
# 35–80; fünf Bögen (Radius 9,3, 10,4, 14,7, 10,4, 12,6), der höchste etwas links der Mitte.
_WOLKE_PFAD = (
    "M20.2 80A9.3 9.3 0 1 1 20.6 61.4A10.4 10.4 0 0 1 33.1 48.9A14.7 14.7 0 0 1 61.2 43.4"
    "A10.4 10.4 0 0 1 76.5 54.8A12.6 12.6 0 0 1 76.4 80Z"
)


def _wolke(hintergrund: str, x: float = 0, y: float = 0, s: float = 1, farbe: str = WOLKE) -> str:
    return (
        f'<path transform="translate({x} {y}) scale({s})" d="{_WOLKE_PFAD}" '
        f'fill="{hintergrund}" stroke="{farbe}" vector-effect="non-scaling-stroke"/>'
    )


def _sonne(cx: float, cy: float, r: float, strahlen: bool = True) -> str:
    teile = [f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{SONNE}" vector-effect="non-scaling-stroke"/>']
    if strahlen:
        for i in range(8):
            w = math.radians(i * 45)
            x1, y1 = cx + math.cos(w) * r * 1.45, cy + math.sin(w) * r * 1.45
            x2, y2 = cx + math.cos(w) * r * 1.95, cy + math.sin(w) * r * 1.95
            teile.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{SONNE}" '
                f'stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
            )
    return "".join(teile)


def _mond(cx: float, cy: float, r: float) -> str:
    # Sichel: großer Kreisbogen außen, kleinerer innen
    x0, y0 = cx + r * 0.35, cy - r * 0.94
    x1, y1 = cx + r * 0.94, cy + r * 0.35
    return (
        f'<path d="M{x0:.1f} {y0:.1f}A{r} {r} 0 1 0 {x1:.1f} {y1:.1f}'
        f'A{r * 0.78:.1f} {r * 0.78:.1f} 0 0 1 {x0:.1f} {y0:.1f}Z" fill="none" stroke="{MOND}" '
        f'stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
    )


def _tropfen(anzahl: int, farbe: str = REGEN, y: float = 78, xs: tuple[float, ...] = ()) -> str:
    xs = xs or {2: (40, 58), 3: (34, 50, 66), 4: (30, 44, 58, 72)}[anzahl]
    return "".join(
        f'<line x1="{x}" y1="{y}" x2="{x - 5}" y2="{y + 13}" stroke="{farbe}" stroke-linecap="round" '
        f'vector-effect="non-scaling-stroke"/>'
        for x in xs
    )


def _flocke(cx: float, cy: float, r: float = 5) -> str:
    teile = []
    for w in (0, 60, 120):
        a = math.radians(w)
        dx, dy = math.cos(a) * r, math.sin(a) * r
        teile.append(
            f'<line x1="{cx - dx:.1f}" y1="{cy - dy:.1f}" x2="{cx + dx:.1f}" y2="{cy + dy:.1f}" '
            f'stroke="{SCHNEE}" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
        )
    return "".join(teile)


def _flocken(xs: tuple[float, ...], y: float = 86) -> str:
    return "".join(_flocke(x, y + (6 if i % 2 else 0)) for i, x in enumerate(xs))


def _nebel() -> str:
    return "".join(
        f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{NEBEL}" stroke-linecap="round" '
        f'vector-effect="non-scaling-stroke"/>'
        for x1, x2, y in ((20, 80, 80), (14, 70, 89), (28, 86, 98))
    )


def _blitz() -> str:
    return (
        f'<path d="M54 68L44 84H54L48 98L64 78H54L60 68Z" fill="{BLITZ}" stroke="{BLITZ}" '
        f'stroke-linejoin="round" vector-effect="non-scaling-stroke"/>'
    )


def _himmel(art: str) -> str:
    """Sonne (bei Tag) oder Mond (bei Nacht) hinter einer Schauerwolke."""
    return _mond(30, 27, 13) if art.endswith("_nacht") else _sonne(30, 26, 12)


def _inhalt(art: str, hg: str) -> str:
    """Zeichnung je Symbol-Art (hg = Hintergrundfarbe, damit Wolken Sonne/Mond verdecken)."""
    oben = -12  # Wolke nach oben, wenn darunter Niederschlag gezeichnet wird
    if art == "sonnig":
        return _sonne(50, 50, 18)
    if art == "nacht":
        return _mond(50, 50, 26)
    if art == "heiter":
        return _sonne(42, 40, 16) + _wolke(hg, 42, 44, 0.62)
    if art == "teilweise_bewoelkt":
        return _sonne(33, 33, 14) + _wolke(hg, 8, 7, 0.9)
    if art == "nacht_wolke":
        return _mond(36, 34, 18) + _wolke(hg, 8, 7, 0.9)
    if art == "bedeckt":
        return _wolke(hg, 24, -6, 0.8, WOLKE_HINTEN) + _wolke(hg, -4, 6, 0.95)
    if art == "nebel":
        return _wolke(hg, 0, -16) + _nebel()
    if art == "niesel":
        return _wolke(hg, 0, oben) + _tropfen(2)
    if art == "regen":
        return _wolke(hg, 0, oben) + _tropfen(3)
    if art == "starkregen":
        return _wolke(hg, 0, oben) + _tropfen(4)
    if art in ("schauer", "schauer_nacht"):
        return _himmel(art) + _wolke(hg, 6, oben + 4, 0.92) + _tropfen(3)
    if art in ("schneeschauer", "schneeschauer_nacht"):
        return _himmel(art) + _wolke(hg, 6, oben + 4, 0.92) + _flocken((34, 50, 66))
    if art == "schneeregen":
        return _wolke(hg, 0, oben) + _tropfen(2) + _flocke(66, 88)
    if art == "schnee_leicht":
        return _wolke(hg, 0, oben) + _flocken((40, 60))
    if art == "schnee":
        return _wolke(hg, 0, oben) + _flocken((32, 50, 68))
    if art == "schnee_stark":
        return _wolke(hg, 0, oben) + _flocken((26, 42, 58, 74))
    # Gewitter: Blitz in der Mitte, Niederschlag links und rechts davon
    if art == "gewitter":
        return _wolke(hg, 0, oben - 2) + _blitz() + _tropfen(2, xs=(32, 76))
    if art == "gewitter_schneeregen":
        return _wolke(hg, 0, oben - 2) + _blitz() + _tropfen(1, xs=(32,)) + _flocke(76, 86)
    if art == "gewitter_schnee":
        return _wolke(hg, 0, oben - 2) + _blitz() + _flocke(30, 84) + _flocke(76, 86)
    return _wolke(hg)


ARTEN = (
    "sonnig", "nacht", "heiter", "teilweise_bewoelkt", "nacht_wolke", "bedeckt", "nebel",
    "niesel", "regen", "starkregen", "schauer", "schauer_nacht", "schneeregen",
    "schnee_leicht", "schnee", "schnee_stark", "schneeschauer", "schneeschauer_nacht",
    "gewitter", "gewitter_schneeregen", "gewitter_schnee",
)


def svg(art: str, groesse: int, hintergrund: str, klasse: str = "sym") -> str:
    """
    Symbol als <svg>-Element mit fester Pixelgröße.

    Die Strichstärke wächst nur leicht mit der Größe (wie beim Widget: kleine Symbole
    fein, das große Symbol etwas kräftiger).
    """
    strich = round(2.2 + groesse / 90, 1)
    return (
        f'<svg class="{klasse}" width="{groesse}" height="{groesse}" viewBox="0 -4 100 108" '
        f'fill="none" stroke-width="{strich}" aria-hidden="true">{_inhalt(art, hintergrund)}</svg>'
    )
