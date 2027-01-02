"""Bausteine, die mehrere Seiten verwenden."""

from __future__ import annotations

from .. import format as fmt
from .. import layout, symbole, wettercodes
from ..modell import Stunde, Tag


def niederschlag(menge: float | None, tropfen_px: int) -> str:
    """Tropfen + Niederschlagsmenge."""
    return f'{layout.tropfen(tropfen_px)}<span class="menge">{fmt.millimeter(menge)}</span>'


def wind(km_h: float | None, symbol_px: int) -> str:
    """Windsymbol + Windstärke."""
    return f'{layout.windsymbol(symbol_px)}<span class="menge">{fmt.km_h(km_h)}</span>'


def uv_index(wert: float | None, symbol_px: int) -> str:
    """UV-Symbol + UV-Index."""
    return f'{layout.uv_symbol(symbol_px)}<span class="menge">{fmt.uv_index(wert)}</span>'


def wert_klasse(basis: str, temperatur: float | None) -> str:
    """CSS-Klasse für die große Temperatur; dreistellig (z. B. „−24“) zusätzlich „lang“ (kleinere Schrift)."""
    return f"{basis} lang" if len(fmt.ganzzahl(temperatur)) >= 3 else basis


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
        f'<div class="std-regen">{niederschlag(s.niederschlag, 22)}</div>'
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
        f'<div class="tag-regen">{niederschlag(t.niederschlag, 24)}</div>'
        "</div>"
    )


# CSS für stunden_spalte() und tag_spalte(); Breiten setzt die jeweilige Seite
CSS = f"""
.std, .tag {{ display: flex; flex-direction: column; align-items: center; margin: 0 10px; }}
.std-zeit {{ font-size: 34px; font-weight: 700; }}
.std-sym {{ margin: 10px 0 6px; }}
.std-temp {{ font-size: 52px; font-weight: 700; }}
.std-regen {{ font-size: 26px; margin-top: 8px; white-space: nowrap; }}
.tag .balken {{ width: 100%; font-size: 40px; height: 62px; line-height: 62px; }}
.tag-datum {{ font-size: 26px; font-weight: 400; color: {layout.F.kopf_titel}; margin-left: 6px; }}
.tag-sym {{ margin: 18px 0 8px; }}
.tag-temp {{ white-space: nowrap; }}
.tag-temp .tmin {{ font-size: 36px; margin-right: 24px; }}
.tag-temp .tmax {{ font-size: 54px; font-weight: 700; }}
.tag-regen {{ font-size: 26px; margin-top: 12px; white-space: nowrap; }}
.std-regen svg, .tag-regen svg {{ vertical-align: -3px; margin-right: 6px; }}
"""
