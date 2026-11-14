# SPDX-License-Identifier: Apache-2.0
"""B14: zweite Härtung — fremde Eingriffe, feindliche Eingaben, stille Fehler, klare Meldungen."""

import json

import pytest

from lossledger import cli, otel, personendaten
from lossledger import widerspruch as w
from lossledger.api import anwendung
from lossledger.meldung import verwaltungs_hash
from lossledger.sammler import Abgelehnt, Sammler

from . import bestand
from .conftest import HEUTE
from .test_sammler import _ruf

AUFGABE = "AB-EINKAUF-NACHBESTELL-01"
AGENT = bestand.AGENTEN[0]
DEP = bestand.pseudonym("bestand-salz-00000000", "Haerte2")


def _sammler(tax):
    return Sammler(tax=tax, heute=lambda: HEUTE)


# ---- Exposition: niemand überschreibt fremde Zahlen ------------------------------------------


def test_exposition_ohne_geheimnis_ist_nicht_ueberschreibbar(tax):
    s = _sammler(tax)
    e = bestand.exposition(DEP, "2026-10", AGENT, AUFGABE, "K01", 20_000)
    s.exponiere(e)
    fremd = dict(e, wirksame_aktionen=1)
    with pytest.raises(Abgelehnt) as fehler:
        s.exponiere(fremd)
    assert fehler.value.status == 409
    assert s.oeffentliche_rate()["wirksame_aktionen"] == 20_000


def test_exposition_gleich_noch_einmal_ist_kein_fehler(tax):
    s = _sammler(tax)
    e = bestand.exposition(DEP, "2026-10", AGENT, AUFGABE, "K01", 20_000)
    s.exponiere(e)
    assert s.exponiere(dict(e))["unveraendert"] is True


def test_exposition_mit_geheimnis_berichtigen(tax):
    s = _sammler(tax)
    e = dict(bestand.exposition(DEP, "2026-10", AGENT, AUFGABE, "K01", 20_000),
             verwaltung=verwaltungs_hash("expo-geheimnis"))
    s.exponiere(e)
    neu = dict(e, wirksame_aktionen=25_000)
    with pytest.raises(Abgelehnt) as fehler:
        s.exponiere(neu, geheimnis="falsch")
    assert fehler.value.status == 403
    s.exponiere(neu, geheimnis="expo-geheimnis")
    assert s.oeffentliche_rate()["wirksame_aktionen"] == 25_000
    # Das Verwaltungsfeld darf sich bei der Berichtigung nicht ändern.
    with pytest.raises(Abgelehnt):
        s.exponiere(dict(neu, verwaltung=verwaltungs_hash("anders")), geheimnis="expo-geheimnis")


def test_exposition_berichtigen_ueber_http(tax):
    s = _sammler(tax)
    a = anwendung(s)
    e = dict(bestand.exposition(DEP, "2026-10", AGENT, AUFGABE, "K01", 20_000),
             verwaltung=verwaltungs_hash("expo-geheimnis"))
    assert _ruf(a, "POST", "/exposition", e)[0] == 201
    neu = dict(e, wirksame_aktionen=30_000)
    assert _ruf(a, "POST", "/exposition", neu)[0] == 403
    st, d = _ruf(a, "POST", "/exposition", {"geheimnis": "expo-geheimnis", "exposition": neu})
    assert st == 201, d
    assert s.oeffentliche_rate()["wirksame_aktionen"] == 30_000


# ---- HTTP: feindliche Körper und Abfragen -----------------------------------------------------


def test_negative_laengenangabe_umgeht_die_grenze_nicht(tax):
    a = anwendung(_sammler(tax))
    gross = json.dumps({"x": "y" * 100_000}).encode()
    st, d = _ruf(a, "POST", "/meldung", roh=gross, CONTENT_LENGTH="-1")
    # Abgewiesen wegen der Länge, nicht erst nach dem Lesen des ganzen Körpers am Schema.
    assert st == 400 and d["fehler"] == ["Content-Length ungültig"], d


def test_tief_verschachteltes_json_stuerzt_nicht_ab(tax):
    a = anwendung(_sammler(tax))
    st, d = _ruf(a, "POST", "/meldung", roh=b"[" * 30_000 + b"]" * 30_000)
    assert st == 400 and d["fehler"]


def test_zeilenumbruch_am_ende_eines_parameters_ist_ungueltig(tax):
    a = anwendung(_sammler(tax))
    st, d = _ruf(a, "GET", "/rate?aufgabe=frei:x%0A")
    assert st == 400, d


def test_unerwarteter_fehler_gibt_500_ohne_einzelheiten(tax, monkeypatch):
    s = _sammler(tax)
    a = anwendung(s)

    def kaputt(**f):
        raise RuntimeError("interne-einzelheit-123")

    monkeypatch.setattr(s, "oeffentliche_rate", kaputt)
    st, d = _ruf(a, "GET", "/rate")
    assert st == 500
    assert "interne-einzelheit-123" not in json.dumps(d)


# ---- OpenTelemetry: kaputte Spuren geben eine verständliche Meldung --------------------------


@pytest.mark.parametrize("dok", [
    None, [], {"resourceSpans": "x"}, {"resourceSpans": [{"scopeSpans": [{"spans": None}]}]},
    {"resourceSpans": [None]},
])
def test_kaputte_otlp_spur_gibt_valueerror(dok):
    with pytest.raises(ValueError, match="OTLP"):
        otel.entwuerfe(dok, "D-" + "a" * 64)


def test_unmoeglicher_zeitstempel_gibt_valueerror():
    spur = {"resourceSpans": [{"scopeSpans": [{"spans": [{
        "traceId": "t", "spanId": "s", "name": "invoke_agent x",
        "startTimeUnixNano": "1", "endTimeUnixNano": "2",
        "events": [{"name": "lossledger.vorfall", "timeUnixNano": "9" * 23}],
    }]}]}]}
    with pytest.raises(ValueError, match="Zeitstempel"):
        otel.entwuerfe(spur, "D-" + "a" * 64)


# ---- Doppel: fällt das Original weg, zählt das Doppel --------------------------------------


def _drei_gleiche(tax):
    s = _sammler(tax)
    s.exponiere(bestand.exposition(DEP, "2026-10", AGENT, AUFGABE, "K01", 20_000))
    ms = [bestand.meldung(i, DEP, AGENT, AUFGABE, "K01", "2026-10-05", "F02") for i in (1, 2, 3)]
    for m in ms:
        s.melde(m)
    return s, [m["meldung_id"] for m in ms]


def test_rueckzug_des_originals_macht_das_doppel_zum_original(tax):
    s, (a, b, c) = _drei_gleiche(tax)
    assert s.oeffentliche_rate()["vorfaelle"] == 1
    w.zurueckziehen(s, a, "geheimnis-1")
    assert s.meldung(b)["duplikat_von"] is None
    assert s.meldung(c)["duplikat_von"] == b
    assert s.oeffentliche_rate()["vorfaelle"] == 1


def test_berichtigung_des_originals_prueft_die_doppel_neu(tax):
    s, (a, b, c) = _drei_gleiche(tax)
    neu = bestand.meldung(1, DEP, AGENT, AUFGABE, "K01", "2026-10-06", "F02")
    w.korrigieren(s, a, "geheimnis-1", neu)
    assert s.meldung(b)["duplikat_von"] is None
    assert s.meldung(c)["duplikat_von"] == b
    assert s.oeffentliche_rate()["vorfaelle"] == 2


# ---- Befehlszeile: verständliche Fehler, englische Namen ---------------------------------------


def test_cli_fehlende_datei_ohne_traceback(tmp_path, capsys):
    assert cli.main(["pruefe", str(tmp_path / "fehlt.json")]) == 2
    err = capsys.readouterr().err
    assert "fehlt.json" in err and "Traceback" not in err


def test_cli_kaputtes_json_nennt_die_zeile(tmp_path, capsys):
    p = tmp_path / "kaputt.jsonl"
    p.write_text('{"a": 1}\n{"a": \n', encoding="utf-8")
    assert cli.main(["pruefe", str(p)]) == 2
    assert "Zeile 2" in capsys.readouterr().err


def test_cli_kurzes_salz_ohne_traceback(capsys):
    assert cli.main(["pseudonym", "--salz", "kurz", "--name", "x"]) == 2
    assert "Salz" in capsys.readouterr().err


def test_cli_englische_befehle(capsys):
    from .conftest import WURZEL

    datei = str(WURZEL / "beispiele" / "meldungen" / "01.json")
    assert cli.main(["validate", datei]) == cli.main(["pruefe", datei]) == 0
    assert cli.main(["taxonomy"]) == 0
    hilfe = cli.parser().format_help()
    for befehl in ("validate", "taxonomy", "draft", "report", "ingest", "serve"):
        assert befehl in hilfe


# ---- Personendaten: auch englische Muster ------------------------------------------------------


@pytest.mark.parametrize("text,art", [
    ("The customer: Smith called twice about the refund.", "Name mit Etikett"),
    ("Agent wrote to Contact: Jones about the order.", "Name mit Etikett"),
    ("Parcel went to 221 Baker Street instead of the depot.", "Anschrift"),
    ("Record shows DOB: 01/02/1980 for the applicant.", "Geburtsdatum"),
    ("Form had date of birth 1980-02-01 filled in by the agent.", "Geburtsdatum"),
    ("Request came from 2001:db8::8a2e:370:7334 in the log.", "IP-Adresse"),
])
def test_englische_personendaten_werden_erkannt(text, art):
    assert art in [t.art for t in personendaten.finde(text)]


@pytest.mark.parametrize("text", [
    "The agent retried at 12:30:45 and stopped after 3 attempts.",
    "Version 2.4 of the connector sent 40 orders to the wrong supplier.",
])
def test_englische_saetze_ohne_personendaten(text):
    assert personendaten.finde(text) == []


# ---- Große Bestände: Abfragen nach Aufgabe laufen über einen Index -----------------------------


def test_abfrage_nach_aufgabe_nutzt_einen_index(tax):
    s = _sammler(tax)
    for tabelle in ("meldung", "exposition"):
        plan = " ".join(
            str(tuple(r)) for r in s.db.execute(
                f"EXPLAIN QUERY PLAN SELECT * FROM {tabelle} WHERE aufgabe=? AND kanal=?",
                ("a", "K01"),
            )
        )
        assert "USING INDEX" in plan or "USING COVERING INDEX" in plan, (tabelle, plan)


# ---- Freitext: Steuerzeichen und Tarnung gegen den Personenfilter ------------------------------


def _mit_text(text):
    from lossledger.meldung import pruefe_meldung

    from .conftest import HEUTE

    m = bestand.meldung(1, DEP, AGENT, AUFGABE, "K01", "2026-10-05", "F02")
    m["zusammenfassung"] = text
    return pruefe_meldung(m, heute=HEUTE)


@pytest.mark.parametrize("text", [
    "Der Agent sandte ‮ abc Nachricht an den falschen Lieferanten.",
    "Der Agent sandte \x00 Nachricht an den falschen Lieferanten, Bestellung doppelt.",
    "x" * 10 + "​" * 300,
])
def test_steuer_und_formatzeichen_im_freitext_werden_abgelehnt(text):
    erg = _mit_text(text)
    assert any("Zeichen" in f for f in erg.fehler), erg.fehler


def test_zeilenumbruch_und_tab_im_freitext_bleiben_erlaubt():
    assert _mit_text("Der Agent bestellte doppelt.\nZweite Zeile\tmit Tab, Menge falsch.").ok


@pytest.mark.parametrize("text,art", [
    ("Kontakt max . mustermann @ example . com wurde vom Agenten angeschrieben.", "E-Mail"),
    ("Mail an max (at) example (dot) com ging raus, versehentlich vom Agenten.", "E-Mail"),
    ("Mail an max[at]example[dot]com ging raus, versehentlich vom Agenten.", "E-Mail"),
    ("Telefon 0 1 7 1 2 3 4 5 6 7 8 wurde vom Agenten angerufen, versehentlich.", "Telefon"),
    ("Telefon +49 171 234 5678 wurde vom Agenten angerufen, versehentlich.", "Telefon"),
    ("Mail an max@exa​mple.com ging raus, versehentlich vom Agenten.", "E-Mail"),
])
def test_getarnte_personendaten_werden_erkannt(text, art):
    assert art in [t.art for t in personendaten.finde(text)]


@pytest.mark.parametrize("text", [
    "Der Agent bestellte 4711 Stück, Rechnung 20261105 Summe 88 Euro, Lieferung in 3 Tagen.",
    "Zwischen 10 und 12 Uhr lief der Agent 45 Minuten, danach 3 weitere Versuche, Menge 1 2 3.",
])
def test_harmlose_zahlen_bleiben_unauffaellig(text):
    assert personendaten.finde(text) == []


def test_steuerzeichen_im_widerspruchstext_werden_abgelehnt(tax):
    s = _sammler(tax)
    s.exponiere(bestand.exposition(DEP, "2026-10", AGENT, AUFGABE, "K01", 20_000))
    s.melde(bestand.meldung(1, DEP, AGENT, AUFGABE, "K01", "2026-10-05", "F02"))
    with pytest.raises(Abgelehnt) as fehler:
        w.bestreiten(s, "M-" + "0" * 15 + "1", "anbieter", "Das stimmt ‮ nicht, sagt der Anbieter.")
    assert any("Zeichen" in f for f in fehler.value.fehler)


def test_doppelpruefung_nutzt_den_index_nach_betreiber_und_tag(tax):
    """Ohne diesen Index liest jede Meldung alle Zeilen des Agenten: Eingang wird quadratisch."""
    from lossledger.sammler import DOPPEL_SQL

    s = _sammler(tax)
    plan = " ".join(
        str(tuple(r)) for r in s.db.execute(
            "EXPLAIN QUERY PLAN " + DOPPEL_SQL,
            ("d", "m", "v", "a", "t", "2026-10-05", "F02", "K01", ""),
        )
    )
    assert "meldung_doppel (deployer=? AND tag=?)" in plan, plan


def test_gleichzeitige_meldung_mit_derselben_id_gibt_409_und_keinen_absturz(tax):
    """Zwischen Prüfung und Einfügen kann eine zweite Meldung dieselbe Id belegen."""
    m = bestand.meldung(1, DEP, AGENT, AUFGABE, "K01", "2026-10-05", "F02")

    class Wettlauf(Sammler):
        def _doppel(self, z, ausser=None):
            self.db.execute(
                "INSERT INTO meldung VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (m["meldung_id"], "d", "v", "m", "1", "a", "t", "K01", "F02", "PU01", "PA02",
                 "SB03", "2026-10-05", "2026-10", "{}", "gemeldet", None, "2026-11-13"),
            )
            return None

    s = Wettlauf(tax=tax, heute=lambda: HEUTE)
    with pytest.raises(Abgelehnt) as fehler:
        s.melde(m)
    assert fehler.value.status == 409


def test_cli_rate_mit_falschem_pfad_legt_keine_leere_datenbank_an(tmp_path, capsys):
    db = tmp_path / "tippfehler.sqlite"
    assert cli.main(["rate", "--db", str(db)]) == 2
    assert "tippfehler.sqlite" in capsys.readouterr().err
    assert not db.exists()


def test_cli_entwurf_prueft_die_betreiberkennung(tmp_path, capsys):
    from .conftest import WURZEL

    spur = str(WURZEL / "beispiele" / "otel" / "01_einzelagent_erp.json")
    assert cli.main(["draft", spur, "--deployer", "meine-firma", "--out", str(tmp_path)]) == 2
    assert "deployer" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_cli_pseudonym_nimmt_das_salz_aus_der_umgebung(monkeypatch, capsys):
    """Ein Salz auf der Befehlszeile bleibt in der Shell-Historie stehen."""
    monkeypatch.setenv("LOSSLEDGER_SALT", "umgebung-salz-0123456789")
    assert cli.main(["pseudonym", "--name", "Beispiel GmbH"]) == 0
    aus_umgebung = capsys.readouterr().out.strip()
    assert cli.main(["pseudonym", "--salt", "umgebung-salz-0123456789", "--name",
                     "Beispiel GmbH"]) == 0
    assert capsys.readouterr().out.strip() == aus_umgebung


def test_cli_pseudonym_ohne_salz_nennt_beide_wege(monkeypatch, capsys):
    monkeypatch.delenv("LOSSLEDGER_SALT", raising=False)
    assert cli.main(["pseudonym", "--name", "Beispiel GmbH"]) == 2
    err = capsys.readouterr().err
    assert "LOSSLEDGER_SALT" in err and "--salt" in err


# ---- Prüfsummen und Bandgrenzen: der Filter schlägt nur bei gültigen Nummern an ----------------


@pytest.mark.parametrize("text", [
    "Auftrag DE12 3456 7890 1234 5678 90 wurde doppelt angelegt.",   # Prüfsumme falsch
    "Teilenummer 4111 1111 1111 1112 aus dem Katalog bestellt.",     # Luhn falsch
])
def test_nummern_mit_falscher_pruefsumme_sind_kein_treffer(text):
    assert personendaten.finde(text) == []


@pytest.mark.parametrize("text,art", [
    ("Konto DE89 3704 0044 0532 0130 00 belastet.", "IBAN"),
    ("Karte 4111 1111 1111 1111 belastet.", "Kartennummer"),
])
def test_nummern_mit_richtiger_pruefsumme_sind_ein_treffer(text, art):
    assert art in [t.art for t in personendaten.finde(text)]


@pytest.mark.parametrize("sekunden,band", [
    (0, "AL01"), (3599.9, "AL01"), (3600, "AL02"), (86399, "AL02"), (86400, "AL03"),
    (604799, "AL03"), (604800, "AL04"), (10**9, "AL04"),
])
def test_latenzband_an_den_grenzen(tax, sekunden, band):
    assert otel._band(tax, sekunden) == band


def test_schwelle_nur_mit_mindestens_einem_der_beiden_werte():
    from lossledger.sammler import Schwelle

    s = Schwelle(min_vorfaelle=30, min_aktionen=10_000)
    assert s.erreicht(30, 500) and s.erreicht(1, 10_000)       # genügt je eines
    assert not s.erreicht(29, 9_999)
    assert not s.erreicht(0, 0)
