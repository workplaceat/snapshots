# -*- coding: utf-8 -*-
"""
Störungsseiten für den öffentlichen Verkehr in Wien (public/stoerungen/) – die Module hinter
erstelle_stoerungen.py.

Ein Modul je Aufgabe (jeweils mit eigener Beschreibung am Dateianfang):

    meldung   eine Meldung des Feeds: Titel in Linien und Überschrift, Text und Zeitangabe zerlegen
    quelle    den RSS-Feed laden und einlesen
    linien    Verkehrsmittel und Farbe einer Linie (U6, S80, 13A, N31 …)
    ablage    alle Meldungen ablegen; daraus entstehen die Seiten
    geplant   Geplantes erkennen: nur das gilt noch, wenn der Feed ausfällt oder stillsteht
    herkunft  Quellenangabe je Quelle (Lizenzen)
    masse     wie groß Schrift und Linienkacheln sein dürfen, damit alles ins Bild passt
    seite     HTML der Seiten
    ablauf    vom Aufruf bis zu den Dateien, Fehlerverhalten

Abhängigkeiten laufen nur in eine Richtung: ablauf → quelle/ablage/geplant/seite → herkunft/linien/masse/meldung.
"""
