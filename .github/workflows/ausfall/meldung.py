"""
Aus dem Verlauf werden Issues: je Bereich höchstens ein offenes.

- Neu: sobald eine Seite lange genug keine frischen Daten hat. GitHub schickt dem Zuständigen eine Mail.
- Kommt eine Seite dazu oder erholt sich eine, wird der Text ergänzt (ohne Mail).
- Haben alle Seiten des Bereichs wieder frische Daten, wird es geschlossen (wieder eine Mail).
- Hat jemand das Issue von Hand geschlossen, kommt für denselben Ausfall der Seiten, die darin stehen, kein neues.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .bereiche import Bereich
from .github import GitHub, Issue
from .verlauf import Ausfall, Verlauf

WIEN = ZoneInfo("Europe/Vienna")


@dataclass(frozen=True)
class Umfeld:
    basis: str       # Adresse der veröffentlichten Seiten
    laeufe: str      # Adresse der Läufe auf GitHub (vollständig: In der Mail gingen relative Links ins Leere)
    zustaendig: str  # GitHub-Konto, dem die Issues zugewiesen werden


def _marke(name: str) -> str:
    """Unsichtbar im Text des Issues; daran erkennt der nächste Lauf, zu welchem Bereich es gehört."""
    return f"<!-- ausfall:{name} -->"


def eigene(issues: list[Issue], name: str) -> list[Issue]:
    """Die Issues zu diesem Bereich. Über der Marke kann eine Notiz stehen, die jemand auf GitHub dazugeschrieben hat."""
    return [i for i in issues if _marke(name) in i.text]


def _zeit(zeit: datetime) -> str:
    return f"{zeit.astimezone(WIEN):%d.%m.%Y, %H:%M} Uhr"


def text(name: str, bereich: Bereich, betroffen: Verlauf, umfeld: Umfeld) -> str:
    zeilen = [f"- [{pfad or 'Alle Seiten'}]({umfeld.basis}/{pfad}): seit dem Lauf vom {_zeit(betroffen[k].seit)}"
              for k, pfad in bereich.seiten.items() if k in betroffen]
    return "\n".join([
        _marke(name), bereich.folge, "", "**Betroffen:**", "", *zeilen, "",
        "Dieses Issue schließt sich von selbst, sobald es wieder frische Daten gibt. Wer es vorher schließt, bekommt zu "
        "diesem Ausfall keine weitere Meldung. Einzelheiten stehen als Warnungen an den "
        f"[Läufen]({umfeld.laeufe}).", ""])


def _schon_gemeldet(issues: list[Issue], pfad: str, ausfall: Ausfall) -> bool:
    """Nur ein Issue, in dem diese Seite steht: Eine andere Seite des Bereichs kann früher ausgefallen sein."""
    return any(i.angelegt >= ausfall.seit and pfad in i.text for i in issues)


def abgleichen(github: GitHub, issues: list[Issue], name: str, bereich: Bereich, verlauf: Verlauf,
               umfeld: Umfeld, jetzt: datetime) -> None:
    bisher = eigene(issues, name)
    offen = next((i for i in bisher if i.offen), None)
    laufend = {k: verlauf[k] for k in bereich.seiten if k in verlauf}
    betroffen = {k: a for k, a in laufend.items() if a.zu_melden(bereich.ab, jetzt)}

    if offen and not laufend:
        github.schliessen(offen.nummer, f"{offen.text.rstrip()}\n\n**Behoben:** wieder frisch seit dem Lauf vom {_zeit(jetzt)}.\n")
        print(f"Ausfälle: Issue {offen.nummer} geschlossen ({name}).")
    elif offen and betroffen:
        notiz = offen.text.partition(_marke(name))[0]
        neu = notiz + text(name, bereich, betroffen, umfeld)
        # GitHub gibt Zeilenenden und Leerraum am Ende nicht unbedingt so zurück, wie sie ankamen
        if neu.split() != offen.text.split():
            github.aendern(offen.nummer, neu)
            print(f"Ausfälle: Issue {offen.nummer} ergänzt ({name}).")
    elif not offen and any(not _schon_gemeldet(bisher, bereich.seiten[k], a) for k, a in betroffen.items()):
        nummer = github.anlegen(bereich.titel, text(name, bereich, betroffen, umfeld), umfeld.zustaendig)
        print(f"Ausfälle: Issue {nummer} angelegt ({name}).")
