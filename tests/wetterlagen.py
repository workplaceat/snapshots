"""
Künstliche Wetterlagen zum Testen der Wetterseiten.

Jede Wetterlage ist ein vollständiges `Wetter`-Objekt (aktuelle Werte, Stunden, Tage), gebaut wie im
Betrieb aus Messung und Vorhersagestunden (`modell.zusammenfuehren()`): So sieht auch ein Ausfall aus wie
dort. Damit lässt sich jede Seite mit jedem Wettercode, Extremwerten und Ausfällen erzeugen, ohne die APIs
abzufragen.

Vorschau aller Wetterlagen als HTML (z. B. zum Ansehen im Browser):
    python tests/wetterlagen.py ZIELVERZEICHNIS
→ ZIEL/<wetterlage>/<seite>.html und ZIEL/index.html
"""

from __future__ import annotations

import html
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "workflows"))

from wetter import modell, wettercodes  # noqa: E402
from wetter.modell import WIEN, Messung, Stunde, Tag, Wetter  # noqa: E402

# Mittag: Tagessymbole, Stunden bis in die Nacht
MITTAG = datetime(2026, 12, 3, 13, 10, tzinfo=WIEN)
ABEND = datetime(2026, 12, 3, 21, 40, tzinfo=WIEN)

# Typische Niederschlagsmenge je Stunde für einen Code (mm)
_MENGE = {
    8: 0.3, 9: 1.2, 10: 4.5, 11: 0.4, 12: 1.0, 13: 3.0, 14: 0.3, 15: 1.0, 16: 3.5,
    17: 0.8, 18: 2.0, 19: 6.0, 20: 0.6, 21: 1.5, 22: 3.0, 23: 0.5, 24: 1.5, 25: 4.0,
    26: 2.5, 27: 5.0, 28: 12.0, 29: 2.0, 30: 6.0, 31: 1.5, 32: 5.0,
}


def menge(code: int) -> float:
    return _MENGE.get(code, 0.0)


def _ist_tag(zeit: datetime) -> bool:
    return 8 <= zeit.hour < 16


def wetter(
    codes_stunden: Iterable[int],
    codes_tage: Iterable[int],
    jetzt: datetime = MITTAG,
    temp: float = 3.4,
    stunden_temp: Optional[Callable[[int], float]] = None,
    tage_temp: Optional[Callable[[int], tuple[float, float]]] = None,
    gemessen: bool = True,
    wind: Optional[float] = 14.0,
    boeen: Optional[float] = 31.0,
    feuchte: Optional[float] = 78.0,
    niederschlag: Optional[Callable[[int, int], float]] = None,
    uv: Optional[float] = 1.7,
) -> Wetter:
    """
    Baut ein Wetter-Objekt. codes_stunden gilt für die Stunden ab der nächsten vollen
    Stunde (wird wiederholt, bis 24 Stunden gefüllt sind), der erste auch für jetzt, codes_tage für
    heute und die folgenden Tage (Anzahl = Anzahl der Tage auf der Wochenseite).
    gemessen=False: Die Messstation antwortet nicht; temp, wind und boeen sind dann vorhergesagt.
    uv: UV-Index für jetzt und jede Stunde.
    """
    codes_stunden = list(codes_stunden)
    codes_tage = list(codes_tage)
    voll = jetzt.replace(minute=0, second=0, microsecond=0)
    stunden = [Stunde(voll, temp, codes_stunden[0], _ist_tag(voll), menge(codes_stunden[0]), wind, boeen, uv=uv)]
    for i in range(24):
        zeit = voll + timedelta(hours=i + 1)
        code = codes_stunden[i % len(codes_stunden)]
        t = stunden_temp(i) if stunden_temp else temp + (i % 5) * 0.4 - 0.8
        mm = niederschlag(i, code) if niederschlag else menge(code)
        stunden.append(Stunde(zeit, t, code, _ist_tag(zeit), mm, wind, boeen, uv=uv))
    tage = []
    for i, code in enumerate(codes_tage):
        lo, hi = tage_temp(i) if tage_temp else (temp - 3 - i % 3, temp + 2 + i % 4)
        tage.append(Tag(jetzt.date() + timedelta(days=i), code, hi, lo, menge(code) * 6,
                        "GeoSphere Austria" if i < 3 else "MET Norway"))
    messung = Messung(jetzt, temp, feuchte, wind, boeen) if gemessen else None
    # Die Tage sind vorgegeben, damit jede Seite jeden Code auch als Tagessymbol zeigt
    w = modell.zusammenfuehren(messung, tuple(stunden), tuple(tage), jetzt)
    return replace(w, tage=tuple(tage))


def je_code(code: int) -> Wetter:
    """Alles mit einem einzigen Wettercode (zeigt Symbol und Text auf jeder Seite)."""
    return wetter([code], [code] * 7, temp=-1.6 if code in range(11, 26) or code > 28 else 4.2)


def _gemischt(codes: list[int], jetzt: datetime = MITTAG) -> Wetter:
    tage = (codes * 2)[:7]
    return wetter(codes, tage, jetzt=jetzt)


WETTERLAGEN: dict[str, Callable[[], Wetter]] = {
    **{f"code-{c:02d}": (lambda c=c: je_code(c)) for c in sorted(wettercodes.CODES)},
    # Viele verschiedene Symbole auf einer Seite
    "gemischt-1-12": lambda: _gemischt(list(range(1, 13))),
    "gemischt-13-24": lambda: _gemischt(list(range(13, 25))),
    "gemischt-25-32": lambda: _gemischt(list(range(25, 33)) + [1, 2, 3, 6]),
    # Nacht: Mond statt Sonne, Tageswechsel in der Stundenleiste
    "nacht-klar": lambda: wetter([1, 2, 3, 1, 2, 3], [1, 2, 3, 2, 1, 3, 2], jetzt=ABEND, temp=-4.3, uv=0.0),
    # Längster Text auf allen Seiten
    "langer-text": lambda: wetter([30], [30, 32, 29, 31, 30, 32, 29], temp=0.4, uv=10.4),
    # Extremwerte
    "hitze": lambda: wetter(
        [1, 2, 26, 28], [1, 2, 3, 28, 1, 1, 2], temp=38.6,
        stunden_temp=lambda i: 39.4 - i * 0.6, tage_temp=lambda i: (24.8 + i, 39.9 - i),
        wind=4.0, boeen=9.0, feuchte=21.0, uv=11.2,
    ),
    "kaelte": lambda: wetter(
        [16, 25, 15, 14], [16, 25, 1, 1, 5, 14, 16], temp=-24.4,
        stunden_temp=lambda i: -24.4 - i * 0.5, tage_temp=lambda i: (-28.6 + i, -14.2 - i),
        wind=46.0, boeen=88.0, feuchte=100.0,
    ),
    "sturm-starkregen": lambda: wetter(
        [19, 10, 28, 10], [19, 28, 10, 10, 9, 19, 28], temp=17.8,
        niederschlag=lambda i, code: (38.5, 12.3, 6.0, 0.04)[i % 4],
        wind=96.0, boeen=134.0, feuchte=99.0,
    ),
    "null-grad": lambda: wetter(
        [5, 6, 7, 12], [5, 6, 7, 12, 5, 6, 7], temp=-0.04,
        stunden_temp=lambda i: (-0.4, 0.4, -0.04, 0.0)[i % 4], tage_temp=lambda i: (-0.4, 0.4),
        wind=0.0, boeen=0.0,
    ),
    # Ausfälle
    "station-ausgefallen": lambda: wetter([3, 8, 9], [3, 8, 9, 5, 3, 2, 1], gemessen=False, uv=10.4),
    # Alles zugleich in der Fußzeile: beide Hinweise und alle drei Wetterdienste
    "alles-ausgefallen": lambda: replace(wetter([3, 8, 9], [3, 8, 9, 5, 3, 2, 1], jetzt=ABEND, gemessen=False),
                                         vorhersage_von=ABEND),
    "nur-3-tage": lambda: wetter([3, 4, 5], [3, 4, 5]),
    "ohne-wind": lambda: wetter([4], [4, 5, 4, 5, 4, 5, 4], wind=None, boeen=None),
    "ohne-uv": lambda: wetter([4], [4, 5, 4, 5, 4, 5, 4], uv=None),
}


def alle() -> dict[str, Wetter]:
    return {name: erzeuge() for name, erzeuge in WETTERLAGEN.items()}


def vorschau(ziel: Path) -> None:
    from wetter.seiten import SEITEN

    links = []
    for name, w in alle().items():
        (ziel / name).mkdir(parents=True, exist_ok=True)
        for seite, modul in SEITEN.items():
            (ziel / name / f"{seite}.html").write_text(modul.html(w), encoding="utf-8")
            links.append(f'<li><a href="{name}/{seite}.html">{html.escape(name)} – {seite}</a></li>')
    (ziel / "index.html").write_text(
        '<!DOCTYPE html><meta charset="utf-8"><ul>' + "".join(links) + "</ul>", encoding="utf-8"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Aufruf: python tests/wetterlagen.py ZIELVERZEICHNIS")
    vorschau(Path(sys.argv[1]))
