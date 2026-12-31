#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nachgebauter RSS-Feed für die Tests der Störungsseiten.

Form wie der echte Feed (Origamihase/wien-oepnv, Stand Dezember 2026), die Meldungen sind erfunden: Nicht alle Texte
im echten Feed stehen unter einer offenen Lizenz, sie gehören deshalb nicht ins Repo.
"""

from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

NBSP = "\u00a0"   # so verbindet der Feed die Wörter der Zeitangabe

# Je Meldung (Titel, Beschreibung, Quelle), dazu für GEPLANTE noch gemeldet, Beginn und Ende (ISO, "" für keines)
Eintrag = tuple[str, ...]
ZEITEN = ("2026-12-22T09:32:00+01:00", "2026-12-22T09:32:00+01:00", "")   # ohne eigene Angabe: heute gemeldet

BEISPIELE: tuple[Eintrag, ...] = (
    ("U6: Rettungseinsatz", f"Nach einer Fahrtbehinderung kommt es zu Wartezeiten. [Seit{NBSP}09:32]", "Wiener Linien"),
    ("U4/13A/N31R: Bahnsteigsanierung Teststation", "Die Züge halten nur in einer Richtung. [Bis 15.03.2027]",
     "Wiener Linien"),
    ("Wien Nordtest ↔ Wien Südtest",
     f"Wegen Bauarbeiten fahren keine Züge. [Ab{NBSP}Mo{NBSP}28.12.{NBSP}bis{NBSP}30.12.]", "ÖBB"),
    ("74A: Testgasse", "Testgasse 1-3 → Testgasse 5. Haltestellenverlegung der Linie 74A. [Heute]", "Wiener Linien"),
)

# Meldungen, bei denen auf der Kachel etwas anderes steht als eine Liniennummer, und eine ganz ohne Kachel
OHNE_LINIE: tuple[Eintrag, ...] = (
    ("Testgasse 67", f"Die Haltestelle wird nach Testgasse Nr. 69 verlegt. [Bis{NBSP}30.10.]", "Stadt Wien"),
    ("S-Bahn Stammstrecke Verspätungen",
     f"Durchschnittliche Verspätung von 14.2 min in Richtung Testling [Seit{NBSP}08:55]", "VOR/VAO"),
    ("N25/SEVU1: Testplatz", f"Testgasse 5-9 → Testgasse 8 (etwa 30 Meter). [Seit{NBSP}13.05.]", "Wiener Linien"),
    ("Haltestelle Testplatz dauerhaft aufgelassen", f"Bitte nahe Haltestellen benutzen. [Seit{NBSP}01.12.]",
     "Wiener Linien"),
)

# So lang wie die längsten Meldungen, die der Feed von September 2025 bis Dezember 2026 enthielt (Titel bis 113, Text
# bis 206 Zeichen, bis zu 36 Linien), zum Teil deutlich länger
_LANGER_TEXT = (
    "Untere Musterauenstraße 40 → Untere Musterauenstraße 42. Haltestellenverlegung der Linien 5A und N31 in Richtung "
    "Griesmusterstraße bzw. Musterersdorf. Grund: Demontage eines Turmdrehkrans."
)
LANGE: tuple[Eintrag, ...] = (
    ("62A: Straßenbau Haltestelle verlegt zur Musterbergbrücke vor Breitenmusterer Straße",
     # länger wird die Zeitangabe nicht: zwei Tage, und das Jahr steht bei beiden
     f"{_LANGER_TEXT} [Ab{NBSP}Fr{NBSP}01.01.2027{NBSP}bis{NBSP}Sa{NBSP}02.01.2027]", "Wiener Linien"),
    ("5/12: Oberleitungsgebrechen, Gegenstände auf der Oberleitung", f"{_LANGER_TEXT} [Seit 09:32]", "Wiener Linien"),
    ("1A: Weihnachtseinkaufstage", f"{_LANGER_TEXT} [Heute]", "Wiener Linien"),
    ("R40/REX41/REX4/S40: Wien Franz-Muster-Bahnhof ↔ Muster an der Donau", f"{_LANGER_TEXT} [Bis Mi 04.11.]", "ÖBB"),
    ("Wien Mustermarkt ↔ Wien Hauptbahnhof / Wien St. Muster", f"{_LANGER_TEXT} [Bis 31.10.2027]", "ÖBB"),
    ("Wien Mustermannhof ↔ Wien Muster Nord / Wien Floridsmust ↔ Mustersdorf / Wien Mustling ↔ Musterhof an der "
     "Nordbahn", f"{_LANGER_TEXT} [Seit 09:32]", "ÖBB"),
    # Hier bricht der Titel in einer breiten Schrift einmal öfter um als geschätzt
    ("Wien Mustermannhof ↔ Wien Mustering",
     "Wegen einer Musterstörung sind zwischen Wien Mustermannhof und Wien Mustering bis voraussichtlich 15 Uhr keine "
     "Fahrten der S 99 zwischen Wien Mustermannhof und Wien Muster Nord möglich. [Seit 08:56]", "ÖBB"),
    ("/".join(["REX41"] + [f"N{n}R" for n in range(60, 77)]) + ": Demonstration", f"{_LANGER_TEXT} [Seit heute]",
     "Wiener Linien"),
    ("/".join(f"{n}A" for n in range(60, 96)) + ": Aktuelle Wetterlage", f"{_LANGER_TEXT} {_LANGER_TEXT} [Heute]",
     "Wiener Linien"),
    ("U6: Test", f"{_LANGER_TEXT} {_LANGER_TEXT} {_LANGER_TEXT} [Heute]", "VOR/VAO"),
)


# Geplantes, wie es der Feed kennzeichnet: nur an den Zeiten zu erkennen (Stand des Feeds: 22.12.2026)
GEPLANTE: tuple[Eintrag, ...] = (
    # am Tag davor angekündigt, ohne Ende
    ("74A: Testgasse", f"Haltestellenverlegung der Linie 74A. [Seit{NBSP}16.11.]", "Wiener Linien",
     "2026-11-11T15:24:00+01:00", "2026-11-16T00:00:00+01:00", ""),
    # Ende steht lange im Voraus fest
    ("U6: Bahnsteigsanierung", "Die Züge halten nur in einer Richtung. [Bis 15.03.2027]", "Wiener Linien",
     "2026-12-14T14:00:53+01:00", "2026-11-30T12:02:00+01:00", "2027-03-15T01:00:00+01:00"),
    # erst am selben Tag gemeldet, aber nur mit dem Datum als Beginn
    ("7A: Bauarbeiten", f"Umleitung über die Testgasse. [Bis{NBSP}Mi{NBSP}23.12.]", "Wiener Linien",
     "2026-12-20T09:00:00+01:00", "2026-12-20T00:00:00+01:00", "2026-12-23T07:00:00+01:00"),
    # beginnt erst
    ("Wien Nordtest ↔ Wien Südtest", f"Wegen Bauarbeiten fahren keine Züge. [Ab{NBSP}Mo{NBSP}28.12.{NBSP}bis{NBSP}30.12.]",
     "ÖBB", "2026-12-01T00:00:00+01:00", "2026-12-28T00:00:00+01:00", "2026-12-30T23:59:59+01:00"),
)

# Aktuelles, das bei einem Ausfall des Feeds wegfällt, zum Teil mit einem Datum statt einer Uhrzeit
AKTUELLE: tuple[Eintrag, ...] = (
    ("U3: Polizeieinsatz", f"Unterschiedliche Intervalle. [Seit{NBSP}09:32]", "Wiener Linien", *ZEITEN),
    ("5: Rettungseinsatz", f"Fahrtbehinderung. [Seit{NBSP}00:12]", "Wiener Linien",    # vor Mitternacht gemeldet
     "2026-12-21T23:58:00+01:00", "2026-12-22T00:12:00+01:00", ""),
    ("U4: Verunreinigung", f"Unregelmäßige Intervalle. [Seit{NBSP}21.12.]", "Wiener Linien",   # läuft seit gestern
     "2026-12-21T23:10:00+01:00", "2026-12-21T23:10:00+01:00", ""),
    ("11/O: Gleisschaden", f"Fahrtbehinderung. [Bis{NBSP}Mi{NBSP}23.12.]", "Wiener Linien",
     "2026-12-22T08:19:00+01:00", "2026-12-22T08:19:00+01:00", "2026-12-23T04:00:00+01:00"),
    # Die ÖBB nennt auch bei Störungen nur den Tag
    ("Wien Nordtest ↔ Teststadt", f"Wegen einer Weichenstörung eingeschränkt. [Bis{NBSP}Mi{NBSP}23.12.]", "ÖBB",
     "2026-12-22T08:00:00+01:00", "2026-12-22T00:00:00+01:00", "2026-12-23T23:59:59+01:00"),
    ("13A: Falschparker", "Umleitung. [Heute]", "Wiener Linien",
     "2026-12-22T08:00:00+01:00", "2026-12-22T08:00:00+01:00", "2026-12-22T15:00:00+01:00"),
)


def zehn() -> tuple[Eintrag, ...]:
    """Zehn unterscheidbare Meldungen, so viele wie im echten Feed."""
    return tuple((f"{n}A: Meldung Nummer {n}", f"Text {n}. [Heute]", "Wiener Linien") for n in range(1, 11))


def stand_vor(zurueck: timedelta = timedelta()) -> str:
    """lastBuildDate eines Feeds, der so lange vor jetzt erstellt wurde (für Tests mit der echten Uhr)."""
    return format_datetime(datetime.now(timezone.utc) - zurueck)


def _zeiten(*zeiten: str) -> str:
    return "".join(f"<ext:{name}>{format_datetime(datetime.fromisoformat(zeit))}</ext:{name}>"
                   for name, zeit in zip(("first_seen", "starts_at", "ends_at"), zeiten, strict=True) if zeit)


def feed_xml(*meldungen: Eintrag, stand: str | None = "Tue, 22 Dec 2026 11:02:23 +0100") -> bytes:
    """Der Feed als XML-Datei; stand: lastBuildDate, None lässt es weg."""
    items = "".join(
        f"""
    <item>
      <title><![CDATA[{titel}]]></title>
      <link>https://example.invalid/</link>
      <guid isPermaLink="false">{nummer}</guid>
      <pubDate>Tue, 22 Dec 2026 09:32:00 +0100</pubDate>
      {f'<source url="https://example.invalid/">{quelle}</source>' if quelle else ""}
      {_zeiten(*(zeiten or ZEITEN))}
      <description>{html.escape(text)}</description>
      <content:encoded><![CDATA[{text.replace(" [", "<br/>[")}]]></content:encoded>
    </item>"""
        for nummer, (titel, text, quelle, *zeiten) in enumerate(meldungen, 1)
    )
    datum = f"<lastBuildDate>{stand}</lastBuildDate>" if stand is not None else ""
    return f"""<?xml version='1.0' encoding='utf-8'?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:ext="https://example.invalid/schema" version="2.0">
  <channel>
    <title>ÖPNV Störungen Wien &amp; Pendler</title>
    <language>de</language>
    {datum}
    <ttl>15</ttl>{items}
  </channel>
</rss>""".encode("utf-8")
