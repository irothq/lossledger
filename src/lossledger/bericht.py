# SPDX-License-Identifier: Apache-2.0
"""Berichte aus einer Meldung, erzeugt beim Betreiber: für den Versicherer und als Entwurf
der Meldung nach Art. 73 KI-Verordnung.

Ohne Marke, ohne Unterschrift, ohne Bestätigung: der Bericht gibt wieder, was der Betreiber
erklärt hat. Was die Meldung nicht hergibt, steht als »vom Betreiber zu ergänzen« da.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any

from .taxonomie import Rahmen, Taxonomie, lade, lade_abbildung, lade_rahmen

ERGAENZEN = "vom Betreiber zu ergänzen"


@dataclass
class Bericht:
    titel: str
    hinweis: str
    abschnitte: list[tuple[str, list[tuple[str, str]]]]


def _codes(e: dict[str, Any], fid: str) -> list[str]:
    v = e[fid]
    return v if isinstance(v, list) else [v]


def _name(tax: Taxonomie, code: str) -> str:
    return f"{tax.wert(code).name_de} ({code})"


def _namen(tax: Taxonomie, e: dict[str, Any], fid: str) -> str:
    return ", ".join(_name(tax, c) for c in _codes(e, fid))


def _abgebildet(abb: dict, rahmen: Rahmen, codes: list[str], praefix: str = "") -> list[str]:
    aus: list[str] = []
    for c in codes:
        zelle = abb["werte"].get(c, {}).get(rahmen.id)
        if isinstance(zelle, list):
            aus += [z for z in zelle if z.startswith(praefix) and z not in aus]
    return [rahmen.namen[z] for z in aus]


def versicherer(m: dict[str, Any], tax: Taxonomie | None = None) -> Bericht:
    tax = tax or lade()
    e, a = m["einordnung"], m["agent"]
    abb, rahmen = lade_abbildung(), lade_rahmen()
    govai = _abgebildet(abb, rahmen["govai"], _codes(e, "SA"))
    return Bericht(
        titel=f"Vorfallbericht {m['meldung_id']}",
        hinweis=(
            "Erklärung des Betreibers, aus seiner Meldung erzeugt. Nicht geprüft, kein Gutachten, "
            "keine Bestätigung, dass der Vorfall so geschah. Beträge nur als Band."
        ),
        abschnitte=[
            ("Vorfall", [
                ("Meldung", m["meldung_id"]),
                ("Tag", m["tag"]),
                ("Zusammenfassung", m["zusammenfassung"]),
                ("Umgebung", _namen(tax, e, "PU")),
                ("Ausgang", _namen(tax, e, "PA")),
            ]),
            ("Agent", [
                ("Modell", a["modell"]),
                ("Version", a["modell_version"]),
                ("Anbieter", a["anbieter"]),
                ("Orchestrierung", a.get("orchestrierung", "—")),
                ("Werkzeug", a.get("werkzeug", "—")),
                ("Aufgabe", a["aufgabe"]),
            ]),
            ("Einordnung", [
                ("Fehlerart", _namen(tax, e, "F")),
                ("Ursache", _namen(tax, e, "U")),
                ("Kanal", _namen(tax, e, "K")),
                ("Kette", _namen(tax, e, "C")),
            ]),
            ("Schaden", [
                ("Schadenart", _namen(tax, e, "SA")),
                ("Betragsband", _namen(tax, e, "SB")),
                ("Umkehrbarkeit", _namen(tax, e, "SR")),
                ("Entsprechung GovAI »harm type«", ", ".join(govai) or "—"),
            ]),
            ("Aufsicht", [
                ("Freigabe", _namen(tax, e, "AF")),
                ("Entdeckt durch", _namen(tax, e, "AD")),
                ("Entdeckungszeit", _namen(tax, e, "AL")),
            ]),
            ("Meldepflichten", [
                ("Art. 73 KI-Verordnung", _namen(tax, e, "RA")),
                ("Andere", _namen(tax, e, "RP")),
            ]),
        ],
    )


def art73_entwurf(m: dict[str, Any], tax: Taxonomie | None = None) -> Bericht:
    """Felder der Kommissionsvorlage (Entwurf 1.0.0), soweit die Meldung sie füllt."""
    tax = tax or lade()
    e, a = m["einordnung"], m["agent"]
    abb, rahmen = lade_abbildung(), lade_rahmen()
    r73 = rahmen["art73"]
    klassen = _abgebildet(abb, r73, _codes(e, "SA"), "1.2g:")
    ra = _codes(e, "RA")[0]
    if ra == "RA01":
        klasse = "; ".join(klassen) or f"{r73.namen['1.2g:other']} ({ERGAENZEN})"
        status = "Nach Angabe des Betreibers schwerwiegender Vorfall (RA01)."
    else:
        klasse = "—"
        status = (
            f"Nach Angabe des Betreibers nicht meldepflichtig ({_name(tax, ra)}). "
            "Der Entwurf dient nur der Ablage."
        )
    andere = [c for c in _codes(e, "RP") if c not in ("RP00", "RP01")]
    feld = r73.namen
    return Bericht(
        titel=f"Entwurf: Incident Report for Serious Incidents (AI Act) — {m['meldung_id']}",
        hinweis=(
            f"{status} Erzeugt aus der Meldung des Betreibers; keine Bestätigung des Vorfalls. "
            f"Grundlage: Vorlage der Kommission, {r73.stand} Die Vorlage selbst ist maßgeblich."
        ),
        abschnitte=[
            ("1 Administrative information", [
                (f"1.2b {feld['1.2b']}", m["tag"]),
                (f"1.2c {feld['1.2c']}", f"{ERGAENZEN} (Band: {_namen(tax, e, 'AL')})"),
                (f"1.2e {feld['1.2e']}", ERGAENZEN),
                (f"1.2g {feld['1.2g']}", klasse),
                (f"1.3.1 {feld['1.3.1']}", f"{ERGAENZEN} (Betreiber: Deployer)"),
                (f"1.3.5 {feld['1.3.5']}",
                 ", ".join(_name(tax, c) for c in andere) or _namen(tax, e, "RP")),
            ]),
            ("2 AI System information", [
                (f"2.2c {feld['2.2c']}", f"{a['modell']} ({a['anbieter']})"),
                (f"2.2g {feld['2.2g']}", a["modell_version"]),
            ]),
            ("3 Incident information", [
                (f"3.1 {feld['3.1']}",
                 f"{m['zusammenfassung']} — Fehlerart: {_namen(tax, e, 'F')}; "
                 f"Wirkung: {_namen(tax, e, 'SA')}, {_namen(tax, e, 'SB')}, "
                 f"{_namen(tax, e, 'SR')}; Ursache: {_namen(tax, e, 'U')}"),
                (f"3.2a {feld['3.2a']}", ERGAENZEN),
                (f"3.2b {feld['3.2b']}", ERGAENZEN),
                (f"3.2c {feld['3.2c']}", ERGAENZEN),
            ]),
            ("4 Provider analysis", [
                (f"4.2a {feld['4.2a']}", f"{_namen(tax, e, 'U')} ({ERGAENZEN})"),
            ]),
        ],
    )


def als_markdown(b: Bericht) -> str:
    zeilen = [f"# {b.titel}", "", f"> {b.hinweis}", ""]
    for titel, felder in b.abschnitte:
        zeilen += [f"## {titel}", "", "| Feld | Angabe |", "|---|---|"]
        for k, v in felder:
            zeilen.append(f"| {k} | {v.replace('|', '/')} |")
        zeilen.append("")
    return "\n".join(zeilen)


_CSS = """
:root{--text:#1b1b1b;--grau:#5a5a5a;--linie:#d4d4d4;--grund:#ffffff;--hinweis:#f4f4f0}
@media (prefers-color-scheme: dark){:root{--text:#ececec;--grau:#a8a8a8;--linie:#3c3c3c;
--grund:#161616;--hinweis:#222220}}
body{font:15px/1.5 system-ui,sans-serif;color:var(--text);background:var(--grund);
max-width:52rem;margin:2rem auto;padding:0 16px}
h1{font-size:1.35rem;margin:0 0 .75rem}h2{font-size:1.05rem;margin:1.6rem 0 .4rem}
.hinweis{background:var(--hinweis);border-left:3px solid var(--grau);padding:.6rem .8rem;
color:var(--grau)}
table{border-collapse:collapse;width:100%}td{border-top:1px solid var(--linie);
padding:.35rem .5rem;vertical-align:top}td:first-child{width:38%;color:var(--grau)}
@media print{body{margin:0;max-width:none}}
"""


def als_html(b: Bericht) -> str:
    e = html.escape
    teile = [
        "<!doctype html>",
        '<html lang="de"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(b.titel)}</title><style>{_CSS}</style></head><body>",
        f"<h1>{e(b.titel)}</h1>",
        f'<p class="hinweis">{e(b.hinweis)}</p>',
    ]
    for titel, felder in b.abschnitte:
        teile.append(f"<h2>{e(titel)}</h2><table>")
        teile += [f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>" for k, v in felder]
        teile.append("</table>")
    teile.append("</body></html>")
    return "\n".join(teile) + "\n"
