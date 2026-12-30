#!/usr/bin/env bash
# Workflow „Wetter-Archiv“ (wetter-archiv.yml): Die Vorhersagen stehen auf den veröffentlichten Seiten nur einen Monat lang
# (wetter/archiv.json). Hier kommen sie dauerhaft in den Ordner wetter-archiv, je Monat ein Ordner, je Tag eine Datei
# (wetter/tagesarchiv.py).
#
# Aufruf (aus dem Wurzelverzeichnis des Repos):
#   bash .github/workflows/wetterarchiv_schritt.sh sichern     Schritt A2: Archiv holen, fehlende Tage festhalten
#   bash .github/workflows/wetterarchiv_schritt.sh hochladen   Schritt A3: hochladen; nur dieser Schritt hat ein Token
# Umgebung: vom Runner GITHUB_* und RUNNER_TEMP; für „hochladen“ dazu GH_TOKEN. BASE_URL (veröffentlichte Seiten) setzen nur
# die Tests.
#
# Gelingt etwas nicht, scheitert der Lauf und ändert nichts: Der nächste holt die fehlenden Tage nach.
set -euo pipefail

ORDNER=wetter-archiv

sichern() {
  local seiten="https://${GITHUB_REPOSITORY_OWNER,,}.github.io/${GITHUB_REPOSITORY#*/}"
  local archiv="${RUNNER_TEMP}/archiv.json" meldung
  curl -fsSL --compressed --connect-timeout 10 --max-time 60 --retry 3 --retry-delay 2 --retry-all-errors \
    "${BASE_URL:-${seiten}}/wetter/archiv.json" -o "${archiv}"
  meldung="$(python3 .github/workflows/sichere_wetterarchiv.py "${archiv}" "${ORDNER}")" || { echo "${meldung}"; exit 1; }
  echo "${meldung}"
  git add "${ORDNER}"
  if git diff --cached --quiet; then
    return
  fi
  git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit --quiet -m "${meldung}"
}

# Das Token gibt git nur auf Nachfrage weiter: So steht es in keiner Adresse und in keiner Datei
hochladen() {
  # GH_TOKEN liest erst die Shell, die git dafür startet
  # shellcheck disable=SC2016
  git -c credential.helper= \
    -c credential.helper='!zugang() { echo username=x-access-token; echo "password=${GH_TOKEN}"; }; zugang' \
    push --quiet origin "HEAD:${GITHUB_REF}"
}

case "${1:-}" in
  sichern | hochladen) "$1" ;;
  *) echo "Aufruf: wetterarchiv_schritt.sh sichern|hochladen" >&2
     exit 2 ;;
esac
