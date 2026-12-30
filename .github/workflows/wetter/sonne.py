"""
Sonnenstand am Vorhersagepunkt: Ist zu einem Zeitpunkt Tag oder Nacht, und steht die Sonne hoch?

Entscheidet, ob ein Symbol Sonne oder Mond zeigt, und ab wann der Sonnenschein etwas über die Wolken sagt
(himmel.py, bewoelkung.py). Tag ist, solange der obere Rand der Sonne
über dem Horizont steht, mit derselben Grenze wie die üblichen Angaben zu Sonnenauf- und
-untergang (−0,833°: Sonnenradius und Lichtbrechung). Rechnung nach den Näherungsformeln der
NOAA (Genauigkeit etwa eine Minute; nachgerechnet gegen das Paket astral), ohne Abruf und ohne weitere Pakete.

Früher galt eine Stunde als Tag, wenn die GeoSphere-Vorhersage Strahlung meldete. Die Strahlung
ist aber der Mittelwert der vorangehenden Stunde: „16 Uhr“ zeigte noch die Sonne, wenn sie
um 15:59 unterging (im Sommer bis fast eine Stunde nach Sonnenuntergang).
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from .ort import BREITE, LAENGE

# Höhe der Sonnenmitte bei Sonnenauf- und -untergang (Grad)
HORIZONT = -0.833
# Steht die Sonne tiefer (Grad), misst die Station auch bei klarem Himmel oft zu wenig Sonnenschein
HOCH_AB = 6.0


def hoehe(zeit: datetime) -> float:
    """Höhe der Sonnenmitte über dem Horizont in Grad, ohne Lichtbrechung (zeit zeitzonenbewusst)."""
    utc = zeit.astimezone(timezone.utc)
    stunde = utc.hour + utc.minute / 60 + utc.second / 3600
    julianisch = utc.toordinal() + 1721424.5 + stunde / 24
    t = (julianisch - 2451545.0) / 36525  # Julianische Jahrhunderte seit J2000

    mittlere_laenge = (280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360
    anomalie = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    exzentrizitaet = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    a = math.radians(anomalie)
    mittelpunkt = (math.sin(a) * (1.914602 - t * (0.004817 + 0.000014 * t))
                   + math.sin(2 * a) * (0.019993 - 0.000101 * t) + math.sin(3 * a) * 0.000289)
    omega = math.radians(125.04 - 1934.136 * t)
    scheinbare_laenge = math.radians(mittelpunkt + mittlere_laenge - 0.00569 - 0.00478 * math.sin(omega))
    schiefe = math.radians(23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60
                           + 0.00256 * math.cos(omega))
    deklination = math.asin(math.sin(schiefe) * math.sin(scheinbare_laenge))

    y = math.tan(schiefe / 2) ** 2
    l0 = math.radians(mittlere_laenge)
    zeitgleichung = 4 * math.degrees(
        y * math.sin(2 * l0) - 2 * exzentrizitaet * math.sin(a)
        + 4 * exzentrizitaet * y * math.sin(a) * math.cos(2 * l0)
        - 0.5 * y * y * math.sin(4 * l0) - 1.25 * exzentrizitaet ** 2 * math.sin(2 * a))  # Minuten

    sonnenzeit = (stunde * 60 + zeitgleichung + 4 * LAENGE) % 1440  # Minuten wahre Ortszeit
    stundenwinkel = math.radians(sonnenzeit / 4 - 180)
    breite = math.radians(BREITE)
    sin_h = (math.sin(breite) * math.sin(deklination)
             + math.cos(breite) * math.cos(deklination) * math.cos(stundenwinkel))
    return math.degrees(math.asin(max(-1.0, min(1.0, sin_h))))


def ist_tag(zeit: datetime) -> bool:
    """Steht die Sonne zu diesem Zeitpunkt über dem Horizont?"""
    return hoehe(zeit) > HORIZONT


def steht_hoch(zeit: datetime) -> bool:
    """Sagt Sonnenschein zu diesem Zeitpunkt etwas über die Wolken?"""
    return hoehe(zeit) >= HOCH_AB
