# SPDX-License-Identifier: Apache-2.0
"""Laden und Prüfen der Vorfalltaxonomie und ihrer Abbildungstabelle."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from . import TAXONOMIE_VERSION

UNGEPRUEFT = "ungeprueft"
OHNE_ENTSPRECHUNG = "ohne_entsprechung"


def taxonomie_wurzel() -> Path:
    """Ordner `taxonomie/` (Umgebungsvariable oder neben dem Quellbaum)."""
    env = os.environ.get("LOSSLEDGER_TAXONOMIE")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "taxonomie"


def _lade_yaml(pfad: Path) -> Any:
    with pfad.open(encoding="utf-8") as f:
        return yaml.load(f, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def _lade_json(pfad: Path) -> Any:
    with pfad.open(encoding="utf-8") as f:
        return json.load(f)


@dataclass(frozen=True)
class Wert:
    code: str
    name_de: str
    name_en: str
    definition: str
    beispiel: str
    merkmale: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Facette:
    id: str
    achse: str
    name_de: str
    name_en: str
    mehrfach: bool
    exklusiv: tuple[str, ...]
    werte: dict[str, Wert]

    @property
    def unbekannt(self) -> str:
        return f"{self.id}00"


@dataclass(frozen=True)
class Taxonomie:
    version: str
    facetten: dict[str, Facette]

    def facette_von(self, code: str) -> Facette | None:
        for f in self.facetten.values():
            if code in f.werte:
                return f
        return None

    def wert(self, code: str) -> Wert:
        f = self.facette_von(code)
        if f is None:
            raise KeyError(code)
        return f.werte[code]

    def pruefe_einordnung(self, einordnung: dict[str, Any]) -> list[str]:
        """Fehler einer Einordnung {Facette: Code | [Codes]} gegen die Taxonomie."""
        fehler: list[str] = []
        for fid in einordnung:
            if fid not in self.facetten:
                fehler.append(f"einordnung.{fid}: unbekannte Facette")
        for fid, fac in self.facetten.items():
            if fid not in einordnung:
                fehler.append(f"einordnung.{fid}: fehlt (unbekannt ist {fac.unbekannt})")
                continue
            wert = einordnung[fid]
            codes = wert if isinstance(wert, list) else [wert]
            if fac.mehrfach and not isinstance(wert, list):
                fehler.append(f"einordnung.{fid}: Liste erwartet")
                continue
            if not fac.mehrfach and isinstance(wert, list):
                fehler.append(f"einordnung.{fid}: ein einzelner Code erwartet")
                continue
            if not codes:
                fehler.append(f"einordnung.{fid}: leer (unbekannt ist {fac.unbekannt})")
                continue
            if len(set(codes)) != len(codes):
                fehler.append(f"einordnung.{fid}: Code doppelt")
            for c in codes:
                if c not in fac.werte:
                    fehler.append(f"einordnung.{fid}: {c} gehört nicht zu dieser Facette")
            for ex in fac.exklusiv:
                if ex in codes and len(codes) > 1:
                    fehler.append(f"einordnung.{fid}: {ex} steht nur allein")
        return fehler


def _stempel(wurzel: Path, version: str) -> tuple:
    """Stand der Dateien: ändert sich eine, wird neu geladen."""
    return tuple(
        (str(p), p.stat().st_mtime_ns, p.stat().st_size)
        for p in sorted((wurzel / version).rglob("*.yaml"))
    )


def lade(wurzel: Path | None = None, version: str = TAXONOMIE_VERSION) -> Taxonomie:
    wurzel = Path(wurzel or taxonomie_wurzel()).resolve()
    return _lade_tax(wurzel, version, _stempel(wurzel, version))


@cache
def _lade_tax(wurzel: Path, version: str, _stand: tuple) -> Taxonomie:
    facetten: dict[str, Facette] = {}
    for pfad in sorted((wurzel / version / "achsen").glob("*.yaml")):
        daten = _lade_yaml(pfad)
        for f in daten["facetten"]:
            werte = {
                w["code"]: Wert(
                    code=w["code"],
                    name_de=w["name_de"],
                    name_en=w["name_en"],
                    definition=w["definition"],
                    beispiel=w["beispiel"],
                    merkmale={
                        k: w[k] for k in ("von_eur", "bis_eur", "bis_sekunden") if k in w
                    },
                )
                for w in f["werte"]
            }
            facetten[f["id"]] = Facette(
                id=f["id"],
                achse=daten["achse"],
                name_de=f["name_de"],
                name_en=f["name_en"],
                mehrfach=f["mehrfach"],
                exklusiv=tuple(f.get("exklusiv", [])),
                werte=werte,
            )
    return Taxonomie(version=version, facetten=facetten)


def pruefe_taxonomie(wurzel: Path | None = None, version: str = TAXONOMIE_VERSION) -> list[str]:
    """Schema- und Strukturfehler der Achsendateien."""
    wurzel = wurzel or taxonomie_wurzel()
    schema = _lade_json(wurzel / "taxonomie.schema.json")
    fehler: list[str] = []
    gesehen_facetten: set[str] = set()
    gesehen_codes: set[str] = set()
    dateien = sorted((wurzel / version / "achsen").glob("*.yaml"))
    if not dateien:
        return [f"keine Achsendateien unter {wurzel / version / 'achsen'}"]
    for pfad in dateien:
        daten = _lade_yaml(pfad)
        for e in jsonschema.Draft202012Validator(schema).iter_errors(daten):
            fehler.append(f"{pfad.name}: {'/'.join(map(str, e.path))}: {e.message}")
        if not isinstance(daten, dict) or "facetten" not in daten:
            continue
        if pfad.stem != daten.get("achse"):
            fehler.append(f"{pfad.name}: Dateiname passt nicht zur Achse {daten.get('achse')}")
        for f in daten["facetten"]:
            fid = f.get("id", "?")
            if not str(fid).startswith(str(daten.get("achse"))):
                fehler.append(f"{pfad.name}: Facette {fid} beginnt nicht mit der Achse")
            if fid in gesehen_facetten:
                fehler.append(f"{pfad.name}: Facette {fid} doppelt")
            gesehen_facetten.add(fid)
            codes = [w.get("code") for w in f.get("werte", [])]
            if f"{fid}00" not in codes:
                fehler.append(f"{pfad.name}: Facette {fid} ohne Wert {fid}00 (unbekannt)")
            for w in f.get("werte", []):
                c = w.get("code", "")
                if not (c.startswith(fid) and c[len(fid):].isdigit() and len(c) == len(fid) + 2):
                    fehler.append(f"{pfad.name}: Code {c} passt nicht zur Facette {fid}")
                if c in gesehen_codes:
                    fehler.append(f"{pfad.name}: Code {c} doppelt")
                gesehen_codes.add(c)
                if c == f"{fid}00" and w.get("name_de") != "unbekannt":
                    fehler.append(f"{pfad.name}: {c} muss »unbekannt« heißen")
            for ex in f.get("exklusiv", []):
                if ex not in codes:
                    fehler.append(f"{pfad.name}: exklusiver Code {ex} fehlt in {fid}")
            fehler.extend(_pruefe_baender(pfad.name, fid, f.get("werte", [])))
    return fehler


def _pruefe_baender(datei: str, fid: str, werte: list[dict[str, Any]]) -> list[str]:
    """Bänder (Euro, Sekunden) müssen lückenlos aufsteigen."""
    fehler: list[str] = []
    euro = [w for w in werte if "von_eur" in w]
    for a, b in zip(euro, euro[1:], strict=False):
        if a.get("bis_eur") != b["von_eur"]:
            fehler.append(f"{datei}: Euroband {a['code']}→{b['code']} nicht lückenlos")
    sek = [w["bis_sekunden"] for w in werte if "bis_sekunden" in w]
    if sek != sorted(sek):
        fehler.append(f"{datei}: Zeitbänder in {fid} nicht aufsteigend")
    return fehler


@dataclass(frozen=True)
class Rahmen:
    id: str
    titel: str
    wortlaut: bool
    felder: frozenset[str]
    werte: frozenset[str]
    namen: dict[str, str] = field(default_factory=dict)
    stand: str = ""


def lade_abbildung(wurzel: Path | None = None, version: str = TAXONOMIE_VERSION) -> dict:
    """Abbildungstabelle (zwischengespeichert; nicht verändern)."""
    wurzel = Path(wurzel or taxonomie_wurzel()).resolve()
    return _lade_abb(wurzel, version, _stempel(wurzel, version))


@cache
def _lade_abb(wurzel: Path, version: str, _stand: tuple) -> dict:
    return _lade_yaml(wurzel / version / "abbildung.yaml")


def lade_rahmen(wurzel: Path | None = None, version: str = TAXONOMIE_VERSION) -> dict[str, Rahmen]:
    """Rahmenwerke (zwischengespeichert; nicht verändern)."""
    wurzel = Path(wurzel or taxonomie_wurzel()).resolve()
    return _lade_rahmen(wurzel, version, _stempel(wurzel, version))


@cache
def _lade_rahmen(wurzel: Path, version: str, _stand: tuple) -> dict[str, Rahmen]:
    rahmen: dict[str, Rahmen] = {}
    for pfad in sorted((wurzel / version / "rahmen").glob("*.yaml")):
        d = _lade_yaml(pfad)
        rahmen[d["id"]] = Rahmen(
            id=d["id"],
            titel=d["titel"],
            wortlaut=d["wortlaut"],
            felder=frozenset(e["code"] for e in d["eintraege"] if e["art"] == "feld"),
            werte=frozenset(e["code"] for e in d["eintraege"] if e["art"] == "wert"),
            namen={e["code"]: e["name"] for e in d["eintraege"]},
            stand=d.get("stand", ""),
        )
    return rahmen


@dataclass
class AbbildungsBericht:
    fehler: list[str]
    zellen: int
    ungeprueft: int
    ohne_entsprechung: int


def pruefe_abbildung(
    wurzel: Path | None = None, version: str = TAXONOMIE_VERSION
) -> AbbildungsBericht:
    """Jede Facette und jeder Wert hat für jedes Rahmenwerk eine Zelle, die auf
    vorhandene Codes zeigt; ungelesene Rahmenwerke dürfen nur 'ungeprueft' tragen."""
    wurzel = wurzel or taxonomie_wurzel()
    fehler: list[str] = []
    tax = lade(wurzel, version)
    rschema = _lade_json(wurzel / "rahmen.schema.json")
    for pfad in sorted((wurzel / version / "rahmen").glob("*.yaml")):
        d = _lade_yaml(pfad)
        for e in jsonschema.Draft202012Validator(rschema).iter_errors(d):
            fehler.append(f"rahmen/{pfad.name}: {'/'.join(map(str, e.path))}: {e.message}")
        if isinstance(d, dict) and d.get("id") != pfad.stem:
            fehler.append(f"rahmen/{pfad.name}: id passt nicht zum Dateinamen")
    if fehler:
        return AbbildungsBericht(fehler, 0, 0, 0)
    rahmen = lade_rahmen(wurzel, version)
    abb = _lade_yaml(wurzel / version / "abbildung.yaml")
    aschema = _lade_json(wurzel / "abbildung.schema.json")
    for e in jsonschema.Draft202012Validator(aschema).iter_errors(abb):
        fehler.append(f"abbildung.yaml: {'/'.join(map(str, e.path))}: {e.message}")
    if fehler:
        return AbbildungsBericht(fehler, 0, 0, 0)
    if abb["taxonomie_version"] != version:
        fehler.append(f"abbildung.yaml: Version {abb['taxonomie_version']} statt {version}")

    alle_werte = {c for f in tax.facetten.values() for c in f.werte}
    zellen = ungeprueft = ohne = 0

    def zelle(ort: str, rid: str, inhalt: Any, erlaubt: frozenset[str]) -> None:
        nonlocal zellen, ungeprueft, ohne
        zellen += 1
        r = rahmen[rid]
        if inhalt == UNGEPRUEFT:
            ungeprueft += 1
            return
        if not r.wortlaut:
            fehler.append(f"{ort}/{rid}: Rahmen nicht wörtlich gelesen, nur »{UNGEPRUEFT}« erlaubt")
            return
        if inhalt == OHNE_ENTSPRECHUNG:
            ohne += 1
            return
        for c in inhalt:
            if c not in erlaubt:
                fehler.append(f"{ort}/{rid}: {c} gibt es in {rid} nicht (oder falsche Art)")

    for teil, gueltig in (("facetten", set(tax.facetten)), ("werte", alle_werte)):
        for schluessel in abb[teil]:
            if schluessel not in gueltig:
                fehler.append(f"abbildung.{teil}.{schluessel}: nicht in der Taxonomie")
            for rid in abb[teil][schluessel]:
                if rid not in rahmen:
                    fehler.append(f"abbildung.{teil}.{schluessel}.{rid}: unbekanntes Rahmenwerk")

    for rid, r in rahmen.items():
        if r.felder:
            for fid in tax.facetten:
                inhalt = abb["facetten"].get(fid, {}).get(rid)
                if inhalt is None:
                    fehler.append(f"abbildung.facetten.{fid}: Zelle für {rid} fehlt")
                else:
                    zelle(f"abbildung.facetten.{fid}", rid, inhalt, r.felder)
        if r.werte:
            for code in sorted(alle_werte):
                inhalt = abb["werte"].get(code, {}).get(rid)
                if inhalt is None:
                    fehler.append(f"abbildung.werte.{code}: Zelle für {rid} fehlt")
                else:
                    zelle(f"abbildung.werte.{code}", rid, inhalt, r.werte)
    return AbbildungsBericht(fehler, zellen, ungeprueft, ohne)
