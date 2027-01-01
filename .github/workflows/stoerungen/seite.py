# -*- coding: utf-8 -*-
"""
Seite: das HTML der Störungsseiten für die TVs (public/stoerungen/<Nummer>/).

Ziel: Samsung-TV mit Tizen 4.0 (Chromium 56), 1920×1080, kein JavaScript. Deshalb nur Flexbox mit margin (kein
CSS-Grid, kein `gap`, kein min()/clamp()), feste Pixelmaße, Logo und Pfeile als Inline-SVG, keine Abrufe.

Gestaltung wie die Küchendienst-Seite (OurRiverty): oben ein grüner Streifen, unten die grüne Leiste mit Logo-Zeichen.
Links auf Grau groß die betroffenen Linien in ihren Farben, rechts auf Weiß Überschrift, Text und der Zeitraum.
Störungen von heute („Seit 09:32“) haben einen roten Zeitraum, alles Geplante einen grünen.
"""

from __future__ import annotations

import html
import re
from datetime import datetime

from . import herkunft, linien, masse
from .meldung import Meldung

# Riverty-Farben (wie wetter/farben.py)
VANGUARD = "#527A42"
CHARCOAL = "#282828"
CHARCOAL_70 = "#686868"
HAZE = "#E7E4E2"
EMBER = "#EF706B"
GRAU = "#F3F3F4"      # Fläche links, wie auf den OurRiverty-Seiten
WEISS = "#FFFFFF"

# Erkennungsmerkmal einer gültigen Seite: Der Workflow übernimmt den veröffentlichten Stand nur damit.
MERKMAL = 'class="stoerung"'

# So heißen die Seiten in der Fußleiste: „Meldungen“, weil auch Geplantes dabei ist, nicht nur Störungen
NAME = "ÖPNV-Meldungen Wien & Pendler"

# So oft lädt sich die Seite selbst neu, in Sekunden. Kürzer als auf den anderen Seiten (1800), weil es hier um
# aktuelle Störungen geht; noch kürzer brächte nichts, so lange darf der Browser eine Seite von GitHub Pages behalten.
NEU_LADEN = 600

# Logo-Zeichen (das „r“ aus zwei Balken) in der Fußleiste, so groß wie auf den OurRiverty-Seiten
_LOGO = (
    '<svg class="logo" width="24" height="24" viewBox="0 0 170 170" aria-hidden="true">'
    f'<path d="M39 39H0V170H39ZM39 0V39H170V0Z" fill="{HAZE}"/></svg>'
)

# Pfeile als Zeichnung: Ob die Schrift des TVs sie enthält, ist nicht bekannt, und „↔“ erscheint auf manchen
# Geräten als buntes Emoji.
_PFEIL_SVG = (
    '<svg class="pfeil" viewBox="0 0 26 16" role="img" aria-label="{name}">'
    '<path d="{weg}" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" '
    'stroke-linejoin="round"/></svg>'
)
_PFEILE = {
    "→": _PFEIL_SVG.format(name="nach", weg="M2 8H24M17.5 2L24 8L17.5 14"),
    "↔": _PFEIL_SVG.format(name="und zurück", weg="M2 8H24M17.5 2L24 8L17.5 14M8.5 2L2 8L8.5 14"),
}

_CSS = f"""
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{
  width: {masse.BREITE}px; height: {masse.HOEHE}px; overflow: hidden;
  background: {WEISS}; color: {CHARCOAL};
  font-family: Roboto, "Samsung One", SamsungOne, "Tizen Sans", "Helvetica Neue", Arial, sans-serif;
  display: flex; flex-direction: column;
}}
.streifen {{ height: {masse.STREIFEN}px; flex: none; background: {VANGUARD}; }}
.flaeche {{ flex: 1; display: flex; overflow: hidden; }}
.linien {{ width: {masse.LINKS_BREITE}px; flex: none; display: flex; align-items: center; background: {GRAU}; }}
.kacheln {{ width: 100%; display: flex; flex-wrap: wrap; justify-content: center; }}
.linie {{
  flex: none; margin: {masse.KACHEL_ABSTAND}px; border-radius: 16px; display: flex; align-items: center;
  justify-content: center; font-weight: 700; line-height: 1; white-space: nowrap;
}}
.meldung {{
  flex: 1; min-width: 0; position: relative;
  display: flex; flex-direction: column; align-items: flex-start; justify-content: center;
  padding: {masse.RAND_OBEN}px {masse.RAND_RECHTS}px {masse.RAND_UNTEN}px {masse.RAND_LINKS}px;
}}
.titel {{
  width: 100%; margin: 0; color: {VANGUARD}; font-weight: 700; line-height: {masse.ZEILENHOEHE_TITEL};
  word-wrap: break-word;
}}
.text {{ width: 100%; margin: {masse.ABSTAND_TEXT}px 0 0; line-height: {masse.ZEILENHOEHE_TEXT}; word-wrap: break-word; }}
.zeit {{
  height: {masse.ZEIT_HOEHE}px; margin-top: {masse.ABSTAND_ZEIT}px; padding: 0 36px; border-radius: 12px; display: flex;
  align-items: center; background: {VANGUARD}; color: {HAZE}; font-size: 48px; font-weight: 700; white-space: nowrap;
}}
.zeit.heute {{ background: {EMBER}; color: {CHARCOAL}; }}
.fest {{ display: inline-block; }}
.pfeil {{ width: .95em; height: .585em; vertical-align: -.01em; }}
.herkunft {{
  position: absolute; left: {masse.RAND_LINKS}px; right: {masse.RAND_RECHTS}px; bottom: 16px;
  font-size: 20px; color: {CHARCOAL_70};
}}
.hinweis {{
  flex: 1; display: flex; align-items: center; justify-content: center; background: {GRAU}; color: {CHARCOAL_70};
  font-size: 64px; text-align: center;
}}
.leiste {{
  height: {masse.LEISTE}px; flex: none; display: flex; align-items: center; padding: 0 48px 0 51px;
  background: {VANGUARD}; color: {HAZE}; font-size: 28px; font-weight: 700;
}}
.leiste .logo {{ display: block; flex: none; margin-right: 28px; }}
.leiste .name {{ flex: 1; }}
.leiste .nummer {{ flex: none; }}
.leiste .stand {{ flex: 1; margin-left: 52px; text-align: right; }}
"""


def _mit_pfeilen(text: str) -> str:
    """Maskiert den Text und zeichnet die Pfeile; ein Pfeil bleibt bei dem Wort davor (nie am Zeilenanfang)."""
    return re.sub(
        r"(?:(\S+) )?([→↔])",
        lambda m: f'<span class="fest">{m.group(1)} {_PFEILE[m.group(2)]}</span>' if m.group(1) else _PFEILE[m.group(2)],
        html.escape(text),
    )


def _titel(stuecke: tuple[str, ...]) -> str:
    """
    Der Titel; Stücke aus mehreren Wörtern (Stationen einer Strecke) bleiben beisammen. Dafür sorgt „inline-block“:
    Anders als „nowrap“ bricht es doch noch um, wenn ein Stück allein breiter als die Zeile ist, statt abzuschneiden.
    """
    return " ".join(
        f'<span class="fest">{_mit_pfeilen(stueck)}</span>' if " " in stueck else _mit_pfeilen(stueck)
        for stueck in stuecke
    )


def _linien(alle: tuple[str, ...]) -> str:
    if len(alle) > masse.MAX_LINIEN:
        alle = (*alle[:masse.MAX_LINIEN - 1], "…")
    groesse = masse.kachel(alle)
    kacheln = []
    for linie in alle:
        flaeche, schrift = linien.farben(linie)
        kacheln.append(
            f'<div class="linie" style="width:{groesse.breite}px;height:{groesse.hoehe}px;'
            f'font-size:{groesse.schrift}px;background:{flaeche};color:{schrift}">{html.escape(linie)}</div>'
        )
    # Eigene Hülle zum senkrechten Zentrieren: „align-content“ wirkt in Chromium 56 bei nur einer Reihe nicht
    return f'<div class="linien"><div class="kacheln">{"".join(kacheln)}</div></div>'


def _zeit(zeit: str) -> str:
    """Der Zeitraum; rot, wenn die Störung heute begonnen hat („Seit 09:32“, „Seit heute“)."""
    if not zeit:
        return ""
    heute = re.fullmatch(r"Seit\s(?:\d{1,2}:\d{2}|heute)", zeit)
    return f'<div class="zeit{" heute" if heute else ""}">{html.escape(zeit)}</div>'


def _dokument(inhalt: str, titel: str, nummer: str = "", stand: datetime | None = None, lizenz: str = "") -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="de">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=1920, initial-scale=1">\n'
        f'<meta http-equiv="refresh" content="{NEU_LADEN}">\n'
        f"<title>{html.escape(titel)}</title>\n"
        + (f'<link rel="license" href="{lizenz}">\n' if lizenz else "")
        + f"<style>{_CSS}</style>\n</head>\n"
        f"<body {MERKMAL}>\n"
        '<div class="streifen"></div>\n'
        f'<main class="flaeche">{inhalt}</main>\n'
        f'<footer class="leiste">{_LOGO}<div class="name">{html.escape(NAME)}</div>'
        f'<div class="nummer">{html.escape(nummer)}</div>'
        f'<div class="stand">{f"Stand {stand:%d.%m.%Y}, {stand:%H:%M} Uhr" if stand else ""}</div></footer>\n'
        "</body>\n</html>\n"
    )


def meldungsseite(meldung: Meldung, nummer: int, gesamt: int, stand: datetime, nur_geplant: bool = False) -> str:
    """
    Eine Meldung. nummer/gesamt: „Meldung 3 von 10“, stand: wann der Feed erstellt wurde, nur_geplant: Der Feed ist
    ausgefallen oder steht still, und aktuelle Störungen fehlen; das steht dann in der Fußleiste.
    """
    kennzeichen = linien.kennzeichen(meldung.linien, meldung.titel, meldung.quelle)
    satz = masse.satz(meldung.titel, meldung.text, bool(meldung.zeit), bool(kennzeichen))
    inhalt = [
        _linien(kennzeichen) if kennzeichen else "",
        '<div class="meldung">',
        f'<h1 class="titel" style="font-size:{satz.titel_px}px">{_titel(satz.titel_stuecke)}</h1>',
        f'<p class="text" style="font-size:{satz.text_px}px">{_mit_pfeilen(meldung.text)}</p>' if meldung.text else "",
        _zeit(meldung.zeit),
        f'<div class="herkunft">{html.escape(herkunft.angabe(meldung.quelle))}</div>',
        "</div>",
    ]
    return _dokument("".join(inhalt), f"{NAME} – Meldung {nummer}", f"Meldung {nummer} von {gesamt}{' (nur Geplantes)' if nur_geplant else ''}", stand,
                     herkunft.lizenz_link(meldung.quelle))


def leerseite(stand: datetime) -> str:
    """Der Feed ist da, enthält aber keine Meldung."""
    return _dokument('<div class="hinweis">Derzeit sind keine Störungen gemeldet.</div>', NAME, stand=stand)


def platzhalter() -> str:
    """Falls der Feed nicht zu haben ist oder stillsteht und es auch nichts Geplantes gibt, ebenso für den allerersten Lauf."""
    return _dokument('<div class="hinweis">Störungsmeldungen derzeit nicht verfügbar</div>', NAME)


def uebersicht(anzahl: int, feed_url: str) -> str:
    """Linkliste aller Seiten (public/stoerungen/index.html) mit den vollständigen Hinweisen zur Herkunft."""
    links = "\n".join(f'  <li><a href="./{n}/">Meldung {n}</a></li>' for n in range(1, anzahl + 1))
    return (
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{html.escape(NAME)}</title>\n"
        "<style>body{font-family:Arial,Helvetica,sans-serif;padding:24px;background:#111;color:#eee} "
        "a{color:#7bd} ul{line-height:1.8}</style>\n"
        f"<h1>{html.escape(NAME)}</h1>\n<ul>\n{links}\n</ul>\n"
        f'<p>Inoffiziell, ohne Gewähr. Alle Meldungen stammen aus dem <a href="{feed_url}">RSS-Feed</a> und sind '
        f'gekürzt und bearbeitet. Quellen: Wiener Linien und Stadt Wien – data.wien.gv.at (<a href="{herkunft.CC_BY}">'
        f'CC BY 4.0</a>), © ÖBB. Verspätungen der S-Bahn – {html.escape(herkunft.angabe("VOR/VAO"))}. '
        f'Näheres in den <a href="{herkunft.HINWEISE}">Hinweisen zum Feed</a>.</p>\n'
    )
