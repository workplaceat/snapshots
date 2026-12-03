#!/usr/bin/env bash
# Aktualisiert eine Snapshot-Seite unter public/<ID>/: das Bild (image.png) und die Seite (index.html).
#
# Aufruf (aus dem Wurzelverzeichnis des Repos, siehe snapshots.yml):
#   bash .github/workflows/safe_fetch.sh ID DIENST BASIS TS [LOKAL]
#
#   ID      Kennung der Seite (Verzeichnisname unter public/)
#   DIENST  geheime Abruf-Adresse des Screenshot-Dienstes; leer = kein Dienst
#   BASIS   Adresse der veröffentlichten Seiten (GitHub Pages)
#   TS      Zeitstempel des Laufs (hängt als ?v=… am Bild)
#   LOKAL   optional: auf dem Runner selbst gerendertes Bild (von erstelle_snapshot.py)
#
# Woher das neue Bild kommt, in dieser Reihenfolge:
#   1. das selbst gerenderte Bild (LOKAL),
#   2. sonst der Screenshot-Dienst (bleibt dafür dauerhaft bestehen),
#   3. sonst bleibt das veröffentlichte Bild.
# Übernommen wird nur ein PNG ab 20 KB (ein fast leeres Bild ist deutlich kleiner).
#
# Geheimhaltung: Die Adresse des Dienstes darf nicht ins öffentliche Log. curl läuft für sie deshalb
# ohne Fehlerausgabe (kein -S), und ohne Adresse wird curl gar nicht erst aufgerufen.
#
# Aussehen: Die index.html muss Byte für Byte so bleiben, auch das „100%%“ (siehe CLAUDE.md).
set -euo pipefail

ID="$1"; REMOTE="$2"; BASE="$3"; TS="$4"; LOKAL="${5:-}"
OUTDIR="public/${ID}"
IMG="${OUTDIR}/image.png"
TMP="${OUTDIR}/.new.png"
OLD="${OUTDIR}/.old.png"
ALT_UNKLAR=0   # 1: Es ist unbekannt, ob schon ein Bild veröffentlicht ist
NEU=0          # 1: Das selbst gerenderte Bild wurde übernommen
TYPE=""        # Dateityp und Größe der zuletzt geprüften Datei (für die Meldungen)
SIZE=0

# Prüft die Datei $1 und setzt TYPE und SIZE. Erfolg nur bei einem PNG ab 20 KB.
bild_pruefen() {
  TYPE="$(file -b --mime-type "$1" || true)"
  SIZE="$(stat -c%s "$1" 2>/dev/null || echo 0)"
  [ "${TYPE}" = "image/png" ] && [ "${SIZE}" -ge 20000 ]
}

# Ausgangsstand: das veröffentlichte Bild (nur ein gültiges PNG).
# ALT_UNKLAR=1: Ob ein Bild veröffentlicht ist, ist unbekannt (Netzwerkfehler, 5xx, kein PNG).
# Nur bei HTTP 404 gibt es sicher noch keines (echter Erstlauf).
veroeffentlichtes_bild_holen() {
  local code
  code="$(curl -sSL --connect-timeout 10 --max-time 30 --retry 1 --retry-delay 2 \
            -w '%{http_code}' "${BASE}/${ID}/image.png" -o "${OLD}" || true)"
  if [ "${code}" = "200" ] && [ "$(file -b --mime-type "${OLD}" || true)" = "image/png" ]; then
    mv -f "${OLD}" "${IMG}"
  else
    rm -f "${OLD}"
    if [ "${code}" != "404" ]; then
      ALT_UNKLAR=1
    fi
  fi
}

# 1. Das auf dem Runner selbst gerenderte Bild (LOKAL). Setzt NEU=1, wenn es übernommen wurde.
eigenes_bild_uebernehmen() {
  if [ -z "${LOKAL}" ]; then
    return 0
  fi
  if [ ! -f "${LOKAL}" ]; then
    echo "Snapshot ${ID}: kein selbst gerendertes Bild vorhanden – Ersatz über den Screenshot-Dienst."
    return 0
  fi
  if bild_pruefen "${LOKAL}" && cp -f "${LOKAL}" "${TMP}"; then
    mv -f "${TMP}" "${IMG}"
    NEU=1
    echo "Snapshot ${ID}: selbst gerendertes Bild übernommen."
  else
    rm -f "${TMP}" 2>/dev/null || true
    echo "::warning::Snapshot ${ID}: selbst gerendertes Bild ungültig (${TYPE}, ${SIZE} Bytes) – Ersatz über den Screenshot-Dienst."
  fi
}

# Nur in der Probezeit: Das Bild des Dienstes wird zum Vergleich geholt und nie veröffentlicht (ein Abruf
# je Lauf wie vor dem Umbau, ohne Wiederholung). So zeigt die Probezeit nicht nur, wie oft das Rendern
# scheitert, sondern auch, ob die Bilder gleich bleiben. Nach der Probezeit entfallen diese Funktion und
# ihr Aufruf unten; der Dienst selbst bleibt als Ersatz (bild_vom_dienst_holen).
mit_dienst_vergleichen() {
  if [ -z "${REMOTE}" ]; then
    return 0
  fi
  if curl -fsL --connect-timeout 15 --max-time 60 "${REMOTE}" -o "${TMP}"; then
    if ! bild_pruefen "${TMP}"; then
      echo "::notice::Snapshot ${ID}: Vergleich mit dem Screenshot-Dienst nicht möglich (ungültiges Bild erhalten)."
    elif cmp -s "${TMP}" "${IMG}"; then
      echo "Snapshot ${ID}: Vergleich mit dem Screenshot-Dienst: identisch."
    else
      echo "::warning::Snapshot ${ID}: Vergleich mit dem Screenshot-Dienst: abweichend (selbst $(stat -c%s "${IMG}" 2>/dev/null || echo 0) Bytes, Dienst ${SIZE} Bytes)."
    fi
  else
    echo "::notice::Snapshot ${ID}: Vergleich mit dem Screenshot-Dienst nicht möglich (Dienst nicht erreichbar)."
  fi
  rm -f "${TMP}" 2>/dev/null || true
}

# 2. Ersatz (und früherer Weg): das Bild vom Screenshot-Dienst.
bild_vom_dienst_holen() {
  if [ -n "${REMOTE}" ] && curl -fsL --connect-timeout 15 --max-time 60 --retry 2 --retry-delay 2 "${REMOTE}" -o "${TMP}"; then
    if bild_pruefen "${TMP}"; then
      mv -f "${TMP}" "${IMG}"
    else
      rm -f "${TMP}"
      echo "::warning::Snapshot ${ID}: ungültiges Bild erhalten (${TYPE}, ${SIZE} Bytes) – vorheriges Bild bleibt."
    fi
  else
    rm -f "${TMP}" 2>/dev/null || true
    echo "::warning::Snapshot ${ID}: neues Bild konnte nicht geladen werden – vorheriges Bild bleibt."
  fi
}

# 3. Weder neues noch veröffentlichtes Bild: Ist unklar, ob eines veröffentlicht ist, wird der Lauf
# abgebrochen (wie beim Kalender). Sonst würde das Platzhalterbild ein gutes Bild ersetzen und bliebe,
# bis die Quelle wieder liefert. Nur beim echten Erstlauf gibt es das Platzhalterbild (schwarzes PNG).
bild_sicherstellen() {
  if [ -s "${IMG}" ]; then
    return 0
  fi
  if [ "${ALT_UNKLAR}" = "1" ]; then
    echo "::error::Snapshot ${ID}: weder neues noch veröffentlichtes Bild verfügbar – Lauf abgebrochen, veröffentlichte Seite bleibt unverändert."
    exit 1
  fi
  echo "::warning::Snapshot ${ID}: noch kein Bild veröffentlicht – Platzhalterbild wird verwendet."
  printf '%s' 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGNgYAAAAAMAAWgmWQ0AAAAASUVORK5CYII=' | base64 -d > "${IMG}"
}

# Die Seite, die der TV anzeigt.
index_schreiben() {
  {
    printf '%s\n' '<!doctype html><html lang="de"><head>'
    printf '%s\n' '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    printf '%s\n' "<title>Snapshot ${ID}</title>"
    printf '%s\n' '<meta http-equiv="refresh" content="1800">'
    printf '%s\n' '<style>html,body{height:100%%;margin:0;background:#111;color:#eee;font-family:Arial,Helvetica,sans-serif}img{width:100%%;height:100%%;object-fit:contain;background:#000}</style>'
    printf '%s\n' '</head><body>'
    printf '%s\n' "  <img src=\"image.png?v=${TS}\" alt=\"Snapshot ${ID}\">"
    printf '%s\n' '</body></html>'
  } > "${OUTDIR}/index.html"
}

mkdir -p "${OUTDIR}"
veroeffentlichtes_bild_holen
eigenes_bild_uebernehmen
if [ "${NEU}" = "1" ]; then
  mit_dienst_vergleichen   # nur in der Probezeit
else
  bild_vom_dienst_holen
fi
bild_sicherstellen
index_schreiben
