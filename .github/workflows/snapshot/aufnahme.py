# -*- coding: utf-8 -*-
"""
Aufnahme: eine Seite laden, auf den fertigen Beitrag warten, fotografieren.

Übernommen wird ein Bild nur, wenn wirklich der Beitrag gerendert wurde: keine Fehlerseite, keine
Umleitung, keine Bot-Abfrage, keine gescheiterte Anfrage nach einem Bild oder einer Schrift (was dabei
nicht auffällt, steht in netz.py). Alles andere endet in einem Fehlschlag mit festem Kurzcode; im
Fehlerfall wird weder Bild noch Seiteninhalt gespeichert.

seite_aufnehmen() ist der Ablauf, die Funktionen davor sind seine Schritte.
"""

from __future__ import annotations

import struct
import time
import urllib.parse

from . import waechter
from .einstellungen import (
    ANTWORT_MS, BREITE, HOEHE, KONTROLLE_S, MAX_AUFNAHMEN, MIN_BYTES, SETZEN_S, SPRACHE, ZEIT_AUFNAHME_S,
    ZEIT_AUFRUF_S, ZEIT_BEREIT_S, ZEIT_LADEN_S, ZEITZONE,
)
from .kurzcode import Fehlschlag, netzcode, typname
from .netz import Netz
from .pruefungen import ABFRAGE_JS, ANTWORTET_JS, BEREIT_JS, KEIN_BEITRAG_JS, SCHRIFTEN_GUT_JS, trifft_zu


def rest_ms(frist: float, limit_s: float) -> int:
    """Zeitlimit für den nächsten Schritt in Millisekunden: limit_s, aber nie über die Frist hinaus."""
    rest = min(limit_s, frist - time.monotonic())
    if rest <= 0.2:
        raise Fehlschlag("zeitbudget", wiederholen=False)
    return int(rest * 1000)


def laden(seite, adresse: str, host: str, frist: float) -> None:
    """Lädt das Dokument und prüft die Antwort: keine Bot-Abfrage, kein anderer Rechner, Status 200."""
    try:
        limit_ms = rest_ms(frist, ZEIT_LADEN_S)
        with waechter.frist(limit_ms / 1000):
            antwort = seite.goto(adresse, wait_until="load", timeout=limit_ms)
    except Fehlschlag:
        raise
    except Exception as exc:  # noqa: BLE001 – Meldung enthält die Adresse
        raise Fehlschlag(f"laden_{netzcode(str(exc)) or typname(exc)}") from None

    status = antwort.status if antwort else 0
    kopf = antwort.headers if antwort else {}
    if kopf.get("cf-mitigated"):
        raise Fehlschlag("bot_schutz", wiederholen=False)
    rechner_pruefen(seite, host)
    if status != 200:
        if status in (403, 429, 503) and trifft_zu(seite, ABFRAGE_JS):
            raise Fehlschlag("bot_schutz", wiederholen=False)
        raise Fehlschlag(f"http_{status}", wiederholen=status >= 500)


def rechner_pruefen(seite, host: str) -> None:
    """Die Seite muss noch auf dem Rechner liegen, der aufgerufen wurde (sonst z. B. eine Anmeldeseite)."""
    if (urllib.parse.urlsplit(seite.url).hostname or "").lower() != host:
        raise Fehlschlag("umleitung", wiederholen=False)


def haengt(seite) -> Fehlschlag | None:
    """
    Antwortet die Seite gar nicht mehr, blockiert ihr Skript. trifft_zu() meldet dann bei jeder Frage Nein;
    wer aus einem Nein einen Befund ableitet, fragt deshalb zuerst hier nach. Ein zweiter Versuch endete
    genauso, also wird nicht wiederholt.
    """
    if trifft_zu(seite, ANTWORTET_JS, ANTWORT_MS):
        return None
    return Fehlschlag("seite_haengt", wiederholen=False)


def schriften_pruefen(seite) -> None:
    """Keine Schrift der Seite darf unbrauchbar sein (siehe pruefungen.SCHRIFTEN_GUT_JS)."""
    if trifft_zu(seite, SCHRIFTEN_GUT_JS):
        return
    # Ein Nein kann auch heißen, dass die Antwort ausblieb: erst klären, dann noch einmal fragen.
    fehlschlag = haengt(seite)
    if fehlschlag:
        raise fehlschlag
    if not trifft_zu(seite, SCHRIFTEN_GUT_JS):
        raise Fehlschlag("schrift_fehler")


def nicht_bereit(seite, netz: Netz) -> Fehlschlag:
    """Die Zeit ist um und der Beitrag nicht fertig zu sehen: Woran liegt es?"""
    fehlschlag = haengt(seite)
    if fehlschlag:
        return fehlschlag
    if trifft_zu(seite, ABFRAGE_JS) and trifft_zu(seite, KEIN_BEITRAG_JS):
        # Eine Abfrage-Seite zeigt nie einen Beitrag. Steht einer im Dokument, ist es die Seite selbst, auch
        # wenn sie Merkmale eines Bot-Schutzes trägt (der kann sich in ganz normale Seiten einklinken).
        return Fehlschlag("bot_schutz", wiederholen=False)
    if trifft_zu(seite, BEREIT_JS):
        return Fehlschlag("netz_unruhig")
    if netz.ruhig() and trifft_zu(seite, KEIN_BEITRAG_JS):
        # Die Seite hat fertig geladen und zeigt keinen Beitrag; ein zweiter Versuch änderte daran nichts.
        return Fehlschlag("kein_beitrag", wiederholen=False)
    return Fehlschlag("inhalt_fehlt")


def auf_beitrag_warten(seite, netz: Netz, bis: float) -> None:
    """Wartet (höchstens bis zum Zeitpunkt bis), bis der Beitrag fertig zu sehen und das Netz ruhig ist."""
    while True:
        netz.pruefen()
        if trifft_zu(seite, BEREIT_JS) and netz.ruhig():
            schriften_pruefen(seite)
            return
        if time.monotonic() >= bis:
            raise nicht_bereit(seite, netz)
        seite.wait_for_timeout(50)


def ruhiges_bild(aufnehmen, abwarten, netz: Netz) -> tuple[bytes, int, bool]:
    """
    Aufnahme mit Kontrolle: Erst wenn zwei Aufnahmen im Abstand gleich sind und seit Beginn der ersten keine
    Anfrage begonnen oder geendet hat, steht das Bild still (keine Einblendung, kein nachgeladenes Foto mehr).

    aufnehmen() liefert ein PNG; abwarten() wartet den Abstand ab und dann, bis die Seite wieder bereit ist.
    Liefert (Bild, Zahl der Aufnahmen, steht still?). Nach MAX_AUFNAHMEN gilt die Seite als dauerhaft bewegt
    (z. B. Video, Fortschrittsbalken); dann zählt die letzte Aufnahme.
    """
    stand = netz.ereignisse
    bild = aufnehmen()
    aufnahmen = 1
    while aufnahmen < MAX_AUFNAHMEN:
        abwarten()
        vorher = netz.ereignisse
        kontrolle = aufnehmen()
        aufnahmen += 1
        if kontrolle == bild and netz.ereignisse == stand:
            return bild, aufnahmen, True
        bild, stand = kontrolle, vorher
    return bild, aufnahmen, False


def png_pruefen(daten: bytes) -> None:
    """Nur ein PNG in der richtigen Größe wird übernommen."""
    if len(daten) < MIN_BYTES or not daten.startswith(b"\x89PNG\r\n\x1a\n") or daten[12:16] != b"IHDR":
        raise Fehlschlag("bild_ungueltig")
    breite, hoehe = struct.unpack(">II", daten[16:24])
    if (breite, hoehe) != (BREITE, HOEHE):
        raise Fehlschlag("bild_groesse")


def seite_aufnehmen(browser, adresse: str, host: str, frist: float) -> tuple[bytes, dict]:
    """
    Lädt die Seite, wartet auf den fertigen Beitrag und liefert (PNG-Daten, Kennzahlen).
    Löst Fehlschlag aus, wenn das Bild nicht übernommen werden darf. frist: time.monotonic()-Zeitpunkt,
    bis zu dem alle Seiten fertig sein müssen.
    """
    kontext = None
    try:
        with waechter.frist(ZEIT_AUFRUF_S):
            # Diese vier Angaben bestimmen zusammen mit dem Browser das Aussehen (siehe einstellungen.py).
            kontext = browser.new_context(
                viewport={"width": BREITE, "height": HOEHE},
                device_scale_factor=1,
                locale=SPRACHE,
                timezone_id=ZEITZONE,
            )
            seite = kontext.new_page()
        netz = Netz(host)
        netz.beobachten(seite)
        start = time.monotonic()

        laden(seite, adresse, host, frist)

        bereit_bis = time.monotonic() + rest_ms(frist, ZEIT_BEREIT_S) / 1000
        auf_beitrag_warten(seite, netz, bereit_bis)
        bereit_ms = int((time.monotonic() - start) * 1000)
        seite.wait_for_timeout(int(SETZEN_S * 1000))

        def aufnehmen() -> bytes:
            limit_ms = rest_ms(frist, ZEIT_AUFNAHME_S)
            with waechter.frist(limit_ms / 1000):
                return seite.screenshot(type="png", full_page=False, timeout=limit_ms)

        def abwarten() -> None:
            seite.wait_for_timeout(int(KONTROLLE_S * 1000))
            auf_beitrag_warten(seite, netz, bereit_bis)

        bild, aufnahmen, ruhig = ruhiges_bild(aufnehmen, abwarten, netz)
        netz.pruefen()
        schriften_pruefen(seite)
        rechner_pruefen(seite, host)
        png_pruefen(bild)
        return bild, {
            "bereit_ms": bereit_ms,
            "gesamt_ms": int((time.monotonic() - start) * 1000),
            "aufnahmen": aufnahmen,
            "ruhig": ruhig,
        }
    except Fehlschlag:
        raise
    except Exception as exc:  # noqa: BLE001 – Meldung enthält evtl. die Adresse
        raise Fehlschlag(f"fehler_{typname(exc)}") from None
    finally:
        try:
            if kontext is not None:
                with waechter.frist(ZEIT_AUFRUF_S):
                    kontext.close()
        except Exception:  # noqa: BLE001 – auch ein Fehlschlag des Wächters: Das Bild ist dann schon fertig
            pass
