"""
Seite „Jetzt“: aktuelles Wetter groß, rechts die nächsten vier Tage
(Aufbau wie die bisherige Widget-Ansicht mit großem Symbol).
"""

from __future__ import annotations

from .. import format as fmt
from .. import layout, symbole, wettercodes
from ..modell import Wetter
from . import teile

TITEL = "Aktuelles Wetter"

CSS = """
.jetzt { display: flex; height: 100%; padding: 30px 40px 0 40px; }
.j-lage { width: 620px; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.j-text { font-size: 56px; font-weight: 700; margin-top: 20px; text-align: center; }
.j-temp { width: 600px; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.j-gefuehlt { font-size: 46px; font-weight: 700; }
.j-wert { font-size: 230px; font-weight: 700; line-height: 1; margin: 24px 0 30px; }
.j-wert.lang { font-size: 180px; }  /* „°C“ soll nicht an die Tagesspalten stoßen */
.j-wert .einheit { font-size: 90px; vertical-align: top; position: relative; top: 26px; margin-left: 6px; }
.j-details { font-size: 34px; line-height: 1.5; text-align: center; }
.j-tage { flex: 1; display: flex; flex-direction: column; justify-content: center; }
.j-tag { display: flex; align-items: center; height: 190px; }
.j-tag-links { width: 420px; }
.j-tag .balken { font-size: 44px; height: 64px; line-height: 64px; }
.j-tag-temp { text-align: center; margin-top: 10px; }
.j-tag-temp .tmin { font-size: 36px; margin-right: 34px; }
.j-tag-temp .tmax { font-size: 50px; font-weight: 700; }
.j-tag-rechts { flex: 1; display: flex; flex-direction: column; align-items: center; }
.j-tag-rechts .regen-zeile { font-size: 26px; margin-top: 4px; }
.regen-zeile svg, .std-regen svg, .tag-regen svg { vertical-align: -3px; margin-right: 6px; }
"""


def _details(w: Wetter) -> str:
    """Die Zeilen unter der Temperatur, in der Reihenfolge, die der Nutzer festgelegt hat (2.1.2027)."""
    a = w.aktuell
    heute = w.tage_ab_heute(1)[0]
    zeilen = []
    if a.feuchte is not None:
        zeilen.append(f"Luftfeuchte {fmt.prozent(a.feuchte)}")
    # Nur noch erwartet: Die Vorhersage beginnt jetzt, gefallene Mengen kennt keine Quelle.
    zeilen.append(f"Niederschlag bis 24 Uhr {fmt.millimeter(heute.niederschlag)}")
    wind = [f"{name} {fmt.km_h(wert)}" for name, wert in (("Wind", a.wind), ("Böen", a.boeen)) if wert is not None]
    if wind:
        zeilen.append(" · ".join(wind))
    if a.uv is not None:
        zeilen.append(f"UV-Index {fmt.uv_index(a.uv)}" + (f" ({fmt.uv_stufe(a.uv)})" if fmt.runden(a.uv) else ""))
    if not a.gemessen:
        zeilen += ["Messstation ausgefallen:", "Werte aus der Vorhersage"]
    return "<br>".join(zeilen)


def html(w: Wetter) -> str:
    a = w.aktuell
    tage = w.tage_ab_heute(5)[1:]  # morgen + 3 weitere
    gefuehlt = f"Gefühlt {fmt.grad(a.gefuehlt)}C" if a.gefuehlt is not None else "&nbsp;"

    tage_html = "".join(
        '<div class="j-tag"><div class="j-tag-links">'
        f'<div class="balken">{fmt.tagesname(t.datum, w.heute)}</div>'
        f'<div class="j-tag-temp"><span class="tmin gedaempft">{fmt.grad(t.min)}</span>'
        f'<span class="tmax">{fmt.grad(t.max)}</span></div></div>'
        f'<div class="j-tag-rechts">{teile.tag_symbol(t, 110)}'
        f'<div class="regen-zeile">{teile.niederschlag(t.niederschlag, 24)}</div></div>'
        "</div>"
        for t in tage
    )
    inhalt = (
        '<div class="jetzt">'
        '<div class="j-lage">'
        f"{symbole.svg(wettercodes.symbol(a.code, a.ist_tag), 420, layout.HINTERGRUND)}"
        f'<div class="j-text">{wettercodes.text(a.code, a.ist_tag)}</div>'
        "</div>"
        '<div class="j-temp">'
        f'<div class="j-gefuehlt">{gefuehlt}</div>'
        f'<div class="{teile.wert_klasse("j-wert", a.temperatur)}">{fmt.ganzzahl(a.temperatur)}'
        '<span class="einheit">°C</span></div>'
        f'<div class="j-details gedaempft">{_details(w)}</div>'
        "</div>"
        f'<div class="j-tage">{tage_html}</div>'
        "</div>"
    )
    return layout.seite(TITEL, w, inhalt, CSS)
