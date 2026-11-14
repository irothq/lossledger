# SPDX-License-Identifier: Apache-2.0
"""B1: Taxonomie v0, ihr Schema und die Abbildungstabelle."""

import shutil

import pytest
import yaml

from lossledger.taxonomie import pruefe_abbildung, pruefe_taxonomie

from .conftest import WURZEL


def test_taxonomie_ohne_fehler():
    assert pruefe_taxonomie() == []


def test_acht_achsen_und_ihre_facetten(tax):
    achsen = {f.achse for f in tax.facetten.values()}
    assert achsen == set("FUKSACPR")
    assert set(tax.facetten) == {
        "F", "U", "K", "SA", "SB", "SR", "AF", "AD", "AL", "C", "PU", "PA", "RA", "RP"
    }


def test_jede_facette_hat_unbekannt(tax):
    for f in tax.facetten.values():
        assert f.werte[f.unbekannt].name_de == "unbekannt"


def test_schadenarten_entsprechen_govai(tax):
    # Die zehn Schadenklassen aus GovAI/AIUC (22.07.2026) plus »unbekannt« und »kein Schaden«.
    assert len(tax.facetten["SA"].werte) == 12


def test_abbildung_vollstaendig_und_gueltig():
    bericht = pruefe_abbildung()
    assert bericht.fehler == []
    assert bericht.zellen > 0


@pytest.fixture
def kopie(tmp_path):
    ziel = tmp_path / "taxonomie"
    shutil.copytree(WURZEL / "taxonomie", ziel)
    return ziel


def _yaml(p):
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def _schreibe(p, d):
    p.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")


def test_doppelter_code_faellt_auf(kopie):
    p = kopie / "v0/achsen/F.yaml"
    d = _yaml(p)
    d["facetten"][0]["werte"][2]["code"] = "F01"
    _schreibe(p, d)
    assert any("F01 doppelt" in f for f in pruefe_taxonomie(kopie))


def test_fehlendes_unbekannt_faellt_auf(kopie):
    p = kopie / "v0/achsen/C.yaml"
    d = _yaml(p)
    d["facetten"][0]["werte"] = d["facetten"][0]["werte"][1:]
    _schreibe(p, d)
    assert any("ohne Wert C00" in f for f in pruefe_taxonomie(kopie))


def test_euroband_mit_luecke_faellt_auf(kopie):
    p = kopie / "v0/achsen/S.yaml"
    d = _yaml(p)
    sb = next(f for f in d["facetten"] if f["id"] == "SB")
    sb["werte"][3]["von_eur"] = 150
    _schreibe(p, d)
    assert any("nicht lückenlos" in f for f in pruefe_taxonomie(kopie))


def test_fehlende_zelle_faellt_auf(kopie):
    p = kopie / "v0/abbildung.yaml"
    d = _yaml(p)
    erste = next(iter(d["werte"]))
    rahmen = next(iter(d["werte"][erste]))
    del d["werte"][erste][rahmen]
    _schreibe(p, d)
    assert any(f"Zelle für {rahmen} fehlt" in f for f in pruefe_abbildung(kopie).fehler)


def test_erfundener_zielcode_faellt_auf(kopie):
    p = kopie / "v0/abbildung.yaml"
    d = _yaml(p)
    for code, zeile in d["werte"].items():
        for rid, zelle in zeile.items():
            if isinstance(zelle, list):
                zeile[rid] = ["GIBT-ES-NICHT"]
                _schreibe(p, d)
                fehler = pruefe_abbildung(kopie).fehler
                assert any("GIBT-ES-NICHT" in f for f in fehler), code
                return
    pytest.fail("keine abgebildete Zelle gefunden")


def test_ungelesenes_rahmenwerk_darf_nur_ungeprueft_tragen(kopie):
    abb = _yaml(kopie / "v0/abbildung.yaml")
    rid = next(
        r
        for zeile in list(abb["werte"].values()) + list(abb["facetten"].values())
        for r, z in zeile.items()
        if isinstance(z, list)
    )
    p = kopie / f"v0/rahmen/{rid}.yaml"
    d = _yaml(p)
    d["wortlaut"] = False
    _schreibe(p, d)
    assert any("nur »ungeprueft«" in f for f in pruefe_abbildung(kopie).fehler)


def test_unbekannte_facette_in_abbildung_faellt_auf(kopie):
    p = kopie / "v0/abbildung.yaml"
    d = _yaml(p)
    d["facetten"]["ZZ"] = {}
    _schreibe(p, d)
    assert any("ZZ: nicht in der Taxonomie" in f for f in pruefe_abbildung(kopie).fehler)


def test_jeder_wert_der_taxonomie_kommt_in_einem_beispiel_vor(tax):
    """Beispiele und öffentliche Fälle decken alle Werte ab; ein neuer Wert braucht ein Beispiel."""
    import json

    from .conftest import WURZEL

    gesehen: set[tuple[str, str]] = set()
    dateien = sorted((WURZEL / "beispiele" / "meldungen").glob("*.json"))
    docs = [json.loads(p.read_text(encoding="utf-8")) for p in dateien]
    docs += [json.loads(z) for z in
             (WURZEL / "beispiele" / "oeffentlich.jsonl").read_text(encoding="utf-8").splitlines()]
    for d in docs:
        for fid, v in d["einordnung"].items():
            gesehen |= {(fid, c) for c in (v if isinstance(v, list) else [v])}
    fehlt = [w for fid, f in tax.facetten.items() for w in f.werte if (fid, w) not in gesehen]
    assert not fehlt, f"ohne Beispiel: {fehlt}"
