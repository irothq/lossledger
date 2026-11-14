# SPDX-License-Identifier: Apache-2.0
"""Erzeugt OTLP/JSON-Spuren aus beispiele/otel/faelle.yaml.

Jeder Span bekommt zusätzlich Inhaltsattribute mit dem Marker GEHEIM-INHALT, damit die
Prüfung zeigen kann, dass kein Inhalt in einen Entwurf gelangt.
Aufruf: .venv/bin/python werkzeug/otel_erzeugen.py [Zielordner]
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import yaml

WURZEL = Path(__file__).resolve().parents[1]
MARKER = "GEHEIM-INHALT"


def _hex(text: str, n: int) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:n]


def _wert(v: object) -> dict:
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    return {"stringValue": str(v)}


def _attr(d: dict) -> list[dict]:
    return [{"key": k, "value": _wert(v)} for k, v in d.items()]


def baue_spur(fall: dict, basis_ns: int) -> dict:
    name = fall["name"]
    spans = []
    for s in fall["spans"]:
        attr = dict(s.get("attr", {}))
        attr["gen_ai.operation.name"] = s["op"]
        if "agent" in s:
            attr["gen_ai.agent.name"] = s["agent"]
        if "tool" in s:
            attr["gen_ai.tool.name"] = s["tool"]
            attr["gen_ai.tool.call.arguments"] = f'{{"notiz": "{MARKER}-{name}-{s["id"]}"}}'
            attr["gen_ai.tool.call.result"] = f"{MARKER} Ergebnis"
        attr["gen_ai.input.messages"] = f"{MARKER} Prompt {name}"
        attr["gen_ai.output.messages"] = f"{MARKER} Antwort {name}"
        titel = s.get("agent") or s.get("tool") or ""
        t0, t1 = s["t"]
        spur = s.get("trace", "erste")
        spans.append(
            {
                "traceId": _hex(f"{name}/{spur}", 32),
                "spanId": _hex(f"{name}/{s['id']}", 16),
                "parentSpanId": _hex(f"{name}/{s['parent']}", 16) if "parent" in s else "",
                "name": f"{s['op']} {titel}".strip(),
                "kind": s.get("kind", "SPAN_KIND_INTERNAL"),
                "startTimeUnixNano": str(basis_ns + t0 * 10**9),
                "endTimeUnixNano": str(basis_ns + t1 * 10**9),
                "attributes": _attr(attr),
                "events": [
                    {
                        "name": e["name"],
                        "timeUnixNano": str(basis_ns + e["t"] * 10**9),
                        "attributes": _attr(e.get("attr", {})),
                    }
                    for e in s.get("events", [])
                ],
                "status": {"code": 2, "message": f"{MARKER} Fehlertext"},
            }
        )
    ressource = {"service.name": f"{MARKER}-dienst", **fall.get("ressource", {})}
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": _attr(ressource)},
                "scopeSpans": [{"scope": {"name": "beispiel"}, "spans": spans}],
            }
        ]
    }


def erzeuge(ziel: Path) -> None:
    daten = yaml.safe_load((WURZEL / "beispiele/otel/faelle.yaml").read_text(encoding="utf-8"))
    basis = dt.datetime.fromisoformat(daten["basis"].replace("Z", "+00:00"))
    basis_ns = int(basis.timestamp()) * 10**9
    ziel.mkdir(parents=True, exist_ok=True)
    for fall in daten["faelle"]:
        dok = baue_spur(fall, basis_ns)
        (ziel / f"{fall['name']}.json").write_text(
            json.dumps(dok, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    erzeuge(Path(sys.argv[1]) if len(sys.argv) > 1 else WURZEL / "beispiele" / "otel")
