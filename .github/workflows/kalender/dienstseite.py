# -*- coding: utf-8 -*-
"""
Dienstseite: wer diese Woche Küchendienst hat, als HTML für die TVs (public/kuechendienst/).

Ziel: Samsung-TV mit Tizen 4.0 (Chromium 56), 1920×1080, kein JavaScript. Deshalb nur Flexbox mit
margin (kein CSS-Grid, kein `gap`, kein min()/clamp()), feste Pixelmaße, Logo als Inline-SVG.

Gestaltung nach dem Riverty-Styleguide wie die Wetterseiten: Kopfzeile in Vanguard mit dem Logo-Zeichen
in Haze, Fläche Haze, Text Charcoal. Je Dienst eine Karte: Küche im Vanguard-Balken, darunter groß, wer
Dienst hat, und an welchen Tagen. Die Schriftgröße richtet sich nach der Zahl der Karten und der Länge
des Namens, damit auch lange Teamnamen ins Bild passen.
"""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from typing import List

from .dienste import Dienst, tage_text

# Riverty-Farben (wie wetter/farben.py)
VANGUARD = "#527A42"
VANGUARD_30 = "#CBD7C6"
CHARCOAL = "#282828"
CHARCOAL_70 = "#686868"
HAZE = "#E7E4E2"
HAZE_50 = "#F3F1F0"

# Erkennungsmerkmal einer gültigen Seite: Der Workflow übernimmt den veröffentlichten Stand nur damit.
MERKMAL = 'class="kuechendienst"'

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
main {{
  flex: 1; display: flex; flex-wrap: wrap; align-items: stretch; align-content: center;
  justify-content: center; padding: 24px 48px;
}}
.dienst {{
  margin: 24px; background: {HAZE_50}; border-radius: 12px; overflow: hidden;
  box-shadow: 0 10px 30px rgba(40,40,40,.10);
  display: flex; flex-direction: column;
}}
.inhalt {{ flex: 1; display: flex; flex-direction: column; justify-content: center; }}
.kueche {{
  background: {VANGUARD}; color: {HAZE}; font-weight: 700; text-align: center;
  padding: 18px 32px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}}
.wer {{
  padding: 48px 40px 12px; text-align: center; font-weight: 700; line-height: 1.1;
  word-wrap: break-word;
}}
.tage {{ padding: 0 40px 44px; text-align: center; color: {CHARCOAL_70}; }}
.leer {{ font-size: 56px; color: {CHARCOAL_70}; text-align: center; }}
.fuss {{
  height: 40px; flex: none; padding: 0 32px; font-size: 18px; color: {CHARCOAL_70};
  display: flex; align-items: center; justify-content: flex-end;
}}
"""


def _masse(anzahl: int) -> tuple[int, int, int]:
    """(Kartenbreite, Schriftgröße Wer, Schriftgröße Küche/Tage) je nach Zahl der Karten."""
    if anzahl <= 1:
        return 1200, 128, 48
    if anzahl == 2 or anzahl == 4:
        return 820, 96, 44
    if anzahl == 3:
        return 540, 80, 36
    return 540, 56, 32   # ab 5: drei je Zeile


# Platz für den Namen in einer Karte (Breite minus Innenabstand) und die geschätzte Breite eines Zeichens
# (fette Schrift, Großbuchstaben eingerechnet, als Anteil der Schriftgröße). Lieber etwas zu klein als ein
# Wort, das mitten im Wort umbricht.
_INNENABSTAND = 80
_ZEICHENBREITE = 0.64
_ZEILEN = 3


def _groesse_wer(wer: str, basis: int, breite: int) -> int:
    """Schriftgröße, bei der das längste Wort in eine Zeile und der Name in höchstens drei Zeilen passt."""
    platz = breite - _INNENABSTAND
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
    wer = dienst.wer or "nicht eingetragen"
    teile.append('<div class="inhalt">')
    teile.append(f'<div class="wer" style="font-size:{_groesse_wer(wer, wer_px, breite)}px">{html.escape(wer)}</div>')
    teile.append(f'<div class="tage" style="font-size:{klein_px}px">{html.escape(tage_text(dienst.tage, montag))}</div>')
    teile.append("</div></section>")
    return "".join(teile)


def _dokument(kopf_rechts: str, zusatz: str, inhalt: str, fuss: str) -> str:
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
        f"<main>{inhalt}</main>\n"
        f'<footer class="fuss">{fuss}</footer>\n'
        "</body>\n</html>\n"
    )


def render_dienstseite(dienste: List[Dienst], montag: date, jetzt: datetime) -> str:
    kalenderwoche = montag.isocalendar()[1]
    if dienste:
        breite, wer_px, klein_px = _masse(len(dienste))
        inhalt = "".join(_karte(d, montag, breite, wer_px, klein_px) for d in dienste)
    else:
        inhalt = '<div class="leer">Diese Woche ist kein Küchendienst eingetragen.</div>'
    return _dokument(
        html.escape(wochen_text(montag)),
        f"Kalenderwoche {kalenderwoche}",
        inhalt,
        f"Zuletzt aktualisiert am {jetzt:%d.%m.%Y} um {jetzt:%H:%M} Uhr",
    )


def platzhalter() -> str:
    """Für den allerersten Lauf, falls der Kalender da nicht erstellt werden konnte."""
    return _dokument("", "", '<div class="leer">Küchendienst derzeit nicht verfügbar</div>', "")
