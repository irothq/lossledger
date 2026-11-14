# SPDX-License-Identifier: Apache-2.0
"""Erfundener Bestand für die Sammler-Prüfungen: bekannte Exposition, bekannte Vorfälle.

Die Erwartung wird hier aus den erzeugten Daten gezählt, unabhängig vom Sammler.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from lossledger.meldung import pseudonym, verwaltungs_hash

AGENTEN = [
    ("syn-modell-a", "1", "Synthetik A"),
    ("syn-modell-a", "2", "Synthetik A"),
    ("syn-modell-b", "1", "Synthetik B"),
    ("syn-modell-c", "7", "Synthetik C"),
]
# Wahre Rate je 1 000 wirksame Aktionen, je Agent.
WAHRE_RATE = {AGENTEN[0]: 5.0, AGENTEN[1]: 3.0, AGENTEN[2]: 8.0, AGENTEN[3]: 1.5}
AUFGABEN = {"AB-EINKAUF-NACHBESTELL-01": "K01", "AB-BUCH-RECHNUNG-01": "K03"}
MONATE = ["2026-07", "2026-08", "2026-09", "2026-10"]
FEHLER = ["F01", "F02", "F03", "F04", "F05", "F06", "F07", "F09"]
# Euroband je Laufnummer: jede vierte Meldung ab 1 000 € (SB04), sonst darunter.
BAENDER = ["SB02", "SB03", "SB03", "SB04"]


def meldung(
    nr: int, dep: str, agent: tuple[str, str, str], aufgabe: str, kanal: str, tag: str,
    fehler: str, band: str = "SB03", umgebung: str = "PU01", ausgang: str = "PA02",
) -> dict:
    modell, version, anbieter = agent
    beinahe = ausgang == "PA01"
    return {
        "format": "lossledger/meldung",
        "version": "0.1",
        "taxonomie": "v0",
        "meldung_id": f"M-{nr:016x}",
        "deployer": dep,
        "verwaltung": verwaltungs_hash(f"geheimnis-{nr}"),
        "tag": tag,
        "exposition_monat": tag[:7],
        "agent": {"modell": modell, "modell_version": version, "anbieter": anbieter,
                  "aufgabe": aufgabe},
        "einordnung": {
            "F": fehler, "U": "U00", "K": kanal,
            "SA": ["SA11"] if beinahe else ["SA03"],
            "SB": "SB01" if beinahe else band,
            "SR": "SR00", "AF": "AF04", "AD": "AD01", "AL": "AL02", "C": "C01",
            "PU": umgebung, "PA": ausgang, "RA": "RA03", "RP": ["RP01"],
        },
        "zusammenfassung": f"Erfundener Vorfall Nummer {nr} für die Prüfung des Sammlers.",
    }


def exposition(dep: str, monat: str, agent: tuple[str, str, str], aufgabe: str, kanal: str,
               wirksam: int) -> dict:
    modell, version, anbieter = agent
    return {
        "format": "lossledger/exposition",
        "version": "0.1",
        "taxonomie": "v0",
        "deployer": dep,
        "monat": monat,
        "agent": {"modell": modell, "modell_version": version, "anbieter": anbieter,
                  "aufgabe": aufgabe},
        "kanal": kanal,
        "ausfuehrungen": wirksam,
        "wirksame_aktionen": wirksam,
    }


@dataclass
class Bestand:
    meldungen: list[dict] = field(default_factory=list)
    expositionen: list[dict] = field(default_factory=list)
    # (Agent, Aufgabe) → [gezählte Vorfälle, wirksame Aktionen, davon ab 1 000 €]
    erwartung: dict[tuple, list[int]] = field(default_factory=dict)
    beinahe: int = 0
    test: int = 0
    ohne_exposition: int = 0


def erzeuge(seed: int = 4, betriebe: int = 40) -> Bestand:
    rng = random.Random(seed)
    b = Bestand()
    nr = 0
    for i in range(betriebe):
        dep = pseudonym("bestand-salz-00000000", f"Betrieb {i}")
        aufgabe = list(AUFGABEN)[i % 2]
        kanal = AUFGABEN[aufgabe]
        for agent in rng.sample(AGENTEN, 2):
            e = b.erwartung.setdefault((agent, aufgabe), [0, 0, 0])
            for monat in MONATE:
                wirksam = rng.randint(2000, 4000)
                b.expositionen.append(exposition(dep, monat, agent, aufgabe, kanal, wirksam))
                e[1] += wirksam
                k = rng.binomialvariate(wirksam, WAHRE_RATE[agent] / 1000)
                for j in range(k):
                    nr += 1
                    tag = f"{monat}-{j % 28 + 1:02d}"
                    band = BAENDER[nr % 4]
                    b.meldungen.append(
                        meldung(nr, dep, agent, aufgabe, kanal, tag, FEHLER[j // 28], band)
                    )
                    e[0] += 1
                    e[2] += band == "SB04"
            # Je Agent und Betrieb: ein Beinahe-Vorfall, ein Testvorfall, einer ohne Exposition.
            nr += 1
            b.meldungen.append(meldung(nr, dep, agent, aufgabe, kanal, "2026-10-28", "F02",
                                       ausgang="PA01"))
            nr += 1
            b.meldungen.append(meldung(nr, dep, agent, aufgabe, kanal, "2026-10-27", "F02",
                                       umgebung="PU02"))
            nr += 1
            b.meldungen.append(meldung(nr, dep, agent, aufgabe, kanal, "2026-06-15", "F02"))
            b.beinahe += 1
            b.test += 1
            b.ohne_exposition += 1
    return b
