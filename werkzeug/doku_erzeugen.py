# SPDX-License-Identifier: Apache-2.0
"""Erzeugt docs/TAXONOMIE.md aus den Achsendateien und der Abbildungstabelle.

Keine Zahl und kein Name von Hand: alles kommt aus taxonomie/v0. Eine Prüfung verlangt,
dass die Datei aktuell ist.
Aufruf: .venv/bin/python werkzeug/doku_erzeugen.py [Zieldatei]
"""

from __future__ import annotations

import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from lossledger.taxonomie import (  # noqa: E402
    lade,
    lade_abbildung,
    lade_rahmen,
    pruefe_abbildung,
)


def _zelle(z: object, namen: dict[str, str]) -> str:
    if z == "ohne_entsprechung":
        return "—"
    if z == "ungeprueft":
        return "ungeprüft"
    return "; ".join(f"{c}" for c in z)  # type: ignore[union-attr]


def text() -> str:
    tax, abb, rahmen = lade(), lade_abbildung(), lade_rahmen()
    b = pruefe_abbildung()
    werte = sum(len(f.werte) for f in tax.facetten.values())
    wert_rahmen = [r for r in rahmen.values() if r.werte]
    feld_rahmen = [r for r in rahmen.values() if r.felder]
    z = [
        "# Vorfalltaxonomie v0 — Übersicht",
        "",
        "Erzeugt aus `taxonomie/v0/` mit `werkzeug/doku_erzeugen.py`. Nicht von Hand ändern.",
        "",
        f"- Achsen: {len({f.achse for f in tax.facetten.values()})}, "
        f"Facetten: {len(tax.facetten)}, Werte: {werte}",
        f"- Abbildung: {b.zellen} Zellen, {b.ungeprueft} ungeprüft, "
        f"{b.ohne_entsprechung} ohne Entsprechung (—)",
        "- Rahmenwerke: " + "; ".join(f"`{r.id}` {r.titel}" for r in rahmen.values()),
        "",
        "Jede Facette verlangt genau einen Wert (Mehrfachfacetten eine Liste); »unbekannt« ist "
        "immer erlaubt, leer nie.",
        "",
    ]
    reihenfolge = "FUKSACPR"  # Reihenfolge der Achsen wie im PLAN
    for fid, f in sorted(tax.facetten.items(), key=lambda x: reihenfolge.index(x[1].achse)):
        art = "mehrere Werte" if f.mehrfach else "ein Wert"
        z += [f"## {fid} — {f.name_de} / {f.name_en} ({art})", ""]
        if f.exklusiv:
            z += [f"Nur allein: {', '.join(f.exklusiv)}.", ""]
        felder = abb["facetten"].get(fid, {})
        z.append("Feld in anderen Werken: " + "; ".join(
            f"{r.id}: {_zelle(felder.get(r.id), r.namen)}" for r in feld_rahmen
        ))
        z.append("")
        kopf = ["Code", "Name", "Definition"] + [r.id for r in wert_rahmen]
        z += ["| " + " | ".join(kopf) + " |", "|" + "---|" * len(kopf)]
        for w in f.werte.values():
            zeile = abb["werte"].get(w.code, {})
            z.append(
                f"| {w.code} | {w.name_de} / {w.name_en} | {w.definition} | "
                + " | ".join(_zelle(zeile.get(r.id), r.namen) for r in wert_rahmen)
                + " |"
            )
        z.append("")
    return "\n".join(z)


if __name__ == "__main__":
    ziel = Path(sys.argv[1]) if len(sys.argv) > 1 else WURZEL / "docs" / "TAXONOMIE.md"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(text(), encoding="utf-8")
