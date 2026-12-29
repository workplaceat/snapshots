# -*- coding: utf-8 -*-
"""
Küchendienst-Seite aus dem Kalender (ICS-Quelle) – die Module hinter erstelle_kalender.py.

Ein Modul je Aufgabe (jeweils mit eigener Beschreibung am Dateianfang):

    filter       welche Termine veröffentlicht werden (nur Küchendienste, nie privat/vertraulich)
    zeit         ICS-Zeiten nach Wiener Zeit, Serienregeln (RRULE)
    quelle       ICS-Datei laden und parsen (Meldungen ohne Adresse und Inhalte)
    sammler      Termine dieser und der nächsten Wochen sammeln: Serien, Ausnahmen, Absagen, geänderte Einzeltermine
    dienste      wer diese Woche Küchendienst hat (aus den Terminen der Woche)
    plan         Dienste dieser und der nächsten Wochen ablegen; daraus entsteht die Seite
    takt         wann der Kalender wieder abgerufen wird (zweimal täglich)
    dienstseite  HTML der Küchendienst-Seite (public/kuechendienst/)
    ablauf       vom Aufruf bis zur Datei, Fehlerverhalten

Abhängigkeiten laufen nur in eine Richtung: ablauf → quelle/sammler/plan/takt/dienstseite → dienste/filter/zeit
(plan und dienstseite benutzen dienste).
"""
