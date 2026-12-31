#!/usr/bin/env bash
# Schritt „5. Küchendienst-Seite erstellen“ in snapshots.yml: public/kuechendienst/index.html aus dem Kalender
# (ICS-Quelle).
#
# Aufruf (aus dem Wurzelverzeichnis des Repos): bash .github/workflows/kalender_schritt.sh
# Umgebung: ICS_URL (geheime ICS-Adresse, nur für erstelle_kalender.py), BASE_URL (veröffentlichte Seiten),
#           KALENDER_NEU („true“: Kalender auf jeden Fall abrufen)
#
# 0. Den zuletzt veröffentlichten Plan holen (kuechendienst/plan.json, siehe kalender/plan.py). Er bleibt auch dann im
#    Deploy, wenn er nicht bis zu dieser Woche reicht. Ist er unklar (Netz, 5xx, nur halb angekommen), hilft ein neuer
#    Abruf des Kalenders.
# 1. Zweimal täglich (kalender/takt.py) den Kalender abrufen und den Plan erneuern; die Seite entsteht immer aus dem Plan
#    (erstelle_kalender.py).
# 2. Scheitert der Abruf, entsteht sie aus dem Plan aus Schritt 0. War er unklar, wird er noch einmal geholt; bleibt er es,
#    bricht der Lauf ab: Ein Deploy ohne plan.json löschte den Plan für das ganze Jahr.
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
# Sekunden je Aufruf des Skripts (anders nur in den Tests). Drei Versuche ohne Antwort brauchen höchstens 135; eine Quelle, die
# nur tröpfelt, hielte den Lauf sonst beliebig lang auf, denn die Zeitlimits beim Abruf gelten je Lesevorgang.
ZEITLIMIT="${KALENDER_ZEITLIMIT:-200}"
ALT="public/kuechendienst/.alt.html"
PLAN="public/kuechendienst/plan.json"
PLAN_KLAR=nein   # „ja“: Der veröffentlichte Plan ist da, oder es gibt noch keinen (404)

# Startet das Skript; der einzige Weg seiner Ausgaben ins Log. Eine Zeile, die nicht ganz auf ein Muster in
# meldungen.txt passt, wird zurückgehalten und nur gezählt: Fehlertexte von Python und den Bibliotheken können die
# geheime ICS-Adresse oder Termine nennen. GitHub maskiert nur die ganze Adresse, nicht Rechnername und Pfad einzeln.
skript() {
  local ausgabe zurueck code=0
  ausgabe="$(timeout "${ZEITLIMIT}" python "${SKRIPT}" "$@" 2>&1)" || code=$?
  if [ -n "${ausgabe}" ]; then
    LC_ALL=C grep -axEf "${MELDUNGEN}" <<< "${ausgabe}"
    zurueck="$(LC_ALL=C grep -acvxEf "${MELDUNGEN}" <<< "${ausgabe}")"
    [ "${zurueck}" = "0" ] || echo "::warning::Kalender: Ausgabe des Skripts zurückgehalten (keine feste Meldung, Zeilen: ${zurueck:-?})."
  fi
  [ "${code}" != "124" ] || echo "::warning::Kalender: Skript nach ${ZEITLIMIT} Sekunden beendet (Zeitlimit)."
  return "${code}"
}

# Fehlt er danach, ruft das Skript den Kalender ab.
plan_holen() {
  local code
  mkdir -p public/kuechendienst
  code="$(curl -sL --connect-timeout 10 --max-time 30 --retry 1 --retry-delay 2 --retry-all-errors \
            -w '%{http_code}' "${BASE_URL}/kuechendienst/plan.json" -o "${PLAN}")" || code="abgebrochen"
  [ "${code}" = "200" ] || rm -f "${PLAN}"
  case "${code}" in 200 | 404) PLAN_KLAR=ja ;; esac
}

seite_erstellen() {
  skript
}

# Rückgabe 1: Es gibt noch keinen Plan, oder er reicht nicht bis zu dieser Woche. Bleibt er unklar, endet der Lauf hier.
aus_plan_erstellen() {
  [ "${PLAN_KLAR}" = "ja" ] || plan_holen
  if [ "${PLAN_KLAR}" != "ja" ]; then
    echo "::error::Küchendienst-Seite: Quelle nicht verfügbar und veröffentlichter Plan nicht abrufbar – Lauf abgebrochen, veröffentlichte Seite und Plan bleiben unverändert."
    exit 1
  fi
  [ -f "${PLAN}" ] || return 1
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

plan_holen
seite_erstellen || aus_plan_erstellen || veroeffentlichten_stand_uebernehmen || abbrechen
