"""
Dauerhaftes Archiv: teilt das veröffentlichte Archiv (archiv.py, ein Monat) in eine Datei je Tag. Sie liegen im Branch
„wetter-archiv“ und bleiben für immer (Wunsch des Nutzers, 30.12.2026: „Vielleicht ein Jahr oder sogar noch mehr?“).

Auf den Seiten wäre dafür kein guter Platz: Jeder Lauf müsste alles holen und wieder hochladen, und ließe es sich einmal nicht
holen, wäre alles weg. Eine Datei im Branch wird einmal geschrieben und nie wieder angefasst.

Geschrieben werden nur abgeschlossene Tage, und zwar alle, die im Branch noch fehlen: Fällt das Sichern aus, holt es der nächste
Lauf nach, solange der Tag im veröffentlichten Archiv steht. Jede Datei ist aufgebaut wie das Archiv, vergleiche_wetter.py liest
also beide.

Nur Standardbibliothek: Der Workflow (wetter-archiv.yml) darf ins Repo schreiben und installiert deshalb keine Pakete.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

LIESMICH = """\
# Wetter-Archiv

Was GeoSphere Austria, Deutscher Wetterdienst und MET Norway für Wien vorhergesagt haben und was die Wetterseiten daraus
gemacht haben („Angezeigt“), alle drei Stunden, je Tag eine Datei. Damit lässt sich nachrechnen, welche Quelle besser trifft.

Der Workflow „Wetter-Archiv“ ergänzt jede Nacht den Vortag. Den Aufbau beschreibt `.github/workflows/wetter/archiv.py` auf `main`.
Auswerten: `python .github/workflows/vergleiche_wetter.py --datei …/2027/*.json`.

Datenquellen: GeoSphere Austria (data.hub.geosphere.at), Deutscher Wetterdienst (opendata.dwd.de), MET Norway (api.met.no),
CC BY 4.0, Daten bearbeitet.
"""


def je_tag(archiv: dict, heute: date) -> dict[date, dict]:
    """Die abgeschlossenen Tage. Ein Eintrag gehört zu dem Tag, an dem er geholt wurde (Wiener Zeit, wie im Archiv)."""
    tage: dict[date, dict] = {}
    for name, eintraege in archiv.items():
        for schluessel, eintrag in eintraege.items():
            tag = datetime.fromisoformat(schluessel).date()
            if tag < heute:
                tage.setdefault(tag, {}).setdefault(name, {})[schluessel] = eintrag
    return tage


def sichern(archiv: dict, ordner: Path, heute: date) -> list[date]:
    """Schreibt, was in ordner noch fehlt, und gibt die neuen Tage zurück."""
    liesmich = ordner / "README.md"
    if not liesmich.exists():
        liesmich.write_text(LIESMICH, encoding="utf-8")
    neu = []
    for tag, inhalt in sorted(je_tag(archiv, heute).items()):
        datei = ordner / f"{tag:%Y}" / f"{tag:%Y-%m-%d}.json"
        if datei.exists():
            continue
        datei.parent.mkdir(exist_ok=True)
        datei.write_text(json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        neu.append(tag)
    return neu
