# SPDX-License-Identifier: Apache-2.0
import datetime as dt
import json
from pathlib import Path

import pytest

from lossledger.taxonomie import lade

WURZEL = Path(__file__).resolve().parents[1]
BEISPIELE = WURZEL / "beispiele"
# Fester Stichtag, damit »Zukunft« nicht vom Tag des Laufs abhängt.
HEUTE = dt.date(2026, 11, 6)


@pytest.fixture(scope="session")
def tax():
    return lade()


@pytest.fixture(scope="session")
def _grosser_bestand(tax):
    """Der erfundene Bestand (über 2 000 Meldungen), einmal eingelesen."""
    from lossledger.sammler import Sammler

    from . import bestand

    daten = bestand.erzeuge()
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    for e in daten.expositionen:
        s.exponiere(e)
    for m in daten.meldungen:
        s.melde(m)
    return s, daten


@pytest.fixture(scope="module")
def grosser_bestand(_grosser_bestand, tax):
    """Eigene Kopie je Modul, damit Änderungen eines Moduls kein anderes berühren."""
    from lossledger.sammler import Sammler

    quelle, daten = _grosser_bestand
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    quelle.db.backup(s.db)
    return s, daten


def beispiel_meldungen() -> list[dict]:
    return [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((BEISPIELE / "meldungen").glob("*.json"))
    ]


def beispiel_exposition() -> list[dict]:
    zeilen = (BEISPIELE / "exposition.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(z) for z in zeilen if z.strip()]
