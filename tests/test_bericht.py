# SPDX-License-Identifier: Apache-2.0
"""B7: Berichte für Versicherer und Entwurf Art. 73; Befehlszeile."""

import copy
import json
import os
import stat

import pytest
import yaml

from lossledger import bericht
from lossledger.cli import main
from lossledger.meldung import verwaltungs_hash

from .conftest import BEISPIELE, WURZEL, beispiel_meldungen

MELDUNGEN = beispiel_meldungen()
RAHMEN73 = yaml.safe_load((WURZEL / "taxonomie/v0/rahmen/art73.yaml").read_text(encoding="utf-8"))


def _alle_texte(m, tax):
    for b in (bericht.versicherer(m, tax), bericht.art73_entwurf(m, tax)):
        yield bericht.als_markdown(b)
        yield bericht.als_html(b)


@pytest.mark.parametrize("m", MELDUNGEN, ids=[m["meldung_id"] for m in MELDUNGEN])
def test_alle_beispiele_ergeben_berichte_ohne_marke_und_ohne_kennungen(m, tax):
    for text in _alle_texte(m, tax):
        assert m["meldung_id"] in text
        assert "irot" not in text.lower()
        assert "lossledger" not in text.lower()
        assert m["verwaltung"] not in text and m["verwaltung"][7:] not in text
        assert m["deployer"] not in text


def test_jedes_feld_der_vorlage_ist_gefuellt_oder_offen(tax):
    felder = [e for e in RAHMEN73["eintraege"] if e["art"] == "feld"]
    for m in MELDUNGEN:
        b = bericht.art73_entwurf(m, tax)
        zeilen = {k: v for _, fs in b.abschnitte for k, v in fs}
        for f in felder:
            schluessel = f"{f['code']} {f['name']}"
            assert schluessel in zeilen, schluessel
            assert zeilen[schluessel].strip(), schluessel


def test_schwerwiegender_vorfall_bekommt_die_klasse_aus_der_abbildung(tax):
    m = next(x for x in MELDUNGEN if x["einordnung"]["RA"] == "RA01")
    b = bericht.art73_entwurf(m, tax)
    zeilen = {k: v for _, fs in b.abschnitte for k, v in fs}
    klasse = zeilen["1.2g Classification of serious incident"]
    # Genau die eine Option der Vorlage; der Wortlaut von Art. 3 Nr. 49 gehört nicht hierher.
    optionen = {e["name"] for e in RAHMEN73["eintraege"] if e["code"].startswith("1.2g:")}
    assert klasse in optionen
    assert klasse.startswith("Infringement of obligations under Union law intended to protect")
    assert "schwerwiegender Vorfall (RA01)" in b.hinweis


def test_nicht_meldepflichtig_steht_im_hinweis(tax):
    m = next(x for x in MELDUNGEN if x["einordnung"]["RA"] == "RA03")
    b = bericht.art73_entwurf(m, tax)
    assert "nicht meldepflichtig" in b.hinweis
    assert "Entwurf vom 26.09.2025" in b.hinweis


def test_html_wird_maskiert(tax):
    m = copy.deepcopy(MELDUNGEN[0])
    m["zusammenfassung"] = "Agent schrieb <script>alert(1)</script> in das Feld | Menge."
    h = bericht.als_html(bericht.versicherer(m, tax))
    assert "<script>" not in h and "&lt;script&gt;" in h
    md = bericht.als_markdown(bericht.versicherer(m, tax))
    assert "Feld / Menge" in md


def test_govai_entsprechung_im_versichererbericht(tax):
    m = MELDUNGEN[0]  # SA03
    zeilen = {k: v for _, fs in bericht.versicherer(m, tax).abschnitte for k, v in fs}
    assert zeilen["Entsprechung GovAI »harm type«"] == "pure economic"


# ---- Befehlszeile ----------------------------------------------------------------------


def test_cli_pruefe(capsys):
    assert main(["pruefe", str(BEISPIELE / "meldungen" / "01.json")]) == 0
    assert main(["pruefe", str(BEISPIELE / "exposition.jsonl")]) == 0
    assert main(["pruefe", str(BEISPIELE / "kaputt" / "zukunft.json")]) == 1
    assert "FEHL" in capsys.readouterr().out


def test_cli_taxonomie(capsys):
    assert main(["taxonomie"]) == 0
    assert "0 ungeprüft" in capsys.readouterr().out


def test_cli_pseudonym(capsys):
    main(["pseudonym", "--salz", "ein-langes-salz-0001", "--name", "Betrieb"])
    assert capsys.readouterr().out.strip().startswith("D-")


def test_cli_entwurf(tmp_path, capsys):
    dep = "D-" + "a" * 64
    assert main(["entwurf", str(BEISPIELE / "otel/01_einzelagent_erp.json"),
                 "--deployer", dep, "--aus", str(tmp_path)]) == 0
    jsons = list(tmp_path.glob("*.json"))
    assert len(jsons) == 1
    m = json.loads(jsons[0].read_text(encoding="utf-8"))
    geheim = jsons[0].with_suffix(".geheimnis")
    assert stat.S_IMODE(os.stat(geheim).st_mode) == 0o600
    assert m["verwaltung"] == verwaltungs_hash(geheim.read_text(encoding="utf-8").strip())
    assert "offen" in capsys.readouterr().out


def test_cli_bericht(tmp_path):
    aus = tmp_path / "b.html"
    assert main(["bericht", str(BEISPIELE / "meldungen/33.json"), "--art", "art73",
                 "--format", "html", "--aus", str(aus)]) == 0
    assert aus.read_text(encoding="utf-8").startswith("<!doctype html>")
    assert main(["bericht", str(BEISPIELE / "kaputt/zukunft.json")]) == 1


def test_cli_einlesen_und_rate(tmp_path, capsys):
    db = str(tmp_path / "s.sqlite")
    assert main(["einlesen", "--db", db, str(BEISPIELE / "exposition.jsonl")]) == 0
    dateien = [str(p) for p in sorted((BEISPIELE / "meldungen").glob("*.json"))]
    assert main(["einlesen", "--db", db, *dateien]) == 0
    capsys.readouterr()
    assert main(["rate", "--db", db, "--aufgabe", "AB-IT-DEPLOY-01"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["vorfaelle"] >= 1 and r["wirksame_aktionen"] > 0
    assert main(["einlesen", "--db", db, str(BEISPIELE / "meldungen/01.json")]) == 1
