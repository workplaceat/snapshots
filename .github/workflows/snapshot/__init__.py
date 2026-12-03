# -*- coding: utf-8 -*-
"""
Snapshots direkt auf dem GitHub-Runner rendern – die Module hinter erstelle_snapshot.py.

Ein Modul je Aufgabe (jeweils mit eigener Beschreibung am Dateianfang):

    einstellungen   Aussehen des Bildes, Zeitlimits, Grenzwerte
    kurzcode        was über einen Fehler gesagt werden darf (feste Kurzcodes, nie Fehlertexte)
    ausgabe         der einzige Weg ins Log; ersetzt geheime Werte und Adressen
    abschottung     Log und Umgebung vor Playwright, Treiber und Chrome abschotten
    adresse         die geheime Adresse prüfen und als geheim anmelden
    waechter        kein Aufruf an den Browser darf hängen bleiben (beendet notfalls Chrome)
    pruefungen      Prüfungen in der Seite: Beitrag fertig zu sehen? Bot-Abfrage?
    netz            Anfragen der Seite verfolgen (Schutz vor Bildern ohne Foto)
    aufnahme        eine Seite laden, abwarten, fotografieren, Bild prüfen
    browser         Chrome starten und nach einem Absturz neu starten
    ablauf          vom Aufruf bis zum Exit-Code

Abhängigkeiten laufen nur in eine Richtung: ablauf → aufnahme/browser →
netz/pruefungen/adresse/abschottung → waechter → ausgabe/kurzcode/einstellungen. Playwright wird erst in
ablauf.ausfuehren() geladen, nachdem Log und Umgebung abgeschottet sind. Beides prüft
tests/test_snapshot_module.py (Klasse Aufbau).

Geheimhaltung (Repo, Pages und Action-Logs sind öffentlich, die Adressen der Quellseiten nicht):

- Adressen kommen nur über Environment-Variablen, nie über die Kommandozeile (ablauf).
- Jede Ausgabe läuft durch ausgabe.sag(); Adresse und Rechnername werden dort ersetzt und zusätzlich beim
  Runner als geheim angemeldet (::add-mask::).
- Vor dem Start von Playwright behält das Skript den einzigen Weg ins Log für sich; stdout und stderr von
  Playwright, seinem Treiber und Chrome führen ins Leere. Gelingt das nicht, startet kein Browser
  (abschottung).
- Der Browser führt den Code der Seite aus und erbt die Umgebung. Deshalb werden die Adressen und die
  Zugangsdaten des Laufs vorher aus der Umgebung entfernt (abschottung).
- Von Ausnahmen wird nur der Typ gemeldet, nie der Text, und es gibt keinen Traceback (kurzcode, ablauf).
- Im Fehlerfall wird kein Bild und kein Seiteninhalt gespeichert oder ausgegeben (aufnahme).
"""
