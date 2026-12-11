# SPDX-License-Identifier: Apache-2.0
"""Prüfen von Meldung und Expositionsmeldung; Ids, Pseudonym und Verwaltungsgeheimnis."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import secrets
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

import jsonschema

from . import personendaten
from .taxonomie import Taxonomie, lade

FORMAT_MELDUNG = "lossledger/meldung"
FORMAT_EXPOSITION = "lossledger/exposition"
FORMAT_ENTWURF = "lossledger/entwurf"
# Verweise, deren Form das Schema auf ein festes Muster begrenzt (kein Freitext, keine Namen). Der
# Personenfilter liest sie nicht: ihre Ziffern bestehen sonst manchmal zufällig die Luhn-Probe.
VERWEISE_MIT_MUSTER = frozenset({"drillbericht_ref"})


@cache
def schema(name: str) -> dict[str, Any]:
    text = resources.files("lossledger").joinpath(f"schema/{name}.schema.json").read_text(
        encoding="utf-8"
    )
    return json.loads(text)


@dataclass
class Ergebnis:
    art: str | None
    fehler: list[str] = field(default_factory=list)
    warnungen: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.fehler


def neue_meldung_id() -> str:
    return "M-" + secrets.token_hex(8)


def neues_verwaltungsgeheimnis() -> tuple[str, str]:
    """(Geheimnis, Feld `verwaltung`). Das Geheimnis bleibt beim Betreiber."""
    geheimnis = secrets.token_urlsafe(24)
    return geheimnis, verwaltungs_hash(geheimnis)


def verwaltungs_hash(geheimnis: str) -> str:
    return "sha256:" + hashlib.sha256(geheimnis.encode("utf-8")).hexdigest()


def pseudonym(salz: str, name: str) -> str:
    """Betreiber-Pseudonym. Ohne das Salz ist der Name nicht zurückzurechnen."""
    if len(salz) < 16:
        raise ValueError("Salz zu kurz (mindestens 16 Zeichen)")
    return "D-" + hashlib.sha256(f"{salz}\x00{name}".encode()).hexdigest()


@cache
def _validator(name: str) -> jsonschema.Draft202012Validator:
    return jsonschema.Draft202012Validator(schema(name))


def _schemafehler(dok: Any, name: str) -> list[str]:
    v = _validator(name)
    out = []
    for e in sorted(v.iter_errors(dok), key=lambda e: list(map(str, e.path))):
        ort = "/".join(map(str, e.path)) or "(Wurzel)"
        out.append(f"{ort}: {e.message}")
    return out


def _freitexte(dok: dict[str, Any]) -> list[tuple[str, str]]:
    texte = [("zusammenfassung", dok.get("zusammenfassung", ""))]
    agent = dok.get("agent", {})
    for k in ("orchestrierung", "werkzeug"):
        if k in agent:
            texte.append((f"agent.{k}", agent[k]))
    for k, v in dok.get("verweise", {}).items():
        if isinstance(v, str) and k not in VERWEISE_MIT_MUSTER:
            texte.append((f"verweise.{k}", v))
    return texte


def _codes(einordnung: dict[str, Any], fid: str) -> list[str]:
    v = einordnung.get(fid, [])
    return v if isinstance(v, list) else [v]


def _stimmigkeit(e: dict[str, Any]) -> list[str]:
    """Regeln zwischen Facetten. Nur, was ohne Zweifel widersprüchlich ist."""
    fehler = []
    sa, sb, pa = _codes(e, "SA"), _codes(e, "SB"), _codes(e, "PA")
    if "PA01" in pa:
        if not set(sb) <= {"SB00", "SB01"}:
            fehler.append("einordnung: Beinahe-Vorfall (PA01) mit Schadensbetrag über 0 €")
        if not set(sa) <= {"SA00", "SA11"}:
            fehler.append("einordnung: Beinahe-Vorfall (PA01) mit Schadenart")
    if "PA02" in pa and sa == ["SA11"]:
        fehler.append("einordnung: eingetretener Vorfall (PA02) mit »kein Schaden« (SA11)")
    if sa == ["SA11"] and not set(sb) <= {"SB00", "SB01"}:
        fehler.append("einordnung: »kein Schaden« (SA11) mit Schadensbetrag über 0 €")
    return fehler


def _hinweise(dok: dict[str, Any]) -> list[str]:
    e, verweise = dok.get("einordnung", {}), dok.get("verweise", {})
    w = []
    if _codes(e, "F") == ["F08"] and "hausregel_ref" not in verweise:
        w.append("F08 ohne verweise.hausregel_ref (Aro 02)")
    if _codes(e, "F")[:1] in (["F01"], ["F07"]) and "aktion_ref" not in verweise:
        w.append("F01/F07 ohne verweise.aktion_ref (Aro 10)")
    if _codes(e, "C") == ["C03"] and "mandat_ref" not in verweise:
        w.append("C03 ohne verweise.mandat_ref (Aro 05)")
    if dok.get("agent", {}).get("aufgabe", "").startswith("frei:"):
        w.append("agent.aufgabe ohne task_type_id (Aro 04); vergleichbar nur mit gleicher Freiform")
    return w


def pruefe_meldung(
    dok: Any, tax: Taxonomie | None = None, heute: dt.date | None = None
) -> Ergebnis:
    erg = Ergebnis("meldung", _schemafehler(dok, "meldung"))
    if not isinstance(dok, dict):
        return erg
    tax = tax or lade()
    heute = heute or dt.date.today()
    tag = dok.get("tag")
    if isinstance(tag, str):
        try:
            d = dt.date.fromisoformat(tag)
            if d > heute:
                erg.fehler.append(f"tag: {tag} liegt in der Zukunft")
            if dok.get("exposition_monat") != tag[:7]:
                erg.fehler.append("exposition_monat: muss der Monat von tag sein")
        except ValueError:
            erg.fehler.append(f"tag: {tag} ist kein Datum")
    if isinstance(dok.get("einordnung"), dict):
        erg.fehler.extend(tax.pruefe_einordnung(dok["einordnung"]))
        erg.fehler.extend(_stimmigkeit(dok["einordnung"]))
    for ort, text in _freitexte(dok):
        if isinstance(text, str):
            zeichen = personendaten.unzulaessiges_zeichen(text)
            if zeichen:
                erg.fehler.append(f"{ort}: unzulässiges Zeichen ({zeichen})")
            for t in personendaten.finde(text):
                erg.fehler.append(
                    f"{ort}: personenbezogene Angabe vermutet ({t.art}: {t.ausschnitt})"
                )
    erg.warnungen.extend(_hinweise(dok))
    return erg


def pruefe_exposition(
    dok: Any, tax: Taxonomie | None = None, heute: dt.date | None = None
) -> Ergebnis:
    erg = Ergebnis("exposition", _schemafehler(dok, "exposition"))
    if not isinstance(dok, dict):
        return erg
    tax = tax or lade()
    heute = heute or dt.date.today()
    monat = dok.get("monat")
    if isinstance(monat, str) and len(monat) == 7 and monat > heute.isoformat()[:7]:
        erg.fehler.append(f"monat: {monat} liegt in der Zukunft")
    kanal = dok.get("kanal")
    if isinstance(kanal, str) and kanal not in tax.facetten["K"].werte:
        erg.fehler.append(f"kanal: {kanal} gibt es in der Taxonomie nicht")
    if kanal == "K00":
        erg.fehler.append("kanal: Exposition braucht einen bekannten Kanal")
    return erg


def pruefe_entwurf(
    dok: Any, tax: Taxonomie | None = None, heute: dt.date | None = None
) -> Ergebnis:
    """Ein Entwurf aus einem Importer: Hülle gegen das Schema, die Meldung darin gegen die
    Meldungsregeln. Offene Felder (»unbekannt«) sind erlaubt; sie stehen in `offen`."""
    erg = Ergebnis("entwurf", _schemafehler(dok, "entwurf"))
    if erg.ok:
        innen = pruefe_meldung(dok["meldung"], tax, heute)
        erg.fehler += [f"meldung/{f}" for f in innen.fehler]
        erg.warnungen += innen.warnungen
        if dok["offen"]:
            erg.warnungen.append(f"noch offen: {', '.join(dok['offen'])}")
    return erg


def pruefe(dok: Any, tax: Taxonomie | None = None, heute: dt.date | None = None) -> Ergebnis:
    """Erkennt die Art am Feld `format`."""
    fmt = dok.get("format") if isinstance(dok, dict) else None
    if fmt == FORMAT_MELDUNG:
        return pruefe_meldung(dok, tax, heute)
    if fmt == FORMAT_EXPOSITION:
        return pruefe_exposition(dok, tax, heute)
    if fmt == FORMAT_ENTWURF:
        return pruefe_entwurf(dok, tax, heute)
    return Ergebnis(None, [f"format: unbekannt ({fmt!r})"])
