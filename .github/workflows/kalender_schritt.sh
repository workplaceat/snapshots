#!/usr/bin/env bash
# Schritt „5. Küchendienst-Seite erstellen“ in snapshots.yml: public/kuechendienst/index.html aus dem Kalender
# (ICS-Quelle).
#
# Aufruf (aus dem Wurzelverzeichnis des Repos): bash .github/workflows/kalender_schritt.sh
# Umgebung: ICS_URL (geheime ICS-Adresse, nur für erstelle_kalender.py), BASE_URL (veröffentlichte Seiten)
#
# 1. Seite neu erstellen (erstelle_kalender.py).
# 2. Sonst den veröffentlichten Stand übernehmen (nur eine echte Küchendienst-Seite mit class="kuechendienst").
#    Die Zeile „Zuletzt aktualisiert“ zeigt dann weiter den Zeitpunkt des letzten Erfolgs.
#    Es zählt nur eine vollständig angekommene Antwort: Bricht die Übertragung ab, nennt curl trotzdem den
#    Status 200, und schon der Anfang der Seite trägt das Merkmal. Dann folgen weitere Versuche
#    (--retry-all-errors) wie bei Snapshots und Wetter; scheitern auch sie, gilt der Stand als unklar.
# 3. Noch nie veröffentlicht (HTTP 404, erster Lauf): Platzhalter wie bei den Wetterseiten.
# 4. Ist der Stand unklar (Netz, 5xx, fremder Inhalt), bricht der Lauf bewusst ab: Ein Deploy ohne die Seite
#    ersetzte sie auf dem TV durch einen 404. So bleibt die zuletzt veröffentlichte Seite komplett online.
set -uo pipefail

SKRIPT=.github/workflows/erstelle_kalender.py
ALT="public/kuechendienst/.alt.html"

seite_erstellen() {
  python "${SKRIPT}"
}

# Rückgabe 0: übernommen oder noch nie veröffentlicht (404, Platzhalter), 1: unklar
veroeffentlichten_stand_uebernehmen() {
  local code
  echo "::warning::Küchendienst-Seite konnte nicht neu erstellt werden – vorheriger Stand wird beibehalten."
  mkdir -p public/kuechendienst
  code="$(curl -sSL --connect-timeout 10 --max-time 30 --retry 2 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/kuechendienst/index.html" -o "${ALT}")" || code="abgebrochen"
  if [ "${code}" = "200" ] && grep -q 'class="kuechendienst"' "${ALT}"; then
    mv -f "${ALT}" public/kuechendienst/index.html
    return 0
  fi
  rm -f "${ALT}"
  [ "${code}" = "404" ] && python "${SKRIPT}" --platzhalter
}

abbrechen() {
  echo "::error::Küchendienst-Seite weder neu erstellt noch vom veröffentlichten Stand übernommen – Lauf abgebrochen, veröffentlichte Seite bleibt unverändert."
  exit 1
}

seite_erstellen || veroeffentlichten_stand_uebernehmen || abbrechen
