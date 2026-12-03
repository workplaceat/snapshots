# -*- coding: utf-8 -*-
"""
Browser: das vorinstallierte Chrome des Runners starten und nach einem Absturz neu starten.

Bewusst Google Chrome (channel="chrome", neuer Headless-Modus) und keine eigenen Start-Schalter: Nur so
entspricht das Bild Pixel für Pixel dem des Screenshot-Dienstes. Playwrights eigene „Headless Shell“
(Start ohne channel) rendert die Schrift anders.
"""

from __future__ import annotations

import os
import re

from . import waechter
from .ausgabe import sag
from .einstellungen import MAX_NEUSTARTS, ZEIT_AUFRUF_S, ZEIT_BROWSERSTART_S
from .kurzcode import Fehlschlag, typname


def browser_starten(playwright):
    """
    Vorinstalliertes Google Chrome des Runners. SNAPSHOT_CHROME_PFAD (nur für lokale Tests) nennt
    stattdessen eine Chrome-Datei.
    """
    pfad = os.environ.get("SNAPSHOT_CHROME_PFAD", "").strip()
    optionen = {"executable_path": pfad} if pfad else {"channel": "chrome"}
    return playwright.chromium.launch(headless=True, timeout=ZEIT_BROWSERSTART_S * 1000, **optionen)


def startgrund(exc: BaseException) -> str:
    """Warum Chrome nicht startete: „nicht_gefunden“ (Datei fehlt), sonst nur der Typ der Ausnahme."""
    text = str(exc)
    if "is not found at" in text or "executable doesn't exist" in text:
        return "nicht_gefunden"
    return typname(exc)


def runner_abbild() -> str:
    """
    Kennung des Runner-Abbilds (z. B. „, Abbild ubuntu24 20261201.1“). Chrome kommt aus diesem Abbild und
    wechselt mit ihm; so lässt sich eine Änderung im Bild später einem Abbild zuordnen.
    """
    teile = [os.environ.get(name, "") for name in ("ImageOS", "ImageVersion")]
    teile = [teil for teil in teile if re.fullmatch(r"[A-Za-z0-9._-]{1,40}", teil)]
    return f", Abbild {' '.join(teile)}" if teile else ""


def playwright_version() -> str:
    """
    Version von Playwright (z. B. „, Playwright 1.65.3“). Playwright bestimmt die Start-Schalter von Chrome
    und damit das Bild mit; steht die Version neben der von Chrome, lässt sich eine Änderung zuordnen.
    """
    try:
        from importlib.metadata import version
        nummer = version("playwright")
    except Exception:  # noqa: BLE001
        return ""
    return f", Playwright {nummer}" if re.fullmatch(r"[A-Za-z0-9.+-]{1,30}", nummer) else ""


def prozessnummer(browser) -> int | None:
    """
    Prozessnummer des gestarteten Chrome – der Wächter braucht sie, um ein hängendes Chrome zu beenden.
    None, wenn sie sich nicht ermitteln lässt (dann greift der Wächter nicht ein).
    """
    try:
        sitzung = browser.new_browser_cdp_session()
        try:
            prozesse = sitzung.send("SystemInfo.getProcessInfo")["processInfo"]
        finally:
            sitzung.detach()
        nummer = next((p.get("id") for p in prozesse if isinstance(p, dict) and p.get("type") == "browser"), None)
    except Exception:  # noqa: BLE001
        return None
    return nummer if type(nummer) is int and nummer > 1 else None


class Chrome:
    """
    Der laufende Browser. Stürzt er ab oder musste ihn der Wächter beenden, wird er für die nächste
    Aufnahme neu gestartet – sonst kostete das bei einer Seite auch die Bilder aller übrigen.
    """

    def __init__(self, playwright) -> None:
        self._playwright = playwright
        self._browser = None
        self._neustarts = 0

    def starten(self):
        self._browser = browser_starten(self._playwright)
        waechter.chrome_merken(prozessnummer(self._browser))
        return self._browser

    @property
    def bewacht(self) -> bool:
        """Kennt der Wächter diesen Chrome? Sonst könnte er ihn nicht beenden, wenn ein Aufruf hängt."""
        return waechter.kennt_chrome()

    def zeile(self, start_ms: int) -> str:
        """
        Die Zeile im Log, die zeigt, womit gerendert wird. „ohne Wächter“ heißt: Die Prozessnummer von
        Chrome ließ sich nicht sicher ermitteln; hinge ein Aufruf, bliebe nur das äußere timeout des Schritts.
        """
        return (f"Chrome {self._browser.version}{playwright_version()}, Start {start_ms} ms{runner_abbild()}"
                f"{'' if self.bewacht else ', ohne Wächter'}.")

    def holen(self):
        """Liefert den laufenden Browser; löst Fehlschlag aus, wenn er sich nicht wieder starten lässt."""
        if self._browser is not None and self._browser.is_connected() and not waechter.hat_chrome_beendet():
            return self._browser
        if self._neustarts >= MAX_NEUSTARTS:
            raise Fehlschlag("chrome_abgestuerzt", wiederholen=False)
        self._neustarts += 1
        self.beenden()
        try:
            self.starten()
        except Exception:  # noqa: BLE001 – Meldung kann Pfade und Parameter enthalten
            raise Fehlschlag("chrome_abgestuerzt", wiederholen=False) from None
        sag("Chrome lief nicht mehr und wurde neu gestartet.")
        return self._browser

    def beenden(self) -> None:
        try:
            if self._browser is not None:
                with waechter.frist(ZEIT_AUFRUF_S):
                    self._browser.close()
        except Exception:  # noqa: BLE001
            pass
        waechter.chrome_merken(None)
        self._browser = None
