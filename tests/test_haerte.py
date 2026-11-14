# SPDX-License-Identifier: Apache-2.0
"""B11: Härtung von Schnittstelle und Eingang."""

import copy

import pytest

from lossledger import widerspruch as w
from lossledger.api import Drossel, anwendung
from lossledger.meldung import pruefe
from lossledger.sammler import Abgelehnt, Sammler

from . import bestand
from .conftest import HEUTE, beispiel_exposition, beispiel_meldungen
from .test_sammler import _ruf

GRUND = "Der Vorfall lag am Lieferanten, nicht am Agenten; Protokoll liegt beim Betreiber."


@pytest.fixture
def app(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    return anwendung(s, post_je_minute=5), s


@pytest.mark.parametrize("abfrage,teil", [
    ("kanal=K1", "kanal: ungültige Form"),
    ("aufgabe=Bestellung", "aufgabe: ungültige Form"),
    ("aufgabe=AB-EINKAUF-NACHBESTELL-01&ordnung=desc", "unbekannter Parameter: ordnung"),
    ("modell=" + "x" * 101, "modell: ungültige Form"),
    ("kanal=K01&kanal=K02", "Parameter doppelt: kanal"),
    ("kanal=", "kanal: ungültige Form"),
])
def test_abfrage_wird_geprueft(app, abfrage, teil):
    st, d = _ruf(app[0], "GET", f"/rate?{abfrage}")
    assert st == 400 and any(teil in f for f in d["fehler"]), d


def test_gueltige_abfrage_geht_durch(app):
    st, _ = _ruf(app[0], "GET", "/rate?aufgabe=AB-EINKAUF-NACHBESTELL-01&kanal=K01")
    assert st == 200


def test_schreiben_wird_gedrosselt(app):
    a, s = app
    for e in beispiel_exposition()[:5]:
        assert _ruf(a, "POST", "/exposition", e)[0] == 201
    st, d = _ruf(a, "POST", "/exposition", beispiel_exposition()[5])
    assert st == 429
    assert _ruf(a, "GET", "/gesund")[0] == 200  # Lesen bleibt frei


def test_drossel_gibt_nach_einer_minute_frei():
    t = [0.0]
    d = Drossel(2, uhr=lambda: t[0])
    assert d.erlaubt() and d.erlaubt() and not d.erlaubt()
    t[0] = 59.9
    assert not d.erlaubt()
    t[0] = 60.0
    assert d.erlaubt()


def test_hoechstzahl_widersprueche(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    m = beispiel_meldungen()[0]
    s.melde(m)
    for _ in range(w.MAX_WIDERSPRUECHE):
        w.bestreiten(s, m["meldung_id"], "sonstige", GRUND)
    with pytest.raises(Abgelehnt) as e:
        w.bestreiten(s, m["meldung_id"], "sonstige", GRUND)
    assert e.value.status == 429
    assert s.oeffentliche_rate()["davon_bestritten"] in (0, 1)  # zählt weiter, einmal


def test_ueberlange_listen_und_zu_grosse_zahlen(tax):
    m = copy.deepcopy(beispiel_meldungen()[0])
    m["einordnung"]["SA"] = ["SA03"] * 21
    # oneOf meldet »not valid under any of the given schemas« am Ort der Liste.
    assert any(f.startswith("einordnung/SA:") for f in pruefe(m, tax, HEUTE).fehler)
    m["einordnung"]["SA"] = ["SA03"] * 20
    assert not any(f.startswith("einordnung/SA:") for f in pruefe(m, tax, HEUTE).fehler)
    e = copy.deepcopy(beispiel_exposition()[0])
    e["wirksame_aktionen"] = 10**13
    assert any("maximum" in f for f in pruefe(e, tax, HEUTE).fehler)


def test_datei_datenbank_im_wal_modus(tmp_path, tax):
    s = Sammler(tmp_path / "s.sqlite", tax=tax, heute=lambda: HEUTE)
    assert s.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    dep = bestand.pseudonym("bestand-salz-00000000", "Wal")
    s.exponiere(bestand.exposition(dep, "2026-10", bestand.AGENTEN[0], "AB-BUCH-RECHNUNG-01",
                                   "K03", 10))
    zweiter = Sammler(tmp_path / "s.sqlite", tax=tax, heute=lambda: HEUTE)
    assert zweiter.oeffentliche_rate()["wirksame_aktionen"] == 10
