#!/usr/bin/env bash
# Workflow „Wetter-Archiv“ (wetter-archiv.yml): Die Vorhersagen stehen auf den veröffentlichten Seiten nur einen Monat lang
# (wetter/archiv.json). Hier kommen sie dauerhaft in den Branch wetter-archiv, je Tag eine Datei (wetter/tagesarchiv.py).
#
# Aufruf (aus dem Wurzelverzeichnis des Repos):
#   bash .github/workflows/wetterarchiv_schritt.sh sichern     Schritt A2: Archiv und Branch holen, fehlende Tage festhalten
#   bash .github/workflows/wetterarchiv_schritt.sh hochladen   Schritt A3: hochladen; nur dieser Schritt hat ein Token
# Umgebung: vom Runner GITHUB_* und RUNNER_TEMP; für „hochladen“ dazu GH_TOKEN. BASE_URL (veröffentlichte Seiten) und REPO_URL
# setzen nur die Tests.
#
# Lässt sich etwas nicht holen, scheitert der Lauf und ändert nichts: Der nächste holt die fehlenden Tage nach.
set -euo pipefail

BASE_URL="${BASE_URL:-https://${GITHUB_REPOSITORY_OWNER,,}.github.io/${GITHUB_REPOSITORY#*/}}"
REPO_URL="${REPO_URL:-${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}}"
BRANCH=wetter-archiv
ARCHIV="${RUNNER_TEMP}/archiv.json"
ORDNER="${RUNNER_TEMP}/${BRANCH}"

im_branch() {
  git -C "${ORDNER}" "$@"
}

archiv_holen() {
  curl -fsSL --compressed --connect-timeout 10 --max-time 60 --retry 3 --retry-delay 2 --retry-all-errors \
    "${BASE_URL}/wetter/archiv.json" -o "${ARCHIV}"
}

# Gibt es den Branch noch nicht (erster Lauf), beginnt er leer und ohne Vorgeschichte: Mit dem Code hat er nichts zu tun.
# Nur die klare Antwort „gibt es nicht“ (Code 2) zählt, sonst entstünde bei einer Störung ein zweiter Anfang.
branch_holen() {
  local code=0
  git ls-remote --exit-code "${REPO_URL}" "refs/heads/${BRANCH}" > /dev/null || code=$?
  case "${code}" in
    0) git clone --quiet --depth 1 --branch "${BRANCH}" "${REPO_URL}" "${ORDNER}" ;;
    2) git init --quiet --initial-branch "${BRANCH}" "${ORDNER}"
       im_branch remote add origin "${REPO_URL}" ;;
    *) echo "::error::Wetter-Archiv: Branch ${BRANCH} nicht abrufbar."
       exit 1 ;;
  esac
}

festhalten() {
  im_branch add --all
  if im_branch diff --cached --quiet; then
    return
  fi
  im_branch -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit --quiet -m "$1"
}

sichern() {
  local meldung
  archiv_holen
  branch_holen
  meldung="$(python3 .github/workflows/sichere_wetterarchiv.py "${ARCHIV}" "${ORDNER}")" || { echo "${meldung}"; exit 1; }
  echo "${meldung}"
  festhalten "${meldung}"
}

# Das Token gibt git nur auf Nachfrage weiter: So steht es in keiner Adresse und in keiner Datei
hochladen() {
  # GH_TOKEN liest erst die Shell, die git dafür startet
  # shellcheck disable=SC2016
  im_branch -c credential.helper= \
    -c credential.helper='!zugang() { echo username=x-access-token; echo "password=${GH_TOKEN}"; }; zugang' \
    push --quiet origin "HEAD:refs/heads/${BRANCH}"
}

case "${1:-}" in
  sichern | hochladen) "$1" ;;
  *) echo "Aufruf: wetterarchiv_schritt.sh sichern|hochladen" >&2
     exit 2 ;;
esac
