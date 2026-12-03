"""
Gemeinsamer Seitenrahmen aller Wetterseiten.

Ziel: Samsung-TV mit Tizen 4.0 (≈ Chromium 56), 1920×1080, kein JavaScript.
Deshalb nur Flexbox (CSS-Grid und `gap` kennt Chromium 56 noch nicht), feste
Pixelmaße und Inline-SVG.
"""

from __future__ import annotations

import html
from datetime import datetime
from typing import Optional

from . import format as fmt

HINTERGRUND = "#2C4159"   # Fläche (wie beim bisherigen Widget)
BALKEN = "#1F2D3D"        # dunkle Beschriftungsbalken
GEDAEMPFT = "#B8C6D6"     # Nebentexte
REGEN = "#6EC1FF"

# Erkennungsmerkmal einer gültigen Wetterseite: Der Workflow übernimmt den
# veröffentlichten Stand nur, wenn er dieses Merkmal enthält.
MERKMAL = 'class="wetter"'

QUELLE = "Datenquelle: GeoSphere Austria – data.hub.geosphere.at · MET Norway – api.met.no (CC BY 4.0)"

_CSS = f"""
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{
  width: 1920px; height: 1080px; overflow: hidden;
  background: {HINTERGRUND}; color: #fff;
  font-family: Roboto, "Samsung One", SamsungOne, "Tizen Sans", "Helvetica Neue", Arial, sans-serif;
  display: flex; flex-direction: column;
}}
.kopf {{
  height: 170px; flex: none; position: relative;
  background: linear-gradient(180deg, #0B4A82 0%, #2F6FAE 60%, #6C9FD0 100%);
  border-bottom: 6px solid #fff;
}}
.kopf .ort {{
  position: absolute; left: 0; top: 46px; width: 960px; height: 80px;
  background: {BALKEN}; display: flex; align-items: center; justify-content: center;
  font-size: 46px; font-weight: 700;
}}
.kopf .ort .titel {{ font-weight: 400; color: {GEDAEMPFT}; margin-left: 18px; }}
.kopf .zeit {{
  position: absolute; right: 48px; top: 40px; text-align: right;
  text-shadow: 0 2px 6px rgba(0,0,0,.45);
}}
.kopf .datum {{ font-size: 40px; font-weight: 700; }}
.kopf .stand {{ font-size: 30px; margin-top: 6px; }}
main {{ flex: 1; position: relative; }}
.fuss {{
  height: 40px; flex: none; padding: 0 32px; font-size: 18px; color: {GEDAEMPFT};
  display: flex; align-items: center; justify-content: flex-end;
}}
.balken {{ background: {BALKEN}; text-align: center; font-weight: 700; }}
.gedaempft {{ color: {GEDAEMPFT}; }}
.regen {{ color: {REGEN}; }}
.sym {{ display: block; }}
"""

_TROPFEN = (
    '<svg class="tropfen" width="{g}" height="{g}" viewBox="0 0 20 20" aria-hidden="true">'
    f'<path d="M10 2C10 2 4 9.5 4 13a6 6 0 0 0 12 0C16 9.5 10 2 10 2Z" fill="{REGEN}"/></svg>'
)


def tropfen(groesse: int) -> str:
    """Kleines Regentropfen-Symbol vor der Niederschlagswahrscheinlichkeit."""
    return _TROPFEN.format(g=groesse)


def seite(titel: str, stand: Optional[datetime], inhalt: str, css: str = "") -> str:
    """
    Vollständiges HTML-Dokument mit Kopf (Ort, Datum, Stand) und Quellenangabe.
    stand=None: Platzhalterseite ohne Datum.
    """
    zeit = ""
    if stand is not None:
        zeit = (
            f'<div class="zeit"><div class="datum">{fmt.datum_lang(stand.date())}</div>'
            f'<div class="stand">Stand {fmt.uhrzeit(stand)} Uhr</div></div>'
        )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="de">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=1920, initial-scale=1">\n'
        '<meta http-equiv="refresh" content="1800">\n'
        f"<title>Wetter Wien – {html.escape(titel)}</title>\n"
        f"<style>{_CSS}{css}</style>\n</head>\n"
        f'<body {MERKMAL}>\n'
        '<header class="kopf">'
        f'<div class="ort">Wien<span class="titel">{html.escape(titel)}</span></div>'
        f"{zeit}</header>\n"
        f"<main>{inhalt}</main>\n"
        f'<footer class="fuss">{html.escape(QUELLE)}</footer>\n'
        "</body>\n</html>\n"
    )


def platzhalter(titel: str) -> str:
    """Seite für den allerersten Lauf, falls noch keine Wetterdaten geladen werden konnten."""
    inhalt = (
        '<div style="display:flex;height:100%;align-items:center;justify-content:center;'
        f'font-size:56px;color:{GEDAEMPFT}">Wetterdaten derzeit nicht verfügbar</div>'
    )
    return seite(titel, None, inhalt)
