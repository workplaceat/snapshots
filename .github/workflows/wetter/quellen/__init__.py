"""
Datenquellen der Wetterseiten, je Quelle ein Modul. Alle liefern freie Daten unter CC BY 4.0, auch für kommerzielle Nutzung.

Eine Vorhersage hat
  DATEI  – Name der Rohdaten bei erstelle_wetter.py --daten (Tests, Vorschau)
  lade() – Rohdaten aus dem Netz
  stand(antwort, jetzt) – geprüft und umgewandelt (modell.Stand)
Neue Quelle = neues Modul + Name in modell.py + Eintrag in VORHERSAGEN: Dann kommt sie in Ablage und Archiv. Ob und
wofür sie gezeigt wird, entscheidet auswahl.py.

Messstation (station) und Wolkenbeobachtung (beobachter) nennen einen Wert von eben: Sie haben statt stand() einlesen().
Gemeinsames: abruf (HTTP), datahub (GeoSphere).
"""

from .. import modell
from . import dwd, geosphere, metno, nowcast

VORHERSAGEN = {
    modell.GEOSPHERE: geosphere,
    modell.DWD: dwd,
    modell.METNO: metno,
    modell.NOWCAST: nowcast,
}
