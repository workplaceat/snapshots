#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nachgebauter RSS-Feed für die Tests der Störungsseiten.

Form wie der echte Feed (Origamihase/wien-oepnv, Stand Dezember 2026), die Meldungen sind erfunden: Nicht alle Texte
im echten Feed stehen unter einer offenen Lizenz, sie gehören deshalb nicht ins Repo.
"""

from __future__ import annotations

import html

NBSP = "\u00a0"   # so verbindet der Feed die Wörter der Zeitangabe

# Je Meldung (Titel, Beschreibung, Quelle)
Eintrag = tuple[str, str, str]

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
     f"{_LANGER_TEXT} [Ab Sa 07.11. bis Mo 09.11.2027]", "Wiener Linien"),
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


def zehn() -> tuple[Eintrag, ...]:
    """Zehn unterscheidbare Meldungen, so viele wie im echten Feed."""
    return tuple((f"{n}A: Meldung Nummer {n}", f"Text {n}. [Heute]", "Wiener Linien") for n in range(1, 11))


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
      <ext:starts_at>Tue, 22 Dec 2026 09:32:00 +0100</ext:starts_at>
      <description>{html.escape(text)}</description>
      <content:encoded><![CDATA[{text.replace(" [", "<br/>[")}]]></content:encoded>
    </item>"""
        for nummer, (titel, text, quelle) in enumerate(meldungen, 1)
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
