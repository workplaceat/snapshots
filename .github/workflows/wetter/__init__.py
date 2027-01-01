"""
Wetterseiten für Wien (statisches HTML für die TVs, kein JavaScript).

Aufbau:
- quellen/        Je Quelle ein Modul (Liste in quellen/__init__.py)
- sammeln.py      Quellen → Ablage: alle holen, ablegen, was brauchbar ist
- ablage.py       Ablage: der letzte gute Stand jeder Quelle (wetter/vorhersage.json)
- auswahl.py      Ablage → Anzeige: welche Quelle auf die Seiten kommt
- abgleich.py     Messwert, Nowcast und Vorhersage so abstimmen, dass sie ohne Sprung ineinander übergehen
- bewoelkung.py   Wie bewölkt eine trockene Stunde aussieht: bei Tag nach dem Sonnenschein
- uv.py           UV-Index aus dem bei klarem Himmel und der Sonnenstrahlung, die durch die Wolken kommt
- himmel.py       Was gerade zu sehen ist → Symbol für „Jetzt“ und Bewölkung der nächsten Stunden
- archiv.py       Was im letzten Monat vorhergesagt und gezeigt wurde (wetter/archiv.json)
- tagesarchiv.py  Dasselbe für immer, je Tag eine Datei (Ordner wetter-archiv; nur für sichere_wetterarchiv.py)
- vergleich.py    Archiv gegen Messwerte (nur für vergleiche_wetter.py)
- zeitrechnung.py Zeitpunkte vergleichen und voneinander abziehen, auch bei der Zeitumstellung
- modell.py       Datenobjekte, Prüfen der Werte und Zusammenführen von Messung, Stunden und Tagen
- wettercodes.py  GeoSphere-Symbolcodes 1–32 → deutscher Text, Symbol-Art und Stärke
- symbole.py      Wettersymbole als Inline-SVG
- format.py       Zahlen, Uhrzeiten und Datum auf Deutsch
- farben.py       Firmenfarben (Schemata HELL und DUNKEL)
- layout.py       Gemeinsamer Seitenrahmen (Kopf, CSS, Fußzeile)
- seiten/         Die einzelnen Seiten (je ein Modul, Liste in seiten/__init__.py)

Einstieg: .github/workflows/erstelle_wetter.py
"""
