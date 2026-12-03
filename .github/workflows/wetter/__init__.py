"""
Wetterseiten für Wien (statisches HTML für die TVs, kein JavaScript).

Aufbau:
- quelle.py       Abruf der Daten bei Open-Meteo
- modell.py       Prüfen und Umwandeln der Antwort in einfache Datenobjekte
- wettercodes.py  WMO-Wettercode → deutscher Text und Symbol-Art
- symbole.py      Wettersymbole als Inline-SVG
- format.py       Zahlen, Uhrzeiten und Datum auf Deutsch
- layout.py       Gemeinsamer Seitenrahmen (Kopf, CSS, Fußzeile)
- seiten/         Die einzelnen Seiten (je ein Modul)

Einstieg: .github/workflows/erstelle_wetter.py
"""
