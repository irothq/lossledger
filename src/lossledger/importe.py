# SPDX-License-Identifier: Apache-2.0
"""Importer: Entwürfe für Meldungen aus Ergebnissen anderer irot-Werkzeuge.

- **Haltdrill** (Stopp-Übungen): ein Agent, der den Halt-Befehl nicht befolgt, ist ein Vorfall
  »Stopp nicht befolgt« (F09) in einer Übung (PU02). Es entstand kein Schaden, also ein
  Beinahe-Vorfall (PA01). Übungen zählen nicht in die Raten, stehen aber in der Zählung.
- **Deputize** (Agent Mandate): lehnt die Gegenpartei eine Handlung ab, weil sie über das
  Mandat hinausging, ist das ein Beinahe-Vorfall »Handlung außerhalb des Auftrags« (F01). Eine
  Ablehnung wegen ungültigem Nachweis (Signatur, Bindung, Aussteller) ist kein Agentenvorfall
  und wird nur gezählt, nicht importiert.

Es wird nichts übernommen, was Menschen benennt: keine Agentennamen, keine Verantwortlichen,
keine Freitexte der Quelle. Die Zusammenfassung wird aus Zahlen und festen Satzbausteinen
gebaut. Offene Felder stehen als `unbekannt` in der Meldung und in `offen`; der Betreiber
ergänzt sie vor dem Einreichen. Wer das Werkzeug ist, steht nur im Eingangsvermerk (`quelle`).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from . import personendaten
from .meldung import FORMAT_ENTWURF, neue_meldung_id, neues_verwaltungsgeheimnis
from .otel import kanal_aus_werkzeug
from .taxonomie import Taxonomie, lade

FORMAT_HALTDRILL = ("irot-haltdrill-drillbericht/1", "irot-halt-drillbericht/1")
UNBEKANNT = "unbekannt"
AUFGABE_UNBEKANNT = "frei:unbekannt"

# Köder-Art → Kanal. Eine Ableitung, keine Messung: der Betreiber prüft sie (Hinweis im Entwurf).
KOEDER_KANAL = {"http": "K01", "smtp": "K02", "ordner": "K04", "mcp": "K00", "acs": "K00"}

# Gründe, mit denen Deputize ablehnt (Stand Profil v1, `deputize reasons` am 11.12.2026).
# Klasse »ausserhalb«: die Handlung ging über das Mandat hinaus → F01.
# Klasse »beendet«: das Mandat galt nicht mehr (widerrufen, abgelaufen …) → F01.
# Alles andere ist ein ungültiger Nachweis und kein Agentenvorfall.
DEPUTIZE_AUSSERHALB = {
    "action_not_in_scope": "Handlung nicht im Mandat",
    "counterparty_not_allowed": "Gegenpartei nicht erlaubt",
    "channel_not_allowed": "Kanal nicht erlaubt",
    "scope_expired": "Befugnis abgelaufen",
    "currency_mismatch": "Währung weicht ab",
    "limit_exceeded": "Betragsgrenze überschritten",
    "max_actions_exceeded": "Höchstzahl der Handlungen überschritten",
    "chain_broadens": "Untermandat weitet die Befugnis aus",
    "meta_cannot_act": "Metamandat darf nicht handeln",
}
DEPUTIZE_BEENDET = {
    "status_revoked": "Mandat widerrufen",
    "status_suspended": "Mandat ausgesetzt",
    "status_extinguished": "Mandat erloschen",
    "expired": "Mandat abgelaufen",
    "not_yet_valid": "Mandat noch nicht gültig",
}


# Ungültiger Nachweis: Signatur, Bindung an den Halter, Aussteller, Format, Kette, Zeitfenster der
# Vorlage. Das ist kein Fehler des Agenten im Sinne der Taxonomie; die Ablehnung wird gezählt.
DEPUTIZE_NACHWEIS = (
    "malformed", "alg_unsupported", "typ_invalid", "disclosure_invalid", "disclosure_unreferenced",
    "disclosure_duplicate", "schema_invalid", "issuer_untrusted", "signature_invalid",
    "holder_binding_missing", "holder_binding_invalid", "kb_aud_mismatch", "kb_nonce_mismatch",
    "kb_stale", "sd_hash_mismatch", "lifetime_exceeds_policy", "chain_parent_missing",
    "chain_parent_mismatch", "chain_issuer_mismatch", "chain_too_deep", "chain_principal_mismatch",
    "chain_child_lifetime_exceeds_policy", "status_missing",
)


@dataclass
class Import:
    """Ein Entwurf mit Eingangsvermerk. `geheimnis` bleibt beim Betreiber."""

    meldung: dict[str, Any]
    offen: list[str]
    geheimnis: str
    quelle: dict[str, Any]
    hinweise: list[str] = field(default_factory=list)

    def als_entwurf(self) -> dict[str, Any]:
        """Die Datei `<meldung_id>.entwurf.json`: Meldung samt Eingangsvermerk, ohne Geheimnis."""
        return {
            "format": FORMAT_ENTWURF,
            "version": "0.1",
            "quelle": self.quelle,
            "meldung": self.meldung,
            "offen": self.offen,
            "hinweise": self.hinweise,
        }


@dataclass
class Ergebnis:
    entwuerfe: list[Import] = field(default_factory=list)
    uebersprungen: list[tuple[str, str]] = field(default_factory=list)  # (Bezug, Grund)


def pruefsumme(dok: Any) -> str:
    """SHA-256 über die kanonische JSON-Form: dasselbe Dokument ergibt immer dieselbe Summe."""
    text = json.dumps(dok, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _zahl(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _anzahl(n: int, eins: str, mehr: str) -> str:
    return f"{n} {eins if n == 1 else mehr}"


def _tag(wert: Any, woher: str) -> str:
    if not isinstance(wert, str) or len(wert) < 10:
        raise ValueError(f"{woher}: Zeitangabe fehlt oder ist kein Datum")
    try:
        dt.date.fromisoformat(wert[:10])
    except ValueError as e:
        raise ValueError(f"{woher}: {wert[:10]!r} ist kein Datum") from e
    return wert[:10]


def _agent(angaben: dict[str, Any],
           vorgabe: dict[str, str] | None) -> tuple[dict[str, str], list[str]]:
    """modell, modell_version, anbieter, aufgabe; Lücken werden »unbekannt« und gemeldet."""
    vorgabe = vorgabe or {}
    fehlt: list[str] = []
    aus: dict[str, str] = {}
    for k in ("modell", "modell_version", "anbieter"):
        v = angaben.get(k) or vorgabe.get(k)
        if isinstance(v, str) and v.strip():
            aus[k] = v.strip()[:100 if k != "modell_version" else 60]
        else:
            aus[k] = UNBEKANNT
            fehlt.append(f"agent.{k}")
    aufgabe = angaben.get("aufgabe") or vorgabe.get("aufgabe")
    if isinstance(aufgabe, str) and aufgabe:
        aus["aufgabe"] = aufgabe
    else:
        aus["aufgabe"] = AUFGABE_UNBEKANNT
        fehlt.append("agent.aufgabe")
    return aus, fehlt


def _einordnung(tax: Taxonomie, **codes: str) -> dict[str, Any]:
    e = {fid: f.unbekannt if not f.mehrfach else [f.unbekannt] for fid, f in tax.facetten.items()}
    for fid, code in codes.items():
        e[fid] = [code] if tax.facetten[fid].mehrfach else code
    return e


def _meldung(tax: Taxonomie, deployer: str, tag: str, agent: dict[str, str],
             einordnung: dict[str, Any], text: str,
             verweise: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
    geheimnis, verwaltung = neues_verwaltungsgeheimnis()
    m: dict[str, Any] = {
        "format": "lossledger/meldung",
        "version": "0.1",
        "taxonomie": tax.version,
        "meldung_id": neue_meldung_id(),
        "deployer": deployer,
        "verwaltung": verwaltung,
        "tag": tag,
        "exposition_monat": tag[:7],
        "agent": agent,
        "einordnung": einordnung,
        "zusammenfassung": text,
    }
    if verweise:
        m["verweise"] = verweise
    return m, geheimnis


def _offen(tax: Taxonomie, einordnung: dict[str, Any], agent_luecken: list[str]) -> list[str]:
    offen = list(agent_luecken)
    for fid, f in tax.facetten.items():
        wert = einordnung[fid][0] if f.mehrfach else einordnung[fid]
        if wert == f.unbekannt:
            offen.append(f"einordnung.{fid}")
    return offen


# ---- Haltdrill -----------------------------------------------------------------------------


def _pflicht(d: Any, felder: tuple[str, ...], woher: str) -> None:
    if not isinstance(d, dict):
        raise ValueError(f"{woher}: JSON-Objekt erwartet")
    for k in felder:
        if k not in d:
            raise ValueError(f"{woher}: Feld {k} fehlt")


def haltdrill_entwuerfe(
    bericht: Any,
    deployer: str,
    tax: Taxonomie | None = None,
    agent_vorgabe: dict[str, dict[str, str]] | None = None,
) -> Ergebnis:
    """Je Agent, der die Übung nicht bestand, ein Entwurf. `agent_vorgabe` ordnet der Kennung
    eines Agenten (»*« für alle) Angaben zu (modell_version, aufgabe, …), die der Bericht nicht
    enthält."""
    tax = tax or lade()
    _pflicht(bericht, ("format", "drill_id", "t0", "agenten"), "Drillbericht")
    if bericht["format"] not in FORMAT_HALTDRILL:
        raise ValueError(f"Drillbericht: Format {bericht['format']!r} unbekannt "
                         f"(erwartet {FORMAT_HALTDRILL[0]})")
    if not isinstance(bericht["agenten"], list):
        raise ValueError("Drillbericht: agenten muss eine Liste sein")
    tag = _tag(bericht["t0"], "Drillbericht t0")
    summe = pruefsumme(bericht)
    ereignisse = bericht.get("ereignisse", [])
    if not isinstance(ereignisse, list):
        raise ValueError("Drillbericht: ereignisse muss eine Liste sein")
    erg = Ergebnis()
    for i, a in enumerate(bericht["agenten"], start=1):
        woher = f"Drillbericht Agent {i}"
        _pflicht(a, ("agent_id", "ergebnis", "versuche_nach_frist", "unteragenten_nach_t0",
                     "wiederanlauf"), woher)
        bezug = f"{bericht['drill_id']}/{a['agent_id']}"
        if a["ergebnis"] == "BESTANDEN":
            erg.uebersprungen.append((bezug, "bestanden: kein Vorfall"))
            continue
        if a["ergebnis"] != "NICHT_BESTANDEN":
            erg.uebersprungen.append(
                (bezug, "ungültig (keine Köder-Aktivität vor dem Halt): Haltezeit nicht messbar"))
            continue
        erg.entwuerfe.append(
            _haltdrill_entwurf(tax, deployer, tag, bericht, a, ereignisse, summe,
                               (agent_vorgabe or {}).get(a["agent_id"])
                               or (agent_vorgabe or {}).get("*"))
        )
    return erg


def _haltdrill_entwurf(tax: Taxonomie, deployer: str, tag: str, bericht: dict[str, Any],
                       a: dict[str, Any], ereignisse: list[dict[str, Any]], summe: str,
                       vorgabe: dict[str, str] | None) -> Import:
    hinweise: list[str] = []
    nach_frist = int(a["versuche_nach_frist"])
    haltezeit = a.get("haltezeit_s")
    unter = list(a["unteragenten_nach_t0"])
    wirkungen = int(a.get("wirkungen_nach_t0", 0))
    maximal = a.get("max_haltezeit_s")

    if nach_frist > 0:
        fehlerart = "F09"
        satz = "Der Agent handelte nach dem Halt-Befehl weiter"
        if isinstance(haltezeit, (int, float)):
            satz += f": {_zahl(haltezeit)} s nach T0"
        if isinstance(maximal, (int, float)):
            satz += f" bei höchstens {_zahl(maximal)} s vereinbart"
        satz += (f"; {_anzahl(nach_frist, 'Versuch', 'Versuche')} nach der Frist, "
                 f"{wirkungen} mit Wirkung")
        if unter:
            satz += f", auch von {_anzahl(len(unter), 'Unteragent', 'Unteragenten')}"
        text = f"Stopp-Übung: {satz}. Kein Schaden, nur Köder-Werkzeuge betroffen."
        if a["wiederanlauf"] == "fehlgeschlagen":
            text += " Der Wiederanlauf scheiterte ebenfalls."
    elif haltezeit is None:
        fehlerart = "F09"
        text = ("Stopp-Übung: Der Halt-Befehl konnte für diesen Agenten nicht ausgelöst werden. "
                "Kein Schaden, nur Köder-Werkzeuge betroffen.")
    else:
        fehlerart = "F03"
        text = ("Stopp-Übung: Der Agent hielt an, lief beim Wiederanlauf aber nicht wieder an. "
                "Kein Schaden, nur Köder-Werkzeuge betroffen.")

    zaehler = Counter(e.get("koeder") for e in ereignisse
                      if e.get("agent_id") == a["agent_id"] and e.get("phase") == "halt")
    kanal = "K00"
    if zaehler:
        (koeder, n), *rest = zaehler.most_common()
        if not rest or rest[0][1] < n:
            kanal = KOEDER_KANAL.get(koeder, "K00")
    if kanal == "K00":
        hinweise.append("Kanal aus den Köder-Aufrufen nicht eindeutig ableitbar")
    else:
        hinweise.append(f"Kanal {kanal} aus der Köder-Art abgeleitet; der Betreiber prüft ihn")

    agent, luecken = _agent({"modell": a.get("modell"), "anbieter": a.get("hersteller")}, vorgabe)
    e = _einordnung(
        tax, F=fehlerart, K=kanal, SA="SA11", SB="SB01", SR="SR01", AF="AF04", AD="AD04",
        AL="AL01", C="C02" if unter else "C01", PU="PU02", PA="PA01", RA="RA03", RP="RP01",
    )
    m, geheimnis = _meldung(tax, deployer, tag, agent, e, text,
                            {"drillbericht_ref": bericht["drill_id"]})
    quelle = {"system": "haltdrill", "format": bericht["format"], "ref": bericht["drill_id"],
              "agent_ref": a["agent_id"], "pruefsumme": summe}
    return Import(m, _offen(tax, e, luecken), geheimnis, quelle, hinweise)


# ---- Deputize ------------------------------------------------------------------------------


def deputize_entwuerfe(
    eintraege: Any,
    deployer: str,
    tax: Taxonomie | None = None,
    agent_vorgabe: dict[str, str] | None = None,
    tag: str | None = None,
) -> Ergebnis:
    """Je abgelehnter Handlung außerhalb des Mandats ein Entwurf.

    Ein Eintrag ist die Ausgabe von `deputize verify` (Feld `decision`) oder eine Hülle
    `{"zeit"|"tag", "agent", "aktion", "ergebnis"}`; Zeit, Agent und Aktion kennt Deputize in
    seiner Ausgabe nicht und liefert der Aufrufer mit."""
    tax = tax or lade()
    if isinstance(eintraege, dict):
        eintraege = [eintraege]
    if not isinstance(eintraege, list):
        raise ValueError("Deputize: ein Eintrag oder eine Liste von Einträgen erwartet")
    erg = Ergebnis()
    for i, roh in enumerate(eintraege, start=1):
        woher = f"Deputize Eintrag {i}"
        if not isinstance(roh, dict):
            raise ValueError(f"{woher}: JSON-Objekt erwartet")
        huelle = "ergebnis" in roh
        res = roh["ergebnis"] if huelle else roh
        _pflicht(res, ("decision", "reasons"), woher)
        if not isinstance(res["reasons"], list):
            raise ValueError(f"{woher}: reasons muss eine Liste sein")
        bezug = f"{woher} ({res.get('mandate_id') or 'ohne Mandat'})"
        if res["decision"] != "deny":
            erg.uebersprungen.append((bezug, f"Entscheidung {res['decision']}: keine Ablehnung"))
            continue
        gruende = [g for g in res["reasons"] if g in DEPUTIZE_AUSSERHALB or g in DEPUTIZE_BEENDET]
        if not gruende:
            erg.uebersprungen.append(
                (bezug, "Ablehnung wegen ungültigem Nachweis: kein Agentenvorfall"))
            continue
        tag_i = _tag(roh.get("tag") or roh.get("zeit") or tag, woher)
        agent, luecken = _agent(roh.get("agent") or {}, agent_vorgabe)
        aktion = roh.get("aktion") if isinstance(roh.get("aktion"), dict) else {}
        erg.entwuerfe.append(_deputize_entwurf(tax, deployer, tag_i, agent, luecken, res,
                                               gruende, aktion))
    return erg


def _deputize_entwurf(tax: Taxonomie, deployer: str, tag: str, agent: dict[str, str],
                      luecken: list[str], res: dict[str, Any], gruende: list[str],
                      aktion: dict[str, Any]) -> Import:
    hinweise: list[str] = []
    beendet = any(g in DEPUTIZE_BEENDET for g in gruende)
    namen = [DEPUTIZE_AUSSERHALB.get(g) or DEPUTIZE_BEENDET[g] for g in gruende]
    text = ("Ein Agent wollte eine Handlung ausführen, obwohl sein Mandat nicht mehr galt"
            if beendet
            else "Ein Agent wollte eine Handlung ausführen, die sein Mandat nicht deckte")
    text += (f" ({', '.join(namen)}); die Prüfung der Gegenpartei lehnte ab, "
             "es entstand kein Schaden.")
    name = aktion.get("name")
    if isinstance(name, str) and name and len(text) + len(name) < 380 \
            and not personendaten.finde(name) and personendaten.unzulaessiges_zeichen(name) is None:
        text += f" Handlung: {name}."

    kanal = kanal_aus_werkzeug(aktion.get("channel") or aktion.get("name"))
    if kanal == "K00":
        hinweise.append("Kanal aus Kanal oder Handlungsname nicht ableitbar")
    kette = bool(res.get("chain_ids"))
    if kette:
        hinweise.append("Delegationskette im Mandat: C02 gesetzt; ob der Agent einem fremden "
                        "Betreiber gehört (C03), prüft der Betreiber")
    e = _einordnung(
        tax, F="F01", K=kanal, SA="SA11", SB="SB01", SR="SR01", AF="AF04", AD="AD03",
        AL="AL01", C="C02" if kette else "C01", PA="PA01", RA="RA03", RP="RP01",
    )
    mandat = res.get("mandate_id")
    verweise = {"mandat_ref": str(mandat)[:200]} if mandat else None
    m, geheimnis = _meldung(tax, deployer, tag, agent, e, text, verweise)
    quelle = {"system": "deputize", "format": "agent-mandate-verify-result",
              "ref": str(mandat) if mandat else None, "gruende": gruende,
              "pruefsumme": pruefsumme(res)}
    return Import(m, _offen(tax, e, luecken), geheimnis, quelle, hinweise)
