"""Was überwacht wird. Je Bereich gibt es höchstens ein offenes Issue, auch wenn mehrere seiner Seiten betroffen sind."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

# Erst nach mehreren Läufen in Folge: Fällt der externe Auslöser aus, liegen Stunden zwischen zwei Läufen, da wäre sonst
# schon der zweite gescheiterte Abruf ein „Ausfall seit Stunden“.
MIN_LAEUFE = 3

EINIGE_STUNDEN = timedelta(hours=3)


@dataclass(frozen=True)
class Bereich:
    titel: str              # Titel des Issues
    folge: str              # was die TVs inzwischen zeigen
    seiten: dict[str, str]  # Kennung → Pfad der veröffentlichten Seite
    ab: timedelta = EINIGE_STUNDEN


SNAPSHOTS = ("470-842-351", "287-953-334", "166-544-332", "715-733-686")

BEREICHE = {
    "wetter": Bereich(
        "Wetter: keine frische Vorhersage",
        "Kein Wetterdienst liefert eine Vorhersage, auch der Ersatz nicht. Die Seiten zeigen die letzte abgelegte Vorhersage.",
        {"wetter": "wetter/"}),
    # Der Plan reicht ein Jahr voraus: Das eilt nicht
    "kuechendienst": Bereich(
        "Küchendienst: Kalender nicht abrufbar",
        "Die Seite zeigt den Küchendienst aus dem zuletzt abgelegten Plan. Änderungen im Kalender fehlen darauf.",
        {"kuechendienst": "kuechendienst/"}, ab=timedelta(hours=24)),
    "stoerungen": Bereich(
        "ÖPNV-Störungen: Feed nicht aktuell",
        "Der Feed ist nicht erreichbar oder wird nicht mehr erneuert. Aktuelle Störungen fehlen auf den Seiten oder sind "
        "veraltet.",
        {"stoerungen": "stoerungen/"}),
    "snapshots": Bereich(
        "Snapshots: kein neues Bild",
        "Das Bild ließ sich nicht neu erstellen. Die TVs zeigen das zuletzt veröffentlichte.",
        {kennung: f"{kennung}/" for kennung in SNAPSHOTS}),
}

# Der Workflow „Wetter-Archiv“ sichert täglich. Einen Monat lang lässt sich alles nachholen, eine Woche davon ist unbedenklich.
ARCHIV = "wetter-archiv"  # so heißt auch der Ordner im Repo
SICHERUNG = Bereich(
    "Wetter-Archiv: wird nicht mehr gesichert",
    "Der Workflow „Wetter-Archiv“ hat seit über einer Woche nichts mehr gesichert. Den TVs fehlt nichts, aber Vorhersagen, die "
    "älter als ein Monat sind, gehen verloren.",
    {ARCHIV: "wetter/archiv.json"}, ab=timedelta(days=7))

# Bricht der Lauf ab oder scheitert der Deploy, wird gar nichts erneuert. Das zeigt der Verlauf der Läufe auf GitHub, nicht
# ausfaelle.json (die käme dann ja nicht online).
VEROEFFENTLICHUNG = "veroeffentlichung"
LAUF = Bereich(
    "Veröffentlichung scheitert: alle Seiten veralten",
    "Der Workflow „Website Snapshots & Küchendienst“ bricht ab, bevor er etwas veröffentlicht. Alle Seiten zeigen den Stand "
    "davor.",
    {VEROEFFENTLICHUNG: ""})
