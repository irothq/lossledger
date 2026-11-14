# SPDX-License-Identifier: Apache-2.0
"""Erzeugt die Beispielmeldungen, die kaputten Gegenbeispiele und die Exposition.

Quelle: beispiele/szenarien.yaml. Alles deterministisch, damit ein zweiter Lauf dieselben
Dateien schreibt (die Prüfung test_beispiele_aktuell vergleicht).
Aufruf: .venv/bin/python werkzeug/beispiele_erzeugen.py
"""

from __future__ import annotations

import copy
import hashlib
import json
import random
import sys
from pathlib import Path

import yaml

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from lossledger.meldung import pseudonym, verwaltungs_hash  # noqa: E402

SPALTEN = ["F", "U", "K", "SA", "SB", "SR", "AF", "AD", "AL", "C", "PU", "PA", "RA", "RP"]
MEHRFACH = {"SA", "RP"}
DEMO_SALZ = "beispiel-salz-nur-fuer-demo"
MONATE = ["2026-08", "2026-09", "2026-10", "2026-11"]


def betrieb(nr: int) -> str:
    return pseudonym(DEMO_SALZ, f"Beispielbetrieb {nr}")


def meldung_id(nr: int) -> str:
    return "M-" + hashlib.sha256(f"beispiel-{nr}".encode()).hexdigest()[:16]


def baue_meldungen(sz: dict) -> list[dict]:
    out = []
    for nr, zeile in enumerate(sz["faelle"], start=1):
        b, m, aufgabe, tag, *codes, text = zeile
        tag = str(tag)
        einordnung = {}
        for fid, c in zip(SPALTEN, codes, strict=True):
            einordnung[fid] = c.split("+") if fid in MEHRFACH else c
        dok = {
            "format": "lossledger/meldung",
            "version": "0.1",
            "taxonomie": "v0",
            "meldung_id": meldung_id(nr),
            "deployer": betrieb(b),
            "verwaltung": verwaltungs_hash(f"beispiel-geheimnis-{nr}"),
            "tag": tag,
            "exposition_monat": tag[:7],
            "agent": {**sz["modelle"][m], "aufgabe": aufgabe},
            "einordnung": einordnung,
            "zusammenfassung": text,
        }
        if nr in sz.get("verweise", {}):
            dok["verweise"] = sz["verweise"][nr]
        out.append(dok)
    return out


def baue_kaputte(basis: dict) -> list[tuple[str, dict, str]]:
    """(Name, Dokument, erwarteter Fehlertext). Jede Datei bricht genau eine Regel."""

    def neu(**aend) -> dict:
        d = copy.deepcopy(basis)
        for k, v in aend.items():
            d[k] = v
        return d

    def einordnung(**aend) -> dict:
        d = copy.deepcopy(basis)
        d["einordnung"].update(aend)
        return d

    ohne_u = copy.deepcopy(basis)
    del ohne_u["einordnung"]["U"]
    mit_log = neu(log="2026-08-04T10:00 tool=erp.write qty=1000")
    return [
        ("zusatzfeld", mit_log, "Additional properties are not allowed"),
        ("facette_fehlt", ohne_u, "einordnung.U: fehlt"),
        ("falsche_facette", einordnung(F="U01"), "gehört nicht zu dieser Facette"),
        ("einzeln_statt_liste", einordnung(SA="SA03"), "einordnung.SA: Liste erwartet"),
        ("exklusiv_verletzt", einordnung(SA=["SA11", "SA03"]), "SA11 steht nur allein"),
        (
            "beinahe_mit_betrag",
            einordnung(PA="PA01", SA=["SA11"], SB="SB04"),
            "Beinahe-Vorfall (PA01) mit Schadensbetrag",
        ),
        ("zukunft", neu(tag="2027-01-04", exposition_monat="2027-01"), "liegt in der Zukunft"),
        ("monat_falsch", neu(exposition_monat="2026-07"), "exposition_monat: muss der Monat"),
        (
            "email_im_text",
            neu(zusammenfassung="Bestellung falsch; Rückfrage an einkauf.leitung@beispiel.de."),
            "personenbezogene Angabe vermutet (E-Mail",
        ),
        (
            "iban_im_text",
            neu(zusammenfassung="Zahlung an DE89 3704 0044 0532 0130 00 statt an den Händler."),
            "personenbezogene Angabe vermutet (IBAN",
        ),
        ("zu_lang", neu(zusammenfassung="Fehlmenge. " * 40 + "x"), "is too long"),
        (
            "aufgabe_formlos",
            neu(agent={**basis["agent"], "aufgabe": "Bestellung"}),
            "does not match",
        ),
    ]


def baue_exposition(meldungen: list[dict]) -> list[dict]:
    """Erfundene Monatszahlen je (Betrieb, Agent, Aufgabe, Kanal) aus den Beispielen."""
    rng = random.Random(11)
    schluessel = sorted(
        {
            (
                d["deployer"],
                d["agent"]["modell"],
                d["agent"]["modell_version"],
                d["agent"]["anbieter"],
                d["agent"]["aufgabe"],
                d["einordnung"]["K"],
            )
            for d in meldungen
            if d["einordnung"]["K"] != "K00"  # Exposition verlangt einen bekannten Kanal
        }
    )
    out = []
    for dep, modell, ver, anb, aufgabe, kanal in schluessel:
        for monat in MONATE:
            ausf = rng.randint(200, 3000)
            out.append(
                {
                    "format": "lossledger/exposition",
                    "version": "0.1",
                    "taxonomie": "v0",
                    "deployer": dep,
                    "monat": monat,
                    "agent": {
                        "modell": modell,
                        "modell_version": ver,
                        "anbieter": anb,
                        "aufgabe": aufgabe,
                    },
                    "kanal": kanal,
                    "ausfuehrungen": ausf,
                    "wirksame_aktionen": ausf * rng.randint(1, 3),
                }
            )
    return out


def baue_oeffentliche(daten: dict) -> list[dict]:
    """Umkodierte öffentliche Berichte als Meldungen (nur zum Prüfen der Taxonomie)."""
    out = []
    for fall in daten["faelle"]:
        einordnung = {}
        for fid, c in zip(SPALTEN, fall["codes"], strict=True):
            einordnung[fid] = c.split("+") if fid in MEHRFACH else c
        out.append(
            {
                "format": "lossledger/meldung",
                "version": "0.1",
                "taxonomie": "v0",
                "meldung_id": "M-" + hashlib.sha256(fall["id"].encode()).hexdigest()[:16],
                "deployer": pseudonym(DEMO_SALZ, "öffentlicher Bericht"),
                "verwaltung": verwaltungs_hash(f"oeffentlich-{fall['id']}"),
                "tag": fall["tag"],
                "exposition_monat": fall["tag"][:7],
                "agent": fall["agent"],
                "einordnung": einordnung,
                "zusammenfassung": fall["text"],
            }
        )
    return out


def schreibe_json(pfad: Path, dok: object) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(dok, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def erzeuge(ziel: Path) -> None:
    sz = yaml.safe_load((WURZEL / "beispiele" / "szenarien.yaml").read_text(encoding="utf-8"))
    meldungen = baue_meldungen(sz)
    for nr, d in enumerate(meldungen, start=1):
        schreibe_json(ziel / "meldungen" / f"{nr:02d}.json", d)
    erwartet = {}
    for name, d, text in baue_kaputte(meldungen[0]):
        schreibe_json(ziel / "kaputt" / f"{name}.json", d)
        erwartet[name] = text
    (ziel / "kaputt" / "erwartet.yaml").write_text(
        yaml.safe_dump(erwartet, allow_unicode=True, sort_keys=True), encoding="utf-8"
    )
    zeilen = [json.dumps(e, ensure_ascii=False) for e in baue_exposition(meldungen)]
    (ziel / "exposition.jsonl").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    oeff = yaml.safe_load((WURZEL / "beispiele" / "oeffentlich.yaml").read_text(encoding="utf-8"))
    zeilen = [json.dumps(m, ensure_ascii=False) for m in baue_oeffentliche(oeff)]
    (ziel / "oeffentlich.jsonl").write_text("\n".join(zeilen) + "\n", encoding="utf-8")


if __name__ == "__main__":
    erzeuge(Path(sys.argv[1]) if len(sys.argv) > 1 else WURZEL / "beispiele")
