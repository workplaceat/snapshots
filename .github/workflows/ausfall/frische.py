"""
Bekam eine Seite in diesem Lauf frische Daten?

Abgelesen an dem, was gleich veröffentlicht wird: In den Ablagen steht, wann die Quelle zuletzt geantwortet hat. So müssen
die Schritte davor nichts eigens melden, und im Zweifel (Ablage fehlt oder ist unlesbar) gilt eine Seite als nicht frisch.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable

from kalender.takt import abruf_faellig

from .bereiche import SNAPSHOTS

# Diese Wetterdienste liefern Vorhersagen (wie modell.QUELLEN im Paket wetter/). Ohne den Nowcast: Er reicht nur drei
# Stunden und ersetzt keine Vorhersage.
VORHERSAGEN = ("GeoSphere Austria", "Deutscher Wetterdienst", "MET Norway")

# So viele Stunden muss eine Vorhersage enthalten (modell.MIN_STUNDEN). MET Norway liefert manchmal nur die Tage.
MIN_STUNDEN = 12

# Der Feed wird alle 30 Minuten neu erstellt; so alt wird er nur, wenn er ausfällt oder stillsteht
FEED_HOECHSTENS = timedelta(minutes=90)


def _zeiten(datei: Path, lesen: Callable[[dict], Iterable[str]]) -> list[datetime]:
    try:
        zeiten = [datetime.fromisoformat(wert) for wert in lesen(json.loads(datei.read_text(encoding="utf-8")))]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return [z for z in zeiten if z.tzinfo]


def _gleich(a: Path, b: Path) -> bool:
    try:
        return a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def nicht_frisch(public: Path, bilder: Path, beginn: datetime, jetzt: datetime) -> set[str]:
    """
    Kennungen der Seiten ohne frische Daten. bilder: Ordner mit den selbst gerenderten Bildern; beginn: Beginn dieses Laufs.
    """
    wetter = _zeiten(public / "wetter/vorhersage.json",
                     lambda d: [s["abgerufen"] for name, s in d["quellen"].items()
                                if name in VORHERSAGEN and len(s["stunden"]) >= MIN_STUNDEN])
    dienste = _zeiten(public / "kuechendienst/plan.json", lambda d: [d["abgerufen"]])
    feed = _zeiten(public / "stoerungen/geplant.json", lambda d: [d["stand"]])
    frisch = {
        "wetter": any(z >= beginn for z in wetter),
        # Der Kalender wird nur zweimal täglich abgerufen: Nicht frisch ist der Plan erst, wenn ein fälliger Abruf scheiterte
        "kuechendienst": any(not abruf_faellig(z, beginn) for z in dienste),
        "stoerungen": any(jetzt - z <= FEED_HOECHSTENS for z in feed),
        # safe_fetch.sh übernimmt das gerenderte Bild unverändert oder gar nicht
        **{k: _gleich(bilder / f"{k}.png", public / k / "image.png") for k in SNAPSHOTS},
    }
    return {kennung for kennung, ja in frisch.items() if not ja}
