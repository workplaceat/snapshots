"""Die GitHub-Schnittstelle: Issues dieses Workflows lesen und schreiben, frühere Läufe ansehen."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

# Unter diesem Konto legt der Workflow Issues an. Nur solche zählen: In einem öffentlichen Repo kann jeder eines eröffnen.
KONTO = "github-actions[bot]"
WORKFLOW = "snapshots.yml"
BUILD_JOB = "build-and-publish"

VERSUCHE = 3
PAUSE_S = 5


@dataclass(frozen=True)
class Issue:
    nummer: int
    offen: bool
    angelegt: datetime
    text: str


class GitHub:
    def __init__(self, api: str, repo: str, token: str) -> None:
        self._basis = f"{api}/repos/{repo}"
        self._token = token

    def _anfrage(self, methode: str, pfad: str, daten: Optional[dict] = None) -> Any:
        anfrage = urllib.request.Request(
            f"{self._basis}{pfad}", method=methode, data=None if daten is None else json.dumps(daten).encode("utf-8"),
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json", "X-GitHub-Api-Version": "2022-11-28"})
        # Ein zweites Anlegen wäre ein zweites Issue samt Mail: Wiederholt wird nur, was sich gefahrlos wiederholen lässt
        versuche = 1 if methode == "POST" else VERSUCHE
        for versuch in range(1, versuche + 1):
            try:
                with urllib.request.urlopen(anfrage, timeout=20) as antwort:
                    return json.loads(antwort.read())
            except OSError as e:
                endgueltig = isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429
                if endgueltig or versuch == versuche:
                    raise
                time.sleep(PAUSE_S)

    def issues(self) -> list[Issue]:
        """Die neuesten Issues dieses Workflows, offene und geschlossene."""
        antwort = self._anfrage("GET", "/issues?state=all&creator=github-actions%5Bbot%5D&per_page=100")
        return [Issue(i["number"], i["state"] == "open", datetime.fromisoformat(i["created_at"].replace("Z", "+00:00")),
                      i["body"] or "")
                for i in antwort if i["user"]["login"] == KONTO and "pull_request" not in i]

    def anlegen(self, titel: str, text: str, zustaendig: str) -> int:
        return self._anfrage("POST", "/issues", {"title": titel, "body": text, "assignees": [zustaendig]})["number"]

    def aendern(self, nummer: int, text: str) -> None:
        self._anfrage("PATCH", f"/issues/{nummer}", {"body": text})

    def schliessen(self, nummer: int, text: str) -> None:
        self._anfrage("PATCH", f"/issues/{nummer}", {"body": text, "state": "closed", "state_reason": "completed"})

    def zuletzt_ergaenzt(self, ordner: str) -> datetime:
        """Zeit des letzten Commits auf main, der an diesem Ordner etwas geändert hat."""
        commit = self._anfrage("GET", f"/commits?path={ordner}&per_page=1")[0]
        return datetime.fromisoformat(commit["commit"]["committer"]["date"].replace("Z", "+00:00"))

    def gescheiterte_laeufe(self) -> tuple[list[datetime], bool]:
        """
        Beginn der letzten Läufe in Folge, die nichts veröffentlicht haben, der neueste zuerst (ohne den laufenden). Es zählt
        der Build-Job: Ein Lauf gilt auch dann als gescheitert, wenn nur das Rendern scheiterte und alles online ging.
        Dazu, ob davor einer gelang. Wenn nicht, begann der Ausfall vor den 100 Läufen (etwa zwei Tage), die GitHub auf einmal
        nennt.
        """
        zeiten: list[datetime] = []
        laeufe = self._anfrage("GET", f"/actions/workflows/{WORKFLOW}/runs?branch=main&status=completed&per_page=100")
        for lauf in laeufe["workflow_runs"]:
            if lauf["conclusion"] in ("cancelled", "skipped"):
                # Sagt nichts aus: etwa ein wartender Lauf, den ein neuerer verdrängt hat. Ein hängender zählt mit: Er scheitert
                # am Zeitlimit eines Schritts (snapshots.yml).
                continue
            if lauf["conclusion"] == "success":
                return zeiten, True
            jobs = self._anfrage("GET", f"/actions/runs/{lauf['id']}/jobs")["jobs"]
            if any(j["name"] == BUILD_JOB and j["conclusion"] == "success" for j in jobs):
                return zeiten, True
            zeiten.append(datetime.fromisoformat(lauf["created_at"].replace("Z", "+00:00")))
        return zeiten, False
