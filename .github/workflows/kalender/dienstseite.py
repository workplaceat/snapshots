# -*- coding: utf-8 -*-
"""
Dienstseite: wer diese Woche Küchendienst hat, als HTML für die TVs (public/kuechendienst/).

Ziel: Samsung-TV mit Tizen 4.0 (Chromium 56), 1920×1080, kein JavaScript. Deshalb nur Flexbox mit
margin (kein CSS-Grid, kein `gap`, kein min()/clamp()), feste Pixelmaße, Logo als Inline-SVG.

Gestaltung nach dem Riverty-Styleguide: Kopfzeile in Vanguard mit dem Logo-Zeichen in Haze (wie die
Wetterseiten). Darunter links auf Haze die Überschrift „Folgendes Team hat diese Woche Küchendienst:“ in
Vanguard und je Dienst eine Karte (Küche im Vanguard-Balken, darunter groß, wer Dienst hat, und an welchen
Tagen), rechts ein Mosaik aus Kacheln in Ember, Vanguard, Charcoal und Haze mit Pixel-Symbolen
(kuechenbilder.py). So vom Nutzer gewünscht (18.12.2026): eigene Kopfzeile und Karten mit seinem Entwurf
kombiniert. Die Schriftgröße richtet sich nach der Zahl der Karten und der Länge des Namens, damit auch
lange Teamnamen ins Bild passen.
"""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from typing import List

from .dienste import Dienst, tage_text
from .kuechenbilder import svg

# Riverty-Farben (wie wetter/farben.py)
VANGUARD = "#527A42"
VANGUARD_30 = "#CBD7C6"
CHARCOAL = "#282828"
CHARCOAL_70 = "#686868"
HAZE = "#E7E4E2"
HAZE_50 = "#F3F1F0"
EMBER = "#EF706B"

# Mosaik rechts: drei Spalten; die mittlere ist eine durchgehende Kachel mit dem Geschirrspüler.
# Je Kachel (Hintergrund, Farbe des Symbols, Symbol)
MOSAIK_BREITE = 780
_SPALTE_LINKS = ((EMBER, HAZE, "tasse"), (HAZE_50, VANGUARD, "spruehflasche"), (CHARCOAL, HAZE, "kuehlschrank"))
_SPALTE_MITTE = (VANGUARD, HAZE, "geschirrspueler")
_SPALTE_RECHTS = ((CHARCOAL, HAZE, "mistkuebel"), (HAZE_50, VANGUARD, "apfel"), (EMBER, HAZE, "kuechenrolle"))
# Funkeln um den Geschirrspüler: (links, oben, Größe) in Pixeln innerhalb der mittleren Spalte
_FUNKELN = ((105, 115, 150), (20, 170, 150), (115, 665, 150), (20, 735, 150))

# Erkennungsmerkmal einer gültigen Seite: Der Workflow übernimmt den veröffentlichten Stand nur damit.
MERKMAL = 'class="kuechendienst"'

KEIN_NAME = "nicht eingetragen"

MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember")

# Logo-Zeichen (das „r“ aus zwei Balken) wie auf den Wetterseiten
_LOGO = (
    '<svg class="logo" width="64" height="64" viewBox="0 0 170 170" aria-hidden="true">'
    f'<path d="M39 39H0V170H39ZM39 0V39H170V0Z" fill="{HAZE}"/></svg>'
)

_CSS = f"""
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{
  width: 1920px; height: 1080px; overflow: hidden;
  background: {HAZE}; color: {CHARCOAL};
  font-family: Roboto, "Samsung One", SamsungOne, "Tizen Sans", "Helvetica Neue", Arial, sans-serif;
  display: flex; flex-direction: column;
}}
.kopf {{
  height: 170px; flex: none; display: flex; align-items: center; padding: 0 48px;
  background: {VANGUARD}; color: {HAZE};
}}
.kopf .logo {{ display: block; flex: none; margin-right: 36px; }}
.kopf .titel {{ flex: 1; font-size: 52px; font-weight: 700; }}
.kopf .titel .zusatz {{ font-weight: 400; color: {VANGUARD_30}; margin-left: 20px; }}
.kopf .woche {{ text-align: right; font-size: 40px; font-weight: 700; }}
.flaeche {{ flex: 1; display: flex; }}
.links {{ flex: 1; display: flex; flex-direction: column; overflow: hidden; }}
.ueberschrift {{
  flex: none; padding: 56px 64px 0; text-align: center; color: {VANGUARD};
  font-size: 68px; font-weight: 700; line-height: 1.12;
}}
.karten {{
  flex: 1; display: flex; flex-wrap: wrap; align-items: stretch; align-content: center;
  justify-content: center; padding: 16px 44px;
}}
.mosaik {{ width: {MOSAIK_BREITE}px; flex: none; display: flex; }}
.spalte {{ flex: 1 1 0; display: flex; flex-direction: column; position: relative; }}
.kachel {{ flex: 1 1 0; display: flex; align-items: center; justify-content: center; }}
.funkeln {{ position: absolute; }}
.pixel {{ display: block; }}
.dienst {{
  margin: 20px; background: {HAZE_50}; border-radius: 12px; overflow: hidden;
  box-shadow: 0 10px 30px rgba(40,40,40,.10);
  display: flex; flex-direction: column;
}}
.inhalt {{ flex: 1; display: flex; flex-direction: column; justify-content: center; }}
.kueche {{
  background: {VANGUARD}; color: {HAZE}; font-weight: 700; text-align: center;
  padding: 18px 32px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}}
.wer {{
  padding: 48px 24px 12px; text-align: center; font-weight: 700; line-height: 1.1;
  word-wrap: break-word;
}}
.tage {{ padding: 0 16px 44px; text-align: center; color: {CHARCOAL_70}; }}
.eng .ueberschrift {{ padding-top: 36px; font-size: 54px; }}
.eng .dienst {{ margin: 14px 20px; }}
.eng .kueche {{ padding: 10px 20px; }}
.eng .wer {{ padding: 20px 20px 8px; }}
.eng .tage {{ padding: 0 20px 20px; }}
.leer {{ font-size: 52px; color: {CHARCOAL_70}; text-align: center; padding: 0 40px; }}
.fuss {{
  height: 40px; flex: none; padding: 0 32px; font-size: 18px; color: {CHARCOAL_70};
  display: flex; align-items: center; justify-content: flex-start;
}}
"""


def _masse(anzahl: int) -> tuple[int, int, int]:
    """(Kartenbreite, Schriftgröße Wer, Schriftgröße Küche/Tage) je nach Zahl der Karten (links 1140 px)."""
    if anzahl <= 1:
        return 760, 112, 44
    if anzahl == 2:
        return 460, 88, 36
    if anzahl == 3:
        return 300, 64, 26
    if anzahl == 4:
        return 460, 64, 30
    return 300, 56, 26   # ab 5: drei je Zeile


# Platz für den Namen in einer Karte (Breite minus Innenabstand) und die geschätzte Breite eines Zeichens
# (fette Schrift, Großbuchstaben eingerechnet, als Anteil der Schriftgröße). Lieber etwas zu klein als ein
# Wort, das mitten im Wort umbricht.
_INNENABSTAND = 48
_ZEICHENBREITE = 0.72
_ZEILEN = 3


def _groesse_wer(wer: str, basis: int, breite: int) -> int:
    """
    Schriftgröße für einen Namen: kurze Namen in einer Zeile (bis auf 65 % der Grundgröße verkleinert),
    sonst so, dass das längste Wort in eine Zeile und der Name in höchstens drei Zeilen passt.
    """
    platz = breite - _INNENABSTAND
    eine_zeile = int(platz / (_ZEICHENBREITE * max(len(wer), 1)))
    if eine_zeile >= basis * 65 // 100:
        return min(basis, eine_zeile)
    laengstes = max((len(w) for w in wer.split()), default=1)
    groesse = min(basis, int(platz / (_ZEICHENBREITE * laengstes)))
    zeilen = (len(wer) * _ZEICHENBREITE * groesse) / platz
    if zeilen > _ZEILEN:
        groesse = int(groesse * _ZEILEN / zeilen)
    return max(groesse, 24)


def wochen_text(montag: date) -> str:
    """„14.–18. Dezember 2026“, über einen Monatswechsel „30. November – 4. Dezember 2026“."""
    freitag = montag + timedelta(days=4)
    if montag.month == freitag.month:
        return f"{montag.day}.–{freitag.day}. {MONATE[freitag.month - 1]} {freitag.year}"
    links = f"{montag.day}. {MONATE[montag.month - 1]}"
    if montag.year != freitag.year:
        links += f" {montag.year}"
    return f"{links} – {freitag.day}. {MONATE[freitag.month - 1]} {freitag.year}"


def _karte(dienst: Dienst, montag: date, breite: int, wer_px: int, klein_px: int) -> str:
    teile = [f'<section class="dienst" style="width:{breite}px">']
    if dienst.kueche:
        teile.append(f'<div class="kueche" style="font-size:{klein_px}px">{html.escape(dienst.kueche)}</div>')
    wer = dienst.wer or KEIN_NAME
    teile.append('<div class="inhalt">')
    teile.append(f'<div class="wer" style="font-size:{wer_px}px">{html.escape(wer)}</div>')
    teile.append(f'<div class="tage" style="font-size:{klein_px}px">{html.escape(tage_text(dienst.tage, montag))}</div>')
    teile.append("</div></section>")
    return "".join(teile)


def mosaik() -> str:
    """Das Kachelmosaik rechts (immer gleich)."""
    def kacheln(spalte, groesse):
        return "".join(
            f'<div class="kachel" style="background:{hg}">{svg(name, farbe, groesse)}</div>'
            for hg, farbe, name in spalte
        )
    hg, farbe, name = _SPALTE_MITTE
    funkeln = "".join(
        f'<div class="funkeln" style="left:{x}px;top:{y}px">{svg("funkeln", HAZE, g)}</div>'
        for x, y, g in _FUNKELN
    )
    return (
        '<aside class="mosaik">'
        f'<div class="spalte">{kacheln(_SPALTE_LINKS, 220)}</div>'
        f'<div class="spalte">{funkeln}<div class="kachel" style="background:{hg}">{svg(name, farbe, 240)}</div></div>'
        f'<div class="spalte">{kacheln(_SPALTE_RECHTS, 220)}</div>'
        "</aside>"
    )


def _dokument(kopf_rechts: str, zusatz: str, inhalt: str, fuss: str, eng: bool = False) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="de">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=1920, initial-scale=1">\n'
        '<meta http-equiv="refresh" content="1800">\n'
        "<title>Küchendienst</title>\n"
        f"<style>{_CSS}</style>\n</head>\n"
        f"<body {MERKMAL}>\n"
        f'<header class="kopf">{_LOGO}'
        f'<div class="titel">Küchendienst<span class="zusatz">{zusatz}</span></div>'
        f'<div class="woche">{kopf_rechts}</div></header>\n'
        f'<main class="flaeche"><div class="links{" eng" if eng else ""}">{inhalt}'
        f'<footer class="fuss">{fuss}</footer></div>{mosaik()}</main>\n'
        "</body>\n</html>\n"
    )


def ueberschrift(dienste: List[Dienst]) -> str:
    """„Folgendes Team hat …“, bei mehreren Teams „Folgende Teams haben …“."""
    if len({d.wer for d in dienste}) > 1:
        return "Folgende Teams haben diese Woche Küchendienst:"
    return "Folgendes Team hat diese Woche Küchendienst:"


def render_dienstseite(dienste: List[Dienst], montag: date, jetzt: datetime) -> str:
    kalenderwoche = montag.isocalendar()[1]
    if dienste:
        breite, basis, klein_px = _masse(len(dienste))
        # Namen möglichst gleich groß: die Größe des Namens, der am meisten Verkleinerung braucht, aber nicht
        # unter 60 % der Grundgröße; ein noch längerer Name wird nur in seiner eigenen Karte kleiner.
        gemeinsam = max(min(_groesse_wer(d.wer or KEIN_NAME, basis, breite) for d in dienste), basis * 60 // 100)
        karten = "".join(
            _karte(d, montag, breite, min(gemeinsam, _groesse_wer(d.wer or KEIN_NAME, basis, breite)), klein_px)
            for d in dienste
        )
        inhalt = f'<div class="ueberschrift">{ueberschrift(dienste)}</div><div class="karten">{karten}</div>'
    else:
        inhalt = '<div class="karten"><div class="leer">Diese Woche ist kein Küchendienst eingetragen.</div></div>'
    return _dokument(
        html.escape(wochen_text(montag)),
        f"Kalenderwoche {kalenderwoche}",
        inhalt,
        f"Zuletzt aktualisiert am {jetzt:%d.%m.%Y} um {jetzt:%H:%M} Uhr",
        eng=len(dienste) >= 4,
    )


def platzhalter() -> str:
    """Für den allerersten Lauf, falls der Kalender da nicht erstellt werden konnte."""
    return _dokument("", "", '<div class="karten"><div class="leer">Küchendienst derzeit nicht verfügbar</div></div>', "")
