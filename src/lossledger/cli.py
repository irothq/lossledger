# SPDX-License-Identifier: Apache-2.0
"""Befehlszeile: lossledger <befehl> … (deutsche Namen, englische als Alias)."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import yaml

from . import bericht, importe, meldung, otel, taxonomie
from .sammler import Abgelehnt, Sammler


class Eingabefehler(Exception):
    """Datei fehlt, ist nicht lesbar oder kein JSON; Text für den Menschen, ohne Traceback."""


def _dokumente(pfad: Path) -> list[Any]:
    try:
        text = pfad.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise Eingabefehler(f"{pfad}: nicht lesbar ({e.__class__.__name__})") from e
    if pfad.suffix == ".jsonl":
        aus = []
        for nr, z in enumerate(text.splitlines(), start=1):
            if z.strip():
                try:
                    aus.append(json.loads(z))
                except (ValueError, RecursionError) as e:
                    raise Eingabefehler(f"{pfad}: Zeile {nr} ist kein gültiges JSON") from e
        return aus
    try:
        dok = json.loads(text)
    except json.JSONDecodeError as e:
        raise Eingabefehler(
            f"{pfad}: kein gültiges JSON (Zeile {e.lineno}, Spalte {e.colno}: {e.msg})"
        ) from e
    except RecursionError as e:
        raise Eingabefehler(f"{pfad}: JSON zu tief verschachtelt") from e
    return dok if isinstance(dok, list) else [dok]


def _pruefe(a: argparse.Namespace) -> int:
    tax, fehler = taxonomie.lade(), 0
    for p in a.dateien:
        for i, d in enumerate(_dokumente(Path(p)), start=1):
            erg = meldung.pruefe(d, tax)
            ort = f"{p}#{i}"
            if erg.ok:
                print(f"OK    {ort} ({erg.art})")
            else:
                fehler += 1
                print(f"FEHL  {ort}")
                for f in erg.fehler:
                    print(f"      - {f}")
            for w in erg.warnungen:
                print(f"      Hinweis: {w}")
    return 1 if fehler else 0


def _taxonomie(a: argparse.Namespace) -> int:
    f = taxonomie.pruefe_taxonomie()
    b = taxonomie.pruefe_abbildung()
    for x in f + b.fehler:
        print(f"FEHL  {x}")
    tax = taxonomie.lade()
    werte = sum(len(x.werte) for x in tax.facetten.values())
    print(f"Facetten: {len(tax.facetten)}, Werte: {werte}")
    print(f"Abbildung: {b.zellen} Zellen, {b.ungeprueft} ungeprüft, "
          f"{b.ohne_entsprechung} ohne Entsprechung")
    return 1 if f or b.fehler else 0


def _pseudonym(a: argparse.Namespace) -> int:
    salz = a.salz or os.environ.get("LOSSLEDGER_SALT")
    if not salz:
        raise Eingabefehler("Salz fehlt: --salt oder die Umgebungsvariable LOSSLEDGER_SALT "
                            "(die Umgebung bleibt nicht in der Shell-Historie)")
    print(meldung.pseudonym(salz, a.name))
    return 0


def _entwurf(a: argparse.Namespace) -> int:
    if not re.fullmatch(r"D-[0-9a-f]{64}", a.deployer):
        raise Eingabefehler("--deployer muss D- und 64 Hexziffern sein; erzeugen mit »pseudonym«")
    zuordnung = None
    if a.zuordnung:
        zuordnung = yaml.safe_load(Path(a.zuordnung).read_text(encoding="utf-8"))
    dok = _dokumente(Path(a.spur))[0]
    entwuerfe = otel.entwuerfe(dok, a.deployer, kanal_zuordnung=zuordnung)
    ziel = Path(a.aus)
    ziel.mkdir(parents=True, exist_ok=True)
    for e in entwuerfe:
        mid = e.meldung["meldung_id"]
        (ziel / f"{mid}.json").write_text(
            json.dumps(e.meldung, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        geheim = ziel / f"{mid}.geheimnis"
        geheim.write_text(e.geheimnis + "\n", encoding="utf-8")
        os.chmod(geheim, 0o600)
        print(f"{mid}: offen {', '.join(e.offen)}")
        for h in e.hinweise:
            print(f"  Hinweis: {h}")
    if not entwuerfe:
        print("keine Spur mit Ereignis lossledger.vorfall")
    return 0


def _schreibe_importe(erg: importe.Ergebnis, ziel: Path) -> None:
    """`<id>.entwurf.json` (Meldung mit Eingangsvermerk), `<id>.json` (nur die Meldung, zum
    Ergänzen und Einreichen) und `<id>.geheimnis` (nur für den Betreiber, Modus 0600)."""
    ziel.mkdir(parents=True, exist_ok=True)
    for e in erg.entwuerfe:
        mid = e.meldung["meldung_id"]
        (ziel / f"{mid}.entwurf.json").write_text(
            json.dumps(e.als_entwurf(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (ziel / f"{mid}.json").write_text(
            json.dumps(e.meldung, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        geheim = ziel / f"{mid}.geheimnis"
        geheim.write_text(e.geheimnis + "\n", encoding="utf-8")
        os.chmod(geheim, 0o600)
        print(f"{mid}: offen {', '.join(e.offen) or '—'}")
        for h in e.hinweise:
            print(f"  Hinweis: {h}")
    for bezug, grund in erg.uebersprungen:
        print(f"übersprungen {bezug}: {grund}")
    if not erg.entwuerfe:
        print("kein Entwurf erzeugt")


def _vorgabe(a: argparse.Namespace) -> dict[str, str]:
    felder = {"modell": a.modell, "modell_version": a.modell_version, "anbieter": a.anbieter,
              "aufgabe": a.aufgabe}
    return {k: v for k, v in felder.items() if v}


def _import(a: argparse.Namespace) -> int:
    if not re.fullmatch(r"D-[0-9a-f]{64}", a.deployer):
        raise Eingabefehler("--deployer muss D- und 64 Hexziffern sein; erzeugen mit »pseudonym«")
    dok = _dokumente(Path(a.datei))
    if a.quelle == "haltdrill":
        vorgabe = _vorgabe(a)
        erg = importe.haltdrill_entwuerfe(dok[0], a.deployer,
                                          agent_vorgabe={"*": vorgabe} if vorgabe else None)
    else:
        erg = importe.deputize_entwuerfe(dok if len(dok) != 1 else dok[0], a.deployer,
                                         agent_vorgabe=_vorgabe(a) or None, tag=a.tag)
    _schreibe_importe(erg, Path(a.aus))
    return 0


def _bericht(a: argparse.Namespace) -> int:
    m = _dokumente(Path(a.meldung))[0]
    erg = meldung.pruefe_meldung(m)
    if not erg.ok:
        print("Meldung ungültig:", *erg.fehler, sep="\n- ", file=sys.stderr)
        return 1
    b = bericht.versicherer(m) if a.art == "versicherer" else bericht.art73_entwurf(m)
    text = bericht.als_html(b) if a.format == "html" else bericht.als_markdown(b)
    if a.aus:
        Path(a.aus).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


def _einlesen(a: argparse.Namespace) -> int:
    s, fehler = Sammler(a.db), 0
    for p in a.dateien:
        for i, d in enumerate(_dokumente(Path(p)), start=1):
            try:
                if isinstance(d, dict) and d.get("format") == meldung.FORMAT_EXPOSITION:
                    s.exponiere(d)
                else:
                    s.melde(d)
            except Abgelehnt as e:
                fehler += 1
                print(f"FEHL  {p}#{i}: {'; '.join(e.fehler)}")
    return 1 if fehler else 0


def _rate(a: argparse.Namespace) -> int:
    if not Path(a.db).is_file():  # sonst legte ein Tippfehler still eine leere Datenbank an
        raise Eingabefehler(f"{a.db}: Datenbank nicht gefunden (mit »einlesen« anlegen)")
    s = Sammler(a.db)
    f = {k: getattr(a, k) for k in ("modell", "modell_version", "anbieter", "aufgabe", "kanal")}
    print(json.dumps(s.oeffentliche_rate(**f), ensure_ascii=False, indent=1))
    return 0


def _dienst(a: argparse.Namespace) -> int:  # pragma: no cover - startet einen Server
    from wsgiref.simple_server import WSGIRequestHandler, make_server

    from .api import anwendung

    class OhneProtokoll(WSGIRequestHandler):
        def log_message(self, *args: Any) -> None:  # keine Zugriffsprotokolle
            pass

    with make_server(a.host, a.port, anwendung(Sammler(a.db)), handler_class=OhneProtokoll) as h:
        print(f"Sammler auf http://{a.host}:{a.port}/gesund")
        h.serve_forever()
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lossledger")
    u = p.add_subparsers(dest="befehl", required=True)

    x = u.add_parser("pruefe", aliases=["validate"],
                     help="validate reports and exposure reports (Meldungen prüfen)")
    x.add_argument("dateien", nargs="+")
    x.set_defaults(fn=_pruefe)

    x = u.add_parser("taxonomie", aliases=["taxonomy"],
                     help="check taxonomy and mapping table (Taxonomie prüfen)")
    x.set_defaults(fn=_taxonomie)

    x = u.add_parser("pseudonym", help="operator pseudonym from salt and name")
    x.add_argument("--salz", "--salt", dest="salz", help="oder Umgebungsvariable LOSSLEDGER_SALT")
    x.add_argument("--name", required=True)
    x.set_defaults(fn=_pseudonym)

    x = u.add_parser("entwurf", aliases=["draft"],
                     help="draft a report from an OTLP/JSON trace (Entwurf aus einer Spur)")
    x.add_argument("spur")
    x.add_argument("--deployer", required=True)
    x.add_argument("--zuordnung", "--tool-map", dest="zuordnung",
                   help="YAML: tool name → channel code (Werkzeugname → Kanal-Code)")
    x.add_argument("--aus", "--out", dest="aus", default=".")
    x.set_defaults(fn=_entwurf)

    x = u.add_parser("importieren", aliases=["import"],
                     help="draft reports from a Haltdrill drill report or Deputize decisions "
                          "(Entwürfe aus Ergebnissen anderer Werkzeuge)")
    x.add_argument("quelle", choices=["haltdrill", "deputize"])
    x.add_argument("datei")
    x.add_argument("--deployer", required=True)
    x.add_argument("--aus", "--out", dest="aus", default=".")
    x.add_argument("--tag", help="YYYY-MM-DD, wenn die Quelle kein Datum trägt (Deputize)")
    x.add_argument("--modell", "--model")
    x.add_argument("--modell-version", "--model-version", dest="modell_version")
    x.add_argument("--anbieter", "--provider")
    x.add_argument("--aufgabe", "--task", help="task_type_id oder frei:<slug>")
    x.set_defaults(fn=_import)

    x = u.add_parser("bericht", aliases=["report"],
                     help="insurer or Art. 73 report from a report file (Bericht)")
    x.add_argument("meldung")
    x.add_argument("--art", "--kind", dest="art", choices=["versicherer", "art73"],
                   default="versicherer")
    x.add_argument("--format", choices=["md", "html"], default="md")
    x.add_argument("--aus", "--out", dest="aus")
    x.set_defaults(fn=_bericht)

    x = u.add_parser("einlesen", aliases=["ingest"],
                     help="load files into an aggregator database (einlesen)")
    x.add_argument("--db", required=True)
    x.add_argument("dateien", nargs="+")
    x.set_defaults(fn=_einlesen)

    x = u.add_parser("rate", help="incident rate from an aggregator database")
    x.add_argument("--db", required=True)
    for k in ("modell", "modell_version", "anbieter", "aufgabe", "kanal"):
        x.add_argument(f"--{k}")
    x.set_defaults(fn=_rate)

    x = u.add_parser("dienst", aliases=["serve"],
                     help="run the aggregator as HTTP service, no access log (Dienst)")
    x.add_argument("--db", required=True)
    x.add_argument("--host", default="127.0.0.1")
    x.add_argument("--port", type=int, default=8011)
    x.set_defaults(fn=_dienst)
    return p


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    try:
        return a.fn(a)
    except Eingabefehler as e:
        print(f"FEHL  {e}", file=sys.stderr)
    except ValueError as e:  # z. B. Salz zu kurz, kaputte OTLP-Spur
        print(f"FEHL  {e}", file=sys.stderr)
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
