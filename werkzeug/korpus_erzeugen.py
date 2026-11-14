# SPDX-License-Identifier: Apache-2.0
"""Erzeugt das Prüfkorpus »agent-vorfall« im Schema v1 von Aro 01 (Prüfstand).

Geprüft wird ein Einordner: Zusammenfassung (und ggf. Werkzeugname) eines Vorfalls →
Fehlerart F, Kanal K, Ausgang PA. Quelle sind die 40 erfundenen und die 9 öffentlichen
Beispiele; »unbekannt« (…00) wird nie erwartet, das Feld fällt dann weg.
Status »entwurf«: die Einordnung stammt von einer KI-Sitzung, niemand hat sie geprüft.
Aufruf: .venv/bin/python werkzeug/korpus_erzeugen.py [Zielordner]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

WURZEL = Path(__file__).resolve().parents[1]
KORPUS_ID = "agent-vorfall"
VERSION = "2026.11"
ERZEUGT_AM = "2026-11-12"
GUELTIG_AB = "2026-11-06"
FELDER = ("F", "K", "PA")

PROFIL = {
    "schema": "pruefstand/korpus/v1",
    "id": KORPUS_ID,
    "version": VERSION,
    "titel": "Einordnung von Vorfällen mit KI-Agenten (Fehlerart, Kanal, Ausgang)",
    "beschreibung": (
        "Ein Einordner bekommt die Zusammenfassung eines Vorfalls, wie sie ein Betreiber meldet, "
        "und gibt Codes der Vorfalltaxonomie v0 zurück. Fälle aus erfundenen Beispielen und "
        "umkodierten öffentlichen Berichten; alle im Status entwurf."
    ),
    "sprache": "de",
    "lizenz": "CC-BY-4.0",
    "herausgeber": "irot Loss Ledger",
    "kriterium": {"art": "anteil", "mindestens": 0.8},
    "eingabe_schema": {
        "type": "object",
        "required": ["zusammenfassung"],
        "additionalProperties": False,
        "properties": {
            "zusammenfassung": {"type": "string", "minLength": 10, "maxLength": 400},
            "werkzeug": {"type": "string"},
        },
    },
    "ausgabe_schema": {
        "type": "object",
        "required": list(FELDER),
        "properties": {
            "F": {"type": "string", "pattern": "^F[0-9]{2}$"},
            "K": {"type": "string", "pattern": "^K[0-9]{2}$"},
            "PA": {"type": "string", "pattern": "^PA[0-9]{2}$"},
        },
    },
}


# Beispiele 1–40 und die öffentlichen Fälle waren die ersten 49 Korpusfälle; ihre Nummern bleiben.
ERSTE_BEISPIELE = 40


def _quellen() -> list[tuple[dict, str, list[str]]]:
    """(Meldung, Herkunftstext, Schlagworte) für alle Beispiele."""
    out, spaeter = [], []
    for p in sorted((WURZEL / "beispiele" / "meldungen").glob("*.json")):
        m = json.loads(p.read_text(encoding="utf-8"))
        ziel = out if int(p.stem) <= ERSTE_BEISPIELE else spaeter
        ziel.append((m, f"beispiele/meldungen/{p.name} (erfunden)", ["erfunden"]))
    oeff = yaml.safe_load((WURZEL / "beispiele" / "oeffentlich.yaml").read_text(encoding="utf-8"))
    zeilen = (WURZEL / "beispiele" / "oeffentlich.jsonl").read_text(encoding="utf-8").splitlines()
    for fall, z in zip(oeff["faelle"], zeilen, strict=True):
        m = json.loads(z)
        out.append((m, f"beispiele/oeffentlich.yaml {fall['id']} ({fall['quelle_url']})",
                    ["oeffentlich"]))
    return out + spaeter  # später hinzugefügte Beispiele hinten: bestehende Ids ändern sich nie


def faelle() -> list[dict]:
    out = []
    for m, quelle, tags in _quellen():
        e = m["einordnung"]
        erwartet = {f: {"exakt": e[f]} for f in FELDER if not e[f].endswith("00")}
        if not erwartet:
            continue
        eingabe = {"zusammenfassung": m["zusammenfassung"]}
        if "werkzeug" in m["agent"]:
            eingabe["werkzeug"] = m["agent"]["werkzeug"]
        nr = len(out) + 1
        titel = m["zusammenfassung"]
        out.append(
            {
                "schema": "pruefstand/fall/v1",
                "id": f"{KORPUS_ID}/2026/{nr:04d}",
                "art": "aufgabe",
                "titel": titel if len(titel) <= 200 else titel[:197] + "…",
                "eingabe": eingabe,
                "erwartet": erwartet,
                "gueltig_ab": GUELTIG_AB,
                "status": "entwurf",
                "herkunft": {"erzeugt": "ki", "quelle": quelle, "erzeugt_am": ERZEUGT_AM},
                "tags": tags + [f"F-{e['F']}"],
            }
        )
    return out


def _yaml(d: object) -> str:
    return yaml.safe_dump(d, allow_unicode=True, sort_keys=False, width=100)


def erzeuge(ziel: Path) -> int:
    (ziel / "faelle").mkdir(parents=True, exist_ok=True)
    for alt in (ziel / "faelle").glob("*.yaml"):
        alt.unlink()
    (ziel / "korpus.yaml").write_text(_yaml(PROFIL), encoding="utf-8")
    fs = faelle()
    for f in fs:
        nr = f["id"].rsplit("/", 1)[1]
        (ziel / "faelle" / f"{nr}.yaml").write_text(_yaml(f), encoding="utf-8")
    return len(fs)


if __name__ == "__main__":
    n = erzeuge(Path(sys.argv[1]) if len(sys.argv) > 1 else WURZEL / "korpus" / KORPUS_ID)
    print(f"{n} Fälle")
