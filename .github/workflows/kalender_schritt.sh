#!/usr/bin/env bash
# Schritt „5. Kalender-HTML erstellen“ in snapshots.yml: public/calendar/index.html und
# public/kuechendienst/index.html (beide aus derselben ICS-Quelle, in einem Aufruf).
#
# Aufruf (aus dem Wurzelverzeichnis des Repos): bash .github/workflows/kalender_schritt.sh
# Umgebung: ICS_URL (geheime ICS-Adresse, nur für erstelle_kalender.py), BASE_URL (veröffentlichte Seiten)
#
# 1. Kalender neu erstellen (erstelle_kalender.py).
# 2. Sonst den veröffentlichten Stand übernehmen (nur eine echte Kalenderseite mit class="grid").
#    Die Zeile „zuletzt aktualisiert“ zeigt dann weiter den Zeitpunkt des letzten Erfolgs.
#    Es zählt nur eine vollständig angekommene Antwort: Bricht die Übertragung ab (curl meldet das, weil
#    GitHub Pages die Länge nennt), folgen weitere Versuche (--retry-all-errors) wie bei Snapshots und Wetter.
# 3. Ist auch der nicht abrufbar, bricht der Lauf bewusst ab: Ein Deploy ohne Kalender ersetzte die
#    Kalenderseite auf dem TV durch einen 404. So bleibt die zuletzt veröffentlichte Seite komplett online.
# 4. Für die Küchendienst-Seite gilt dasselbe (Merkmal class="kuechendienst"), nur bekommt sie beim echten
#    Erstlauf (HTTP 404) einen Platzhalter wie die Wetterseiten.
set -uo pipefail

ALT="public/calendar/.alt.html"
DIENST_ALT="public/kuechendienst/.alt.html"

kalender_erstellen() {
  python .github/workflows/erstelle_kalender.py
}

veroeffentlichten_kalender_uebernehmen() {
  echo "::warning::Kalender konnte nicht neu erstellt werden – vorheriger Stand wird beibehalten."
  mkdir -p public/calendar
  if curl -fsS --connect-timeout 10 --max-time 30 --retry 2 --retry-delay 2 --retry-all-errors \
       "${BASE_URL}/calendar/index.html" -o "${ALT}" \
     && grep -q 'class="grid"' "${ALT}"; then
    mv -f "${ALT}" public/calendar/index.html
    return 0
  fi
  rm -f "${ALT}"
  return 1
}

# Rückgabe 0: übernommen oder noch nie veröffentlicht (404, Platzhalter folgt), 1: unklar
veroeffentlichte_dienstseite_uebernehmen() {
  local code
  mkdir -p public/kuechendienst
  code="$(curl -sSL --connect-timeout 10 --max-time 30 --retry 2 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/kuechendienst/index.html" -o "${DIENST_ALT}")" || code="abgebrochen"
  if [ "${code}" = "200" ] && grep -q 'class="kuechendienst"' "${DIENST_ALT}"; then
    mv -f "${DIENST_ALT}" public/kuechendienst/index.html
    return 0
  fi
  rm -f "${DIENST_ALT}"
  [ "${code}" = "404" ] && python .github/workflows/erstelle_kalender.py --platzhalter
}

abbrechen() {
  echo "::error::Kalender weder neu erstellt noch vom veröffentlichten Stand übernommen – Lauf abgebrochen, veröffentlichte Seite bleibt unverändert."
  exit 1
}

dienstseite_abbrechen() {
  echo "::error::Küchendienst-Seite weder neu erstellt noch vom veröffentlichten Stand übernommen – Lauf abgebrochen, veröffentlichte Seite bleibt unverändert."
  exit 1
}

kalender_erstellen || {
  veroeffentlichten_kalender_uebernehmen || abbrechen
  veroeffentlichte_dienstseite_uebernehmen || dienstseite_abbrechen
}
