"""
Wetterseiten für Wien (statisches HTML für die TVs, kein JavaScript).

Aufbau:
- quellen/        Abruf der Daten: geosphere (Messstation, Vorhersagemodell), metno (weitere Tage),
                  abruf (gemeinsamer HTTP-Abruf), ort (Vorhersagepunkt Wien Hauptbahnhof)
- modell.py       Prüfen der Werte, Datenobjekte und Zusammenführen der Quellen
- wettercodes.py  GeoSphere-Symbolcodes 1–32 → deutscher Text, Symbol-Art und Stärke
- symbole.py      Wettersymbole als Inline-SVG
- format.py       Zahlen, Uhrzeiten und Datum auf Deutsch
- farben.py       Firmenfarben (Schemata HELL und DUNKEL)
- layout.py       Gemeinsamer Seitenrahmen (Kopf, CSS, Fußzeile)
- seiten/         Die einzelnen Seiten (je ein Modul, Liste in seiten/__init__.py)

Einstieg: .github/workflows/erstelle_wetter.py
"""
