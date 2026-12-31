#!/usr/bin/env bash
# Schritt „5b. Wetterseiten erstellen“ in snapshots.yml: public/wetter/<seite>/index.html.
#
# Aufruf (aus dem Wurzelverzeichnis des Repos): bash .github/workflows/wetter_schritt.sh
# Umgebung: BASE_URL (veröffentlichte Seiten). Keine Secrets: Die Daten sind frei
# (GeoSphere, Deutscher Wetterdienst, MET Norway).
#
# 1. Wetterseiten neu erstellen (erstelle_wetter.py). Antwortet die GeoSphere nicht, nimmt das Skript die
#    Vorhersage des Deutschen Wetterdienstes, dann die von MET Norway, zuletzt die neueste abgelegte
#    (wetter/vorhersage.json auf den veröffentlichten Seiten, mit den Vorhersagen aller Quellen).
# 2. Sonst je Seite den veröffentlichten Stand übernehmen (nur echte Wetterseiten mit class="wetter"), dazu die
#    Ablagen. Die Seiten zeigen „Stand hh:mm Uhr“, ein älterer Stand ist auf dem TV also erkennbar.
# 3. Noch nie veröffentlichte Seiten (HTTP 404, erster Lauf) bekommen einen Platzhalter.
# 4. Ist unklar, ob eine Seite oder Ablage veröffentlicht ist (Netz, 5xx, fremder Inhalt), bricht der Lauf ab, statt
#    sie durch einen 404 oder Platzhalter zu ersetzen. Bewusst so (wie bei der Küchendienst-Seite), auch wenn dann
#    Snapshots und Küchendienst in diesem Lauf nicht aktualisiert werden: Beides zugleich ist selten, und der
#    nächste Lauf holt es nach.
set -uo pipefail

SKRIPT=.github/workflows/erstelle_wetter.py
ALT="public/wetter/.alt.html"
ABLAGEN="vorhersage.json archiv.json"

# Schickt ein Server seine Antwort nur tröpfelnd, greift kein Zeitlimit eines Abrufs, und der Lauf hinge bis zum Limit
# des Jobs. Ohne so eine Antwort dauert es höchstens 439 Sekunden: je Versuch 40, dreimal für die Ablage und viermal
# für das Archiv, dann dreimal für alle Quellen zugleich, dazu die Pausen (2 + 4, 3 + 6 + 9 und 5 + 10).
ZEITLIMIT="${WETTER_ZEITLIMIT:-480}"  # Sekunden; nur die Tests setzen es kürzer

wetter_erstellen() {
  timeout "${ZEITLIMIT}" python "${SKRIPT}"
}

# Übernimmt die veröffentlichte Seite $1. Rückgabe 0: übernommen oder noch nie veröffentlicht (404),
# 1: unklar.
# Es zählt nur eine vollständig angekommene Antwort: Bricht die Übertragung ab, nennt curl trotzdem den
# Status 200, und schon der Anfang der Seite trägt das Merkmal class="wetter". Dann folgen weitere Versuche
# (--retry-all-errors); scheitern auch sie, gilt die Seite als unklar.
seite_uebernehmen() {
  local seite="$1" code
  mkdir -p "public/wetter/${seite}"
  code="$(curl -sSL --connect-timeout 10 --max-time 30 --retry 2 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/wetter/${seite}/index.html" -o "${ALT}")" || code="abgebrochen"
  if [ "${code}" = "200" ] && grep -q 'class="wetter"' "${ALT}"; then
    mv -f "${ALT}" "public/wetter/${seite}/index.html"
    return 0
  fi
  rm -f "${ALT}"
  # 404: Noch nie veröffentlicht (erster Lauf), der Platzhalter folgt
  [ "${code}" = "404" ]
}

# Übernimmt die Ablage $1 (Vorhersagen für den nächsten Ausfall, Archiv eines Monats): Was im Deploy fehlt, ist weg.
# Rückgabe wie bei seite_uebernehmen.
ablage_uebernehmen() {
  local datei="public/wetter/$1" code
  code="$(curl -sSL --connect-timeout 10 --max-time 30 --retry 2 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/wetter/$1" -o "${datei}")" || code="abgebrochen"
  [ "${code}" = "200" ] && return 0
  rm -f "${datei}"
  [ "${code}" = "404" ]
}

veroeffentlichten_stand_uebernehmen() {
  echo "::warning::Wetterseiten konnten nicht neu erstellt werden – vorheriger Stand wird beibehalten."
  mkdir -p public/wetter
  local seite datei
  for seite in $(python "${SKRIPT}" --liste); do
    if ! seite_uebernehmen "${seite}"; then
      echo "::error::Wetterseite ${seite} weder neu erstellt noch vom veröffentlichten Stand übernommen – Lauf abgebrochen, veröffentlichte Seite bleibt unverändert."
      exit 1
    fi
  done
  for datei in ${ABLAGEN}; do
    if ! ablage_uebernehmen "${datei}"; then
      echo "::error::Wetter: ${datei} nicht vom veröffentlichten Stand übernommen – Lauf abgebrochen, sonst wären die abgelegten Vorhersagen weg."
      exit 1
    fi
  done
  python "${SKRIPT}" --platzhalter
}

wetter_erstellen || veroeffentlichten_stand_uebernehmen
