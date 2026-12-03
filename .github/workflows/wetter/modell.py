"""
Prüft die Antwort von Open-Meteo und wandelt sie in einfache Datenobjekte um.

Alle Zeiten sind Wiener Ortszeit (die API liefert sie mit timezone=Europe/Vienna
ohne Zonenangabe). Fehlt etwas Wesentliches oder sind Werte unplausibel, wird
DatenFehler ausgelöst: Dann bleibt im Workflow die zuletzt veröffentlichte Seite.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any, Optional

# Plausible Grenzen (°C); außerhalb davon ist die Antwort fehlerhaft
MIN_TEMP = -45.0
MAX_TEMP = 50.0

# So viele Tage und Stunden brauchen die Seiten mindestens
MIN_TAGE = 7
MIN_STUNDEN = 36


class DatenFehler(Exception):
    """Antwort unvollständig oder unplausibel (Meldung ohne Inhalte der Antwort)."""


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
    niederschlag: Optional[float]


@dataclass(frozen=True)
class Stunde:
    zeit: datetime
    temperatur: float
    code: int
    ist_tag: bool
    regen_wkt: Optional[float]
    niederschlag: Optional[float]


@dataclass(frozen=True)
class Tag:
    datum: date
    code: int
    max: float
    min: float
    niederschlag: Optional[float]
    regen_wkt: Optional[float]
    sonnenaufgang: Optional[datetime]
    sonnenuntergang: Optional[datetime]
    wind_max: Optional[float]


@dataclass(frozen=True)
class Wetter:
    aktuell: Aktuell
    stunden: tuple[Stunde, ...]
    tage: tuple[Tag, ...]

    @property
    def stand(self) -> datetime:
        """Zeitpunkt der aktuellen Werte (wird auf den Seiten als „Stand“ gezeigt)."""
        return self.aktuell.zeit

    def naechste_stunden(self, anzahl: int) -> tuple[Stunde, ...]:
        """Die nächsten Stunden nach dem Stand (Stand 13:45 → ab 14:00)."""
        return tuple([s for s in self.stunden if s.zeit > self.stand][:anzahl])

    def tage_ab_heute(self, anzahl: int) -> tuple[Tag, ...]:
        heute = self.stand.date()
        return tuple([t for t in self.tage if t.datum >= heute][:anzahl])


# ------------------------------------------------------------------ Hilfen

def _zahl(wert: Any, pflicht: bool, feld: str) -> Optional[float]:
    if wert is None:
        if pflicht:
            raise DatenFehler(f"Wert fehlt ({feld})")
        return None
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        raise DatenFehler(f"Kein Zahlenwert ({feld})")
    return float(wert)


def _temperatur(wert: Any, feld: str, pflicht: bool = True) -> Optional[float]:
    t = _zahl(wert, pflicht, feld)
    if t is not None and not (MIN_TEMP <= t <= MAX_TEMP):
        raise DatenFehler(f"Unplausible Temperatur ({feld})")
    return t


def _code(wert: Any, feld: str) -> int:
    c = _zahl(wert, True, feld)
    return int(c)  # type: ignore[arg-type]


def _zeit(wert: Any, feld: str, pflicht: bool = True) -> Optional[datetime]:
    if wert is None and not pflicht:
        return None
    try:
        return datetime.fromisoformat(str(wert))
    except ValueError:
        raise DatenFehler(f"Ungültige Zeitangabe ({feld})") from None


def _block(daten: dict, name: str) -> dict:
    block = daten.get(name)
    if not isinstance(block, dict):
        raise DatenFehler(f"Abschnitt fehlt ({name})")
    return block


def _spalten(block: dict, name: str, felder: tuple[str, ...]) -> int:
    zeiten = block.get("time")
    if not isinstance(zeiten, list):
        raise DatenFehler(f"Zeitreihe fehlt ({name})")
    for feld in felder:
        werte = block.get(feld)
        if not isinstance(werte, list) or len(werte) != len(zeiten):
            raise DatenFehler(f"Zeitreihe unvollständig ({name}.{feld})")
    return len(zeiten)


# ------------------------------------------------------------------ Einlesen

def _aktuell(daten: dict) -> Aktuell:
    a = _block(daten, "current")
    return Aktuell(
        zeit=_zeit(a.get("time"), "current.time"),  # type: ignore[arg-type]
        temperatur=_temperatur(a.get("temperature_2m"), "current.temperature_2m"),  # type: ignore[arg-type]
        gefuehlt=_temperatur(a.get("apparent_temperature"), "current.apparent_temperature", pflicht=False),
        code=_code(a.get("weather_code"), "current.weather_code"),
        ist_tag=bool(a.get("is_day", 1)),
        wind=_zahl(a.get("wind_speed_10m"), False, "current.wind_speed_10m"),
        boeen=_zahl(a.get("wind_gusts_10m"), False, "current.wind_gusts_10m"),
        feuchte=_zahl(a.get("relative_humidity_2m"), False, "current.relative_humidity_2m"),
        niederschlag=_zahl(a.get("precipitation"), False, "current.precipitation"),
    )


def _stunden(daten: dict) -> tuple[Stunde, ...]:
    h = _block(daten, "hourly")
    n = _spalten(h, "hourly", ("temperature_2m", "weather_code"))
    opt = {f: h.get(f) if isinstance(h.get(f), list) and len(h.get(f)) == n else [None] * n
           for f in ("precipitation_probability", "precipitation", "is_day")}
    stunden = []
    for i in range(n):
        temp = _temperatur(h["temperature_2m"][i], "hourly.temperature_2m", pflicht=False)
        code = h["weather_code"][i]
        if temp is None or code is None:
            # Am Ende der Vorhersage fehlen manchmal Werte → diese Stunden weglassen
            continue
        ist_tag = opt["is_day"][i]
        stunden.append(Stunde(
            zeit=_zeit(h["time"][i], "hourly.time"),  # type: ignore[arg-type]
            temperatur=temp,
            code=_code(code, "hourly.weather_code"),
            ist_tag=True if ist_tag is None else bool(ist_tag),
            regen_wkt=_zahl(opt["precipitation_probability"][i], False, "hourly.precipitation_probability"),
            niederschlag=_zahl(opt["precipitation"][i], False, "hourly.precipitation"),
        ))
    return tuple(stunden)


def _tage(daten: dict) -> tuple[Tag, ...]:
    d = _block(daten, "daily")
    n = _spalten(d, "daily", ("weather_code", "temperature_2m_max", "temperature_2m_min"))
    opt_felder = ("precipitation_sum", "precipitation_probability_max", "sunrise", "sunset", "wind_speed_10m_max")
    opt = {f: d.get(f) if isinstance(d.get(f), list) and len(d.get(f)) == n else [None] * n for f in opt_felder}
    tage = []
    for i in range(n):
        if d["weather_code"][i] is None or d["temperature_2m_max"][i] is None or d["temperature_2m_min"][i] is None:
            continue
        tage.append(Tag(
            datum=_zeit(d["time"][i], "daily.time").date(),  # type: ignore[union-attr]
            code=_code(d["weather_code"][i], "daily.weather_code"),
            max=_temperatur(d["temperature_2m_max"][i], "daily.temperature_2m_max"),  # type: ignore[arg-type]
            min=_temperatur(d["temperature_2m_min"][i], "daily.temperature_2m_min"),  # type: ignore[arg-type]
            niederschlag=_zahl(opt["precipitation_sum"][i], False, "daily.precipitation_sum"),
            regen_wkt=_zahl(opt["precipitation_probability_max"][i], False, "daily.precipitation_probability_max"),
            sonnenaufgang=_zeit(opt["sunrise"][i], "daily.sunrise", pflicht=False),
            sonnenuntergang=_zeit(opt["sunset"][i], "daily.sunset", pflicht=False),
            wind_max=_zahl(opt["wind_speed_10m_max"][i], False, "daily.wind_speed_10m_max"),
        ))
    return tuple(tage)


# Codes 0–3 beschreiben nur die Bewölkung; ab 45 (Nebel, Regen, Schnee, Gewitter) „Wetter“
_NUR_WOLKEN = 3


def tagescode(tag: Tag, stunden: tuple[Stunde, ...]) -> int:
    """
    Wettercode für das Tagessymbol.

    Open-Meteo liefert pro Tag den „schwersten“ Code des ganzen Tages. Eine einzige
    bedeckte Nachtstunde macht so aus einem sonnigen Tag „bedeckt“. Deshalb:
    - Niederschlag, Nebel, Gewitter (Code > 3) irgendwann am Tag → der schwerste davon.
    - Sonst die Bewölkung der Stunden bei Tageslicht (Median).
    Ohne Stundenwerte für den Tag bleibt der Code von Open-Meteo.
    """
    des_tages = [s for s in stunden if s.zeit.date() == tag.datum]
    if not des_tages:
        return tag.code
    wetter = [s.code for s in des_tages if s.code > _NUR_WOLKEN]
    if wetter:
        return max(wetter)
    hell = sorted(s.code for s in des_tages if s.ist_tag) or sorted(s.code for s in des_tages)
    return hell[(len(hell) - 1) // 2]  # unterer Median: im Zweifel das freundlichere Symbol


def einlesen(daten: Any) -> Wetter:
    """Wandelt die JSON-Antwort in ein Wetter-Objekt um und prüft sie."""
    if not isinstance(daten, dict):
        raise DatenFehler("Antwort ist kein JSON-Objekt")
    stunden = _stunden(daten)
    tage = tuple(replace(t, code=tagescode(t, stunden)) for t in _tage(daten))
    wetter = Wetter(aktuell=_aktuell(daten), stunden=stunden, tage=tage)
    if len(wetter.tage_ab_heute(MIN_TAGE)) < MIN_TAGE:
        raise DatenFehler("Zu wenige Vorhersagetage")
    if len(wetter.naechste_stunden(MIN_STUNDEN)) < MIN_STUNDEN:
        raise DatenFehler("Zu wenige Vorhersagestunden")
    return wetter
