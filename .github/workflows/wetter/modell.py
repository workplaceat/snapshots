"""
Datenobjekte der Wetterseiten und das Zusammenführen der Quellen.

Alle Zeiten sind zeitzonenbewusst in Wiener Ortszeit (Europe/Vienna).

- Aktuell: Messwerte der Station (GeoSphere), auch das Wettersymbol nach dem, was gerade zu sehen ist (himmel.py)
- Stunden: Vorhersagemodell der GeoSphere (etwa 2,5 Tage), bei einem Ausfall eine Ersatzquelle; die Temperatur vom
  Deutschen Wetterdienst, der Wind gemittelt aus beiden, Regen und Bewölkung nach der Mehrheit der drei Wetterdienste
  (auswahl.py), der UV-Index aus der Sonnenstrahlung (uv.py). Die nächsten Stunden abgestimmt mit Messwert und Nowcast
  (abgleich.py) und mit der beobachteten Bewölkung (himmel.py)
- Tage: heute, morgen und übermorgen aus diesen Stunden, soweit sie den Tag abdecken, danach MET Norway

Fehlt Wesentliches oder sind Werte unplausibel, wird DatenFehler ausgelöst: Dann
bleibt im Workflow die zuletzt veröffentlichte Seite.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from . import sonne, wettercodes
from .zeitrechnung import ist_nach, plus, vergangen

WIEN = ZoneInfo("Europe/Vienna")

# Namen der Quellen
GEOSPHERE = "GeoSphere Austria"
DWD = "Deutscher Wetterdienst"
METNO = "MET Norway"
QUELLEN = (GEOSPHERE, DWD, METNO)  # in der Reihenfolge, in der sie gelten (auswahl.py)
TEMPERATUR = DWD  # von ihr kommt die Temperatur, gleich welche Quelle sonst gilt
GEMITTELT = (GEOSPHERE, DWD)  # aus ihnen werden Wind und Sonnenstrahlung gemittelt (abgleich.mit_mittel())
NOWCAST = "GeoSphere-Nowcast"  # nur drei Stunden, ohne Wettersymbol: allein keine Vorhersage für die Seiten
ABGELEGT = QUELLEN + (NOWCAST,)  # was jeder Lauf holt und ablegt (ablage.py)
STATION = "Messstation"
BEOBACHTER = "Wolkenbeobachtung"
ANGEZEIGT = "Angezeigt"  # was die Seiten daraus machen (abgleich.py)
ARCHIVIERT = ABGELEGT + (ANGEZEIGT,)  # was archiv.py für den Vergleich aufhebt

# Plausible Grenzen; außerhalb davon ist eine Antwort fehlerhaft
MIN_TEMP = -45.0  # °C
MAX_TEMP = 50.0
MAX_MENGE = 300.0  # mm in einer Stunde oder in einem 6-Stunden-Block
MAX_WIND = 400.0  # km/h, auch für Böen
MAX_STRAHLUNG = 1500.0  # W/m²: Mehr kommt nicht einmal über den Wolken an
MAX_UV = 20.0
MAX_FEUCHTE = 110.0  # %: Modelle rechnen sich knapp über 100

# So viel brauchen die Seiten mindestens (die Stundenansicht zeigt acht Stunden, der Rest ist Reserve)
MIN_STUNDEN = 12
MIN_TAGE = 3
# So viele Tage nach heute zeigt die Woche; nur wenn MET Norway bis dahin reicht, taugt seine Antwort (sammeln.py)
TAGE_VORAUS = 6

# Älter darf der Modelllauf hinter einer Vorhersage nicht sein (nicht_veraltet())
MAX_ALTER_LAUF = timedelta(hours=24)

# Messwerte, die älter sind, gelten als ausgefallen (dann Werte aus der Vorhersage)
MAX_ALTER_MESSUNG = timedelta(hours=2)
# So alt darf die gemeldete Bewölkung sein; je älter, desto weniger zählt sie (himmel.py)
MAX_ALTER_BEOBACHTUNG = timedelta(hours=6)
# So viele Minuten muss der Regenmelder anschlagen, damit es regnet, obwohl noch nichts messbar ist
REGENZEIT_AB = 5.0

# So lange nach dem Abruf ergänzt eine Quelle noch die Vorhersage einer anderen (der Nowcast reicht nur drei Stunden)
MAX_ALTER_ERGAENZUNG = {
    GEOSPHERE: timedelta(hours=24),
    DWD: timedelta(hours=24),
    METNO: timedelta(hours=24),
    NOWCAST: timedelta(hours=1),
}

# Ein Tag wird aus den Vorhersagestunden gebildet, wenn sie ihn bis mindestens zu
# dieser Uhrzeit abdecken (der Abend fehlt beim letzten Vorhersagetag oft)
STUNDEN_TAG_BIS = time(18, 0)
# Höchstens so viele Tage (heute, morgen, übermorgen), auch wenn sie weiter reichen: Länger stimmen die anderen
# Wetterdienste nicht mit ab, und die Stunden des Deutschen Wetterdienstes nennen dann kaum noch Regen (siehe dwd.py)
TAGE_AUS_STUNDEN = 3

# Wettercodes (GeoSphere-Symbolcodes, siehe wettercodes.py) bis hier: nur Bewölkung/Nebel
NUR_WOLKEN = 7


class DatenFehler(Exception):
    """Antwort unvollständig oder unplausibel (Meldung nennt nur das Feld, keine Werte)."""


@dataclass(frozen=True)
class Messung:
    zeit: datetime
    temperatur: float
    feuchte: Optional[float]
    wind: Optional[float]     # km/h
    boeen: Optional[float]    # km/h
    # In den zehn Minuten bis `zeit`; None, wenn die Station es nicht nennt
    niederschlag: Optional[float] = None  # mm
    regenzeit: Optional[float] = None     # Minuten, in denen der Regenmelder anschlug
    sonne: Optional[float] = None         # Anteil mit Sonnenschein (0 bis 1)
    strahlung: Optional[float] = None     # Sonnenstrahlung auf ebenem Boden (W/m²)

    @property
    def regnet(self) -> Optional[bool]:
        """Nach Regenmesser und Regenmelder; None: Die Station sagt es nicht."""
        if self.niederschlag is None and self.regenzeit is None:
            return None
        return wettercodes.ist_nass(self.niederschlag or 0.0) or (self.regenzeit or 0.0) >= REGENZEIT_AB

    @property
    def gefallen(self) -> float:
        """Was in den zehn Minuten mindestens gefallen ist (mm): Regnet es, ist es nie weniger als die kleinste gezeigte Menge."""
        return max(self.niederschlag or 0.0, wettercodes.NASS_AB) if self.regnet else 0.0


@dataclass(frozen=True)
class Himmel:
    """Wie bewölkt es zu einer Zeit war: gesehen, nicht vorhergesagt."""
    zeit: datetime
    code: int  # Stufe der Bewölkung (wettercodes.SONNIG bis BEDECKT)


@dataclass(frozen=True)
class Stunde:
    zeit: datetime
    temperatur: float
    code: Optional[int]  # None nur beim Nowcast; auf den Seiten gilt das Symbol der Vorhersage (abgleich.py)
    ist_tag: bool
    niederschlag: Optional[float]  # mm in der Stunde bis `zeit`
    wind: Optional[float] = None   # km/h
    boeen: Optional[float] = None  # km/h
    # Anteil der Stunde bis `zeit`, in dem nach der Vorhersage die Sonne scheint (0 bis 1); für die Seiten steckt er im
    # Code (bewoelkung.py)
    sonne: Optional[float] = None
    # Am wärmsten und am kältesten ist es selten genau zur vollen Stunde. So viele Grad kommen an der wärmsten und an der
    # kältesten Stunde eines halben Tages dazu (nur Deutscher Wetterdienst, siehe dwd.py)
    waermer: float = 0.0
    kaelter: float = 0.0
    # Wahrscheinlichkeit für mehr als 0,1 mm in der Stunde bis `zeit` (0 bis 1, nur Deutscher Wetterdienst). Sie steht nur im
    # Archiv: Erst muss sich zeigen, ob sie besser trifft als die Menge
    regenchance: Optional[float] = None
    # Woraus der UV-Index entsteht (uv.py): Sonnenstrahlung (W/m², Mittel der Stunde bis `zeit`) und der UV-Index, den MET
    # Norway um `zeit` bei wolkenlosem Himmel erwartet
    strahlung: Optional[float] = None
    uv_klar: Optional[float] = None
    uv: Optional[float] = None  # um `zeit`, mit Wolken: erst für die Seiten berechnet
    # Relative Luftfeuchtigkeit um `zeit` (%). Auch sie steht nur im Archiv: Die Seiten zeigen nur die gemessene
    feuchte: Optional[float] = None

    @property
    def hoechst(self) -> float:
        return self.temperatur + self.waermer

    @property
    def tiefst(self) -> float:
        return self.temperatur - self.kaelter


@dataclass(frozen=True)
class Block:
    """Sechs Stunden ab `beginn` mit einem gemeinsamen Symbol (so nennt MET Norway die späteren Tage)."""
    beginn: datetime
    code: int

    @property
    def mitte(self) -> datetime:
        return plus(self.beginn, timedelta(hours=3))

    @property
    def ist_tag(self) -> bool:
        return 7 <= self.mitte.hour <= 17


@dataclass(frozen=True)
class Tag:
    """
    Ein Tag der Vorschau. Für heute gelten max, min und niederschlag nur von jetzt bis Mitternacht
    (die Vorhersage beginnt jetzt; was schon gefallen ist, liefert keine Quelle).
    """
    datum: date
    code: int
    max: float
    min: float
    niederschlag: Optional[float]
    quelle: str
    bloecke: tuple[Block, ...] = ()  # nur MET Norway: woraus code entstand; so zählt die Temperatur zur richtigen Zeit


@dataclass(frozen=True)
class Stand:
    """Was eine Quelle bei einem Abruf vorhergesagt hat."""
    abgerufen: datetime
    stunden: tuple[Stunde, ...]
    tage: tuple[Tag, ...] = ()  # nur MET Norway
    # Vorher soll niemand dieselbe Vorhersage noch einmal abrufen (nur MET Norway nennt so eine Zeit)
    gueltig_bis: Optional[datetime] = None

    def aktuell(self, jetzt: datetime) -> bool:
        """In diesem Lauf abgerufen oder laut Quelle noch gültig? Sonst ist sie ausgefallen und der Stand nur abgelegt."""
        return (self.abgerufen.timestamp() == jetzt.timestamp()
                or (self.gueltig_bis is not None and ist_nach(self.gueltig_bis, jetzt)))

    def reicht(self, jetzt: datetime, stunden: int = MIN_STUNDEN) -> bool:
        """Sind noch so viele Stunden vor uns? Ohne Angabe: genug für die Seiten."""
        return sum(ist_nach(s.zeit, jetzt) for s in self.stunden) >= stunden

    def ganze_woche(self, jetzt: datetime) -> bool:
        return bool(self.tage) and self.tage[-1].datum >= jetzt.date() + timedelta(days=TAGE_VORAUS)


@dataclass(frozen=True)
class Aktuell:
    zeit: datetime
    temperatur: float
    gefuehlt: Optional[float]
    code: int
    ist_tag: bool
    wind: Optional[float]
    boeen: Optional[float]
    feuchte: Optional[float]
    gemessen: bool  # False: Station ausgefallen, Werte aus der Vorhersage
    uv: Optional[float] = None


@dataclass(frozen=True)
class Wetter:
    aktuell: Aktuell
    stunden: tuple[Stunde, ...]
    tage: tuple[Tag, ...]
    # Danach beginnt, was noch kommt, und dieser Tag heißt „Heute“: der Stand oder die letzte volle Stunde, falls er älter ist
    ab: datetime
    # Nur gesetzt, wenn die Vorhersage aus der Ablage kommt (keine Quelle verfügbar): Zeit ihres Abrufs
    vorhersage_von: Optional[datetime] = None
    # Woher die Stunden kommen: die GeoSphere oder, wenn sie ausfällt, eine Ersatzquelle (siehe auswahl.py)
    quelle: str = GEOSPHERE
    # Nur gesetzt, wenn die Temperatur vom Deutschen Wetterdienst kommt; sonst kommt sie von derselben Quelle wie die Stunden
    temperatur_von: Optional[str] = None
    # Alle Wetterdienste, von denen etwas auf den Seiten steht (Quellenangabe)
    quellen: tuple[str, ...] = QUELLEN

    @property
    def stand(self) -> datetime:
        """Zeitpunkt der aktuellen Werte (auf den Seiten als „Stand“ gezeigt)."""
        return self.aktuell.zeit

    @property
    def heute(self) -> date:
        return self.ab.date()

    def naechste_stunden(self, anzahl: int) -> tuple[Stunde, ...]:
        """Die nächsten Stunden (Stand 14:10 → ab 15:00)."""
        return tuple([s for s in self.stunden if ist_nach(s.zeit, self.ab)][:anzahl])

    def tage_ab_heute(self, anzahl: int) -> tuple[Tag, ...]:
        return tuple([t for t in self.tage if t.datum >= self.heute][:anzahl])


# ------------------------------------------------------------------ Prüfhilfen

def zahl(wert, feld: str, pflicht: bool = False) -> Optional[float]:
    if wert is None:
        if pflicht:
            raise DatenFehler(f"Wert fehlt ({feld})")
        return None
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or math.isnan(wert):
        raise DatenFehler(f"Kein Zahlenwert ({feld})")
    return float(wert)


def temperatur(wert, feld: str, pflicht: bool = True) -> Optional[float]:
    t = zahl(wert, feld, pflicht)
    if t is not None and not (MIN_TEMP <= t <= MAX_TEMP):
        raise DatenFehler(f"Unplausible Temperatur ({feld})")
    return t


def zeitpunkt(wert, feld: str) -> datetime:
    """ISO-Zeit mit Zonenangabe (z. B. 2026-12-03T13:00+00:00 oder ...Z) → Wiener Ortszeit."""
    try:
        z = datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
    except ValueError:
        raise DatenFehler(f"Ungültige Zeitangabe ({feld})") from None
    if z.tzinfo is None:
        raise DatenFehler(f"Zeitangabe ohne Zone ({feld})")
    return z.astimezone(WIEN)


def nicht_veraltet(erstellt: Optional[str], jetzt: datetime, feld: str, pflicht: bool = False) -> None:
    """
    Alle drei Wetterdienste rechnen mehrmals am Tag neu. Bleibt das einmal stehen, antworten sie trotzdem weiter, und eine
    Vorhersage reicht Tage voraus: Ohne diese Prüfung fiele es niemandem auf.

    erstellt: die Zeitangabe aus der Antwort. Fehlt sie, gilt die Antwort trotzdem, außer mit pflicht.
    """
    if (erstellt is not None or pflicht) and vergangen(zeitpunkt(erstellt, feld), jetzt) > MAX_ALTER_LAUF:
        raise DatenFehler(f"Vorhersage veraltet ({feld})")


def menge(wert, feld: str) -> Optional[float]:
    """Niederschlag in mm. Manche Modelle rechnen sich knapp unter null; das zählt als nichts."""
    mm = zahl(wert, feld)
    if mm is not None and mm > MAX_MENGE:
        raise DatenFehler(f"Unplausible Menge ({feld})")
    return None if mm is None else max(mm, 0.0)


def wind(m_s, feld: str) -> Optional[float]:
    """Wind oder Böen: m/s, wie alle Quellen sie nennen → km/h."""
    v = zahl(m_s, feld)
    if v is not None and v * 3.6 > MAX_WIND:
        raise DatenFehler(f"Unplausibler Wind ({feld})")
    return None if v is None else v * 3.6


def _entbehrlich(wert, hoechstens: float, feld: str) -> Optional[float]:
    """Ohne UV-Index und Luftfeuchte taugt alles andere trotzdem: Ein fehlender oder unmöglicher Wert gilt nur als unbekannt."""
    try:
        w = zahl(wert, feld)
    except DatenFehler:
        return None
    return None if w is None or w > hoechstens else max(w, 0.0)


def strahlung(w_m2, feld: str) -> Optional[float]:
    return _entbehrlich(w_m2, MAX_STRAHLUNG, feld)


def uv_index(wert, feld: str) -> Optional[float]:
    return _entbehrlich(wert, MAX_UV, feld)


def feuchte(prozent, feld: str) -> Optional[float]:
    w = _entbehrlich(prozent, MAX_FEUCHTE, feld)
    return None if w is None else min(w, 100.0)


# ------------------------------------------------------------------ Berechnungen

def gefuehlte_temperatur(temp: float, wind_km_h: Optional[float]) -> Optional[float]:
    """
    Windchill (Formel des kanadischen/US-Wetterdienstes), gilt bis 10 °C und ab 5 km/h.
    Sonst die gemessene Temperatur. None: Bis 10 °C lässt sich ohne Windwert nichts dazu sagen.
    """
    if temp > 10:
        return temp
    if wind_km_h is None:
        return None
    if wind_km_h < 5:
        return temp
    v = wind_km_h ** 0.16
    return 13.12 + 0.6215 * temp - 11.37 * v + 0.3965 * temp * v


def tagescode(werte: Iterable[tuple[int, bool]]) -> Optional[int]:
    """
    Wettercode für das Tagessymbol aus (Code, ist_tag)-Paaren eines Tages.

    - Niederschlag oder Gewitter (Code > 7) irgendwann am Tag → das stärkste Wetter davon:
      Gewitter vor Niederschlag, dann die Stärke (stark vor normal vor leicht, siehe
      wettercodes.staerke()), bei gleicher Stärke der häufigste Code, zuletzt Dauerniederschlag
      vor Schauer. Nicht der höchste Code: Die Codes sind nicht nach Stärke geordnet.
    - Sonst die Bewölkung bei Tageslicht (unterer Median, im Zweifel das freundlichere Symbol).
    So macht eine einzelne bedeckte Nachtstunde aus einem sonnigen Tag kein „bedeckt“.
    """
    werte = list(werte)
    if not werte:
        return None
    wetter = [c for c, _ in werte if c > NUR_WOLKEN]
    if wetter:
        return max(sorted(set(wetter)), key=lambda c: (
            c in wettercodes.GEWITTER, wettercodes.staerke(c), wetter.count(c), c not in wettercodes.SCHAUER,
        ))
    hell = sorted(c for c, tag in werte if tag) or sorted(c for c, _ in werte)
    return hell[(len(hell) - 1) // 2]


def code_aus_bloecken(bloecke: Iterable[Block]) -> Optional[int]:
    return tagescode((b.code, b.ist_tag) for b in bloecke)


def naechste_stunde(stunden: tuple[Stunde, ...], zeit: datetime) -> Optional[Stunde]:
    """Die Stunde, die `zeit` am nächsten liegt, davor oder danach."""
    if not stunden:
        return None
    return min(stunden, key=lambda s: abs(vergangen(zeit, s.zeit)))


def wert_um(stunden: Iterable[Stunde], zeit: datetime, groesse: str) -> Optional[float]:
    """Der Verlauf zwischen den Stunden davor und danach; beginnt er erst danach, der Wert der ersten Stunde."""
    bekannt = [s for s in stunden if getattr(s, groesse) is not None]
    davor = max((s for s in bekannt if not ist_nach(s.zeit, zeit)), key=lambda s: s.zeit.timestamp(), default=None)
    danach = min((s for s in bekannt if timedelta(0) < vergangen(zeit, s.zeit) <= timedelta(hours=1)),
                 key=lambda s: s.zeit.timestamp(), default=None)
    if davor is None or danach is None:
        eine = davor or danach
        return getattr(eine, groesse) if eine else None
    anteil = vergangen(davor.zeit, zeit) / vergangen(davor.zeit, danach.zeit)
    return getattr(davor, groesse) + anteil * (getattr(danach, groesse) - getattr(davor, groesse))


def _aktuell(messung: Optional[Messung], stunden: tuple[Stunde, ...], jetzt: datetime, symbol: Optional[int],
             uv: Optional[float]) -> Aktuell:
    if messung is not None and vergangen(messung.zeit, jetzt) <= MAX_ALTER_MESSUNG:
        bezug = naechste_stunde(stunden, messung.zeit)
        if bezug is None:
            raise DatenFehler("Keine Vorhersagestunden")
        code = bezug.code if symbol is None else symbol
        return Aktuell(
            zeit=messung.zeit,
            temperatur=messung.temperatur,
            gefuehlt=gefuehlte_temperatur(messung.temperatur, messung.wind),
            code=wettercodes.zur_temperatur(code, messung.temperatur),  # type: ignore[arg-type]
            ist_tag=sonne.ist_tag(messung.zeit),
            wind=messung.wind,
            boeen=messung.boeen,
            feuchte=messung.feuchte,
            gemessen=True,
            uv=bezug.uv if uv is None else uv,
        )
    # Station ausgefallen: Werte der Vorhersage für die laufende Stunde
    bezug = naechste_stunde(stunden, jetzt)
    if bezug is None or abs(vergangen(jetzt, bezug.zeit)) > timedelta(hours=1):
        raise DatenFehler("Weder Messwerte noch passende Vorhersage für jetzt")
    zeit = jetzt.replace(second=0, microsecond=0)
    zeit = zeit.replace(minute=zeit.minute - zeit.minute % 10)
    return Aktuell(
        zeit=zeit,
        temperatur=bezug.temperatur,
        gefuehlt=gefuehlte_temperatur(bezug.temperatur, bezug.wind),
        code=bezug.code,
        ist_tag=sonne.ist_tag(zeit),
        wind=bezug.wind,
        boeen=bezug.boeen,
        feuchte=None,
        gemessen=False,
        uv=bezug.uv,
    )


def _beginn(aktuell: Aktuell, jetzt: datetime) -> datetime:
    """
    Ab hier zählt, was noch kommt (Wetter.ab). Antwortet die Station nicht, gilt ihre letzte Messung noch bis zu zwei Stunden:
    Was seither vergangen ist, gehört nicht mehr zur Vorschau, und nach Mitternacht ist ein neuer Tag „Heute“.
    """
    return max(aktuell.zeit, jetzt.replace(minute=0, second=0, microsecond=0), key=datetime.timestamp)


def _tage_aus_stunden(stunden: tuple[Stunde, ...], aktuell: Aktuell, ab: datetime, quelle: str) -> list[Tag]:
    """
    Tage, die die Vorhersagestunden (nach `ab`) bis mindestens STUNDEN_TAG_BIS abdecken.

    Die Temperatur gilt um `zeit`, Symbol und Niederschlag für die Stunde bis dahin: Um 0 Uhr gehören sie noch zum Vortag.
    """
    heute = ab.date()
    nach_datum: dict[date, list[Stunde]] = {heute: []}  # kurz vor Mitternacht bleibt für heute nur der aktuelle Wert
    bis: dict[date, list[Stunde]] = {}
    for s in stunden:
        if ist_nach(s.zeit, ab):
            nach_datum.setdefault(s.zeit.date(), []).append(s)
            bis.setdefault(plus(s.zeit, -timedelta(hours=1)).date(), []).append(s)
    tage = []
    for datum in sorted(nach_datum):
        teil = nach_datum[datum]
        if teil and max(s.zeit for s in teil).time() < STUNDEN_TAG_BIS:
            break  # Tag nicht abgedeckt → ab hier eine andere Quelle
        if datum != heute and min(s.zeit for s in teil).time() > time(1, 0):
            break
        jetzt = [aktuell.temperatur] if datum == heute else []  # heute: der restliche Tag samt jetzt
        mengen = [s.niederschlag for s in bis.get(datum, []) if s.niederschlag is not None]
        code = tagescode((s.code, s.ist_tag) for s in bis.get(datum, []))
        if datum == heute and code is None:
            code = aktuell.code
        tage.append(Tag(
            datum=datum, code=code,  # type: ignore[arg-type]
            max=max([s.hoechst for s in teil] + jetzt), min=min([s.tiefst for s in teil] + jetzt),
            niederschlag=sum(mengen) if mengen else None, quelle=quelle,
        ))
    return tage


def zusammenfuehren(
    messung: Optional[Messung],
    stunden: tuple[Stunde, ...],
    weitere_tage: tuple[Tag, ...] = (),
    jetzt: Optional[datetime] = None,
    vorhersage_von: Optional[datetime] = None,
    quelle: str = GEOSPHERE,
    symbol: Optional[int] = None,
    reserve: tuple[Stunde, ...] = (),
    uv: Optional[float] = None,
) -> Wetter:
    """
    Baut das Wetter-Objekt aus Messung (darf fehlen), Vorhersagestunden und den Tagen
    von MET Norway (dürfen fehlen; dann nur die von den Stunden abgedeckten Tage, auch über TAGE_AUS_STUNDEN hinaus).
    quelle: woher die Stunden kommen.
    vorhersage_von: Zeit des Abrufs, wenn die Stunden aus der Ablage kommen.
    symbol: Code zur Messung (himmel.symbol()); ohne gilt der vorhergesagte.
    reserve: Stunden des Deutschen Wetterdienstes, wenn die anderen von einer anderen Quelle kommen. Aus ihnen werden die Tage,
    die danach noch fehlen: So endet die Woche nicht früher, wenn MET Norway ausfällt.
    uv: UV-Index zur Messung (uv.jetzt()); ohne gilt der vorhergesagte.
    """
    jetzt = (jetzt or datetime.now(WIEN)).astimezone(WIEN)
    stunden = tuple(sorted(stunden, key=lambda s: s.zeit.timestamp()))
    aktuell = _aktuell(messung, stunden, jetzt, symbol, uv)
    ab = _beginn(aktuell, jetzt)
    spaetere = {t.datum: t for t in weitere_tage if t.datum >= ab.date() + timedelta(days=TAGE_AUS_STUNDEN)}
    tage = [spaetere.get(t.datum, t) for t in _tage_aus_stunden(stunden, aktuell, ab, quelle)]
    for weitere in (sorted(weitere_tage, key=lambda t: t.datum),
                    _tage_aus_stunden(reserve, aktuell, ab, DWD) if reserve else ()):
        letzter = tage[-1].datum if tage else ab.date() - timedelta(days=1)
        tage += [t for t in weitere if t.datum > letzter]

    wetter = Wetter(aktuell=aktuell, stunden=stunden, tage=tuple(tage), ab=ab, vorhersage_von=vorhersage_von, quelle=quelle)
    if len(wetter.naechste_stunden(MIN_STUNDEN)) < MIN_STUNDEN:
        raise DatenFehler("Zu wenige Vorhersagestunden")
    if len(wetter.tage_ab_heute(MIN_TAGE)) < MIN_TAGE:
        raise DatenFehler("Zu wenige Vorhersagetage")
    return wetter
