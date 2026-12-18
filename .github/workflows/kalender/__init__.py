# -*- coding: utf-8 -*-
"""
Wochenkalender (Mo–Fr) aus einer ICS-Quelle – die Module hinter erstelle_kalender.py.

Ein Modul je Aufgabe (jeweils mit eigener Beschreibung am Dateianfang):

    filter       welche Termine erscheinen (Begriffe im Titel, nie privat/vertraulich)
    zeit         ICS-Zeiten nach Wiener Zeit, Serienregeln (RRULE)
    quelle       ICS-Datei laden und parsen (Meldungen ohne Adresse und Inhalte)
    sammler      Termine der Woche sammeln: Serien, Ausnahmen, Absagen, geänderte Einzeltermine
    seite        HTML der Wochenübersicht (Aussehen nicht ändern)
    dienste      wer diese Woche Küchendienst hat (aus den Terminen der Woche)
    kuechenbilder  Pixel-Symbole für das Kachelmosaik der Küchendienst-Seite
    dienstseite  HTML der Küchendienst-Seite (public/kuechendienst/)
    ablauf       vom Aufruf bis zur Datei, Fehlerverhalten

Abhängigkeiten laufen nur in eine Richtung: ablauf → quelle/sammler/seite/dienstseite → dienste/filter/zeit
(dienstseite benutzt dienste und kuechenbilder).
"""
