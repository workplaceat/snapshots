"""
Seite „Nächste Stunden“: die kommenden acht Stunden als Spalten, darunter die
Niederschlagsmenge als Balken, die Windstärke und der UV-Index. Bis 02.01.2027 waren
es zwölf: Mit Wind und UV-Index wirkte die Seite so zu voll (Nutzer).
"""

from __future__ import annotations

from .. import format as fmt
from .. import layout
from ..modell import Wetter
from . import teile

ANZAHL = 8
TITEL = f"Die nächsten {ANZAHL} Stunden"
BALKEN_HOEHE = 220  # px für VOLL_MM
VOLL_MM = 4.0       # ab dieser Menge pro Stunde ist der Balken voll (kräftiger Regen)

CSS = teile.CSS + f"""
.stunden {{ display: flex; justify-content: center; padding-top: 90px; }}
.stunden .std {{ width: 214px; margin: 0 7px; }}
.std-balken {{ height: {BALKEN_HOEHE}px; width: 64px; margin-top: 18px; position: relative;
  background: {layout.F.leer}; }}
.std-balken .fuell {{ position: absolute; left: 0; right: 0; bottom: 0; background: {layout.REGEN}; }}
.std-wind {{ font-size: 26px; margin-top: 14px; white-space: nowrap; }}
.std-wind svg {{ vertical-align: -4px; margin-right: 4px; }}
.std-uv {{ font-size: 26px; margin-top: 8px; white-space: nowrap; }}
.std-uv svg {{ vertical-align: -15px; margin-right: 6px; }}
.std.neuer-tag {{ border-left: 2px dashed {layout.F.trenner}; padding-left: 8px; }}
.std-tag {{ font-size: 22px; height: 28px; }}
"""


def _spalte(s, heute, erster_neuer_tag: bool) -> str:
    menge = s.niederschlag or 0.0
    if menge < fmt.KEIN_NIEDERSCHLAG:  # wird als „0 mm“ angezeigt → kein Balken
        menge = 0.0
    hoehe = round(BALKEN_HOEHE * max(0.0, min(menge, VOLL_MM)) / VOLL_MM)
    tag = fmt.tagesname(s.zeit.date(), heute) if s.zeit.date() != heute and erster_neuer_tag else "&nbsp;"
    klasse = "std neuer-tag" if erster_neuer_tag and s.zeit.date() != heute else "std"
    return (
        f'<div class="{klasse}">'
        f'<div class="std-tag gedaempft">{tag}</div>'
        f'<div class="std-zeit">{fmt.stunde(s.zeit)}</div>'
        f'<div class="std-sym">{teile.stunden_symbol(s, 100)}</div>'
        f'<div class="std-temp">{fmt.grad(s.temperatur)}</div>'
        f'<div class="std-balken"><div class="fuell" style="height:{hoehe}px"></div></div>'
        f'<div class="std-regen">{teile.niederschlag(s.niederschlag, 22)}</div>'
        f'<div class="std-wind">{teile.wind(s.wind, 24)}</div>'
        f'<div class="std-uv">{teile.uv_index(s.uv, 48)}</div>'
        "</div>"
    )


def html(w: Wetter) -> str:
    spalten = []
    vorheriges = w.heute
    for s in w.naechste_stunden(ANZAHL):
        spalten.append(_spalte(s, w.heute, s.zeit.date() != vorheriges))
        vorheriges = s.zeit.date()
    inhalt = f'<div class="stunden">{"".join(spalten)}</div>'
    return layout.seite(TITEL, w, inhalt, CSS)
