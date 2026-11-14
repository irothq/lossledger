# SPDX-License-Identifier: Apache-2.0
"""B12: erzeugte Übersicht ist aktuell; Spezifikation nennt, was der Code tut."""

import subprocess
import sys

from lossledger import api, risikoklasse, widerspruch
from lossledger.sammler import Schwelle

from .conftest import WURZEL


def test_taxonomie_uebersicht_ist_aktuell(tmp_path):
    ziel = tmp_path / "T.md"
    subprocess.run([sys.executable, str(WURZEL / "werkzeug" / "doku_erzeugen.py"), str(ziel)],
                   check=True)
    assert ziel.read_text(encoding="utf-8") == (WURZEL / "docs" / "TAXONOMIE.md").read_text(
        encoding="utf-8"
    )


def test_spec_nennt_die_vorlaeufigen_werte_des_codes():
    """Ändert jemand eine Zahl im Code, muss die Spezifikation mitziehen."""
    spec = (WURZEL / "docs" / "SPEC.md").read_text(encoding="utf-8")
    s = Schwelle()
    assert f"{s.min_vorfaelle} Vorfälle oder {s.min_aktionen:,} Aktionen".replace(",", " ") in spec
    grenzen = " / ".join(f"{g:g}".replace(".", ",") for g in risikoklasse.GRENZEN_JE_1000)
    assert grenzen in spec
    assert f"vorläufig {api.POST_JE_MINUTE} schreibende Aufrufe" in spec
    assert f"Höchstens {widerspruch.MAX_WIDERSPRUECHE} Widersprüche" in spec
    assert f"{api.MAX_KOERPER // 1024} KiB" in spec
