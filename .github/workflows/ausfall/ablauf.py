"""
Ablauf der beiden Aufrufe.

Exit-Codes: 0 ok, 1 gescheitert. „melden“ scheitert bewusst sichtbar (der Lauf wird rot): Alles ist dann schon online, und eine
Überwachung, die still ausfällt, wäre keine.
"""

from __future__ import annotations

import os
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

from . import frische, meldung, verlauf
from .bereiche import ARCHIV, BEREICHE, LAUF, MIN_LAEUFE, SICHERUNG, VEROEFFENTLICHUNG
from .github import WORKFLOW, GitHub
from .verlauf import Ausfall

PUBLIC = Path("public")


def pruefen(env: dict[str, str], jetzt: datetime) -> None:
    """Umgebung: BASE_URL, TS (Beginn des Laufs, aus Schritt 4), RUNNER_TEMP, GITHUB_OUTPUT."""
    beginn = datetime.strptime(env["TS"], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    ohne = frische.nicht_frisch(PUBLIC, Path(env["RUNNER_TEMP"]) / "snapshots", beginn, jetzt)
    neu = verlauf.fortschreiben(verlauf.lade(env["BASE_URL"]), ohne, jetzt)
    (PUBLIC / verlauf.DATEI).write_text(verlauf.packen(neu) + "\n", encoding="utf-8")
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as ausgabe:
        ausgabe.write(f"ausfaelle={verlauf.packen(neu)}\n")
    for kennung, a in neu.items():
        print(f"Ausfälle: {kennung} ohne frische Daten, Läufe in Folge: {a.laeufe}.")
    if not neu:
        print("Ausfälle: keine, alle Seiten haben frische Daten.")


def melden(env: dict[str, str], jetzt: datetime) -> None:
    """Umgebung: ERGEBNIS (des Build-Jobs), AUSFAELLE, ZUSTAENDIG, GH_TOKEN; vom Runner GITHUB_*."""
    repo = env["GITHUB_REPOSITORY"]
    konto, name = repo.split("/")
    umfeld = meldung.Umfeld(
        # wie BASE_URL in Schritt 4; die gibt es hier nicht, wenn der Build-Job früh scheitert
        basis=f"https://{konto.lower()}.github.io/{name}",
        laeufe=f"{env['GITHUB_SERVER_URL']}/{repo}/actions/workflows/{WORKFLOW}",
        zustaendig=env["ZUSTAENDIG"])
    github = GitHub(env["GITHUB_API_URL"], repo, env["GH_TOKEN"])
    issues = github.issues()
    if env["ERGEBNIS"] == "success":
        bereiche = {**BEREICHE, VEROEFFENTLICHUNG: LAUF, ARCHIV: SICHERUNG}
        stand = verlauf.auspacken(env["AUSFAELLE"])
        gesichert = github.zuletzt_ergaenzt(ARCHIV)
        if jetzt - gesichert >= SICHERUNG.ab:
            stand[ARCHIV] = Ausfall(gesichert, MIN_LAEUFE)
    else:
        # Nichts wurde veröffentlicht: Über die einzelnen Quellen sagt dieser Lauf nichts
        frueher, beginn_bekannt = github.gescheiterte_laeufe()
        if not beginn_bekannt and meldung.eigene(issues, VEROEFFENTLICHUNG):
            return  # dauert schon Tage und ist längst gemeldet; den richtigen Beginn nennt nur noch das Issue
        bereiche = {VEROEFFENTLICHUNG: LAUF}
        stand = {VEROEFFENTLICHUNG: Ausfall(frueher[-1] if frueher else jetzt, len(frueher) + 1)}
    for name, bereich in bereiche.items():
        meldung.abgleichen(github, issues, name, bereich, stand, umfeld, jetzt)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    aufrufe = {"pruefen": pruefen, "melden": melden}
    if len(argv) != 1 or argv[0] not in aufrufe:
        print("Aufruf: melde_ausfaelle.py pruefen|melden", file=sys.stderr)
        return 1
    try:
        aufrufe[argv[0]](dict(os.environ), datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001 – nur den Typ melden, kein Traceback im öffentlichen Log
        grund = f"HTTP {e.code}" if isinstance(e, urllib.error.HTTPError) else type(e).__name__
        print(f"::error::Ausfälle: „{argv[0]}“ gescheitert ({grund}).")
        return 1
    return 0
