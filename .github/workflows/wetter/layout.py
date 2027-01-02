"""
Gemeinsamer Seitenrahmen aller Wetterseiten.

Ziel: Samsung-TV mit Tizen 4.0 (≈ Chromium 56), 1920×1080, kein JavaScript.
Deshalb nur Flexbox (CSS-Grid und `gap` kennt Chromium 56 noch nicht), feste
Pixelmaße und Inline-SVG.
"""

from __future__ import annotations

import html
from typing import Optional

from . import farben, modell
from . import format as fmt

F = farben.AKTIV
HINTERGRUND = F.hintergrund
GEDAEMPFT = F.gedaempft
REGEN = F.regen

# Erkennungsmerkmal einer gültigen Wetterseite: Der Workflow übernimmt den
# veröffentlichten Stand nur, wenn er dieses Merkmal enthält.
MERKMAL = 'class="wetter"'

_ADRESSEN = {
    modell.GEOSPHERE: "GeoSphere Austria – data.hub.geosphere.at",
    modell.DWD: "Deutscher Wetterdienst – opendata.dwd.de",
    modell.METNO: "MET Norway – api.met.no",
}
_LIZENZ = "(CC BY 4.0, Daten bearbeitet)"

# Logo-Zeichen (das „r“ aus zwei Balken, wie auf der Küchendienst-Seite) als Inline-SVG
_LOGO = (
    '<svg class="logo" width="64" height="64" viewBox="0 0 170 170" aria-hidden="true">'
    f'<path d="M39 39H0V170H39ZM39 0V39H170V0Z" fill="{F.kopf_text}"/></svg>'
)

_CSS = f"""
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{
  width: 1920px; height: 1080px; overflow: hidden;
  background: {F.hintergrund}; color: {F.text};
  font-family: Roboto, "Samsung One", SamsungOne, "Tizen Sans", "Helvetica Neue", Arial, sans-serif;
  display: flex; flex-direction: column;
}}
.kopf {{
  height: 170px; flex: none; display: flex; align-items: center; padding: 0 48px;
  background: {F.kopf}; color: {F.kopf_text};
}}
.kopf .logo {{ display: block; flex: none; margin-right: 36px; }}
.kopf .ort {{ flex: 1; font-size: 52px; font-weight: 700; }}
.kopf .ort .titel {{ font-weight: 400; color: {F.kopf_titel}; margin-left: 20px; }}
.kopf .zeit {{ text-align: right; }}
.kopf .datum {{ font-size: 40px; font-weight: 700; }}
.kopf .stand {{ font-size: 30px; margin-top: 6px; color: {F.kopf_titel}; }}
main {{ flex: 1; position: relative; }}
.fuss {{
  height: 40px; flex: none; padding: 0 32px; font-size: 18px; color: {F.gedaempft};
  display: flex; align-items: center; justify-content: flex-end; text-align: right;
}}
.balken {{ background: {F.balken}; color: {F.balken_text}; text-align: center; font-weight: 700; }}
.gedaempft {{ color: {F.gedaempft}; }}
.regen {{ color: {F.regen}; }}
.sym {{ display: block; }}
"""

_TROPFEN = (
    '<svg class="tropfen" width="{g}" height="{g}" viewBox="0 0 20 20" aria-hidden="true">'
    f'<path d="M10 2C10 2 4 9.5 4 13a6 6 0 0 0 12 0C16 9.5 10 2 10 2Z" fill="{REGEN}"/></svg>'
)

# Selbst gezeichnet, im Stil der Riverty-Bediensymbole
_WINDSYMBOL = (
    '<svg class="wind" width="{g}" height="{g}" viewBox="0 0 26 26" aria-hidden="true">'
    f'<path d="M1 9.5H12.5A3.5 3.5 0 1 0 9 6M1 14.5H20.5A3.75 3.75 0 1 1 16.75 18.25M1 19.5H12" '
    f'fill="none" stroke="{F.text}" stroke-width="2.2"/></svg>'
)

# Nach der Vorlage des Nutzers (eine Sonne mit „UV“ darin), gezeichnet wie das Windsymbol. Die Buchstaben sind Linien,
# keine Schrift: So sehen sie auf jedem Gerät gleich aus
_UV_SYMBOL = (
    '<svg class="uv" width="{g}" height="{g}" viewBox="0 0 48 48" role="img" aria-label="UV-Index">'
    '<g fill="none" stroke-width="2.4">'
    f'<path d="M21.5 8.8A15.4 15.4 0 1 1 15.1 11.5'
    f'M42.8 24L47.4 24M37.3 37.3L40.5 40.5M24 42.8L24 47.4M10.7 37.3L7.5 40.5'
    f'M5.2 24L0.6 24M10.7 10.7L7.5 7.5M24 5.2L24 0.6M37.3 10.7L40.5 7.5" stroke="{F.sonne}"/>'
    f'<path d="M14.2 18V24.9A4.15 4.15 0 0 0 22.5 24.9V18M25 18L29.7 29.6L34.4 18" stroke="{F.text}"/></g></svg>'
)


def tropfen(groesse: int) -> str:
    """Kleines Regentropfen-Symbol vor der Niederschlagsmenge."""
    return _TROPFEN.format(g=groesse)


def windsymbol(groesse: int) -> str:
    """Kleines Windsymbol vor der Windstärke."""
    return _WINDSYMBOL.format(g=groesse)


def uv_symbol(groesse: int) -> str:
    """Kleine Sonne mit „UV“ darin, vor dem UV-Index. Unter etwa 40 px sind die Buchstaben nicht mehr zu lesen."""
    return _UV_SYMBOL.format(g=groesse)


def _quellen(namen: tuple[str, ...]) -> str:
    return f"Datenquelle: {' · '.join(_ADRESSEN[name] for name in namen)} {_LIZENZ}"


QUELLE = _quellen(modell.QUELLEN)


def fusszeile(w: modell.Wetter) -> str:
    """
    Quellenangabe (Pflicht nach CC BY 4.0). Davor, was gerade nicht wie sonst ist: Die Messstation ist ausgefallen, oder keine
    Quelle hat geantwortet, dann auch, von wann die Vorhersage ist.
    """
    von = w.vorhersage_von
    ohne_station = "" if w.aktuell.gemessen else "Messstation ausgefallen · "
    vom = "" if von is None else f"Vorhersage vom {fmt.datum_kurz(von.date())}, {fmt.uhrzeit(von)} Uhr · "
    return ohne_station + vom + _quellen(w.quellen)


def seite(titel: str, w: Optional[modell.Wetter], inhalt: str, css: str = "") -> str:
    """
    Vollständiges HTML-Dokument mit Kopf (Ort, Datum von heute, Stand) und Fußzeile.
    w=None: Platzhalterseite ohne Datum.
    """
    zeit, fuss = "", QUELLE
    if w is not None:
        fuss = fusszeile(w)
        zeit = (
            f'<div class="zeit"><div class="datum">{fmt.datum_lang(w.heute)}</div>'
            f'<div class="stand">Stand {fmt.uhrzeit(w.stand)} Uhr</div></div>'
        )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="de">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=1920, initial-scale=1">\n'
        '<meta http-equiv="refresh" content="1800">\n'
        f"<title>Wetter Wien – {html.escape(titel)}</title>\n"
        f"<style>{_CSS}{css}</style>\n</head>\n"
        f'<body {MERKMAL}>\n'
        f'<header class="kopf">{_LOGO}'
        f'<div class="ort">Wien<span class="titel">{html.escape(titel)}</span></div>'
        f"{zeit}</header>\n"
        f"<main>{inhalt}</main>\n"
        f'<footer class="fuss">{html.escape(fuss)}</footer>\n'
        "</body>\n</html>\n"
    )


def platzhalter(titel: str) -> str:
    """Seite für den allerersten Lauf, falls noch keine Wetterdaten geladen werden konnten."""
    inhalt = (
        '<div style="display:flex;height:100%;align-items:center;justify-content:center;'
        f'font-size:56px;color:{GEDAEMPFT}">Wetterdaten derzeit nicht verfügbar</div>'
    )
    return seite(titel, None, inhalt)
