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
  display: flex; align-items: center; justify-content: flex-end;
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


def tropfen(groesse: int) -> str:
    """Kleines Regentropfen-Symbol vor der Niederschlagsmenge."""
    return _TROPFEN.format(g=groesse)


def _quellen(temperatur: str = "") -> str:
    return f"Datenquelle: {_ADRESSEN[modell.GEOSPHERE]} · {temperatur}{_ADRESSEN[modell.METNO]} {_LIZENZ}"


QUELLE = _quellen()


def fusszeile(w: modell.Wetter) -> str:
    """Quellenangabe (Pflicht nach CC BY 4.0); bei einem Ausfall der GeoSphere auch, welche Vorhersage gezeigt wird."""
    von = w.vorhersage_von  # nur aus der Ablage
    vom = "" if von is None else f" vom {fmt.datum_kurz(von.date())}, {fmt.uhrzeit(von)} Uhr"
    temperatur = f"Temperatur: {_ADRESSEN[w.temperatur_von]} · " if w.temperatur_von else ""
    if w.quelle != modell.GEOSPHERE:
        return (f"Ersatzvorhersage{vom}: {_ADRESSEN[w.quelle]} · {temperatur}"
                f"Messwerte: {_ADRESSEN[modell.GEOSPHERE]} {_LIZENZ}")
    return (f"Vorhersage{vom} · " if vom else "") + _quellen(temperatur)


def seite(titel: str, stand: Optional[datetime], inhalt: str, css: str = "", fuss: str = QUELLE) -> str:
    """
    Vollständiges HTML-Dokument mit Kopf (Ort, Datum, Stand) und Quellenangabe.
    stand=None: Platzhalterseite ohne Datum.
    fuss: Quellenangabe, siehe fusszeile().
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
