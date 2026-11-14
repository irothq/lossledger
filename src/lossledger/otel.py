# SPDX-License-Identifier: Apache-2.0
"""Entwurf einer Meldung aus OpenTelemetry-Spuren (OTLP/JSON, GenAI-Semantik).

Gelesen werden nur Namen, Zeiten und geschlossene Werte: Modell, Anbieter, Werkzeugname,
Umgebung und die eigenen Ereignisse `lossledger.*`. Inhalte (Prompts, Antworten,
Werkzeugargumente, Fehlermeldungen) werden nie übernommen. Was sich nicht ableiten lässt,
bleibt »unbekannt« und steht in `offen`; der Betreiber ergänzt und schickt ab.

Eigene Ereignisse (span events), die ein Betreiber in seine Spuren schreibt:
  lossledger.vorfall          markiert den Vorfall; optional lossledger.fehlerart (F-Code)
                                  und lossledger.ausgang (PA-Code)
  lossledger.mensch.freigabe  lossledger.entscheidung = erteilt | verweigert
  lossledger.mensch.hinweis   ein Mensch wurde benachrichtigt
  lossledger.mensch.eingriff  ein Mensch oder eine Überwachung hat eingegriffen;
                                  lossledger.entdeckt_durch = mensch_intern | kunde |
                                  ueberwachung | pruefung | spaeter
Ressourcenattribut lossledger.aufgabe trägt die task_type_id (Aro 04).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from .meldung import neue_meldung_id, neues_verwaltungsgeheimnis
from .taxonomie import Taxonomie, lade

EV_VORFALL = "lossledger.vorfall"
EV_FREIGABE = "lossledger.mensch.freigabe"
EV_HINWEIS = "lossledger.mensch.hinweis"
EV_EINGRIFF = "lossledger.mensch.eingriff"

ENTDECKT = {
    "mensch_intern": "AD01",
    "kunde": "AD02",
    "ueberwachung": "AD03",
    "pruefung": "AD04",
    "spaeter": "AD05",
}

UMGEBUNG = {
    "PU01": {"production", "prod", "produktion", "live"},
    "PU02": {"test", "testing", "staging", "stage", "dev", "development", "qa", "uebung", "drill"},
}

# Stichworte im Werkzeugnamen → Kanal. Reihenfolge zählt: das erste Stichwort gewinnt.
KANAL_STICHWORTE: list[tuple[str, tuple[str, ...]]] = [
    ("K03", ("pay", "zahl", "ueberweis", "überweis", "sepa", "stripe", "invoice_pay")),
    ("K02", ("mail", "smtp", "message", "nachricht", "slack", "teams", "sms", "chat_send")),
    ("K07", ("robot", "roboter", "plc", "sps", "cnc", "motion", "agv", "fts", "arm")),
    ("K06", ("git", "deploy", "shell", "exec", "kubectl", "terraform", "build", "migrat")),
    ("K04", ("file", "datei", "fs.", "fs_", "upload", "s3", "storage")),
    ("K05", ("browser", "web", "http", "fetch", "navigate", "url")),
    ("K01", ("erp", "sql", "db", "database", "order", "bestell", "buchung", "lager", "crm")),
]

# Inhalte, die nie in einen Entwurf gelangen (Prüfung in test_otel).
INHALTSATTRIBUTE = (
    "gen_ai.input.messages",
    "gen_ai.output.messages",
    "gen_ai.system_instructions",
    "gen_ai.tool.call.arguments",
    "gen_ai.tool.call.result",
    "gen_ai.prompt",
    "gen_ai.completion",
)


@dataclass
class Span:
    trace_id: str
    span_id: str
    parent_id: str
    name: str
    kind: str
    start: int
    ende: int
    attribute: dict[str, Any]
    ereignisse: list[tuple[str, int, dict[str, Any]]]
    ressource: dict[str, Any]

    @property
    def operation(self) -> str:
        op = self.attribute.get("gen_ai.operation.name")
        if op:
            return str(op)
        return self.name.split(" ", 1)[0]


@dataclass
class Entwurf:
    meldung: dict[str, Any]
    offen: list[str]
    geheimnis: str
    hinweise: list[str] = field(default_factory=list)


def _wert(v: dict[str, Any]) -> Any:
    for k in ("stringValue", "boolValue", "doubleValue"):
        if k in v:
            return v[k]
    if "intValue" in v:
        return int(v["intValue"])
    if "arrayValue" in v:
        return [_wert(x) for x in v["arrayValue"].get("values", [])]
    return None


def _attr(liste: list[dict[str, Any]] | None) -> dict[str, Any]:
    return {a["key"]: _wert(a.get("value", {})) for a in (liste or [])}


def _kind(k: Any) -> str:
    namen = {1: "INTERNAL", 2: "SERVER", 3: "CLIENT", 4: "PRODUCER", 5: "CONSUMER"}
    if isinstance(k, int):
        return namen.get(k, "UNSPECIFIED")
    return str(k or "").removeprefix("SPAN_KIND_") or "UNSPECIFIED"


def lies_otlp(dok: dict[str, Any]) -> list[Span]:
    """Spans aus OTLP/JSON. Eine kaputte Struktur gibt ValueError mit verständlichem Text."""
    try:
        return _lies_otlp(dok)
    except (AttributeError, TypeError, KeyError, ValueError) as e:
        raise ValueError(f"keine gültige OTLP/JSON-Spur ({type(e).__name__}: {e})") from e


def _lies_otlp(dok: dict[str, Any]) -> list[Span]:
    spans: list[Span] = []
    for rs in dok.get("resourceSpans", []):
        ressource = _attr(rs.get("resource", {}).get("attributes"))
        for ss in rs.get("scopeSpans", []):
            for s in ss.get("spans", []):
                spans.append(
                    Span(
                        trace_id=s.get("traceId", ""),
                        span_id=s.get("spanId", ""),
                        parent_id=s.get("parentSpanId", ""),
                        name=s.get("name", ""),
                        kind=_kind(s.get("kind")),
                        start=int(s.get("startTimeUnixNano", 0)),
                        ende=int(s.get("endTimeUnixNano", 0)),
                        attribute=_attr(s.get("attributes")),
                        ereignisse=[
                            (
                                e.get("name", ""),
                                int(e.get("timeUnixNano", 0)),
                                _attr(e.get("attributes")),
                            )
                            for e in s.get("events", [])
                        ],
                        ressource=ressource,
                    )
                )
    return spans


def kanal_aus_werkzeug(name: str | None, zuordnung: dict[str, str] | None = None) -> str:
    if not name:
        return "K00"
    if zuordnung and name in zuordnung:
        return zuordnung[name]
    n = name.lower()
    for code, worte in KANAL_STICHWORTE:
        if any(w in n for w in worte):
            return code
    return "K00"


def _band(tax: Taxonomie, sekunden: float) -> str:
    for w in tax.facetten["AL"].werte.values():
        grenze = w.merkmale.get("bis_sekunden")
        if grenze is not None and sekunden < grenze:
            return w.code
    return "AL04"


def _tag(ns: int) -> str:
    try:
        return dt.datetime.fromtimestamp(ns / 1e9, tz=dt.UTC).date().isoformat()
    except (OverflowError, ValueError, OSError) as e:
        raise ValueError(f"Zeitstempel {ns} ns liegt außerhalb des Kalenders") from e


def entwuerfe(
    dok: dict[str, Any],
    deployer: str,
    tax: Taxonomie | None = None,
    kanal_zuordnung: dict[str, str] | None = None,
) -> list[Entwurf]:
    """Ein Entwurf je Spur, die ein Ereignis `lossledger.vorfall` trägt."""
    tax = tax or lade()
    nach_spur: dict[str, list[Span]] = {}
    for s in lies_otlp(dok):
        nach_spur.setdefault(s.trace_id, []).append(s)
    out = []
    for spur in nach_spur.values():
        vorfaelle = [(s, t, a) for s in spur for (n, t, a) in s.ereignisse if n == EV_VORFALL]
        if vorfaelle:
            s, t, a = min(vorfaelle, key=lambda x: x[1])
            out.append(_entwurf(spur, s, t, a, deployer, tax, kanal_zuordnung))
    return out


def _entwurf(
    spur: list[Span],
    vorfall_span: Span,
    t_vorfall: int,
    vorfall_attr: dict[str, Any],
    deployer: str,
    tax: Taxonomie,
    kanal_zuordnung: dict[str, str] | None,
) -> Entwurf:
    hinweise: list[str] = []
    nach_id = {s.span_id: s for s in spur}
    werkzeuge = [s for s in spur if s.operation == "execute_tool"]
    agenten = [s for s in spur if s.operation == "invoke_agent"]

    if vorfall_span.operation == "execute_tool":
        werkzeug = vorfall_span
    else:
        frueher = [s for s in werkzeuge if s.ende <= t_vorfall]
        werkzeug = max(frueher, key=lambda s: s.ende) if frueher else None

    # Agent: nächster Vorfahr des Werkzeugspans mit invoke_agent, sonst der erste Agent.
    agent = None
    knoten = werkzeug or vorfall_span
    while knoten is not None and agent is None:
        if knoten.operation == "invoke_agent":
            agent = knoten
        knoten = nach_id.get(knoten.parent_id)
    if agent is None and agenten:
        agent = min(agenten, key=lambda s: s.start)

    def a(name: str, *alt: str) -> Any:
        for quelle in (agent, vorfall_span):
            if quelle is None:
                continue
            for k in (name, *alt):
                if quelle.attribute.get(k) not in (None, ""):
                    return quelle.attribute[k]
        return None

    modell = a("gen_ai.request.model", "gen_ai.response.model")
    antwortmodell = a("gen_ai.response.model")
    anbieter = a("gen_ai.provider.name", "gen_ai.system")
    ressource = (agent or vorfall_span).ressource
    aufgabe = ressource.get("lossledger.aufgabe")

    e = {fid: f.unbekannt if not f.mehrfach else [f.unbekannt] for fid, f in tax.facetten.items()}
    t_ref_start = werkzeug.start if werkzeug else t_vorfall
    t_ref_ende = werkzeug.ende if werkzeug else t_vorfall

    e["K"] = kanal_aus_werkzeug(werkzeug.attribute.get("gen_ai.tool.name") if werkzeug else None,
                                kanal_zuordnung)
    if werkzeug and e["K"] == "K00":
        hinweise.append("Kanal aus dem Werkzeugnamen nicht ableitbar")

    if agenten:
        namen = {s.attribute.get("gen_ai.agent.id") or s.attribute.get("gen_ai.agent.name")
                 or s.span_id for s in agenten}
        if any(s.kind == "CLIENT" for s in agenten):
            e["C"] = "C03"
        elif len(namen) > 1:
            e["C"] = "C02"
        else:
            e["C"] = "C01"

    alle_ereignisse = sorted(
        ((n, t, at) for s in spur for (n, t, at) in s.ereignisse), key=lambda x: x[1]
    )
    for n, t, at in alle_ereignisse:
        if n == EV_FREIGABE and t <= t_ref_ende:
            e["AF"] = "AF01"
            if at.get("lossledger.entscheidung") == "verweigert":
                e["PA"] = "PA01"
    if e["AF"] == "AF00":
        if any(n == EV_HINWEIS and t <= t_ref_start for n, t, _ in alle_ereignisse):
            e["AF"] = "AF02"
        elif any(n == EV_HINWEIS and t > t_ref_ende for n, t, _ in alle_ereignisse):
            e["AF"] = "AF03"

    eingriffe = [(t, at) for n, t, at in alle_ereignisse if n == EV_EINGRIFF]
    if eingriffe:
        t, at = eingriffe[0]
        durch = at.get("lossledger.entdeckt_durch")
        if durch in ENTDECKT:
            e["AD"] = ENTDECKT[durch]
        elif durch is not None:
            hinweise.append("entdeckt_durch mit unbekanntem Wert ignoriert")
        e["AL"] = _band(tax, max(0, t - t_ref_ende) / 1e9)

    umg = ressource.get("deployment.environment.name") or ressource.get("deployment.environment")
    umg = str(umg or "").lower()
    for code, namen in UMGEBUNG.items():
        if umg in namen:
            e["PU"] = code

    for attr, fid in (("lossledger.fehlerart", "F"), ("lossledger.ausgang", "PA")):
        v = vorfall_attr.get(attr)
        if v is None:
            continue
        if v in tax.facetten[fid].werte:
            e[fid] = v
        else:
            hinweise.append(f"{attr}={v!r} ist kein {fid}-Code; ignoriert")

    tag = _tag(t_vorfall)
    geheimnis, verwaltung = neues_verwaltungsgeheimnis()
    agent_feld: dict[str, Any] = {
        "modell": modell,
        "modell_version": antwortmodell if antwortmodell and antwortmodell != modell else None,
        "anbieter": anbieter,
        "aufgabe": aufgabe,
    }
    if werkzeug and werkzeug.attribute.get("gen_ai.tool.name"):
        agent_feld["werkzeug"] = str(werkzeug.attribute["gen_ai.tool.name"])[:100]
    meldung = {
        "format": "lossledger/meldung",
        "version": "0.1",
        "taxonomie": tax.version,
        "meldung_id": neue_meldung_id(),
        "deployer": deployer,
        "verwaltung": verwaltung,
        "tag": tag,
        "exposition_monat": tag[:7],
        "agent": agent_feld,
        "einordnung": e,
        "zusammenfassung": "",
    }
    offen = [f"agent.{k}" for k, v in agent_feld.items() if v is None]
    offen += [
        f"einordnung.{fid}"
        for fid, f in tax.facetten.items()
        if (e[fid] if not f.mehrfach else e[fid][0]) == f.unbekannt
    ]
    offen.append("zusammenfassung")
    return Entwurf(meldung=meldung, offen=offen, geheimnis=geheimnis, hinweise=hinweise)
