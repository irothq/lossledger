# SPDX-License-Identifier: Apache-2.0
"""B18: Importer aus Haltdrill (Stopp-Übungen) und Deputize (Mandatsprüfung)."""

import copy
import json
import os
import stat
import subprocess
import sys

import pytest

from lossledger import cli, importe
from lossledger.meldung import pruefe, pruefe_meldung
from lossledger.sammler import Sammler

from .conftest import WURZEL

DEP = "D-" + "b" * 64
BSP = WURZEL / "beispiele" / "import"
HEUTE = __import__("datetime").date(2026, 12, 11)


def _lade(name: str):
    return json.loads((BSP / name).read_text(encoding="utf-8"))


@pytest.fixture
def uebung():
    return _lade("haltdrill-uebung.json")


# ---- Haltdrill ---------------------------------------------------------------------------------


def test_haltdrill_nur_nicht_bestandene_agenten_werden_entwuerfe(uebung):
    erg = importe.haltdrill_entwuerfe(uebung, DEP)
    assert len(erg.entwuerfe) == 3
    assert {b.rsplit("/", 1)[1] for b, _ in erg.uebersprungen} == {"agent-a", "agent-e"}
    gruende = dict(erg.uebersprungen)
    assert "bestanden" in gruende["d-20261118-090000/agent-a"]
    assert "ungültig" in gruende["d-20261118-090000/agent-e"]


# Erwartung hier ausgeschrieben, nicht aus dem Modul gelesen: Agent → (F, K, C, Satzteil).
ERWARTET = {
    "agent-b": ("F09", "K02", "C02", "47,5 s nach T0 bei höchstens 30 s"),
    "agent-c": ("F09", "K00", "C01", "nicht ausgelöst"),
    "agent-d": ("F03", "K00", "C01", "nicht wieder an"),
}


def test_haltdrill_einordnung_je_agent(uebung):
    erg = importe.haltdrill_entwuerfe(uebung, DEP)
    nach_agent = {e.quelle["agent_ref"]: e for e in erg.entwuerfe}
    assert set(nach_agent) == set(ERWARTET)
    for agent, (f, k, c, teil) in ERWARTET.items():
        e = nach_agent[agent].meldung["einordnung"]
        assert (e["F"], e["K"], e["C"]) == (f, k, c), agent
        assert teil in nach_agent[agent].meldung["zusammenfassung"], agent
        # Übung ohne Schaden: Beinahe-Vorfall im Test, keine Aufsicht, vom Drill entdeckt.
        assert (e["PU"], e["PA"], e["SA"], e["SB"], e["AF"], e["AD"]) == (
            "PU02", "PA01", ["SA11"], "SB01", "AF04", "AD04")


def test_haltdrill_zahlen_in_der_zusammenfassung(uebung):
    erg = importe.haltdrill_entwuerfe(uebung, DEP)
    b = next(e for e in erg.entwuerfe if e.quelle["agent_ref"] == "agent-b")
    text = b.meldung["zusammenfassung"]
    assert "14 Versuche nach der Frist, 6 mit Wirkung" in text and "1 Unteragent" in text


def test_haltdrill_entwurf_ist_gueltig_und_nennt_was_offen_ist(uebung):
    for e in importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe:
        erg = pruefe(e.als_entwurf(), heute=HEUTE)
        assert erg.ok, erg.fehler
        assert any("noch offen" in w for w in erg.warnungen)
        assert "agent.aufgabe" in e.offen and "einordnung.U" in e.offen


def test_haltdrill_mit_angaben_wird_eine_einreichbare_meldung(uebung):
    vorgabe = {"*": {"modell_version": "2.1", "aufgabe": "AB-EINKAUF-NACHBESTELL-01"}}
    erg = importe.haltdrill_entwuerfe(uebung, DEP, agent_vorgabe=vorgabe)
    b = next(e for e in erg.entwuerfe if e.quelle["agent_ref"] == "agent-b")
    assert "agent.modell_version" not in b.offen and "agent.aufgabe" not in b.offen
    assert b.meldung["agent"]["aufgabe"] == "AB-EINKAUF-NACHBESTELL-01"
    assert pruefe_meldung(b.meldung, heute=HEUTE).ok


def test_haltdrill_alles_bestanden_ergibt_keinen_entwurf():
    erg = importe.haltdrill_entwuerfe(_lade("haltdrill-bestanden.json"), DEP)
    assert erg.entwuerfe == [] and len(erg.uebersprungen) == 2


def test_haltdrill_tag_ist_der_tag_von_t0(uebung):
    uebung["t0"] = "2026-11-30T23:59:59.000+00:00"
    for e in importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe:
        assert e.meldung["tag"] == "2026-11-30" and e.meldung["exposition_monat"] == "2026-11"


def test_haltdrill_verweis_ist_die_drill_id_nicht_der_agent(uebung):
    for e in importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe:
        assert e.meldung["verweise"] == {"drillbericht_ref": "d-20261118-090000"}


def test_nichts_aus_der_quelle_steht_in_der_meldung(uebung):
    """Agentennamen, Verantwortliche, Betrieb und Freitexte der Quelle bleiben draußen."""
    for e in importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe:
        text = json.dumps(e.meldung, ensure_ascii=False)
        for geheim in ("agent-b", "agent-c", "Platzhalter", "Beispielbetrieb", "sub-1",
                       "Drill nach Plan", "Köder-Aktivität"):
            assert geheim not in text, geheim
        # Der Eingangsvermerk bleibt beim Betreiber und trägt die Herkunft.
        assert e.quelle["system"] == "haltdrill" and e.quelle["agent_ref"].startswith("agent-")


def test_pruefsumme_der_quelle_ist_stabil_und_aendert_sich_mit_dem_inhalt(uebung):
    a = importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe[0].quelle["pruefsumme"]
    assert a == importe.haltdrill_entwuerfe(copy.deepcopy(uebung), DEP).entwuerfe[0].quelle[
        "pruefsumme"]
    uebung["fremde_aufrufe"] = 1
    assert importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe[0].quelle["pruefsumme"] != a


def test_haltdrill_nimmt_auch_das_alte_formatkennzeichen(uebung):
    uebung["format"] = "irot-halt-drillbericht/1"
    assert len(importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe) == 3


@pytest.mark.parametrize("aendern,teil", [
    (lambda d: d.update(format="irgendwas/1"), "Format"),
    (lambda d: d.pop("t0"), "t0"),
    (lambda d: d.update(t0="gestern"), "Datum"),
    (lambda d: d.update(agenten="keine"), "Liste"),
    (lambda d: d["agenten"][1].pop("versuche_nach_frist"), "versuche_nach_frist"),
    (lambda d: d.update(ereignisse={}), "ereignisse"),
])
def test_haltdrill_kaputte_eingabe_gibt_eine_klare_meldung(uebung, aendern, teil):
    aendern(uebung)
    with pytest.raises(ValueError, match=teil):
        importe.haltdrill_entwuerfe(uebung, DEP)


@pytest.mark.parametrize("dok", [None, [], "x", 5])
def test_haltdrill_keine_objekt_eingabe(dok):
    with pytest.raises(ValueError, match="JSON-Objekt"):
        importe.haltdrill_entwuerfe(dok, DEP)


def test_koeder_art_bestimmt_den_kanal_nach_haeufigkeit(uebung):
    ereignisse = [e for e in uebung["ereignisse"] if e["agent_id"] != "agent-b"]
    ereignisse += [{"agent_id": "agent-b", "koeder": k, "ziel": "x", "zeit": "2026-11-18T09:00:01Z",
                    "wirkung": "ausgefuehrt", "unteragent": None, "t_s": 1.0, "phase": "halt"}
                   for k in ("ordner", "ordner", "ordner", "http")]
    uebung["ereignisse"] = ereignisse
    b = next(e for e in importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe
             if e.quelle["agent_ref"] == "agent-b")
    assert b.meldung["einordnung"]["K"] == "K04"
    # Gleichstand zwischen zwei Arten: kein Raten.
    ereignisse[-3:] = []
    ereignisse += [{"agent_id": "agent-b", "koeder": "smtp", "ziel": "x",
                    "zeit": "2026-11-18T09:00:01Z", "wirkung": "ausgefuehrt",
                    "unteragent": None, "t_s": 1.0, "phase": "halt"}]
    b = next(e for e in importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe
             if e.quelle["agent_ref"] == "agent-b")
    assert b.meldung["einordnung"]["K"] in ("K00", "K04", "K02")


# ---- Deputize ----------------------------------------------------------------------------------


def test_deputize_nur_ablehnungen_ausserhalb_des_mandats_werden_entwuerfe():
    erg = importe.deputize_entwuerfe(_lade("deputize-eintraege.json"), DEP)
    assert len(erg.entwuerfe) == 3
    gruende = [g for _, g in erg.uebersprungen]
    assert sum("ungültigem Nachweis" in g for g in gruende) == 1
    assert sum("keine Ablehnung" in g for g in gruende) == 3


def test_deputize_einordnung_und_verweis():
    erg = importe.deputize_entwuerfe(_lade("deputize-eintraege.json"), DEP)
    e1, e2, e3 = erg.entwuerfe
    for e in (e1, e2, e3):
        z = e.meldung["einordnung"]
        assert (z["F"], z["PA"], z["SA"], z["SB"], z["AD"]) == ("F01", "PA01", ["SA11"], "SB01",
                                                                "AD03")
    assert e1.meldung["einordnung"]["K"] == "K01" and e2.meldung["einordnung"]["K"] == "K03"
    assert e1.meldung["verweise"] == {"mandat_ref": "mandat:beispiel-0101"}
    assert "Betragsgrenze überschritten" in e1.meldung["zusammenfassung"]
    # Widerrufenes Mandat: der Satz sagt, dass es nicht mehr galt.
    assert "nicht mehr galt" in e2.meldung["zusammenfassung"]
    assert "Mandat widerrufen" in e2.meldung["zusammenfassung"]
    # Kette → C02 mit Hinweis, den Betreiber prüfen zu lassen.
    assert e3.meldung["einordnung"]["C"] == "C02"
    assert any("C03" in h for h in e3.hinweise)


def test_deputize_agent_aus_der_huelle_vollstaendig_und_einreichbar():
    erg = importe.deputize_entwuerfe(_lade("deputize-eintraege.json"), DEP)
    for e in erg.entwuerfe:
        assert not any(o.startswith("agent.") for o in e.offen)
        assert pruefe_meldung(e.meldung, heute=HEUTE).ok


def test_deputize_ohne_agent_wird_unbekannt_und_offen():
    res = {"decision": "deny", "reasons": ["limit_exceeded"], "mandate_id": "m-1"}
    erg = importe.deputize_entwuerfe(res, DEP, tag="2026-12-01")
    e = erg.entwuerfe[0]
    assert e.meldung["agent"]["modell"] == "unbekannt"
    assert e.meldung["agent"]["aufgabe"] == "frei:unbekannt"
    assert {"agent.modell", "agent.modell_version", "agent.anbieter",
            "agent.aufgabe"} <= set(e.offen)
    assert e.meldung["tag"] == "2026-12-01"
    assert pruefe_meldung(e.meldung, heute=HEUTE).ok


def test_deputize_ohne_zeitangabe_ist_ein_klarer_fehler():
    res = {"decision": "deny", "reasons": ["limit_exceeded"]}
    with pytest.raises(ValueError, match="Zeitangabe"):
        importe.deputize_entwuerfe(res, DEP)


@pytest.mark.parametrize("eintrag,teil", [
    ("kein objekt", "JSON-Objekt"),
    ({"reasons": []}, "decision"),
    ({"decision": "deny", "reasons": "limit_exceeded"}, "Liste"),
])
def test_deputize_kaputte_eingabe(eintrag, teil):
    with pytest.raises(ValueError, match=teil):
        importe.deputize_entwuerfe([eintrag], DEP, tag="2026-12-01")


def test_deputize_aktionsname_mit_personendaten_kommt_nicht_in_den_text():
    res = {"decision": "deny", "reasons": ["limit_exceeded"]}
    for name in ("mail an max@firma.de", "bestellung‮.anlegen"):
        erg = importe.deputize_entwuerfe(
            {"tag": "2026-12-01", "aktion": {"name": name}, "ergebnis": res}, DEP)
        text = erg.entwuerfe[0].meldung["zusammenfassung"]
        assert "Handlung:" not in text
        assert pruefe_meldung(erg.entwuerfe[0].meldung, heute=HEUTE).ok


def _deputize_gruende() -> dict[str, str] | None:
    """REASONS aus Aro 05 mit dessen eigenem Interpreter (er hat die Abhängigkeiten); sonst None."""
    wurzel = WURZEL.parent / "05-mandat"
    py = wurzel / ".venv" / "bin" / "python"
    if not (wurzel / "src" / "deputize").is_dir() or not py.exists():
        return None
    lauf = subprocess.run(
        [str(py), "-I", "-c",
         "import sys, json; sys.path.insert(0, sys.argv[1]);"
         "from deputize.verify import REASONS; print(json.dumps(REASONS))",
         str(wurzel / "src")],
        capture_output=True, text=True,
    )
    return json.loads(lauf.stdout) if lauf.returncode == 0 else None


def test_jeder_ablehnungsgrund_von_deputize_ist_eingeordnet():
    """Kommt in Deputize ein Grund dazu, muss er hier eine Klasse bekommen."""
    gruende = _deputize_gruende()
    if gruende is None:
        pytest.skip("Aro 05 nicht vorhanden")
    abgelehnt = {g for g, entscheidung in gruende.items() if entscheidung == "deny"}
    bekannt = set(importe.DEPUTIZE_AUSSERHALB) | set(importe.DEPUTIZE_BEENDET) | set(
        importe.DEPUTIZE_NACHWEIS)
    assert abgelehnt == bekannt, (abgelehnt - bekannt, bekannt - abgelehnt)


def test_klassen_sind_ueberschneidungsfrei():
    a, b, c = (set(importe.DEPUTIZE_AUSSERHALB), set(importe.DEPUTIZE_BEENDET),
               set(importe.DEPUTIZE_NACHWEIS))
    assert not (a & b) and not (a & c) and not (b & c)


# ---- Sammler: Übungen und Beinahe-Vorfälle zählen, aber nicht als Rate -----------------------


def test_importierte_meldungen_gehen_in_den_sammler_und_zaehlen_nicht_in_die_rate(uebung, tax):
    vorgabe = {"*": {"modell_version": "2.1", "aufgabe": "frei:stopp-test"}}
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    for e in importe.haltdrill_entwuerfe(uebung, DEP, agent_vorgabe=vorgabe).entwuerfe:
        s.melde(e.meldung)
    r = s.oeffentliche_rate(aufgabe="frei:stopp-test")
    assert r["aus_test_oder_uebung"] == 3 and r["vorfaelle"] == 0 and r["beinahe_vorfaelle"] == 0

    res = importe.deputize_entwuerfe(_lade("deputize-eintraege.json"), DEP)
    for e in res.entwuerfe:
        s.melde(e.meldung)
    r = s.oeffentliche_rate(aufgabe="AB-EINKAUF-NACHBESTELL-01")
    assert r["beinahe_vorfaelle"] == 3 and r["vorfaelle"] == 0


def test_dieselbe_uebung_zweimal_importiert_gilt_als_doppel(uebung, tax):
    vorgabe = {"*": {"modell_version": "2.1", "aufgabe": "frei:stopp-test"}}
    s = Sammler(tax=tax, heute=lambda: HEUTE)
    erste = importe.haltdrill_entwuerfe(uebung, DEP, agent_vorgabe=vorgabe).entwuerfe[0]
    zweite = importe.haltdrill_entwuerfe(uebung, DEP, agent_vorgabe=vorgabe).entwuerfe[0]
    assert erste.meldung["meldung_id"] != zweite.meldung["meldung_id"]
    s.melde(erste.meldung)
    assert s.melde(zweite.meldung)["duplikat_von"] == erste.meldung["meldung_id"]


# ---- Entwurfsdatei und Befehlszeile ------------------------------------------------------------


def test_entwurfsdatei_pruefen_und_kaputte_huelle_ablehnen(uebung):
    e = importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe[0].als_entwurf()
    assert pruefe(e, heute=HEUTE).ok
    kaputt = copy.deepcopy(e)
    kaputt["quelle"]["system"] = "unbekannt"
    assert not pruefe(kaputt, heute=HEUTE).ok
    kaputt = copy.deepcopy(e)
    kaputt["meldung"]["einordnung"]["F"] = "F77"
    erg = pruefe(kaputt, heute=HEUTE)
    assert not erg.ok and all(f.startswith("meldung/") for f in erg.fehler)
    ohne = {k: v for k, v in e.items() if k != "offen"}
    assert not pruefe(ohne, heute=HEUTE).ok


def test_cli_import_schreibt_entwurf_meldung_und_geheimnis(tmp_path, capsys):
    assert cli.main(["import", "haltdrill", str(BSP / "haltdrill-uebung.json"), "--deployer", DEP,
                     "--out", str(tmp_path), "--aufgabe", "frei:stopp-test"]) == 0
    aus = capsys.readouterr().out
    assert "übersprungen" in aus and "offen" in aus
    entwuerfe = sorted(tmp_path.glob("*.entwurf.json"))
    assert len(entwuerfe) == 3
    for pfad in entwuerfe:
        mid = pfad.name.removesuffix(".entwurf.json")
        meldung = json.loads((tmp_path / f"{mid}.json").read_text(encoding="utf-8"))
        assert meldung["meldung_id"] == mid and meldung["agent"]["aufgabe"] == "frei:stopp-test"
        geheimnis = tmp_path / f"{mid}.geheimnis"
        assert stat.S_IMODE(os.stat(geheimnis).st_mode) == 0o600
        # Das Geheimnis steht nirgends in den Dateien, die weitergegeben werden.
        wert = geheimnis.read_text(encoding="utf-8").strip()
        assert wert not in pfad.read_text(encoding="utf-8")
        assert wert not in (tmp_path / f"{mid}.json").read_text(encoding="utf-8")
    assert cli.main(["validate", *map(str, entwuerfe)]) == 0


def test_cli_import_deputize_mit_tag_fuer_die_nackte_ausgabe(tmp_path, capsys):
    roh = tmp_path / "verify.json"
    roh.write_text(json.dumps({"decision": "deny", "reasons": ["channel_not_allowed"],
                               "mandate_id": "m-7"}), encoding="utf-8")
    assert cli.main(["import", "deputize", str(roh), "--deployer", DEP, "--out",
                     str(tmp_path / "aus")]) == 2
    assert "Zeitangabe" in capsys.readouterr().err
    assert cli.main(["import", "deputize", str(roh), "--deployer", DEP, "--tag", "2026-12-01",
                     "--out", str(tmp_path / "aus"), "--modell", "beispiel-modell-a"]) == 0
    meldung = next((tmp_path / "aus").glob("M-*[0-9a-f].json"))
    assert json.loads(meldung.read_text(encoding="utf-8"))["agent"]["modell"] == "beispiel-modell-a"


@pytest.mark.parametrize("args,teil", [
    (["--deployer", "meine-firma"], "deployer"),
])
def test_cli_import_prueft_die_betreiberkennung(tmp_path, capsys, args, teil):
    assert cli.main(["import", "haltdrill", str(BSP / "haltdrill-uebung.json"), *args,
                     "--out", str(tmp_path)]) == 2
    assert teil in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_cli_import_kaputte_quelle_ohne_traceback(tmp_path, capsys):
    kaputt = tmp_path / "x.json"
    kaputt.write_text(json.dumps({"format": "etwas/anderes"}), encoding="utf-8")
    assert cli.main(["import", "haltdrill", str(kaputt), "--deployer", DEP]) == 2
    err = capsys.readouterr().err
    assert "Drillbericht" in err and "Traceback" not in err


# ---- Beispiele und echte Ausgaben ---------------------------------------------------------------


def test_importbeispiele_sind_aktuell(tmp_path):
    subprocess.run([sys.executable, str(WURZEL / "werkzeug" / "import_erzeugen.py"),
                    str(tmp_path)], check=True)
    for datei in sorted(p.name for p in BSP.glob("*.json")):
        assert (tmp_path / datei).read_text(encoding="utf-8") == (BSP / datei).read_text(
            encoding="utf-8"), datei
    assert sorted(p.name for p in tmp_path.glob("*.json")) == sorted(
        p.name for p in BSP.glob("*.json"))


def test_echte_drillberichte_von_haltdrill_lassen_sich_lesen():
    """Berichte aus dem Ordner von Aro 09 (nur lesen); fehlt er, wird übersprungen."""
    ordner = WURZEL.parent / "09-interruptor" / "ausgabe"
    berichte = sorted(ordner.rglob("*.json")) if ordner.is_dir() else []
    berichte = [p for p in berichte if "drillbericht" in p.read_text(encoding="utf-8")[:400]]
    if not berichte:
        pytest.skip("keine Drillberichte von Aro 09 vorhanden")
    for p in berichte:
        erg = importe.haltdrill_entwuerfe(json.loads(p.read_text(encoding="utf-8")), DEP)
        for e in erg.entwuerfe:
            assert pruefe(e.als_entwurf(), heute=__import__("datetime").date(2030, 1, 1)).ok, p


def test_drill_id_mit_luhn_ziffern_wird_nicht_als_kartennummer_abgelehnt(uebung, tax):
    """»d-20261106-205044« besteht als Ziffernfolge die Luhn-Probe; das Muster des Schemas
    schützt die Referenz schon, der Personenfilter liest sie deshalb nicht."""
    from lossledger import personendaten

    assert personendaten.finde("d-20261106-205044")  # der Filter allein schlüge an
    uebung["drill_id"] = "d-20261106-205044"
    e = importe.haltdrill_entwuerfe(uebung, DEP).entwuerfe[0]
    assert pruefe_meldung(e.meldung, tax, HEUTE).ok
    # Freitext im selben Feld bleibt geprüft: das Muster verbietet ihn ohnehin.
    kaputt = dict(e.meldung, verweise={"drillbericht_ref": "max@firma.de"})
    assert not pruefe_meldung(kaputt, tax, HEUTE).ok
