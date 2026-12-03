# -*- coding: utf-8 -*-
"""
Wächter: Kein Aufruf an den Browser darf den ganzen Lauf aufhalten.

Playwrights eigene Zeitlimits greifen nicht in jedem Fall. Blockiert eine Seite ihren Hauptthread, während
eine Prüfung in ihr läuft (Endlosschleife im Skript der Seite), kommt wait_for_function() trotz timeout
nie zurück: Playwright wartet dann ohne Zeitlimit darauf, in der Seite aufzuräumen (gemessen mit 1.65.3).
Der Aufruf hinge bis zum äußeren timeout des Workflow-Schritts, und die übrigen Seiten kämen nicht mehr dran.

Deshalb läuft neben jedem Aufruf, der an der Seite hängen kann, eine Uhr (frist). Ist der Aufruf KULANZ_S
nach seinem Zeitlimit noch nicht zurück, beendet der Wächter Chrome von außen. Der hängende Aufruf endet
damit sofort, die Seite scheitert mit „seite_haengt“, und für die nächste Seite startet Chrome neu
(browser.Chrome).

Der Wächter ruft nie Playwright auf (aus einem zweiten Thread wäre das nicht erlaubt). Er kennt nur die
Prozessnummer von Chrome – und beendet nie etwas auf Verdacht: Die Nummer gilt nur, wenn der Prozess von
diesem Skript abstammt (Chrome wird vom Treiber gestartet, der Treiber von uns), und nur, solange er
derselbe Prozess ist (gleiche Startzeit). So trifft er weder einen fremden Prozess, der die Nummer nach dem
Ende von Chrome bekommen hat, noch einen, der zufällig so heißt, weil Chrome seine Nummern anders zählt
(eigener Prozessraum).
"""

from __future__ import annotations

import os
import signal
import threading

from .einstellungen import KULANZ_S
from .kurzcode import Fehlschlag

_sperre = threading.Lock()
_chrome: tuple[int, str | None] | None = None   # (Prozessnummer, Startzeit) des laufenden Chrome; None: keiner bekannt
_beendet = False                                 # hat der Wächter diesen Chrome beendet?


def _angaben(prozessnummer: int) -> list[bytes] | None:
    """Die Angaben zum Prozess aus /proc/<Nummer>/stat ab Feld 3 (Linux); None, wenn es sie nicht gibt."""
    try:
        with open(f"/proc/{prozessnummer}/stat", "rb") as datei:
            # Feld 2 (der Name in Klammern) darf selbst Leerzeichen und Klammern enthalten
            angaben = datei.read().rsplit(b")", 1)[1].split()
    except (OSError, IndexError):
        return None
    return angaben if len(angaben) >= 20 else None


def _startzeit(prozessnummer: int) -> str | None:
    """
    Startzeit des Prozesses, wie Linux sie führt (Feld 22). Zwei Prozesse, die nacheinander dieselbe Nummer
    bekommen, unterscheiden sich darin. None, wenn sie sich nicht lesen lässt.
    """
    angaben = _angaben(prozessnummer)
    return angaben[19].decode("ascii", "replace") if angaben else None


def _stammt_von_uns(prozessnummer: int) -> bool:
    """Ist der Prozess ein Nachfahre dieses Skripts (Kind, Enkel …)? Ohne /proc gilt: nicht feststellbar, nein."""
    nummer = prozessnummer
    for _ in range(64):   # kein Prozessbaum ist so tief; die Grenze schützt nur vor einer Endlosschleife
        angaben = _angaben(nummer)
        try:
            nummer = int(angaben[1])   # Feld 4: Nummer des Elternprozesses
        except (TypeError, ValueError):
            return False
        if nummer == os.getpid():
            return True
        if nummer <= 1:
            return False
    return False


def _proc_vorhanden() -> bool:
    """Gibt es /proc (Linux, also auch auf dem Runner)? Nur dann lässt sich die Abstammung prüfen."""
    return _angaben(os.getpid()) is not None


def chrome_merken(prozessnummer: object) -> None:
    """
    Nennt dem Wächter den laufenden Chrome; None, wenn keiner läuft. Alles, was keine Prozessnummer eines
    Nachfahren dieses Skripts ist, gilt als „keiner bekannt“ – der Wächter beendet nie etwas auf Verdacht.
    (Ohne /proc, also außerhalb von Linux, lässt sich die Abstammung nicht prüfen; dort zählt die Nummer.)
    """
    global _chrome, _beendet
    gueltig = type(prozessnummer) is int and prozessnummer > 1 and prozessnummer not in (os.getpid(), os.getppid())
    gueltig = gueltig and (_stammt_von_uns(prozessnummer) or not _proc_vorhanden())
    with _sperre:
        _chrome = (prozessnummer, _startzeit(prozessnummer)) if gueltig else None
        _beendet = False


def kennt_chrome() -> bool:
    """Kann der Wächter eingreifen? Ohne Prozessnummer bleibt nur das äußere timeout des Workflow-Schritts."""
    return _chrome is not None


def hat_chrome_beendet() -> bool:
    """
    Hat der Wächter den zuletzt genannten Chrome beendet? Dann taugt dessen Browser-Objekt nicht mehr – auch
    wenn Playwright vom Ende noch nichts weiß (is_connected() erfährt es erst mit einem späteren Aufruf).
    """
    return _beendet


class frist:
    """
    Bewacht einen Aufruf an den Browser:

        with frist(sekunden):
            seite.aufruf(timeout=sekunden * 1000)

    sekunden ist das Zeitlimit, das der Aufruf selbst hat. Ist er KULANZ_S danach noch nicht zurück, wird
    Chrome beendet. Der Block endet dann mit Fehlschlag „seite_haengt“ – gleich, was der Aufruf noch
    geliefert oder gemeldet hat (sein Ergebnis stammt aus einem Browser, den es nicht mehr gibt).
    """

    def __init__(self, sekunden: float) -> None:
        self._ausgeloest = False
        self._uhr = threading.Timer(max(0.0, sekunden) + KULANZ_S, self._beenden)
        self._uhr.daemon = True

    def _beenden(self) -> None:
        global _beendet
        with _sperre:
            if _chrome is None:
                return
            self._ausgeloest = True
            _beendet = True
            nummer, startzeit = _chrome
            if startzeit is not None and _startzeit(nummer) != startzeit:
                return   # Chrome ist schon beendet; seine Nummer gehört inzwischen womöglich einem anderen Prozess
            try:
                os.kill(nummer, signal.SIGKILL)
            except OSError:
                pass   # Chrome ist schon beendet

    def __enter__(self) -> "frist":
        self._uhr.start()
        return self

    def __exit__(self, typ, wert, spur) -> bool:
        self._uhr.cancel()
        self._uhr.join()   # läuft _beenden() gerade, wird es abgewartet
        if self._ausgeloest:
            # Nicht wiederholen: Eine Seite, die ihren Hauptthread blockiert, tut das beim zweiten Versuch
            # wieder, und jeder Versuch kostete einen Neustart von Chrome.
            raise Fehlschlag("seite_haengt", wiederholen=False) from None
        return False
