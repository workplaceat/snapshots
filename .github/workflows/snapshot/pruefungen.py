# -*- coding: utf-8 -*-
"""
Prüfungen in der Seite: Ist der Beitrag fertig zu sehen? Ist es überhaupt die Seite?

Die Prüfungen sind JavaScript-Funktionen, die im Dokument ausgewertet werden und nur Ja oder Nein
liefern. Sie müssen Funktionen bleiben (Pfeilfunktion als Text): Nur so lassen sie sich auch dann
auswerten, wenn die Seite per Content-Security-Policy eval() verbietet.
"""

from __future__ import annotations

from . import waechter
from .einstellungen import ANIMATION_ABWARTEN_MS, PRUEFEN_MS
from .kurzcode import typname

# Bereit, wenn der Titel eines Beitrags voll sichtbar ist, die Schriften geladen und alle sichtbaren
# <img> fertig sind und keine Einblendung mehr läuft. Die Seite blendet Text und Bild rund 0,5 s lang
# ein; ein zu frühes Bild wäre blass oder ohne Foto.
#
# Geprüft wird nur, was gerade zu sehen ist, für Titel und <img> gleich: voll eingeblendet, nicht verborgen und
# im Fenster. Zeigt eine Seite mehrere Beiträge im Wechsel, dürfen die gerade verborgenen die Aufnahme nicht
# aufhalten. Lange Abläufe (z. B. ein Fortschrittsbalken über die Anzeigedauer) gelten als Dauerbewegung und
# werden nicht abgewartet – nur, was in den nächsten Sekunden endet. Das Foto selbst ist ein CSS-Hintergrund;
# ob es geladen ist, sieht nur netz.Netz.
#
# Ohne sichtbaren Beitragstitel ist die Seite nie bereit, auch nicht mit einem großen Bild: Eine Anmelde-
# oder Fehlerseite mit Bild sähe genauso aus, ebenso ein Beitrag, dessen Text erst noch kommt.
# Lieber kein neues Bild als ein falsches.
BEREIT_JS = """
() => {
  const im_bild = (el) => {
    const r = el.getBoundingClientRect();
    return Math.min(r.right, innerWidth) > Math.max(r.left, 0) && Math.min(r.bottom, innerHeight) > Math.max(r.top, 0);
  };
  const voll_sichtbar = (el) => {
    if (!im_bild(el)) return false;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.999) return false;
    }
    return true;
  };
  // Zuerst der Titel: Die Frage nach seiner Lage erzwingt nebenbei das Layout. Erst danach weiß
  // document.fonts verlässlich, ob für den sichtbaren Text noch eine Schrift geladen wird.
  if (![...document.querySelectorAll('article h1')].some(h => h.textContent.trim() && voll_sichtbar(h))) return false;
  if (document.fonts.status !== 'loaded') return false;
  for (const i of document.images) {
    if (voll_sichtbar(i) && (!i.complete || i.naturalWidth === 0)) return false;
  }
  for (const a of document.getAnimations()) {
    if (a.playState !== 'running' || !a.effect) continue;
    const ende = Number(a.effect.getComputedTiming().endTime);
    if (!Number.isFinite(ende)) continue;
    const stand = Number(a.currentTime);
    if (ende - (Number.isFinite(stand) ? stand : 0) <= %(abwarten)d) return false;
  }
  return true;
}
""" % {"abwarten": ANIMATION_ABWARTEN_MS}

# Steht im Dokument gar kein Beitragstitel? Dann hat die Seite zwar geladen, zeigt aber keinen Beitrag
# (keiner vorhanden, Anmelde- oder Hinweisseite, oder die Seite wurde umgebaut). Bewusst so gefragt, dass
# eine Seite, die nicht antwortet, mit Nein endet.
KEIN_BEITRAG_JS = """
() => ![...document.querySelectorAll('article h1')].some(h => h.textContent.trim())
"""

# Sind alle Schriften brauchbar? Eine Schriftdatei kann mit Status 200 ankommen und trotzdem unbrauchbar
# sein (abgeschnitten, beschädigt). Dann meldet das Netz keinen Fehler, document.fonts.status steht auf
# „loaded“, und die Seite zeigt eine Ersatzschrift – das Bild sähe anders aus.
SCHRIFTEN_GUT_JS = """
() => ![...document.fonts].some(f => f.status === 'error')
"""

# Sieht das Dokument nach einer Bot-Abfrage aus (statt nach der Seite)? Es zählen nur Merkmale der
# Abfrage-Seite selbst. Ein Bot-Schutz kann auch in ganz normale Seiten ein Skript einbinden, dessen Pfad
# „challenge-platform“ enthält – das allein ist keine Abfrage (sonst hieße jede langsame Seite
# „bot_schutz“ und würde nicht wiederholt). Eine Abfrage wird nie umgangen, nur erkannt.
ABFRAGE_JS = """
() => {
  const t = (document.title || '').toLowerCase();
  return typeof window._cf_chl_opt !== 'undefined'
    || !!document.querySelector('#challenge-form, #challenge-stage, #challenge-error-text, #cf-error-details')
    || t.includes('just a moment') || t.includes('attention required');
}
"""


# Antwortet die Seite überhaupt noch? Trifft nicht einmal das zu, blockiert ihr Skript den Hauptthread.
ANTWORTET_JS = """
() => true
"""


def trifft_zu(seite, quelltext: str, limit_ms: int = PRUEFEN_MS) -> bool:
    """
    Wertet quelltext in der Seite aus – mit Zeitlimit: True, sobald die Bedingung zutrifft, sonst nach
    limit_ms False. Ein schlichtes evaluate() käme nie zurück, wenn die Seite ihren Hauptthread blockiert
    (Endlosschleife im Skript der Seite); dann hinge der ganze Aufruf bis zum äußeren timeout, und die
    übrigen Seiten kämen nicht mehr dran.

    Das Zeitlimit von wait_for_function() allein genügt dafür nicht: Blockiert die Seite, während die
    Prüfung schon läuft, kommt auch dieser Aufruf nicht zurück. Dann greift der Wächter (Fehlschlag
    „seite_haengt“, siehe waechter.py).
    """
    try:
        with waechter.frist(limit_ms / 1000):
            seite.wait_for_function(quelltext, timeout=limit_ms, polling=50)
        return True
    except Exception as exc:  # noqa: BLE001
        if typname(exc) == "TimeoutError":
            return False
        raise
