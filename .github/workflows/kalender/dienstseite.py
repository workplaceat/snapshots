# -*- coding: utf-8 -*-
"""
Dienstseite: wer diese Woche Küchendienst hat, als HTML für die TVs (public/kuechendienst/).

Ziel: Samsung-TV mit Tizen 4.0 (Chromium 56), 1920×1080, kein JavaScript. Deshalb nur Flexbox mit
margin (kein CSS-Grid, kein `gap`, kein min()/clamp()), feste Pixelmaße, Logo als Inline-SVG.

Gestaltung nach dem Riverty-Styleguide: Kopfzeile in Vanguard mit dem Logo-Zeichen in Haze und der Kalenderwoche (wie die
Wetterseiten). Darunter links auf Haze die Überschrift „Folgendes Team hat diese Woche Küchendienst:“ in
Vanguard und je Dienst eine Karte als breite Zeile, die Karten untereinander (links die Küche im
Vanguard-Feld, rechts groß, wer Dienst hat, und an welchen Tagen), rechts das Kachelmosaik aus dem Entwurf des Nutzers (assets/kuechendienst-mosaik.jpg, 910×910,
als data:-URI eingebettet: kein Abruf, und die Seite bleibt eine einzige Datei, auch wenn der Workflow den
veröffentlichten Stand übernimmt). So vom Nutzer gewünscht (18.12.2026): eigene Kopfzeile und Karten mit
seinem Entwurf kombiniert, und statt nachgezeichneter Symbole sein Bild. Die Schriftgröße richtet sich nach der Zahl der Karten und der Länge des Namens, damit auch
lange Teamnamen ins Bild passen.
"""

from __future__ import annotations

import base64
import html
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List

from .dienste import Dienst, tage_text

# Riverty-Farben (wie wetter/farben.py)
VANGUARD = "#527A42"
CHARCOAL = "#282828"
CHARCOAL_70 = "#686868"
HAZE = "#E7E4E2"
HAZE_50 = "#F3F1F0"

# Mosaik rechts: Bild aus dem Entwurf des Nutzers, quadratisch in der Höhe unter der Kopfzeile
MOSAIK_DATEI = Path(__file__).resolve().parents[3] / "assets" / "kuechendienst-mosaik.jpg"
MOSAIK_GROESSE = 910   # 1080 minus Kopfzeile (170)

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
.kopf .woche {{ text-align: right; font-size: 40px; font-weight: 700; }}
.flaeche {{ flex: 1; display: flex; }}
.links {{ flex: 1; display: flex; flex-direction: column; overflow: hidden; }}
.ueberschrift {{
  flex: none; padding: 56px 64px 0; text-align: center; color: {VANGUARD};
  font-size: 62px; font-weight: 700; line-height: 1.12;
}}
.karten {{
  flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
  padding: 16px 44px;
}}
.mosaik {{ width: {MOSAIK_GROESSE}px; height: {MOSAIK_GROESSE}px; flex: none; display: block; }}
.dienst {{
  flex: none; margin: 20px 0; background: {HAZE_50}; border-radius: 12px; overflow: hidden;
  box-shadow: 0 10px 30px rgba(40,40,40,.10);
  display: flex; flex-direction: row;
}}
.kueche {{
  flex: none; display: flex; align-items: center; justify-content: center;
  background: {VANGUARD}; color: {HAZE}; font-weight: 700; text-align: center; line-height: 1.15;
  padding: 24px; word-wrap: break-word;
}}
.inhalt {{ flex: 1; display: flex; flex-direction: column; justify-content: center; padding: 44px 24px; }}
.wer {{ text-align: center; font-weight: 700; line-height: 1.1; word-wrap: break-word; }}
.tage {{ margin-top: 12px; text-align: center; color: {CHARCOAL_70}; }}
.eng .ueberschrift {{ padding-top: 36px; font-size: 50px; }}
.eng .dienst {{ margin: 8px 0; }}
.eng .inhalt {{ padding: 14px 24px; }}
.eng .tage {{ margin-top: 6px; }}
.leer {{ font-size: 52px; color: {CHARCOAL_70}; text-align: center; padding: 0 40px; }}
.fuss {{
  height: 40px; flex: none; padding: 0 32px; font-size: 18px; color: {CHARCOAL_70};
  display: flex; align-items: center; justify-content: flex-start;
}}
"""


# Karten stehen untereinander (es gibt immer zwei Küchen, Wunsch des Nutzers 18.12.2026): je Karte eine
# breite Zeile, links die Küche im Vanguard-Feld, rechts wer Dienst hat und an welchen Tagen.
KARTENBREITE = 880   # links 1010 px minus Rand


def _masse(anzahl: int) -> tuple[int, int, int]:
    """(Breite des Küchenfelds, Schriftgröße Wer, Schriftgröße Küche/Tage) je nach Zahl der Karten."""
    if anzahl <= 2:
        return 300, 96 if anzahl == 1 else 84, 44
    if anzahl == 3:
        return 280, 56, 30
    if anzahl == 4:
        return 260, 52, 28
    return 260, 44, 26


# Platz für den Namen in einer Karte (Breite minus Innenabstand) und die geschätzte Breite eines Zeichens
# (fette Schrift, Großbuchstaben eingerechnet, als Anteil der Schriftgröße). Lieber etwas zu klein als ein
# Wort, das mitten im Wort umbricht.
_INNENABSTAND = 48
_ZEICHENBREITE = 0.72
_ZEILEN = 2


def _groesse_wer(wer: str, basis: int, breite: int) -> int:
    """
    Schriftgröße für einen Namen: kurze Namen in einer Zeile (bis auf 65 % der Grundgröße verkleinert),
    sonst so, dass das längste Wort in eine Zeile und der Name in höchstens zwei Zeilen passt.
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


def _platz(dienst: Dienst, kueche_breite: int) -> int:
    """Breite, die der Name in seiner Karte hat (ohne Küche die ganze Karte)."""
    return KARTENBREITE - (kueche_breite if dienst.kueche else 0)


def ganze_woche(dienst: Dienst) -> bool:
    """Dienst an allen fünf Werktagen der Woche."""
    return {tag.weekday() for tag in dienst.tage} >= set(range(5))


def _karte(dienst: Dienst, montag: date, kueche_breite: int, wer_px: int, klein_px: int) -> str:
    teile = [f'<section class="dienst" style="width:{KARTENBREITE}px">']
    if dienst.kueche:
        teile.append(
            f'<div class="kueche" style="width:{kueche_breite}px;font-size:{klein_px}px">'
            f"{html.escape(dienst.kueche)}</div>"
        )
    wer = dienst.wer or KEIN_NAME
    teile.append('<div class="inhalt">')
    teile.append(f'<div class="wer" style="font-size:{wer_px}px">{html.escape(wer)}</div>')
    if not ganze_woche(dienst):
        # Die ganze Woche ist der Normalfall, das wissen die Teams (Nutzer, 18.12.2026): Tage nur bei einem Wechsel
        teile.append(f'<div class="tage" style="font-size:{klein_px}px">{html.escape(tage_text(dienst.tage, montag))}</div>')
    teile.append("</div></section>")
    return "".join(teile)


def mosaik() -> str:
    """Das Kachelmosaik rechts (immer gleich), als eingebettetes Bild."""
    daten = base64.b64encode(MOSAIK_DATEI.read_bytes()).decode("ascii")
    return (
        f'<img class="mosaik" width="{MOSAIK_GROESSE}" height="{MOSAIK_GROESSE}" alt="" '
        f'src="data:image/jpeg;base64,{daten}">'
    )


def _dokument(kopf_rechts: str, titel: str, inhalt: str, fuss: str, eng: bool = False) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="de">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=1920, initial-scale=1">\n'
        '<meta http-equiv="refresh" content="1800">\n'
        "<title>Küchendienst</title>\n"
        f"<style>{_CSS}</style>\n</head>\n"
        f"<body {MERKMAL}>\n"
        f'<header class="kopf">{_LOGO}'
        f'<div class="titel">{titel}</div>'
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
        kueche_breite, basis, klein_px = _masse(len(dienste))
        groessen = [_groesse_wer(d.wer or KEIN_NAME, basis, _platz(d, kueche_breite)) for d in dienste]
        # Namen möglichst gleich groß: die Größe des Namens, der am meisten Verkleinerung braucht, aber nicht
        # unter 60 % der Grundgröße; ein noch längerer Name wird nur in seiner eigenen Karte kleiner.
        gemeinsam = max(min(groessen), basis * 60 // 100)
        karten = "".join(
            _karte(d, montag, kueche_breite, min(gemeinsam, g), klein_px) for d, g in zip(dienste, groessen)
        )
        inhalt = f'<div class="ueberschrift">{ueberschrift(dienste)}</div><div class="karten">{karten}</div>'
    else:
        inhalt = '<div class="karten"><div class="leer">Diese Woche ist kein Küchendienst eingetragen.</div></div>'
    return _dokument(
        html.escape(wochen_text(montag)),
        f"Kalenderwoche {kalenderwoche}",
        inhalt,
        f"Zuletzt aktualisiert am {jetzt:%d.%m.%Y} um {jetzt:%H:%M} Uhr",
        eng=len(dienste) >= 3,
    )


def platzhalter() -> str:
    """Für den allerersten Lauf, falls der Kalender da nicht erstellt werden konnte."""
    return _dokument("", "", '<div class="karten"><div class="leer">Küchendienst derzeit nicht verfügbar</div></div>', "")
