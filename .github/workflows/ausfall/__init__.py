"""
Ausfälle melden: ein Modul je Aufgabe.

  bereiche   was überwacht wird, ab wann gemeldet wird, was dann auf dem TV steht
  frische    bekam eine Seite in diesem Lauf frische Daten? (liest nur, was ohnehin veröffentlicht wird)
  verlauf    seit wann und in wie vielen Läufen nicht: public/ausfaelle.json, von Lauf zu Lauf weitergegeben
  github     die GitHub-Schnittstelle: Issues, frühere Läufe, letzte Änderung an einem Ordner
  meldung    welches Issue anlegen, ergänzen oder schließen, und sein Text
  ablauf     Aufruf und Exit-Codes

Issues und Logs sind öffentlich: Darin stehen nur Name und Adresse der veröffentlichten Seite und Zeiten, nie die Adresse
einer Quelle, ein Fehlertext oder ein Termin.
"""
