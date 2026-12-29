#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Meldet länger dauernde Ausfälle als GitHub-Issue. GitHub schickt dem Zuständigen dann eine E-Mail.

Aufrufe (zwei Schritte in zwei Jobs von snapshots.yml, weil nur der zweite in Issues schreiben darf):
  melde_ausfaelle.py pruefen   im Build-Job, vor dem Deploy: Was bekam in diesem Lauf keine frischen Daten?
                               Schreibt public/ausfaelle.json und die Ausgabe „ausfaelle“ des Schritts
  melde_ausfaelle.py melden    im Job „melden“: Issues anlegen, ergänzen, schließen

Nur Standardbibliothek. Die Arbeit steckt im Paket ausfall/ daneben, Übersicht in ausfall/__init__.py.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ausfall.ablauf import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
