# -*- coding: utf-8 -*-
"""
Adresse: die geheime Adresse einer Quellseite prüfen und beim Log als geheim anmelden.
"""

from __future__ import annotations

import re
import urllib.parse

from .ausgabe import verbergen

LOKALE_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def adresse_pruefen(wert: str) -> tuple[str, str] | None:
    """
    Liefert (Adresse, Hostname) oder None, wenn der Wert keine brauchbare Adresse ist.
    Erlaubt ist nur https (http nur für den eigenen Rechner – das brauchen die Tests).
    Ein Rechnername mit Sonderzeichen (Umlaute) muss in der Punycode-Form „xn--…“ angegeben sein: Chrome
    nennt ihn nur so, und der Vergleich „noch derselbe Rechner?“ schlüge sonst bei jedem Lauf fehl.
    """
    adresse = wert.strip()
    if not adresse or re.search(r"\s", adresse):
        return None
    try:
        teile = urllib.parse.urlsplit(adresse)
        host = (teile.hostname or "").lower()
        teile.port  # löst bei ungültigem Port ValueError aus
    except ValueError:
        return None
    if not host or not host.isascii():
        return None
    if teile.scheme == "https" or (teile.scheme == "http" and host in LOKALE_HOSTS):
        return adresse, host
    return None


def adresse_verbergen(roh: str) -> None:
    """Meldet die Adresse und alles daraus Ableitbare als geheim an – auch wenn sie ungültig ist."""
    adresse = roh.strip()
    verbergen(roh)
    verbergen(adresse)
    verbergen(adresse.rstrip("/"))
    try:
        teile = urllib.parse.urlsplit(adresse)
        host = teile.hostname or ""     # von urlsplit kleingeschrieben
        netz = teile.netloc
        zugang = (teile.username, teile.password)
    except ValueError:
        return
    if netz:
        verbergen(f"{teile.scheme}://{netz}")
        verbergen(netz)
        verbergen(netz.lower())
    for wert in zugang:                 # Zugangsdaten in der Adresse (Benutzer:Kennwort@Rechner)
        verbergen(wert)
    if host and host not in LOKALE_HOSTS:
        verbergen(host)
        stelle = netz.lower().rfind(host)
        if stelle >= 0:                 # der Rechnername in der Schreibweise des Secrets
            verbergen(netz[stelle:stelle + len(host)])
        try:
            verbergen(host.encode("idna").decode("ascii"))
        except (UnicodeError, ValueError):
            pass
