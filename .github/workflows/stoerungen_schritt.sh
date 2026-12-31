#!/usr/bin/env bash
# Schritt „5c. Störungsseiten erstellen“ in snapshots.yml: public/stoerungen/<Nummer>/index.html.
#
# Aufruf (aus dem Wurzelverzeichnis des Repos): bash .github/workflows/stoerungen_schritt.sh
# Umgebung: BASE_URL (veröffentlichte Seiten). Keine Secrets: Der RSS-Feed ist öffentlich.
#
# 1. Feed ablegen und die Störungsseiten aus der Ablage erstellen (erstelle_stoerungen.py).
# 2. Sonst aus der Ablage, die jeder gute Lauf als stoerungen/geplant.json mitveröffentlicht (stoerungen/ablage.py), nur
#    die geplanten Meldungen zeigen (stoerungen/geplant.py). Aktuelle Störungen entfallen: Ohne den Feed ist nicht bekannt, ob sie noch gelten.
#    Ist unklar, ob es eine Ablage gibt (Netz, 5xx), bricht der Lauf ab: Ein Deploy ohne sie löschte sie.
# 3. Gibt es keine Ablage (HTTP 404) oder ist sie unbrauchbar, je Seite den veröffentlichten Stand übernehmen (nur echte
#    Störungsseiten mit class="stoerung"). Die Seiten zeigen „Stand …“, ein älterer Stand ist auf dem TV also erkennbar.
# 4. Noch nie veröffentlichte Seiten (HTTP 404, erster Lauf) bekommen einen Platzhalter.
# 5. Ist unklar, ob eine Seite veröffentlicht ist (Netz, 5xx, fremder Inhalt), bricht der Lauf ab, statt sie
#    durch einen 404 oder Platzhalter zu ersetzen (wie bei Küchendienst und Wetter).
set -uo pipefail

SKRIPT=.github/workflows/erstelle_stoerungen.py
ALT="public/stoerungen/.alt.html"
ABLAGE="public/stoerungen/geplant.json"

# Sekunden für den ganzen Aufruf (anders nur in den Tests): Die Limits im Skript gelten je Verbindung und je Stück der Antwort.
# Kommt der Feed nur tröpfchenweise an, griffen sie nie. Ist eine seiner Adressen nicht erreichbar, bleibt genug Zeit für die andere.
ZEITLIMIT="${STOERUNGEN_ZEITLIMIT:-200}"

stoerungen_erstellen() {
  timeout "${ZEITLIMIT}" python "${SKRIPT}"
}

# Rückgabe 1: keine Ablage veröffentlicht (404), oder sie ist unbrauchbar. Wie bei den Seiten zählt nur eine vollständig
# angekommene Antwort (siehe seite_uebernehmen); bleibt nach drei Versuchen unklar, ob es eine gibt, endet der Lauf hier.
aus_ablage_erstellen() {
  local code
  mkdir -p public/stoerungen
  code="$(curl -sSL --connect-timeout 10 --max-time 30 --retry 2 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/stoerungen/geplant.json" -o "${ABLAGE}")" || code="abgebrochen"
  if [ "${code}" != "200" ]; then
    rm -f "${ABLAGE}"
    [ "${code}" = "404" ] && return 1
    echo "::error::Störungs-Feed nicht verfügbar und unklar, ob es abgelegte Meldungen gibt – Lauf abgebrochen, veröffentlichte Seiten bleiben unverändert."
    exit 1
  fi
  python "${SKRIPT}" --aus-ablage || return 1
  echo "::warning::Störungs-Feed nicht verfügbar – Seiten zeigen nur geplante Meldungen."
}

# Übernimmt die veröffentlichte Seite $1. Rückgabe 0: übernommen oder noch nie veröffentlicht (404),
# 1: unklar.
# Es zählt nur eine vollständig angekommene Antwort: Bricht die Übertragung ab, nennt curl trotzdem den
# Status 200, und schon der Anfang der Seite trägt das Merkmal class="stoerung". Dann folgen weitere Versuche
# (--retry-all-errors); scheitern auch sie, gilt die Seite als unklar.
seite_uebernehmen() {
  local seite="$1" code
  mkdir -p "public/stoerungen/${seite}"
  code="$(curl -sSL --connect-timeout 10 --max-time 30 --retry 2 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/stoerungen/${seite}/index.html" -o "${ALT}")" || code="abgebrochen"
  if [ "${code}" = "200" ] && grep -q 'class="stoerung"' "${ALT}"; then
    mv -f "${ALT}" "public/stoerungen/${seite}/index.html"
    return 0
  fi
  rm -f "${ALT}"
  # 404: Noch nie veröffentlicht (erster Lauf), der Platzhalter folgt
  [ "${code}" = "404" ]
}

veroeffentlichten_stand_uebernehmen() {
  echo "::warning::Störungsseiten konnten nicht neu erstellt werden – vorheriger Stand wird beibehalten."
  local seite
  for seite in $(python "${SKRIPT}" --liste); do
    if ! seite_uebernehmen "${seite}"; then
      echo "::error::Störungsseite ${seite} weder neu erstellt noch vom veröffentlichten Stand übernommen – Lauf abgebrochen, veröffentlichte Seite bleibt unverändert."
      exit 1
    fi
  done
  python "${SKRIPT}" --platzhalter
}

stoerungen_erstellen || aus_ablage_erstellen || veroeffentlichten_stand_uebernehmen
