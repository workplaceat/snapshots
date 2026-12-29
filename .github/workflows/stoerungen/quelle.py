# -*- coding: utf-8 -*-
"""
Quelle: den RSS-Feed „ÖPNV Störungen Wien & Pendler“ laden und einlesen.

Der Feed ist öffentlich und wird alle 30 Minuten neu erstellt (kurz nach der vollen und der halben Stunde). Welche
Meldungen gerade gelten und in welcher Reihenfolge sie stehen, entscheidet der Feed; hier wird nichts aussortiert.

Er liegt an zwei Stellen, und die neuere Fassung zählt: im Repo des Feeds, sobald sie erstellt ist, und auf GitHub
Pages, der offiziellen Adresse. Dort kommt sie erst mit dem nächsten Pages-Build an, und davor sitzt ein
Zwischenspeicher, der zehn Minuten lang die vorige Fassung ausliefern darf; ein Zusatz in der Adresse („?t=…“) umgeht ihn
nicht. Am 22.12.2026 kam um 12:46 von dort noch die Fassung von 12:00, obwohl die von 12:32 längst im Repo lag.
"""

from __future__ import annotations

import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

import requests

from .meldung import Feed, Meldung, glaetten, meldung

FEED_URL = "https://origamihase.github.io/wien-oepnv/feed.xml"   # die offizielle Adresse
ADRESSEN = {
    "Repo": "https://raw.githubusercontent.com/Origamihase/wien-oepnv/main/docs/feed.xml",
    "GitHub Pages": FEED_URL,
}
WIEN = ZoneInfo("Europe/Vienna")

# Der Feed hat etwa 15 KB. Eine viel größere Antwort ist nicht der Feed.
MAX_BYTES = 2_000_000


class AbrufFehler(Exception):
    """Der Feed konnte nicht geladen werden. Der Text nennt nur den HTTP-Status oder die Art des Fehlers."""


class DatenFehler(Exception):
    """Der Feed ist da, aber nicht zu gebrauchen. Der Text nennt nur, was fehlt, keine Inhalte."""


def lade_feed(adresse: str, versuche: int = 2, pause: float = 5.0) -> bytes:
    """Lädt den Feed von einer Adresse, bei einem Fehler nach einer Pause noch einmal."""
    for versuch in range(1, versuche + 1):
        try:
            antwort = requests.get(adresse, timeout=(10, 30))
            antwort.raise_for_status()
            return antwort.content   # Bytes: Die Kodierung nennt die XML-Datei selbst
        except requests.HTTPError as e:
            grund = f"HTTP {e.response.status_code}"
        except requests.RequestException as e:
            grund = type(e).__name__
        if versuch < versuche:
            time.sleep(pause)
    raise AbrufFehler(f"nicht abrufbar, {grund}")


def _zeitpunkt(text: str | None) -> datetime | None:
    """Ein Zeitpunkt einer Meldung in Wiener Zeit; None, wenn er fehlt oder nicht lesbar ist (die Meldung gilt trotzdem)."""
    try:
        zeitpunkt = parsedate_to_datetime(glaetten(text))
    except ValueError:
        return None
    return zeitpunkt.astimezone(WIEN) if zeitpunkt.tzinfo else None


def _meldung(item: ET.Element) -> Meldung:
    return meldung(
        item.findtext("title"), item.findtext("description"), item.findtext("source"),
        gemeldet=_zeitpunkt(item.findtext("{*}first_seen")),
        beginn=_zeitpunkt(item.findtext("{*}starts_at")),
        ende=_zeitpunkt(item.findtext("{*}ends_at")),
    )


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
    alle = map(_meldung, kanal.findall("item"))
    return Feed(stand=stand.astimezone(WIEN), meldungen=tuple(m for m in alle if m.titel or m.text))


def neuester_feed() -> Feed:
    """Der Feed in der neueren Fassung. Ist eine Adresse nicht erreichbar oder liefert Unbrauchbares, zählt die andere."""
    feeds: dict[str, Feed] = {}
    for ort, adresse in ADRESSEN.items():
        try:
            feeds[ort] = feed_einlesen(lade_feed(adresse))
        except (AbrufFehler, DatenFehler) as e:
            print(f"::notice::Störungen: Feed ({ort}) nicht verwendbar ({e}).")
    if not feeds:
        raise AbrufFehler("Störungs-Feed an keiner Adresse verwendbar.")
    print("Störungs-Feed: " + ", ".join(f"{ort} {feed.stand:%d.%m. %H:%M}" for ort, feed in feeds.items()))
    return max(feeds.values(), key=lambda feed: feed.stand)
