# SPDX-License-Identifier: Apache-2.0
"""B6: Widerspruch, Stellungnahme, Rückzug und Berichtigung."""

import copy

import pytest

from lossledger import widerspruch as w
from lossledger.api import anwendung
from lossledger.sammler import Abgelehnt, Sammler

from . import bestand
from .conftest import HEUTE
from .test_sammler import _ruf

AUFGABE = "AB-EINKAUF-NACHBESTELL-01"
AGENT = bestand.AGENTEN[0]
DEP = bestand.pseudonym("bestand-salz-00000000", "Widerspruch")
GRUND = "Der Vorfall lag am Lieferanten, nicht am Agenten; Protokoll liegt beim Betreiber."


def _neu(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    s.exponiere(bestand.exposition(DEP, "2026-10", AGENT, AUFGABE, "K01", 20_000))
    m = bestand.meldung(1, DEP, AGENT, AUFGABE, "K01", "2026-10-05", "F02")
    s.melde(m)
    return s, m, "geheimnis-1"


def _in_zustand(tax, zustand):
    s, m, g = _neu(tax)
    mid = m["meldung_id"]
    if zustand == "bestritten":
        w.bestreiten(s, mid, "anbieter", GRUND)
    elif zustand == "korrigiert":
        w.korrigieren(s, mid, g, m)
    elif zustand == "zurueckgezogen":
        w.zurueckziehen(s, mid, g)
    return s, m, g


def _aktion(s, m, g, aktion):
    mid = m["meldung_id"]
    if aktion == "bestreiten":
        return w.bestreiten(s, mid, "anbieter", GRUND)
    if aktion == "stellungnahme":
        return w.stellungnahme(s, mid, g, "Der Lieferant bestätigt die richtige Menge nicht.")
    if aktion == "zurueckziehen":
        return w.zurueckziehen(s, mid, g)
    return w.korrigieren(s, mid, g, m)


# Erwartete Zustandstabelle, hier ausgeschrieben (nicht aus dem Modul gelesen).
TABELLE = {
    ("gemeldet", "bestreiten"): "bestritten",
    ("gemeldet", "stellungnahme"): "gemeldet",
    ("gemeldet", "zurueckziehen"): "zurueckgezogen",
    ("gemeldet", "korrigieren"): "korrigiert",
    ("bestritten", "bestreiten"): "bestritten",
    ("bestritten", "stellungnahme"): "bestritten",
    ("bestritten", "zurueckziehen"): "zurueckgezogen",
    ("bestritten", "korrigieren"): "korrigiert",
    ("korrigiert", "bestreiten"): "bestritten",
    ("korrigiert", "stellungnahme"): "korrigiert",
    ("korrigiert", "zurueckziehen"): "zurueckgezogen",
    ("korrigiert", "korrigieren"): "korrigiert",
    ("zurueckgezogen", "bestreiten"): None,
    ("zurueckgezogen", "stellungnahme"): None,
    ("zurueckgezogen", "zurueckziehen"): None,
    ("zurueckgezogen", "korrigieren"): None,
}


@pytest.mark.parametrize("von,aktion", sorted(TABELLE))
def test_zustandstabelle(von, aktion, tax):
    s, m, g = _in_zustand(tax, von)
    erwartet = TABELLE[(von, aktion)]
    if erwartet is None:
        with pytest.raises(Abgelehnt) as e:
            _aktion(s, m, g, aktion)
        assert e.value.status == 409
    else:
        assert _aktion(s, m, g, aktion)["status"] == erwartet
        assert s.meldung(m["meldung_id"])["status"] == erwartet


def test_bestrittene_zaehlt_weiter_und_ist_markiert(tax):
    s, m, _ = _neu(tax)
    w.bestreiten(s, m["meldung_id"], "anbieter", GRUND)
    r = s.oeffentliche_rate()
    assert r["vorfaelle"] == 1 and r["davon_bestritten"] == 1
    verlauf = s.meldung(m["meldung_id"])["verlauf"]
    assert verlauf[-1]["rolle"] == "anbieter" and verlauf[-1]["text"] == GRUND


def test_zurueckgezogene_faellt_heraus_spur_bleibt(tax):
    s, m, g = _neu(tax)
    w.zurueckziehen(s, m["meldung_id"], g, "Doppelt gemeldet, siehe andere Meldung.")
    assert s.oeffentliche_rate()["vorfaelle"] == 0
    d = s.meldung(m["meldung_id"])
    assert d["status"] == "zurueckgezogen" and d["dokument"] is None
    assert [e["art"] for e in d["verlauf"]] == ["eingang", "zurueckziehen"]
    assert w.fassungen(s, m["meldung_id"]) == []


def test_falsches_geheimnis(tax):
    s, m, _ = _neu(tax)
    for fn in (
        lambda: w.zurueckziehen(s, m["meldung_id"], "falsch"),
        lambda: w.korrigieren(s, m["meldung_id"], "falsch", m),
        lambda: w.stellungnahme(s, m["meldung_id"], None, GRUND),
    ):
        with pytest.raises(Abgelehnt) as e:
            fn()
        assert e.value.status == 403
    assert s.meldung(m["meldung_id"])["status"] == "gemeldet"


def test_geheimnis_wird_nie_gespeichert(tax):
    s, m, g = _neu(tax)
    w.stellungnahme(s, m["meldung_id"], g, "Ergänzung: die Menge stammte aus der Schnittstelle.")
    w.korrigieren(s, m["meldung_id"], g, m)
    assert g not in "\n".join(s.db.iterdump())


def test_berichtigung_ersetzt_und_behaelt_die_alte_fassung(tax):
    s, m, g = _neu(tax)
    assert s.oeffentliche_rate()["vorfaelle"] == 1
    neu = copy.deepcopy(m)
    neu["einordnung"].update(PA="PA01", SA=["SA11"], SB="SB01")
    erg = w.korrigieren(s, m["meldung_id"], g, neu)
    assert erg["fassung"] == 2
    r = s.oeffentliche_rate()
    assert r["vorfaelle"] == 0 and r["beinahe_vorfaelle"] == 1
    f = w.fassungen(s, m["meldung_id"])
    assert [x["dokument"]["einordnung"]["PA"] for x in f] == ["PA02", "PA01"]
    assert all("verwaltung" not in x["dokument"] for x in f)


@pytest.mark.parametrize("feld,wert", [
    ("meldung_id", "M-00000000000000ff"),
    ("deployer", bestand.pseudonym("bestand-salz-00000000", "Anderer")),
    ("verwaltung", "sha256:" + "0" * 64),
])
def test_berichtigung_darf_kennung_nicht_aendern(feld, wert, tax):
    s, m, g = _neu(tax)
    neu = copy.deepcopy(m)
    neu[feld] = wert
    with pytest.raises(Abgelehnt) as e:
        w.korrigieren(s, m["meldung_id"], g, neu)
    assert e.value.status == 400


def test_berichtigung_wird_geprueft(tax):
    s, m, g = _neu(tax)
    neu = copy.deepcopy(m)
    neu["zusammenfassung"] = "Rückfrage bei Herr Schneider ergab eine andere Menge."
    with pytest.raises(Abgelehnt) as e:
        w.korrigieren(s, m["meldung_id"], g, neu)
    assert any("personenbezogene" in f for f in e.value.fehler)


@pytest.mark.parametrize("rolle,text,teil", [
    ("anbieter", "kurz", "Zeichen"),
    ("anbieter", "x" * 1001, "Zeichen"),
    ("anbieter", "Bitte an max.muster@firma.de wenden, dort Klärung.", "personenbezogene"),
    ("richter", GRUND, "rolle"),
])
def test_widerspruch_wird_geprueft(rolle, text, teil, tax):
    s, m, _ = _neu(tax)
    with pytest.raises(Abgelehnt) as e:
        w.bestreiten(s, m["meldung_id"], rolle, text)
    assert any(teil in f for f in e.value.fehler)


def test_unbekannte_meldung(tax):
    s, _, _ = _neu(tax)
    with pytest.raises(Abgelehnt) as e:
        w.bestreiten(s, "M-00000000000000aa", "anbieter", GRUND)
    assert e.value.status == 404


def test_http_ablauf(tax):
    s, m, g = _neu(tax)
    app = anwendung(s)
    mid = m["meldung_id"]
    st, d = _ruf(app, "POST", f"/meldung/{mid}/widerspruch", {"rolle": "anbieter", "text": GRUND})
    assert (st, d["status"]) == (200, "bestritten")
    st, d = _ruf(app, "POST", f"/meldung/{mid}/stellungnahme",
                 {"geheimnis": g, "text": "Wir halten an der Meldung fest, Menge war falsch."})
    assert (st, d["status"]) == (200, "bestritten")
    st, d = _ruf(app, "POST", f"/meldung/{mid}/korrektur", {"geheimnis": g, "meldung": m})
    assert (st, d["status"]) == (200, "korrigiert")
    st, d = _ruf(app, "GET", f"/meldung/{mid}/fassungen")
    assert st == 200 and len(d["fassungen"]) == 2
    assert _ruf(app, "POST", f"/meldung/{mid}/rueckzug", {"geheimnis": "x"})[0] == 403
    st, d = _ruf(app, "POST", f"/meldung/{mid}/rueckzug", {"geheimnis": g})
    assert (st, d["status"]) == (200, "zurueckgezogen")
    st, _ = _ruf(app, "POST", f"/meldung/{mid}/widerspruch", {"rolle": "anbieter", "text": GRUND})
    assert st == 409
    assert _ruf(app, "POST", f"/meldung/{mid}/widerspruch", [1, 2])[0] == 400
