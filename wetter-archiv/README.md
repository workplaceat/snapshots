# Wetter-Archiv

Was GeoSphere Austria, Deutscher Wetterdienst und MET Norway für Wien vorhergesagt haben und was die Wetterseiten daraus
gemacht haben („Angezeigt“), alle drei Stunden. Damit lässt sich nachrechnen, welche Quelle besser trifft.

Jeder Monat hat seinen Ordner, jeder Tag seine Datei. Der Workflow „Wetter-Archiv“ ergänzt jede Nacht den Vortag. Den Aufbau
der Dateien beschreibt `.github/workflows/wetter/archiv.py`. Auswerten, einen Monat oder alles:

```bash
python .github/workflows/vergleiche_wetter.py --datei wetter-archiv/2027-01/*.json
python .github/workflows/vergleiche_wetter.py --datei wetter-archiv/*/*.json
```

Datenquellen: GeoSphere Austria (data.hub.geosphere.at), Deutscher Wetterdienst (opendata.dwd.de), MET Norway (api.met.no),
CC BY 4.0, Daten bearbeitet.
