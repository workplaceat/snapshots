# -*- coding: utf-8 -*-
"""
Netz: die Anfragen einer Seite verfolgen – was ist noch unterwegs, was ist gescheitert?

Nur das schützt vor einem Bild ohne Foto: Das Foto ist ein CSS-Hintergrund, dem Dokument sieht man nicht
an, ob es schon geladen ist (siehe pruefungen.BEREIT_JS). Fotografiert wird erst, wenn keine wichtige
Anfrage mehr unterwegs ist und eine kurze Zeit Ruhe war. Bewusst selbst gezählt und nicht Playwrights
„networkidle“: Das meldet nur die erste ruhige halbe Sekunde und bemerkt spätere Anfragen nicht mehr.

Grenze: Als gescheitert gilt nur eine Anfrage, die mit einem Status ab 400 beantwortet wird oder gar nicht
ankommt (Netzfehler, abgebrochene Übertragung, sofern die Antwort ihre Länge nennt oder stückweise kommt).
Eine Antwort mit einem Status darunter, die kein brauchbares Bild ist (Fehler- oder Anmeldeseite, leere oder
beschädigte Datei), fällt hier nicht auf: Die Seite wird dann ohne Foto fotografiert, siehe „Bekannte
Grenzen“ in CLAUDE.md.
"""

from __future__ import annotations

import time
import urllib.parse

from .einstellungen import NETZ_RUHE_S, WICHTIGE_ARTEN
from .kurzcode import Fehlschlag, netzcode


class Netz:
    """Verfolgt die Anfragen einer Seite (nur die Arten in WICHTIGE_ARTEN, keine data:-Adressen)."""

    def __init__(self, host: str) -> None:
        self.host = host
        self.offen: set = set()
        self.ereignisse = 0                 # Zähler: Beginn und Ende jeder verfolgten Anfrage
        self.letzte_aktivitaet = time.monotonic()
        self.probleme: list[str] = []
        self.abfrage = False                # Der Rechner der Seite hat mit einer Bot-Abfrage geantwortet

    def beobachten(self, seite) -> None:
        """Meldet sich bei der Seite an; muss vor dem Laden geschehen."""
        seite.on("request", self.anfrage)
        seite.on("requestfinished", self.beendet)
        seite.on("requestfailed", self.gescheitert)
        seite.on("response", self.antwort)

    def _ort(self, anfrage) -> str:
        """„eigen“: Die Anfrage ging an den Rechner der Seite selbst, „fremd“: an einen anderen."""
        try:
            return "eigen" if (urllib.parse.urlsplit(anfrage.url).hostname or "").lower() == self.host else "fremd"
        except ValueError:
            return "fremd"

    def _bewegung(self) -> None:
        self.ereignisse += 1
        self.letzte_aktivitaet = time.monotonic()

    # ---- Ereignisse der Seite (dürfen das Rendern nie stören, deshalb fangen sie alles ab) ----

    def anfrage(self, anfrage) -> None:
        try:
            if anfrage.resource_type in WICHTIGE_ARTEN and not anfrage.url.startswith(("data:", "blob:", "about:")):
                self.offen.add(anfrage)
                self._bewegung()
        except Exception:  # noqa: BLE001
            pass

    def beendet(self, anfrage) -> None:
        try:
            if anfrage in self.offen:
                self.offen.discard(anfrage)
                self._bewegung()
        except Exception:  # noqa: BLE001
            pass

    def gescheitert(self, anfrage) -> None:
        try:
            if anfrage in self.offen:
                grund = netzcode(anfrage.failure) or "abgebrochen"
                self.probleme.append(f"{anfrage.resource_type}_{grund}_{self._ort(anfrage)}")
        except Exception:  # noqa: BLE001
            pass
        self.beendet(anfrage)

    def antwort(self, antwort) -> None:
        try:
            anfrage = antwort.request
            ort = self._ort(anfrage)
            # Ein Bot-Schutz kann auch einen einzelnen Datenabruf mit einer Abfrage beantworten.
            if ort == "eigen" and antwort.headers.get("cf-mitigated"):
                self.abfrage = True
            if anfrage.resource_type in WICHTIGE_ARTEN and antwort.status >= 400:
                self.probleme.append(f"{anfrage.resource_type}_{int(antwort.status)}_{ort}")
        except Exception:  # noqa: BLE001
            pass

    # ---- Auswertung ----

    def ruhig(self) -> bool:
        """Keine verfolgte Anfrage unterwegs, und seit NETZ_RUHE_S hat keine begonnen oder geendet."""
        return not self.offen and time.monotonic() - self.letzte_aktivitaet >= NETZ_RUHE_S

    def pruefen(self) -> None:
        """Löst Fehlschlag aus, wenn eine Bot-Abfrage kam oder eine verfolgte Anfrage gescheitert ist."""
        if self.abfrage:
            # Eine Abfrage wird nie umgangen und nicht wiederholt.
            raise Fehlschlag("bot_schutz", wiederholen=False)
        if self.probleme:
            raise Fehlschlag(f"ressource_{self.probleme[0]}")
