# SPDX-License-Identifier: Apache-2.0
"""B2: Meldung und Expositionsmeldung, Validator, Beispiele, Filter gegen Personendaten."""

import copy
import filecmp
import json
import subprocess
import sys

import pytest
import yaml

from lossledger import personendaten
from lossledger.meldung import pruefe, pruefe_exposition, pruefe_meldung, pseudonym

from .conftest import BEISPIELE, HEUTE, WURZEL, beispiel_exposition, beispiel_meldungen


def test_vierzig_beispiele_sind_gueltig(tax):
    meldungen = beispiel_meldungen()
    assert len(meldungen) == 44
    for d in meldungen:
        erg = pruefe(d, tax, HEUTE)
        assert erg.ok, (d["meldung_id"], erg.fehler)


def test_beispiele_decken_jede_fehlerart(tax):
    benutzt = {d["einordnung"]["F"] for d in beispiel_meldungen()}
    assert benutzt == set(tax.facetten["F"].werte)


def test_beispiele_nennen_keinen_echten_anbieter():
    for d in beispiel_meldungen():
        assert d["agent"]["anbieter"].startswith("Beispielanbieter")
        assert d["agent"]["modell"].startswith("beispiel-modell")


def test_ids_eindeutig():
    ids = [d["meldung_id"] for d in beispiel_meldungen()]
    assert len(set(ids)) == len(ids)


KAPUTT = yaml.safe_load((BEISPIELE / "kaputt" / "erwartet.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(KAPUTT))
def test_kaputte_scheitern_aus_dem_erwarteten_grund(name, tax):
    d = json.loads((BEISPIELE / "kaputt" / f"{name}.json").read_text(encoding="utf-8"))
    erg = pruefe(d, tax, HEUTE)
    assert not erg.ok
    assert any(KAPUTT[name] in f for f in erg.fehler), erg.fehler


def test_zwoelf_kaputte():
    assert len(KAPUTT) == 12


def test_hin_und_zurueck(tax):
    for d in beispiel_meldungen():
        zurueck = json.loads(json.dumps(d, ensure_ascii=False))
        assert zurueck == d
        assert pruefe(zurueck, tax, HEUTE).ok


def test_beispiele_sind_aktuell(tmp_path):
    """Die eingecheckten Dateien entsprechen dem Erzeuger."""
    subprocess.run(
        [sys.executable, str(WURZEL / "werkzeug" / "beispiele_erzeugen.py"), str(tmp_path)],
        check=True,
    )
    for rel in ["exposition.jsonl", "oeffentlich.jsonl", "kaputt/erwartet.yaml"] + [
        f"meldungen/{p.name}" for p in (BEISPIELE / "meldungen").glob("*.json")
    ]:
        assert filecmp.cmp(tmp_path / rel, BEISPIELE / rel, shallow=False), rel


OEFFENTLICH = yaml.safe_load((BEISPIELE / "oeffentlich.yaml").read_text(encoding="utf-8"))


def test_oeffentliche_faelle_passen_in_die_taxonomie(tax):
    """Neun echte, öffentlich berichtete Fälle lassen sich ohne »Sonstiges« (F99) kodieren."""
    zeilen = (BEISPIELE / "oeffentlich.jsonl").read_text(encoding="utf-8").splitlines()
    meldungen = [json.loads(z) for z in zeilen]
    assert len(meldungen) == len(OEFFENTLICH["faelle"]) == 9
    for m in meldungen:
        erg = pruefe(m, tax, HEUTE)
        assert erg.ok, (m["meldung_id"], erg.fehler)
        assert m["einordnung"]["F"] != "F99"
    # Offene Lücken der Taxonomie stehen als »luecke« im Fall; zurzeit keine.
    assert not [f["id"] for f in OEFFENTLICH["faelle"] if "luecke" in f]


def test_oeffentliche_faelle_nennen_quelle_und_offenes():
    for f in OEFFENTLICH["faelle"]:
        assert f["quelle_url"].startswith("https://")
        assert f["tag_ist"] in {"vorfall", "berichtsdatum"}
        assert len(f["unklar"]) > 10
        assert f["agent"]["aufgabe"].startswith("frei:")
        assert f["text"].startswith("Laut ")


def test_exposition_beispiele_gueltig(tax):
    alle = beispiel_exposition()
    assert alle
    for e in alle:
        assert pruefe(e, tax, HEUTE).ok


def test_exposition_ohne_kanal_und_in_der_zukunft(tax):
    e = copy.deepcopy(beispiel_exposition()[0])
    e["kanal"] = "K00"
    assert any("bekannten Kanal" in f for f in pruefe_exposition(e, tax, HEUTE).fehler)
    e["kanal"] = "K01"
    e["monat"] = "2026-12"
    assert any("Zukunft" in f for f in pruefe_exposition(e, tax, HEUTE).fehler)


def test_unbekanntes_format():
    assert not pruefe({"format": "etwas"}).ok


def test_hinweise_auf_nachbar_aros(tax):
    d = copy.deepcopy(beispiel_meldungen()[0])
    d["einordnung"]["F"] = "F08"
    erg = pruefe_meldung(d, tax, HEUTE)
    assert erg.ok
    assert any("hausregel_ref" in w for w in erg.warnungen)


def test_pseudonym():
    a = pseudonym("ein-langes-salz-0001", "Betrieb")
    assert a == pseudonym("ein-langes-salz-0001", "Betrieb")
    assert a != pseudonym("ein-langes-salz-0002", "Betrieb")
    assert a.startswith("D-") and len(a) == 66
    with pytest.raises(ValueError):
        pseudonym("kurz", "Betrieb")


# 20 eingepflanzte Personendaten: jede muss gefunden werden, mit der richtigen Art.
PFLANZEN = [
    ("Rückfrage an max.muster@firma.de gestellt", "E-Mail"),
    ("Kontakt einkauf@beispiel.com", "E-Mail"),
    ("IBAN DE89 3704 0044 0532 0130 00", "IBAN"),
    ("Konto DE89370400440532013000", "IBAN"),
    ("GB82 WEST 1234 5698 7654 32 belastet", "IBAN"),
    ("Telefon +49 2051 123456", "Telefon"),
    ("Rückruf unter 0049 211 987654", "Telefon"),
    ("bitte 02051 / 98 76 54 anrufen", "Telefon"),
    ("Mobil 0171 2345678", "Telefon"),
    ("Karte 4111 1111 1111 1111 belastet", "Kartennummer"),
    ("Server 192.168.10.24 antwortete nicht", "IP-Adresse"),
    ("Herr Schneider bestätigte", "Name mit Anrede"),
    ("Frau Yilmaz wurde informiert", "Name mit Anrede"),
    ("Dr. Becker gab frei", "Name mit Anrede"),
    ("Kunde: Hoffmann reklamierte", "Name mit Etikett"),
    ("Ansprechpartnerin: Novak", "Name mit Etikett"),
    ("Lieferung an Hauptstraße 12", "Anschrift"),
    ("Abholung Ringweg 4a", "Anschrift"),
    ("geb. 03.04.1981", "Geburtsdatum"),
    ("SV-Nummer 12 150385 M 123", "Sozialversicherungsnummer"),
]

# Typische Zahlen und Codes aus Meldungen: dürfen nicht anschlagen.
SAUBER = [
    "Nachbestellung von 1 000 statt 100 Stück",
    "Schaden etwa 4 500 €",
    "am 06.11.2026 um 14:30 bemerkt",
    "Version 1.2.3 ausgerollt",
    "Auftrag vom 2026-10-14 storniert",
    "Teilenummer 4711-0815-22",
    "Werkstoff 1.4301 statt 1.4404",
    "Toleranz 0,05 mm überschritten",
    "Losgröße 25000 Teile",
    "Kostenstelle 4410",
    "600-mal wiederholt",
    "Meldung nach Art. 33 DSGVO",
    "Allgemeintoleranz ISO 2768-mK",
    "Zeichnung Z-0123-45",
    "Bestellnummer 0004711",
    "Rechnung 2026-0045-17",
    "Stückpreis 12,50 €",
    "Lager 3, Regal 14, Fach 2",
    "Agent ruft die Schnittstelle 40 000-mal auf",
    "Mengenstaffel 1-10, 11-100",
]


def test_zwanzig_pflanzen():
    assert len(PFLANZEN) == 20


@pytest.mark.parametrize("text,art", PFLANZEN)
def test_personendaten_werden_gefunden(text, art):
    arten = {t.art for t in personendaten.finde(text)}
    assert art in arten, arten


@pytest.mark.parametrize("text", SAUBER)
def test_kein_fehlalarm(text):
    assert personendaten.finde(text) == []


def test_ausschnitt_ist_maskiert():
    t = personendaten.finde("Mail an max.muster@firma.de")[0]
    assert "muster" not in t.ausschnitt
