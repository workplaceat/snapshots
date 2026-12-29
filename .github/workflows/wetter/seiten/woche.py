"""
Seite „7 Tage“: oben das aktuelle Wetter in einer Zeile, darunter heute und
die sechs folgenden Tage (Aufbau wie die bisherige Widget-Ansicht mit Tagesleiste).
"""

from __future__ import annotations

from .. import format as fmt
from .. import layout, symbole, wettercodes
from ..modell import Wetter
from . import teile

TITEL = "7 Tage"
ANZAHL = 7

CSS = teile.CSS + """
.w-jetzt { display: flex; align-items: center; height: 300px; padding: 0 40px; }
.w-jetzt .balken { width: 380px; font-size: 48px; height: 72px; line-height: 72px; }
.w-jetzt .w-sym { margin: 0 60px 0 90px; }
.w-temp { width: 420px; text-align: center; }
.w-temp .gefuehlt { font-size: 34px; font-weight: 700; }
.w-temp .wert { font-size: 110px; font-weight: 700; line-height: 1.05; }
.w-text { flex: 1; font-size: 52px; font-weight: 700; text-align: center; }
.w-tage { display: flex; justify-content: center; padding-top: 30px; }
.w-tage .tag { width: 248px; }
"""


def html(w: Wetter) -> str:
    a = w.aktuell
    heute = w.stand.date()
    gefuehlt = f"Gefühlt {fmt.grad(a.gefuehlt)}C" if a.gefuehlt is not None else "&nbsp;"
    tage = "".join(teile.tag_spalte(t, heute, 150) for t in w.tage_ab_heute(ANZAHL))
    inhalt = (
        '<div class="w-jetzt">'
        '<div class="balken">Jetzt</div>'
        f'<div class="w-sym">{symbole.svg(wettercodes.symbol(a.code, a.ist_tag), 190, layout.HINTERGRUND)}</div>'
        f'<div class="w-temp"><div class="gefuehlt">{gefuehlt}</div>'
        f'<div class="wert">{fmt.grad(a.temperatur)}C</div></div>'
        f'<div class="w-text">{wettercodes.text(a.code, a.ist_tag)}</div>'
        "</div>"
        f'<div class="w-tage">{tage}</div>'
    )
    return layout.seite(TITEL, w.stand, inhalt, CSS, layout.fusszeile(w))
