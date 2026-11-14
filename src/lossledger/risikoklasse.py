# SPDX-License-Identifier: Apache-2.0
"""Risikoklasse je (Aufgabe, Kanal), wie die Typklasse beim Auto.

Gezählt werden Vorfälle mit geschätztem Schaden ab 1 000 € je 1 000 wirksame Aktionen.
Für ein bestimmtes Modell erscheint die Klasse nur, wenn dessen Daten reichen; sonst gilt
die Klasse der Aufgabe, und die Antwort sagt das. Keine Note für Anbieter, kein Urteil.
"""

from __future__ import annotations

from typing import Any

from .sammler import Sammler
from .statistik import wilson

SCHWER_AB_EUR = 1000
# Klassengrenzen je 1 000 wirksame Aktionen. Vorläufig (noch nicht festgelegt).
GRENZEN_JE_1000 = (0.01, 0.1, 1.0, 10.0)


def schwere_baender(sammler: Sammler) -> set[str]:
    return {
        w.code
        for w in sammler.tax.facetten["SB"].werte.values()
        if w.merkmale.get("von_eur", -1) >= SCHWER_AB_EUR
    }


def _klasse_aus_rate(rate_je_1000: float) -> int:
    return 1 + sum(rate_je_1000 >= g for g in GRENZEN_JE_1000)


def _berechne(sammler: Sammler, f: dict[str, str | None]) -> dict[str, Any]:
    r = sammler.rate(**f)
    schwer = schwere_baender(sammler)
    gezaehlt = r["_gezaehlt"]
    k = sum(z["betragsband"] in schwer for z in gezaehlt)
    n = r["wirksame_aktionen"]
    aus: dict[str, Any] = {
        "schwere_vorfaelle": k,
        "betrag_unbekannt": sum(z["betragsband"] == "SB00" for z in gezaehlt),
        "wirksame_aktionen": n,
        "klasse": None,
        "rate_je_1000": None,
        "intervall_95_je_1000": None,
    }
    if n > 0 and k <= n and sammler.schwelle.erreicht(k, n):
        lo, hi = wilson(k, n)
        rate = 1000 * k / n
        aus.update(
            klasse=_klasse_aus_rate(rate),
            rate_je_1000=round(rate, 6),
            intervall_95_je_1000=[round(1000 * lo, 6), round(1000 * hi, 6)],
        )
    return aus


def klasse(
    sammler: Sammler,
    aufgabe: str,
    kanal: str | None = None,
    modell: str | None = None,
    modell_version: str | None = None,
    anbieter: str | None = None,
) -> dict[str, Any]:
    basis = {"aufgabe": aufgabe, "kanal": kanal}
    agent = {"modell": modell, "modell_version": modell_version, "anbieter": anbieter}
    aus: dict[str, Any] = {
        "aufgabe": aufgabe,
        "kanal": kanal,
        "agent": {k: v for k, v in agent.items() if v} or None,
        "stand": sammler.heute().isoformat(),
        "schwer_ab_eur": SCHWER_AB_EUR,
        "grenzen_je_1000": list(GRENZEN_JE_1000),
    }
    if aus["agent"]:
        eigen = _berechne(sammler, {**basis, **agent})
        if eigen["klasse"] is not None:
            return {**aus, **eigen, "grundlage": "agent", "ergebnis": "klasse"}
        aus["agent_unzureichend"] = True
    allgemein = _berechne(sammler, basis)
    if allgemein["klasse"] is None:
        return {**aus, **allgemein, "grundlage": "aufgabe", "ergebnis": "unzureichend"}
    return {**aus, **allgemein, "grundlage": "aufgabe", "ergebnis": "klasse"}
