"""
Datenquellen der Wetterseiten.

- geosphere: GeoSphere Austria (amtlicher Wetterdienst), Messstation Wien Innere Stadt und
  Vorhersagemodell mit 1 km Auflösung (etwa 2,5 Tage)
- metno: MET Norway (norwegischer Wetterdienst), Vorhersage für die Tage danach
- ablage: die letzte gute Vorhersage der GeoSphere, mitveröffentlicht für den Fall, dass sie nicht antwortet

Beide liefern freie Daten unter CC BY 4.0, auch für kommerzielle Nutzung.
Jede Quelle (außer der Ablage) hat lade() (Rohdaten als JSON) und einlesen() (prüfen, umwandeln).
"""
