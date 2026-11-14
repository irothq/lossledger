# SPDX-License-Identifier: Apache-2.0
"""B5: Risikoklasse je (Aufgabe, Kanal) und Intervall je Agent."""

import zlib

import pytest

from lossledger.api import anwendung
from lossledger.risikoklasse import klasse
from lossledger.sammler import Sammler

from . import bestand
from .conftest import HEUTE
from .test_sammler import _ruf

AUFGABE = "AB-EINKAUF-NACHBESTELL-01"
AGENT = bestand.AGENTEN[0]
# Dokumentierte, vorläufige Grenzen (docs/SPEC.md); hier bewusst abgeschrieben, nicht importiert.
GRENZEN = (0.01, 0.1, 1.0, 10.0)


def erwartete_klasse(k, n):
    r = 1000 * k / n
    return 1 + sum(r >= g for g in GRENZEN)


def kleiner_bestand(tax, n, baender, agent=AGENT, dep_name="Klasse", sammler=None):
    s = sammler or Sammler(tax=tax, heute=lambda: HEUTE)
    dep = bestand.pseudonym("bestand-salz-00000000", dep_name)
    if n:
        s.exponiere(bestand.exposition(dep, "2026-10", agent, AUFGABE, "K01", n))
    start = s.db.execute("SELECT COUNT(*) FROM meldung").fetchone()[0]
    for j, band in enumerate(baender):
        i = start + j  # laufend über alle Aufrufe, damit kein Doppel entsteht
        nr = i + 1 + zlib.crc32(dep_name.encode()) % 10**6 * 1000
        tag = f"2026-10-{i % 28 + 1:02d}"
        fehler = bestand.FEHLER[i // 28]
        s.melde(bestand.meldung(nr, dep, agent, AUFGABE, "K01", tag, fehler, band))
    return s


def test_ohne_exposition_unzureichend(tax):
    s = kleiner_bestand(tax, 0, ["SB04"] * 3)
    r = klasse(s, AUFGABE, "K01")
    assert r["ergebnis"] == "unzureichend" and r["klasse"] is None


def test_knapp_unter_und_auf_der_schwelle(tax):
    unter = klasse(kleiner_bestand(tax, 9_999, ["SB04"] * 5), AUFGABE, "K01")
    assert unter["ergebnis"] == "unzureichend" and unter["rate_je_1000"] is None
    auf = klasse(kleiner_bestand(tax, 10_000, ["SB04"] * 5), AUFGABE, "K01")
    assert auf["ergebnis"] == "klasse"
    assert auf["klasse"] == erwartete_klasse(5, 10_000)


def test_schwelle_ueber_die_zahl_der_vorfaelle(tax):
    r = klasse(kleiner_bestand(tax, 5_000, ["SB05"] * 30), AUFGABE)
    assert r["ergebnis"] == "klasse" and r["klasse"] == erwartete_klasse(30, 5_000)
    r = klasse(kleiner_bestand(tax, 5_000, ["SB05"] * 29), AUFGABE)
    assert r["ergebnis"] == "unzureichend"


def test_ein_schwerer_vorfall_mehr_hebt_die_klasse(tax):
    s = kleiner_bestand(tax, 10_000, ["SB04"] * 9)
    vorher = klasse(s, AUFGABE, "K01")
    kleiner_bestand(tax, 0, ["SB06"], dep_name="Klasse", sammler=s)
    nachher = klasse(s, AUFGABE, "K01")
    assert vorher["klasse"] == erwartete_klasse(9, 10_000)
    assert nachher["klasse"] == erwartete_klasse(10, 10_000)
    assert nachher["klasse"] == vorher["klasse"] + 1


def test_nur_ab_tausend_euro_zaehlt(tax):
    s = kleiner_bestand(tax, 20_000, ["SB04", "SB03", "SB02", "SB00", "SB05", "SB06"])
    r = klasse(s, AUFGABE, "K01")
    assert r["schwere_vorfaelle"] == 3
    assert r["betrag_unbekannt"] == 1


def test_agent_mit_zu_wenig_daten_bekommt_klasse_der_aufgabe(tax):
    s = kleiner_bestand(tax, 50_000, ["SB04"] * 10)
    klein = ("syn-modell-z", "1", "Synthetik Z")
    kleiner_bestand(tax, 300, ["SB04"], agent=klein, dep_name="Z", sammler=s)
    r = klasse(s, AUFGABE, "K01", *klein)
    assert r["grundlage"] == "aufgabe" and r["agent_unzureichend"] is True
    assert r["klasse"] == erwartete_klasse(11, 50_300)
    eigen = klasse(s, AUFGABE, "K01", *AGENT)
    assert eigen["grundlage"] == "agent"
    assert eigen["klasse"] == erwartete_klasse(10, 50_000)


@pytest.fixture(scope="module")
def voll(grosser_bestand):
    return grosser_bestand


def test_klasse_im_grossen_bestand(voll):
    s, daten = voll
    for aufgabe in bestand.AUFGABEN:
        werte = [v for (a, auf), v in daten.erwartung.items() if auf == aufgabe]
        k, n = sum(v[2] for v in werte), sum(v[1] for v in werte)
        r = klasse(s, aufgabe)
        assert (r["schwere_vorfaelle"], r["wirksame_aktionen"]) == (k, n)
        assert r["klasse"] == erwartete_klasse(k, n)
        lo, hi = r["intervall_95_je_1000"]
        assert lo <= r["rate_je_1000"] <= hi


def test_http_klasse(voll):
    s, _ = voll
    app = anwendung(s)
    st, d = _ruf(app, "GET", f"/klasse?aufgabe={AUFGABE}")
    assert st == 200 and d["ergebnis"] == "klasse" and d["grundlage"] == "aufgabe"
    assert _ruf(app, "GET", "/klasse")[0] == 400
