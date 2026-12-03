"""Bausteine, die mehrere Seiten verwenden."""

from __future__ import annotations

from .. import format as fmt
from .. import layout, symbole, wettercodes
from ..modell import Stunde, Tag


def niederschlag(wkt: float | None, menge: float | None, tropfen_px: int) -> str:
    """Tropfen + Wahrscheinlichkeit, dahinter die Menge (nur wenn > 0)."""
    teile = [layout.tropfen(tropfen_px), f'<span class="wkt">{fmt.prozent(wkt)}</span>']
    if menge:
        teile.append(f'<span class="menge gedaempft">{fmt.millimeter(menge)}</span>')
    return "".join(teile)


def tag_symbol(tag: Tag, groesse: int) -> str:
    return symbole.svg(wettercodes.symbol(tag.code), groesse, layout.HINTERGRUND)


def stunden_symbol(stunde: Stunde, groesse: int) -> str:
    return symbole.svg(wettercodes.symbol(stunde.code, stunde.ist_tag), groesse, layout.HINTERGRUND)


def stunden_spalte(s: Stunde, symbol_px: int) -> str:
    return (
        '<div class="std">'
        f'<div class="std-zeit">{fmt.stunde(s.zeit)}</div>'
        f'<div class="std-sym">{stunden_symbol(s, symbol_px)}</div>'
        f'<div class="std-temp">{fmt.grad(s.temperatur)}</div>'
        f'<div class="std-regen">{niederschlag(s.regen_wkt, None, 22)}</div>'
        "</div>"
    )


def tag_spalte(t: Tag, heute, symbol_px: int) -> str:
    return (
        '<div class="tag">'
        f'<div class="tag-name balken">{fmt.tagesname(t.datum, heute, kurz=True)}'
        f' <span class="tag-datum">{fmt.datum_kurz(t.datum)}</span></div>'
        f'<div class="tag-sym">{tag_symbol(t, symbol_px)}</div>'
        f'<div class="tag-temp"><span class="tmin gedaempft">{fmt.grad(t.min)}</span>'
        f'<span class="tmax">{fmt.grad(t.max)}</span></div>'
        f'<div class="tag-regen">{niederschlag(t.regen_wkt, t.niederschlag, 24)}</div>'
        "</div>"
    )


# CSS für stunden_spalte() und tag_spalte(); Breiten setzt die jeweilige Seite
CSS = """
.std, .tag { display: flex; flex-direction: column; align-items: center; margin: 0 10px; }
.std-zeit { font-size: 34px; font-weight: 700; }
.std-sym { margin: 10px 0 6px; }
.std-temp { font-size: 52px; font-weight: 700; }
.std-regen { font-size: 26px; margin-top: 8px; white-space: nowrap; }
.tag .balken { width: 100%; font-size: 40px; height: 62px; line-height: 62px; }
.tag-datum { font-size: 26px; font-weight: 400; color: #B8C6D6; margin-left: 6px; }
.tag-sym { margin: 18px 0 8px; }
.tag-temp { white-space: nowrap; }
.tag-temp .tmin { font-size: 36px; margin-right: 24px; }
.tag-temp .tmax { font-size: 54px; font-weight: 700; }
.tag-regen { font-size: 26px; margin-top: 12px; white-space: nowrap; }
.tag-regen .menge { margin-left: 10px; }
.std-regen svg, .tag-regen svg { vertical-align: -3px; margin-right: 6px; }
"""
