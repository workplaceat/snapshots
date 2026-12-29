"""
Datenquellen der Wetterseiten.

- geosphere: GeoSphere Austria (amtlicher Wetterdienst), Messstation Wien Innere Stadt und
  Vorhersagemodell mit 1 km Auflösung (etwa 2,5 Tage)
- dwd: Deutscher Wetterdienst, Stationsvorhersage für Wien Innere Stadt; Ersatz, wenn die GeoSphere ausfällt
- metno: MET Norway (norwegischer Wetterdienst), Vorhersage für die Tage danach; zweiter Ersatz
- ablage: die letzte gute Vorhersage der GeoSphere, mitveröffentlicht für den Fall, dass sie nicht antwortet

Alle liefern freie Daten unter CC BY 4.0, auch für kommerzielle Nutzung.
Jede Quelle (außer der Ablage) hat lade() (Rohdaten) und einlesen() (prüfen, umwandeln).
"""
