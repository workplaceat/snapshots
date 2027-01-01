"""
Ablage → Anzeige: stimmt Messwert, Nowcast und Vorhersage aufeinander ab, damit sie ohne Sprung ineinander übergehen
(Wunsch des Nutzers, 29.12.2026). Die Ablage und das Archiv behalten die Werte, wie sie von den Quellen kamen.

Temperatur: Liegt die Messung neben der Vorhersage, gilt der Unterschied weiter und klingt mit der Zeit ab. So beginnt der
Verlauf beim gemessenen Wert, gleich von welcher Quelle die Vorhersage kommt, und endet nach einem Tag bei ihr. Der Nowcast
zählt hier nicht: Am 29.12.2026 nachgemessen, machte er jede Vorhersage schlechter.

Kommt die Temperatur von einer anderen Quelle als die übrige Vorhersage (auswahl.py), ersetzt mit_temperatur() sie vorher.
Erst wenn sie feststeht, entscheidet abstimmen(), ob es für Schnee zu warm ist (wettercodes.zur_temperatur()). An den
späteren Tagen zählt dafür die Temperatur zu der Zeit, für die MET Norway den Schnee nennt (_tag_mit_temperatur()).

Niederschlag und Bewölkung: GeoSphere, Deutscher Wetterdienst und MET Norway stimmen ab (nach_mehrheit()). Regen und
Gewitter stehen nur da, wenn zwei von ihnen Niederschlag sehen (oder die führende deutlich, sonst also die GeoSphere),
gezeigt wird das Mittel aller Mengen. Bei den Wolken zählt die mittlere Meinung, bei Tag nach dem Sonnenschein
(bewoelkung.py). Allein sagt jede der drei zu oft Regen voraus. Kennt nur eine die Stunde, zählt ihre Menge: Der Deutsche
Wetterdienst nennt oft Regen und dazu 0,0 mm.

Danach zählt beim Niederschlag die Menge vom Nowcast, soweit er reicht, und in der laufenden Stunde, was die Station schon
gemessen hat. Weniger als 0,1 mm (wettercodes.NASS_AB) zählen als 0. Das Symbol richtet sich nach der gezeigten Menge
(wettercodes.zur_menge()). Nur ein Gewitter lässt der Nowcast samt Menge stehen: Neue sieht er nicht kommen.

Wind: das Mittel von GeoSphere und Deutschem Wetterdienst (mit_wind(), modell.WIND), das wie die Temperatur beim Messwert
beginnt, nur klingt der Unterschied viel schneller ab. Der Nowcast und MET Norway zählen hier nicht: Beide sagten zu viel
Wind voraus.

Wie aus der beobachteten Bewölkung die der nächsten Stunden wird, steht in himmel.py.

Woher die Zahlen kommen, steht in docs/wetter-auswertungen.md.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Iterable, Optional

from . import bewoelkung, modell, wettercodes
from .modell import Block, Messung, Stunde, Tag
from .zeitrechnung import ist_nach, vergangen

ABKLINGEN = 0.75  # so viel von einem Unterschied zur Vorhersage ist eine Stunde später noch übrig
ABKLINGEN_WIND = 0.4  # dasselbe beim Wind: Er wechselt rascher, nach drei Stunden zählt die Messung fast nichts mehr
EINIG_AB = 0.15  # mm in der Stunde: So viel muss es im Mittel aller Quellen sein, damit Regen dasteht

_STUNDE = timedelta(hours=1)
_GANZER_TAG = 23  # Stunden; so viele hat der kürzeste Tag (Beginn der Sommerzeit)


def _tag_mit_temperatur(t: Tag, werte: dict[float, Stunde], stunden: list[Stunde]) -> Tag:
    """
    Zu warm für Schnee? Das entscheidet das Mittel der sechs Stunden, für die das Symbol gilt, nicht der kälteste Wert des
    Tages: Schneeregen am Morgen bei 4 °C wird zu Regen, auch wenn es am Abend noch 2 °C hat.
    """
    def zu_temperatur(b: Block) -> Block:
        w = [werte[z].temperatur for i in range(1, 7) if (z := b.beginn.timestamp() + 3600 * i) in werte]
        return replace(b, code=wettercodes.zur_temperatur(b.code, sum(w) / len(w))) if w else b

    bloecke = tuple(zu_temperatur(b) for b in t.bloecke)
    code = modell.code_aus_bloecken(bloecke)
    return replace(t, max=max(s.hoechst for s in stunden), min=min(s.tiefst for s in stunden),
                   code=t.code if code is None else code, bloecke=bloecke)


def mit_temperatur(stunden: tuple[Stunde, ...], tage: tuple[Tag, ...], andere: tuple[Stunde, ...], jetzt: datetime
                   ) -> Optional[tuple[tuple[Stunde, ...], tuple[Tag, ...]]]:
    """
    Stunden und Tage mit der Temperatur einer anderen Quelle. Fehlt ihr eine der kommenden Stunden, None: Mitten im
    Verlauf die Quelle zu wechseln, gäbe einen Sprung. Tage, die sie nicht ganz abdeckt, bleiben, wie sie sind.
    """
    werte = {s.zeit.timestamp(): s for s in andere}
    if any(ist_nach(s.zeit, jetzt) and s.zeit.timestamp() not in werte for s in stunden):
        return None
    neue = tuple(replace(s, temperatur=a.temperatur, waermer=a.waermer, kaelter=a.kaelter)
                 for s in stunden if (a := werte.get(s.zeit.timestamp())))
    je_tag: dict[date, list[Stunde]] = {}
    for s in andere:
        je_tag.setdefault(s.zeit.date(), []).append(s)
    return neue, tuple(_tag_mit_temperatur(t, werte, w) if len(w := je_tag.get(t.datum, [])) >= _GANZER_TAG else t
                       for t in tage)


def _ist_nass(s: Stunde) -> bool:
    """Ohne Menge zählt das Symbol: Die erste Stunde von MET Norway hat keine."""
    return wettercodes.staerke(s.code) > 0 if s.niederschlag is None else wettercodes.ist_nass(s.niederschlag)


def _abstimmung(s: Stunde, andere: list[Stunde]) -> Stunde:
    """s: von der führenden Quelle. Fehlt ihr die Menge, bleibt ihr Symbol; kennt nur sie die Stunde, zählt ihre Menge."""
    if s.niederschlag is None:
        return s if wettercodes.staerke(s.code) else replace(s, code=bewoelkung.stufe(s))
    if not andere:
        if wettercodes.ist_nass(s.niederschlag):
            return replace(s, code=wettercodes.zur_menge(s.code, s.niederschlag, s.temperatur))
        return replace(s, niederschlag=0.0, code=bewoelkung.stufe(s))
    stimmen = [s, *andere]
    mengen = [x.niederschlag for x in stimmen if x.niederschlag is not None]
    menge = sum(mengen) / len(mengen)
    nasse = [x for x in stimmen if _ist_nass(x)]
    if s.niederschlag >= wettercodes.NORMAL_AB or (len(nasse) >= 2 and menge >= EINIG_AB):
        return replace(s, niederschlag=menge, code=wettercodes.zur_menge(nasse[0].code, menge, s.temperatur))
    return replace(s, niederschlag=0.0, code=wettercodes.mittlere_bewoelkung([bewoelkung.stufe(x) for x in stimmen]))


def nach_mehrheit(stunden: tuple[Stunde, ...], andere: Iterable[tuple[Stunde, ...]]) -> tuple[Stunde, ...]:
    """
    Niederschlag und Symbol aus mehreren Vorhersagen, die Temperatur bleibt. Je Stunde stimmen die ab, die sie kennen; sind
    es nur zwei, müssen beide Regen sehen, und es gelten die dichteren Wolken. Der Sonnenschein steckt danach im Symbol.
    """
    nach_zeit = [{s.zeit.timestamp(): s for s in a} for a in andere]
    return tuple(replace(_abstimmung(s, [a[z] for a in nach_zeit if (z := s.zeit.timestamp()) in a]), sonne=None)
                 for s in stunden)


def mit_wind(stunden: tuple[Stunde, ...], quellen: Iterable[tuple[Stunde, ...]]) -> tuple[Stunde, ...]:
    """Wind und Böen als Mittel der Quellen, die sie für die Stunde nennen; nennt sie keine, bleibt der Wert der Stunde."""
    nach_zeit = [{s.zeit.timestamp(): s for s in q} for q in quellen]

    def mittel(s: Stunde, groesse: str) -> Optional[float]:
        werte = [w for q in nach_zeit if (x := q.get(s.zeit.timestamp())) and (w := getattr(x, groesse)) is not None]
        return sum(werte) / len(werte) if werte else getattr(s, groesse)

    return tuple(replace(s, wind=mittel(s, "wind"), boeen=mittel(s, "boeen")) for s in stunden)


def _wert_um(stunden: tuple[Stunde, ...], zeit: datetime, groesse: str) -> Optional[float]:
    """Der Verlauf zwischen den Stunden davor und danach; beginnt er erst danach, der Wert der ersten Stunde."""
    bekannt = [s for s in stunden if getattr(s, groesse) is not None]
    davor = max((s for s in bekannt if not ist_nach(s.zeit, zeit)), key=lambda s: s.zeit.timestamp(), default=None)
    danach = min((s for s in bekannt if timedelta(0) < vergangen(zeit, s.zeit) <= _STUNDE),
                 key=lambda s: s.zeit.timestamp(), default=None)
    if davor is None or danach is None:
        eine = davor or danach
        return getattr(eine, groesse) if eine else None
    anteil = vergangen(davor.zeit, zeit) / vergangen(davor.zeit, danach.zeit)
    return getattr(davor, groesse) + anteil * (getattr(danach, groesse) - getattr(davor, groesse))


def _ab_messwert(stunden: tuple[Stunde, ...], messung: Messung, groesse: str, abklingen: float,
                 mindestens: float = -math.inf) -> tuple[Stunde, ...]:
    """
    Verschiebt den Verlauf einer Größe (temperatur, wind) zum Messwert. Bis zur Messung gilt der Unterschied ganz (die Stunde
    davor liefert das Symbol zum Messwert), danach klingt er ab.
    """
    gemessen, erwartet = getattr(messung, groesse), _wert_um(stunden, messung.zeit, groesse)
    if gemessen is None or erwartet is None:
        return stunden

    def verschoben(s: Stunde) -> Stunde:
        wert = getattr(s, groesse)
        if wert is None:
            return s
        uebrig = abklingen ** max(0.0, vergangen(messung.zeit, s.zeit) / _STUNDE)
        return replace(s, **{groesse: max(mindestens, wert + (gemessen - erwartet) * uebrig)})

    return tuple(verschoben(s) for s in stunden)


def _niederschlag(s: Stunde, nowcast: Optional[Stunde]) -> Stunde:
    menge = nowcast.niederschlag if nowcast else None
    if menge is None or (s.code in wettercodes.GEWITTER and not wettercodes.ist_nass(menge)):
        return s
    return replace(s, niederschlag=menge if wettercodes.ist_nass(menge) else 0.0,
                   code=wettercodes.zur_menge(s.code, menge, s.temperatur))


def _schon_gemessen(s: Stunde, messung: Messung) -> Stunde:
    """Regnet es in der laufenden Stunde schon, ist sie nass, gleich was vorhergesagt war."""
    menge, laeuft = messung.gefallen, timedelta(0) <= vergangen(messung.zeit, s.zeit) < _STUNDE
    if not laeuft or menge <= (s.niederschlag or 0.0):
        return s
    return replace(s, niederschlag=menge, code=wettercodes.zur_menge(s.code, menge, s.temperatur))


def abstimmen(stunden: tuple[Stunde, ...], nowcast: tuple[Stunde, ...],
              messung: Optional[Messung]) -> tuple[Stunde, ...]:
    """Die Stunden für die Seiten. Nowcast und Messung dürfen fehlen; ohne beide bleibt die Vorhersage, wie sie ist."""
    bald = {n.zeit.timestamp(): n for n in nowcast}  # Sekunden: So bleiben bei der Zeitumstellung beide Stunden getrennt
    if messung:
        stunden = _ab_messwert(stunden, messung, "temperatur", ABKLINGEN)
        stunden = _ab_messwert(stunden, messung, "wind", ABKLINGEN_WIND, mindestens=0.0)
    stunden = tuple(_niederschlag(s, bald.get(s.zeit.timestamp())) for s in stunden)
    if messung:
        stunden = tuple(_schon_gemessen(s, messung) for s in stunden)
    return tuple(replace(s, code=wettercodes.zur_temperatur(s.code, s.temperatur)) for s in stunden)
