"""
Was gerade zu sehen ist → Symbol für „Jetzt“ und Bewölkung der nächsten Stunden.

Ob es regnet, weiß die Messstation (Regenmesser und Regenmelder). Wie bewölkt es ist, zeigt bei Tageslicht ihr Sonnenschein
der letzten zehn Minuten, sonst die letzte Meldung von der Hohen Warte (quellen/beobachter.py). Die Vorhersage gilt für
„Jetzt“ nur, wo beides fehlt.

Danach geht die Bewölkung in die vorhergesagte über, wie bei der Temperatur (abgleich.py): In den ersten sechs Stunden
trifft beides zusammen besser als die Vorhersage allein. Woher die Zahlen hier stammen, steht in CLAUDE.md, „Wetterseiten“.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Optional

from . import modell, sonne, wettercodes
from .modell import Himmel, Messung, Stunde
from .wettercodes import BEDECKT, HEITER, STARK_BEWOELKT, TEILWEISE_BEWOELKT

ABKLINGEN = 0.8  # so viel zählt eine Stunde nach der Beobachtung noch, was zu sehen war; der Rest ist Vorhersage

SONNENHOEHE_AB = 6.0  # Grad: Steht die Sonne tiefer, misst die Station auch bei klarem Himmel oft zu wenig Sonnenschein
SONNIG_AB = 0.8       # Anteil der zehn Minuten mit Sonnenschein
TEILWEISE_AB = 0.1
REGENZEIT_AB = 5.0    # Minuten: So lange muss der Regenmelder anschlagen, wenn noch nichts messbar ist

_STUNDE = timedelta(hours=1)


def _regnet(m: Messung) -> Optional[bool]:
    """None: Die Station sagt es nicht."""
    if m.niederschlag is None and m.regenzeit is None:
        return None
    return wettercodes.ist_nass(m.niederschlag or 0.0) or (m.regenzeit or 0.0) >= REGENZEIT_AB


def _vorhergesagt(stunden: tuple[Stunde, ...], zeit: datetime) -> int:
    s = modell.naechste_stunde(stunden, zeit)
    return BEDECKT if s is None or s.code is None else s.code


def beobachtet(messung: Optional[Messung], gemeldet: Optional[Himmel], stunden: tuple[Stunde, ...]) -> Optional[Himmel]:
    """
    Die jüngste Beobachtung. Der Sonnenschein geht vor, weil er von eben ist und näher am Hauptbahnhof gemessen, kennt aber
    nur drei Stufen. Ob sonnig oder heiter, stark bewölkt oder bedeckt, sagt die letzte Meldung oder die Vorhersage.
    """
    if messung is None or messung.sonne is None or sonne.hoehe(messung.zeit) < SONNENHOEHE_AB:
        return gemeldet
    wolken = gemeldet.code if gemeldet else wettercodes.ohne_niederschlag(_vorhergesagt(stunden, messung.zeit))
    if messung.sonne >= SONNIG_AB:
        return Himmel(messung.zeit, min(wolken, HEITER))
    if messung.sonne >= TEILWEISE_AB:
        return Himmel(messung.zeit, TEILWEISE_BEWOELKT)
    return Himmel(messung.zeit, max(wolken, STARK_BEWOELKT))


def _uebergang(himmel: Optional[Himmel], vorhergesagt: int, zeit: datetime) -> int:
    """Die Bewölkung zu einer Zeit. Kommt die vorhergesagte Stufe heraus, gilt deren Code: So bleibt auch Nebel stehen."""
    if himmel is None:
        return vorhergesagt
    gesehen, erwartet = min(himmel.code, BEDECKT), min(vorhergesagt, BEDECKT)
    anteil = ABKLINGEN ** max(0.0, (zeit - himmel.zeit) / _STUNDE)
    stufe = int(anteil * gesehen + (1 - anteil) * erwartet + 0.5)
    return vorhergesagt if stufe == erwartet else stufe


def symbol(stunden: tuple[Stunde, ...], messung: Messung, himmel: Optional[Himmel]) -> int:
    """Der Code zum Messwert: ob es regnet und wie stark, sonst die Bewölkung. himmel: von beobachtet()."""
    code = _vorhergesagt(stunden, messung.zeit)
    regnet = _regnet(messung)
    if regnet:
        in_der_stunde = max(6 * (messung.niederschlag or 0.0), wettercodes.NASS_AB)
        return wettercodes.zur_menge(code, in_der_stunde, messung.temperatur)
    if regnet is None and wettercodes.staerke(code):
        return code
    return _uebergang(himmel, wettercodes.ohne_niederschlag(code), messung.zeit)


def fortsetzen(stunden: tuple[Stunde, ...], himmel: Optional[Himmel]) -> tuple[Stunde, ...]:
    """Die Stunden mit der Bewölkung, wie sie nach der beobachteten zu erwarten ist. Wo Niederschlag steht, bleibt er."""
    return tuple(s if s.code is None or wettercodes.staerke(s.code)
                 else replace(s, code=_uebergang(himmel, s.code, s.zeit)) for s in stunden)
