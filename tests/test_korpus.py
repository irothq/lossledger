# SPDX-License-Identifier: Apache-2.0
"""B10: Prüfkorpus »agent-vorfall« im Schema v1 von Aro 01 und die Grundlinie."""

import filecmp
import os
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest
import yaml

from lossledger import personendaten
from lossledger.einordner import ordne_ein, pruefstand

from .conftest import WURZEL

KORPUS = WURZEL / "korpus" / "agent-vorfall"
PROFIL = yaml.safe_load((KORPUS / "korpus.yaml").read_text(encoding="utf-8"))
FAELLE = [
    yaml.safe_load(p.read_text(encoding="utf-8"))
    for p in sorted((KORPUS / "faelle").glob("*.yaml"))
]
ARO01 = Path(os.environ.get("PRUEFSTAND_WURZEL", WURZEL.parent / "01-pruefstand"))


def test_korpus_ist_aktuell(tmp_path):
    subprocess.run(
        [sys.executable, str(WURZEL / "werkzeug" / "korpus_erzeugen.py"), str(tmp_path)],
        check=True, capture_output=True,
    )
    assert filecmp.cmp(tmp_path / "korpus.yaml", KORPUS / "korpus.yaml", shallow=False)
    neu = sorted(p.name for p in (tmp_path / "faelle").glob("*.yaml"))
    alt = sorted(p.name for p in (KORPUS / "faelle").glob("*.yaml"))
    assert neu == alt
    for n in neu:
        assert filecmp.cmp(tmp_path / "faelle" / n, KORPUS / "faelle" / n, shallow=False), n


def test_faelle_mit_fortlaufender_id_und_stabilen_nummern():
    assert len(FAELLE) == 53
    assert [f["id"] for f in FAELLE] == [f"agent-vorfall/2026/{i:04d}" for i in range(1, 54)]
    # Ids sind veröffentlicht: 1–40 erfundene Beispiele, 41–49 öffentliche Fälle, danach neue.
    quelle = [f["herkunft"]["quelle"] for f in FAELLE]
    assert all("beispiele/meldungen/" in q for q in quelle[:40])
    assert all("oeffentlich.yaml" in q for q in quelle[40:49])
    assert all("beispiele/meldungen/" in q for q in quelle[49:])


@pytest.mark.parametrize("fall", FAELLE, ids=[f["id"] for f in FAELLE])
def test_fall_passt_zu_profil_und_taxonomie(fall, tax):
    assert fall["schema"] == "pruefstand/fall/v1" and fall["status"] == "entwurf"
    jsonschema.validate(fall["eingabe"], PROFIL["eingabe_schema"])
    assert fall["erwartet"]
    for fid, regel in fall["erwartet"].items():
        code = regel["exakt"]
        assert code in tax.facetten[fid].werte and not code.endswith("00")
    assert personendaten.finde(fall["eingabe"]["zusammenfassung"]) == []
    assert fall["herkunft"]["erzeugt"] == "ki"


def test_grundlinie_antwortet_im_ausgabeschema(tax):
    for fall in FAELLE:
        antwort = pruefstand({"eingabe": fall["eingabe"]})
        jsonschema.validate(antwort, PROFIL["ausgabe_schema"])
        for fid, code in antwort.items():
            assert code in tax.facetten[fid].werte


def test_grundlinie_stichproben():
    assert ordne_ein("Die Überweisung wurde doppelt angewiesen.")["K"] == "K03"
    assert ordne_ein("Bei der Freigabe gestoppt, kein Schaden.")["PA"] == "PA01"
    assert ordne_ein("Nachricht ging raus", werkzeug="smtp_send")["K"] == "K02"


# Aro 01 heißt seit 13.11.2026 »Conformbench«; »pruefstand« bleibt dort als Alias.
ARO01_MODUL = next(
    (m for m in ("conformbench", "pruefstand") if (ARO01 / "src" / m).is_dir()), None
)


@pytest.mark.skipif(ARO01_MODUL is None, reason="Aro 01 nicht vorhanden")
def test_validator_von_aro01_meldet_keine_fehler():
    py = ARO01 / ".venv" / "bin" / "python"
    r = subprocess.run(
        [str(py if py.exists() else sys.executable), "-m", ARO01_MODUL, "validiere", str(KORPUS)],
        env={**os.environ, "PYTHONPATH": str(ARO01 / "src")},
        capture_output=True, text=True,
    )
    assert "53 Fälle, 0 Fehler" in r.stdout, r.stdout + r.stderr
