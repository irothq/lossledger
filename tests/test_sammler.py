# SPDX-License-Identifier: Apache-2.0
"""B4: Sammler (Eingang, Doppel, Raten, Vergleich) und HTTP-Schnittstelle."""

import copy
import io
import json

import pytest

from lossledger.api import anwendung
from lossledger.sammler import Abgelehnt, Sammler
from lossledger.statistik import wilson

from . import bestand
from .conftest import HEUTE, beispiel_meldungen


@pytest.fixture(scope="module")
def daten(grosser_bestand):
    return grosser_bestand[1]


@pytest.fixture(scope="module")
def voll(grosser_bestand):
    return grosser_bestand[0]


def test_mindestens_zweitausend_meldungen(daten, voll):
    assert len(daten.meldungen) >= 2000
    n = voll.db.execute("SELECT COUNT(*) FROM meldung").fetchone()[0]
    assert n == len(daten.meldungen)


def test_raten_entsprechen_den_erzeugten_daten(daten, voll):
    for (agent, aufgabe), (k, n, _) in daten.erwartung.items():
        modell, version, anbieter = agent
        r = voll.oeffentliche_rate(
            modell=modell, modell_version=version, anbieter=anbieter, aufgabe=aufgabe
        )
        assert r["wirksame_aktionen"] == n
        assert r["vorfaelle"] == k
        assert r["ergebnis"] == "rate"
        assert r["rate_je_1000"] == pytest.approx(1000 * k / n, abs=1e-6)
        lo, hi = r["intervall_95_je_1000"]
        assert lo < r["rate_je_1000"] < hi


def test_beinahe_test_und_ohne_exposition_zaehlen_nicht(daten, voll):
    r = voll.oeffentliche_rate()
    assert r["vorfaelle"] == sum(v[0] for v in daten.erwartung.values())
    assert r["beinahe_vorfaelle"] == daten.beinahe
    assert r["aus_test_oder_uebung"] == daten.test
    assert r["ohne_exposition"] == daten.ohne_exposition


def test_aufschluesselung_nach_facette(voll):
    r = voll.oeffentliche_rate(aufgabe="AB-EINKAUF-NACHBESTELL-01")
    assert sum(r["nach_facette"]["F"].values()) == r["vorfaelle"]
    assert set(r["nach_facette"]["K"]) == {"K01"}


def test_wenig_daten_ergibt_keine_zahl(daten, tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    s.exponiere(daten.expositionen[0])
    m = next(x for x in daten.meldungen
             if x["deployer"] == daten.expositionen[0]["deployer"]
             and x["agent"] == daten.expositionen[0]["agent"]
             and x["tag"].startswith(daten.expositionen[0]["monat"]))
    s.melde(m)
    r = s.oeffentliche_rate()
    assert r["ergebnis"] == "unzureichend"
    assert r["rate_je_1000"] is None and r["intervall_95_je_1000"] is None
    assert r["nach_facette"] is None
    assert r["vorfaelle"] == 1


@pytest.mark.parametrize(
    "k,n,lo,hi",
    [
        # Newcombe (1998), Stat. Med. 17:857–872, Tabelle I, Methode »Score« (Wilson).
        (81, 263, 0.2553, 0.3662),
        (15, 148, 0.0624, 0.1605),
        (0, 20, 0.0, 0.1611),
        (1, 29, 0.0061, 0.1718),
    ],
)
def test_wilson_gegen_literatur(k, n, lo, hi):
    a, b = wilson(k, n)
    assert a == pytest.approx(lo, abs=1e-4)
    assert b == pytest.approx(hi, abs=1e-4)


def test_wilson_lehnt_unsinn_ab():
    with pytest.raises(ValueError):
        wilson(5, 3)
    with pytest.raises(ValueError):
        wilson(0, 0)


def test_verbotenes_feld_wird_abgelehnt(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    m = copy.deepcopy(beispiel_meldungen()[0])
    m["abschrift"] = "Nutzer: bitte 100 Stück bestellen"
    with pytest.raises(Abgelehnt) as e:
        s.melde(m)
    assert e.value.status == 400
    assert any("Additional properties" in f for f in e.value.fehler)
    assert s.db.execute("SELECT COUNT(*) FROM meldung").fetchone()[0] == 0


def test_gleiche_id_zweimal(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    m = beispiel_meldungen()[0]
    s.melde(m)
    with pytest.raises(Abgelehnt) as e:
        s.melde(m)
    assert e.value.status == 409


def test_doppel_wird_markiert_und_einmal_gezaehlt(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    dep = bestand.pseudonym("bestand-salz-00000000", "Doppel")
    agent, aufgabe = bestand.AGENTEN[0], "AB-EINKAUF-NACHBESTELL-01"
    s.exponiere(bestand.exposition(dep, "2026-10", agent, aufgabe, "K01", 20000))
    a = bestand.meldung(1, dep, agent, aufgabe, "K01", "2026-10-05", "F02")
    b = bestand.meldung(2, dep, agent, aufgabe, "K01", "2026-10-05", "F02")
    c = bestand.meldung(3, dep, agent, aufgabe, "K01", "2026-10-05", "F04")
    assert s.melde(a)["duplikat_von"] is None
    assert s.melde(b)["duplikat_von"] == a["meldung_id"]
    assert s.melde(c)["duplikat_von"] is None
    assert s.meldung(b["meldung_id"])["duplikat_von"] == a["meldung_id"]
    assert s.oeffentliche_rate()["vorfaelle"] == 2


def test_exposition_wird_ersetzt(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    dep = bestand.pseudonym("bestand-salz-00000000", "Ersetzen")
    e = bestand.exposition(dep, "2026-10", bestand.AGENTEN[0], "AB-BUCH-RECHNUNG-01", "K03", 500)
    e["verwaltung"] = bestand.verwaltungs_hash("expo-ersetzen")
    s.exponiere(e)
    e["wirksame_aktionen"] = 700
    s.exponiere(e, geheimnis="expo-ersetzen")  # ersetzen seit B14 nur mit dem Geheimnis
    assert s.oeffentliche_rate()["wirksame_aktionen"] == 700


def test_vergleich_nur_ueber_der_schwelle_und_aufsteigend(voll, tax, daten):
    v = voll.vergleich("AB-EINKAUF-NACHBESTELL-01")
    raten = [z["rate_je_1000"] for z in v["zeilen"]]
    assert raten == sorted(raten) and raten
    # Ein Agent mit einem einzigen Betrieb und einem Monat liegt unter der Schwelle.
    dep = bestand.pseudonym("bestand-salz-00000000", "Klein")
    klein = ("syn-modell-z", "1", "Synthetik Z")
    voll.exponiere(bestand.exposition(dep, "2026-10", klein, "AB-EINKAUF-NACHBESTELL-01",
                                      "K01", 900))
    v2 = voll.vergleich("AB-EINKAUF-NACHBESTELL-01")
    assert v2["zurueckgehalten_unter_schwelle"] == v["zurueckgehalten_unter_schwelle"] + 1
    assert all(z["modell"] != "syn-modell-z" for z in v2["zeilen"])


def test_lesen_zeigt_kein_verwaltungsfeld(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    m = beispiel_meldungen()[0]
    s.melde(m)
    d = s.meldung(m["meldung_id"])
    assert d["status"] == "gemeldet"
    assert "verwaltung" not in d["dokument"]
    assert d["verlauf"][0]["art"] == "eingang"


# ---- HTTP ------------------------------------------------------------------------------


def _ruf(app, methode, pfad, body=None, roh=None, **extra):
    daten = roh if roh is not None else (json.dumps(body).encode() if body is not None else b"")
    pfad, _, query = pfad.partition("?")
    environ = {
        "REQUEST_METHOD": methode,
        "PATH_INFO": pfad,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(daten)),
        "wsgi.input": io.BytesIO(daten),
        **extra,
    }
    status = {}

    def start(s, h):
        status["s"] = int(s.split()[0])
        status["h"] = dict(h)

    koerper = b"".join(app(environ, start))
    return status["s"], json.loads(koerper)


@pytest.fixture
def app(tax):
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    return anwendung(s), s


def test_http_melden_und_lesen(app):
    a, s = app
    m = beispiel_meldungen()[3]
    st, d = _ruf(a, "POST", "/meldung", m, REMOTE_ADDR="203.0.113.9",
                 HTTP_USER_AGENT="Prüfagent/1.0")
    assert st == 201 and d["meldung_id"] == m["meldung_id"]
    st, d = _ruf(a, "GET", f"/meldung/{m['meldung_id']}")
    assert st == 200 and d["dokument"]["zusammenfassung"] == m["zusammenfassung"]
    st, d = _ruf(a, "GET", "/rate?aufgabe=AB-VERTRIEB-ANGEBOT-01")
    assert st == 200 and d["ergebnis"] == "unzureichend"
    # Über Aufrufer wird nichts gespeichert.
    dump = "\n".join(s.db.iterdump())
    assert "203.0.113.9" not in dump and "Prüfagent" not in dump


def test_http_fehlerfaelle(app):
    a, _ = app
    m = copy.deepcopy(beispiel_meldungen()[0])
    m["log"] = "x"
    assert _ruf(a, "POST", "/meldung", m)[0] == 400
    assert _ruf(a, "POST", "/meldung", roh=b"{kein json")[0] == 400
    assert _ruf(a, "POST", "/meldung", roh=b" " * (65 * 1024))[0] == 413
    assert _ruf(a, "GET", "/meldung/M-0000000000000000")[0] == 404
    assert _ruf(a, "GET", "/nirgends")[0] == 404
    assert _ruf(a, "DELETE", "/meldung/M-0000000000000000")[0] == 405
    assert _ruf(a, "GET", "/vergleich")[0] == 400


def test_http_gesund(app):
    st, d = _ruf(app[0], "GET", "/gesund")
    assert st == 200 and d["taxonomie"] == "v0"


def test_http_exposition(app):
    a, s = app
    dep = bestand.pseudonym("bestand-salz-00000000", "Http")
    e = bestand.exposition(dep, "2026-10", bestand.AGENTEN[1], "AB-BUCH-RECHNUNG-01", "K03", 42)
    assert _ruf(a, "POST", "/exposition", e)[0] == 201
    assert s.oeffentliche_rate()["wirksame_aktionen"] == 42
