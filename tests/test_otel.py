# SPDX-License-Identifier: Apache-2.0
"""B3: Entwurf einer Meldung aus OpenTelemetry-Spuren."""

import filecmp
import json
import subprocess
import sys

import pytest
import yaml

from lossledger.meldung import pruefe_meldung, pseudonym, verwaltungs_hash
from lossledger.otel import entwuerfe, kanal_aus_werkzeug

from .conftest import BEISPIELE, HEUTE, WURZEL

OTEL = BEISPIELE / "otel"
FAELLE = yaml.safe_load((OTEL / "faelle.yaml").read_text(encoding="utf-8"))["faelle"]
DEPLOYER = pseudonym("test-salz-0000000000", "Testbetrieb")


def _entwuerfe(fall, tax):
    dok = json.loads((OTEL / f"{fall['name']}.json").read_text(encoding="utf-8"))
    return entwuerfe(dok, DEPLOYER, tax, fall.get("zuordnung"))


def test_fuenfzehn_faelle():
    assert len(FAELLE) == 15


@pytest.mark.parametrize("fall", FAELLE, ids=[f["name"] for f in FAELLE])
def test_entwurf_feld_fuer_feld(fall, tax):
    erw = fall["erwartet"]
    out = _entwuerfe(fall, tax)
    assert len(out) == erw["anzahl"]
    if not out:
        return
    e = out[0]
    for fid, code in erw.get("einordnung", {}).items():
        assert e.meldung["einordnung"][fid] == code, fid
    for k, v in erw.get("agent", {}).items():
        assert e.meldung["agent"].get(k) == v, k
    if "tag" in erw:
        assert e.meldung["tag"] == erw["tag"]
        assert e.meldung["exposition_monat"] == erw["tag"][:7]
    for o in erw.get("offen", []):
        assert o in e.offen, o
    for o in erw.get("nicht_offen", []):
        assert o not in e.offen, o
    for h in erw.get("hinweise_enthalten", []):
        assert any(h in x for x in e.hinweise), e.hinweise


@pytest.mark.parametrize("fall", FAELLE, ids=[f["name"] for f in FAELLE])
def test_kein_inhalt_im_entwurf(fall, tax):
    for e in _entwuerfe(fall, tax):
        text = json.dumps(e.meldung, ensure_ascii=False) + " ".join(e.offen + e.hinweise)
        assert "GEHEIM-INHALT" not in text


def test_entwurf_ist_erst_nach_ergaenzung_gueltig(tax):
    e = _entwuerfe(FAELLE[0], tax)[0]
    assert not pruefe_meldung(e.meldung, tax, HEUTE).ok  # Zusammenfassung fehlt
    e.meldung["zusammenfassung"] = "Bestellung mit falscher Menge angelegt; vor Versand bemerkt."
    erg = pruefe_meldung(e.meldung, tax, HEUTE)
    assert erg.ok, erg.fehler


def test_geheimnis_passt_zur_verwaltung(tax):
    e = _entwuerfe(FAELLE[0], tax)[0]
    assert e.meldung["verwaltung"] == verwaltungs_hash(e.geheimnis)
    assert e.geheimnis not in json.dumps(e.meldung)


def test_zuordnung_ohne_eintrag_bleibt_unbekannt(tax):
    fall = dict(FAELLE[14], zuordnung=None)
    assert _entwuerfe(fall, tax)[0].meldung["einordnung"]["K"] == "K00"


@pytest.mark.parametrize(
    "name,code",
    [
        ("erp.bestellung_anlegen", "K01"),
        ("smtp_send", "K02"),
        ("stripe.charge", "K03"),
        ("s3.put_object", "K04"),
        ("browser.click", "K05"),
        ("kubectl_apply", "K06"),
        ("robot.move_to", "K07"),
        ("etwas_anderes", "K00"),
        (None, "K00"),
    ],
)
def test_kanal_aus_werkzeugname(name, code):
    assert kanal_aus_werkzeug(name) == code


def test_otel_beispiele_sind_aktuell(tmp_path):
    subprocess.run(
        [sys.executable, str(WURZEL / "werkzeug" / "otel_erzeugen.py"), str(tmp_path)], check=True
    )
    for f in FAELLE:
        rel = f"{f['name']}.json"
        assert filecmp.cmp(tmp_path / rel, OTEL / rel, shallow=False), rel
