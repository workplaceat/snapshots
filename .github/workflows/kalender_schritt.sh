#!/usr/bin/env bash
# Schritt „5. Küchendienst-Seite erstellen“ in snapshots.yml: public/kuechendienst/index.html aus dem Kalender
# (ICS-Quelle).
#
# Aufruf (aus dem Wurzelverzeichnis des Repos): bash .github/workflows/kalender_schritt.sh
# Umgebung: ICS_URL (geheime ICS-Adresse, nur für erstelle_kalender.py), BASE_URL (veröffentlichte Seiten)
#
# 1. Kalender abrufen, den Plan ablegen und die Seite daraus erstellen (erstelle_kalender.py).
# 2. Sonst aus dem zuletzt veröffentlichten Plan, den jeder gute Lauf als kuechendienst/plan.json mitgibt
#    (kalender/plan.py). Er bleibt auch dann im Deploy, wenn er nicht bis zu dieser Woche reicht.
# 3. Sonst den veröffentlichten Stand übernehmen (nur eine echte Küchendienst-Seite mit class="kuechendienst").
#    Die Zeile „Zuletzt aktualisiert“ zeigt dann weiter den Zeitpunkt des letzten Erfolgs.
#    Es zählt nur eine vollständig angekommene Antwort: Bricht die Übertragung ab, nennt curl trotzdem den
#    Status 200, und schon der Anfang der Seite trägt das Merkmal. Dann folgen weitere Versuche
#    (--retry-all-errors) wie bei Snapshots und Wetter; scheitern auch sie, gilt der Stand als unklar.
# 4. Noch nie veröffentlicht (HTTP 404, erster Lauf): Platzhalter wie bei den Wetterseiten.
# 5. Ist der Stand unklar (Netz, 5xx, fremder Inhalt), bricht der Lauf bewusst ab: Ein Deploy ohne die Seite
#    ersetzte sie auf dem TV durch einen 404. So bleibt die zuletzt veröffentlichte Seite komplett online.
#
# Ins öffentliche Log kommen vom Skript nur die festen Meldungen aus kalender/meldungen.txt (siehe skript()).
set -uo pipefail

SKRIPT=.github/workflows/erstelle_kalender.py
MELDUNGEN=.github/workflows/kalender/meldungen.txt
ALT="public/kuechendienst/.alt.html"
PLAN="public/kuechendienst/plan.json"

# Startet das Skript; der einzige Weg seiner Ausgaben ins Log. Eine Zeile, die nicht ganz auf ein Muster in
# meldungen.txt passt, wird zurückgehalten und nur gezählt: Fehlertexte von Python und den Bibliotheken können die
# geheime ICS-Adresse oder Termine nennen. GitHub maskiert nur die ganze Adresse, nicht Rechnername und Pfad einzeln.
skript() {
  local ausgabe zurueck code=0
  ausgabe="$(python "${SKRIPT}" "$@" 2>&1)" || code=$?
  if [ -n "${ausgabe}" ]; then
    LC_ALL=C grep -axEf "${MELDUNGEN}" <<< "${ausgabe}"
    zurueck="$(LC_ALL=C grep -acvxEf "${MELDUNGEN}" <<< "${ausgabe}")"
    [ "${zurueck}" = "0" ] || echo "::warning::Kalender: Ausgabe des Skripts zurückgehalten (keine feste Meldung, Zeilen: ${zurueck:-?})."
  fi
  return "${code}"
}

seite_erstellen() {
  skript
}

# Rückgabe 1: kein Plan veröffentlicht oder abrufbar, oder er reicht nicht bis zu dieser Woche
aus_plan_erstellen() {
  local code
  mkdir -p public/kuechendienst
  code="$(curl -sL --connect-timeout 10 --max-time 30 --retry 1 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/kuechendienst/plan.json" -o "${PLAN}")" || code="abgebrochen"
  if [ "${code}" != "200" ]; then
    rm -f "${PLAN}"
    return 1
  fi
  skript --aus-plan || return 1
  echo "::warning::Küchendienst-Seite: Quelle nicht verfügbar – Seite aus dem abgelegten Plan erstellt."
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
  [ "${code}" = "404" ] && skript --platzhalter
}

abbrechen() {
  echo "::error::Küchendienst-Seite weder neu erstellt noch vom veröffentlichten Stand übernommen – Lauf abgebrochen, veröffentlichte Seite bleibt unverändert."
  exit 1
}

seite_erstellen || aus_plan_erstellen || veroeffentlichten_stand_uebernehmen || abbrechen
