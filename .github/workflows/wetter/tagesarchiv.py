"""
Dauerhaftes Archiv: teilt das veröffentlichte Archiv (archiv.py, ein Monat) in eine Datei je Tag. Sie liegen im Repo unter
wetter-archiv, jeder Monat in einem eigenen Ordner, und bleiben für immer (Wünsche des Nutzers, 30.12.2026: „Vielleicht ein Jahr
oder sogar noch mehr?“, „Jedes Monat zB für sich“).

Auf den Seiten wäre dafür kein guter Platz: Jeder Lauf müsste alles holen und wieder hochladen, und ließe es sich einmal nicht
holen, wäre alles weg. Hier wird jede Datei einmal geschrieben und nie wieder angefasst.

Geschrieben werden nur abgeschlossene Tage, und zwar alle, die noch fehlen: Fällt das Sichern aus, holt es der nächste
Lauf nach, solange der Tag im veröffentlichten Archiv steht. Jede Datei ist aufgebaut wie das Archiv, vergleiche_wetter.py liest
also beide.

Nur Standardbibliothek: Der Workflow (wetter-archiv.yml) darf ins Repo schreiben und installiert deshalb keine Pakete.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path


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
    neu = []
    for tag, inhalt in sorted(je_tag(archiv, heute).items()):
        datei = ordner / f"{tag:%Y-%m}" / f"{tag:%Y-%m-%d}.json"
        if datei.exists():
            continue
        datei.parent.mkdir(exist_ok=True)
        datei.write_text(json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        neu.append(tag)
    return neu
