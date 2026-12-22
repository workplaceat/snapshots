# -*- coding: utf-8 -*-
"""
Quelle: den RSS-Feed „ÖPNV Störungen Wien & Pendler“ laden und einlesen.

Der Feed ist öffentlich und wird alle 30 Minuten neu erstellt (kurz nach der vollen und der halben Stunde). Welche
Meldungen gerade gelten und in welcher Reihenfolge sie stehen, entscheidet der Feed; hier wird nichts aussortiert.
"""

from __future__ import annotations

import sys
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import requests

from .meldung import Feed, glaetten, meldung

FEED_URL = "https://origamihase.github.io/wien-oepnv/feed.xml"
WIEN = ZoneInfo("Europe/Vienna")

# Der Feed hat etwa 15 KB. Eine viel größere Antwort ist nicht der Feed.
MAX_BYTES = 2_000_000


class AbrufFehler(Exception):
    """Der Feed konnte nicht geladen werden."""


class DatenFehler(Exception):
    """Der Feed ist da, aber nicht zu gebrauchen. Der Text nennt nur, was fehlt, keine Inhalte."""


def lade_feed(url: str = FEED_URL, versuche: int = 3, pause: float = 5.0) -> bytes:
    """
    Lädt den Feed mit mehreren Versuchen. Der Zeitstempel in der Adresse umgeht den Zwischenspeicher von GitHub
    Pages, der sonst bis zu zehn Minuten lang noch den vorigen Stand liefern dürfte.
    """
    for versuch in range(1, versuche + 1):
        try:
            antwort = requests.get(url, params={"t": str(int(time.time()))}, timeout=(10, 30))
            antwort.raise_for_status()
            return antwort.content   # Bytes: Die Kodierung nennt die XML-Datei selbst
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            print(f"Versuch {versuch}: Störungs-Feed nicht abrufbar (HTTP {status})", file=sys.stderr)
        except requests.RequestException as e:
            print(f"Versuch {versuch}: Störungs-Feed nicht abrufbar ({type(e).__name__})", file=sys.stderr)
        if versuch < versuche:
            time.sleep(pause * versuch)
    raise AbrufFehler("Störungs-Feed konnte nicht geladen werden.")


def feed_einlesen(daten: bytes) -> Feed:
    """
    Liest den Feed ein. Ein Feed ohne Meldungen ist gültig (gerade keine Störungen); eine Meldung ohne Titel und
    Text wird übergangen. Ohne Kanal oder ohne Zeitpunkt der Erstellung ist es nicht der erwartete Feed.
    """
    if len(daten) > MAX_BYTES:
        raise DatenFehler("Antwort zu groß")
    if b"<!DOCTYPE" in daten or b"<!ENTITY" in daten:
        # Der Feed braucht beides nicht; eigene Entitäten könnten beim Einlesen beliebig groß werden
        raise DatenFehler("Dokumenttyp nicht erlaubt")
    try:
        kanal = ET.fromstring(daten).find("channel")
    except ET.ParseError:
        raise DatenFehler("kein gültiges XML") from None
    if kanal is None:
        raise DatenFehler("kein RSS-Kanal")
    try:
        stand = parsedate_to_datetime(glaetten(kanal.findtext("lastBuildDate")))
    except ValueError:
        raise DatenFehler("lastBuildDate fehlt oder ist ungültig") from None
    if stand.tzinfo is None:
        raise DatenFehler("lastBuildDate ohne Zeitzone")
    alle = (meldung(i.findtext("title"), i.findtext("description"), i.findtext("source")) for i in kanal.findall("item"))
    return Feed(stand=stand.astimezone(WIEN), meldungen=tuple(m for m in alle if m.titel or m.text))
