"""
Seite „Übersicht“: alles auf einen Blick – aktuelles Wetter, die nächsten
sechs Stunden und die nächsten fünf Tage. Für TVs, die nicht durch die
Einzelseiten wechseln.
"""

from __future__ import annotations

from .. import format as fmt
from .. import layout, symbole, wettercodes
from ..modell import Wetter
from . import teile

TITEL = "Übersicht"

CSS = teile.CSS + """
.u-oben { display: flex; height: 420px; align-items: center; padding: 0 30px; }
.u-jetzt { width: 820px; display: flex; align-items: center; }
.u-jetzt-text { margin-left: 30px; }
.u-wert { font-size: 150px; font-weight: 700; line-height: 1; }
.u-wert.lang { font-size: 124px; }
.u-lage { font-size: 44px; font-weight: 700; margin-top: 10px; }
.u-gefuehlt { font-size: 32px; margin-top: 8px; }
.u-stunden { flex: 1; display: flex; justify-content: center; }
.u-stunden .std { width: 160px; }
.u-tage { display: flex; justify-content: center; padding-top: 10px; }
.u-tage .tag { width: 330px; margin: 0 16px; }
"""


def html(w: Wetter) -> str:
    a = w.aktuell
    heute = w.stand.date()
    stunden = "".join(teile.stunden_spalte(s, 90) for s in w.naechste_stunden(6))
    tage = "".join(teile.tag_spalte(t, heute, 110) for t in w.tage_ab_heute(5))
    gefuehlt = f"Gefühlt {fmt.grad(a.gefuehlt)}C" if a.gefuehlt is not None else ""
    inhalt = (
        '<div class="u-oben">'
        '<div class="u-jetzt">'
        f"{symbole.svg(wettercodes.symbol(a.code, a.ist_tag), 300, layout.HINTERGRUND)}"
        '<div class="u-jetzt-text">'
        f'<div class="{teile.wert_klasse("u-wert", a.temperatur)}">{fmt.grad(a.temperatur)}C</div>'
        f'<div class="u-lage">{wettercodes.text(a.code, a.ist_tag)}</div>'
        f'<div class="u-gefuehlt gedaempft">{gefuehlt}</div>'
        "</div></div>"
        f'<div class="u-stunden">{stunden}</div>'
        "</div>"
        f'<div class="u-tage">{tage}</div>'
    )
    return layout.seite(TITEL, w.stand, inhalt, CSS, layout.fusszeile(w))
