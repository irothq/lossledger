# SPDX-License-Identifier: Apache-2.0
"""HTTP-Schnittstelle des Sammlers als WSGI-Anwendung (nur Standardbibliothek).

Lesen ohne Konto und ohne Erlaubnis. Es wird nichts über Aufrufer gespeichert: keine
IP-Adressen, keine Zugriffsprotokolle.

GET  /gesund
GET  /rate?modell=&modell_version=&anbieter=&aufgabe=&kanal=
GET  /vergleich?aufgabe=&kanal=
GET  /klasse?aufgabe=&kanal=&modell=&modell_version=&anbieter=
GET  /meldung/{id}
GET  /meldung/{id}/fassungen
POST /meldung                      (Meldung als JSON)
POST /exposition                   (Expositionsmeldung als JSON)
                                   Berichtigung: {geheimnis, exposition}
POST /meldung/{id}/widerspruch     {rolle, text}
POST /meldung/{id}/stellungnahme   {geheimnis, text}
POST /meldung/{id}/rueckzug        {geheimnis, grund?}
POST /meldung/{id}/korrektur       {geheimnis, meldung}
"""

from __future__ import annotations

import json
import re
import time
from collections import deque
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import parse_qs

from . import TAXONOMIE_VERSION, __version__, risikoklasse, widerspruch
from .sammler import Abgelehnt, Sammler

MAX_KOERPER = 64 * 1024
FILTER = ("modell", "modell_version", "anbieter", "aufgabe", "kanal")
# Erlaubte Abfrageparameter und ihre Form; alles andere ist ein Fehler, kein stilles Ignorieren.
ABFRAGE_MUSTER = {
    "modell": re.compile(r"^.{1,100}$"),
    "modell_version": re.compile(r"^.{1,60}$"),
    "anbieter": re.compile(r"^.{1,100}$"),
    "aufgabe": re.compile(
        r"^(AB-[A-Z]{2,10}-[A-Z0-9]{2,16}-[0-9]{2}|frei:[a-z0-9][a-z0-9-]{0,59})$"
    ),
    "kanal": re.compile(r"^K[0-9]{2}$"),
}
# Schreibende Aufrufe je Minute, für alle Aufrufer zusammen (keine Adressen, kein Protokoll).
# Vorläufig (noch nicht festgelegt); in Betrieb gehört eine Grenze zusätzlich vor den Dienst.
POST_JE_MINUTE = 120

Route = Callable[[Sammler, dict[str, str], Any, re.Match[str]], tuple[int, Any]]


class Drossel:
    """Gleitendes Fenster über 60 Sekunden, ohne Bezug auf Aufrufer."""

    def __init__(self, je_minute: int, uhr: Callable[[], float] = time.monotonic):
        self.je_minute, self.uhr, self.zeiten = je_minute, uhr, deque()

    def erlaubt(self) -> bool:
        jetzt = self.uhr()
        while self.zeiten and jetzt - self.zeiten[0] >= 60:
            self.zeiten.popleft()
        if len(self.zeiten) >= self.je_minute:
            return False
        self.zeiten.append(jetzt)
        return True


def _pruefe_abfrage(q: dict[str, str]) -> list[str]:
    fehler = []
    for k, v in q.items():
        muster = ABFRAGE_MUSTER.get(k)
        if muster is None:
            fehler.append(f"unbekannter Parameter: {k}")
        elif not muster.fullmatch(v):
            fehler.append(f"{k}: ungültige Form")
    return fehler


def _antwort(start: Callable, status: int, daten: Any) -> Iterable[bytes]:
    text = {200: "OK", 201: "Created", 400: "Bad Request", 403: "Forbidden", 404: "Not Found",
            405: "Method Not Allowed", 409: "Conflict", 413: "Payload Too Large",
            429: "Too Many Requests", 500: "Internal Server Error"}[status]
    koerper = json.dumps(daten, ensure_ascii=False, indent=1).encode("utf-8")
    start(
        f"{status} {text}",
        [
            ("Content-Type", "application/json; charset=utf-8"),
            ("Content-Length", str(len(koerper))),
            ("Cache-Control", "no-store"),
        ],
    )
    return [koerper]


def _gesund(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    return 200, {"version": __version__, "taxonomie": TAXONOMIE_VERSION}


def _rate(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    return 200, s.oeffentliche_rate(**{k: q.get(k) for k in FILTER})


def _vergleich(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    if not q.get("aufgabe"):
        return 400, {"fehler": ["aufgabe fehlt"]}
    return 200, s.vergleich(q["aufgabe"], q.get("kanal"))


def _klasse(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    if not q.get("aufgabe"):
        return 400, {"fehler": ["aufgabe fehlt"]}
    return 200, risikoklasse.klasse(
        s, q["aufgabe"], q.get("kanal"), q.get("modell"), q.get("modell_version"),
        q.get("anbieter"),
    )


def _meldung_lesen(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    d = s.meldung(m["id"])
    return (200, d) if d else (404, {"fehler": ["unbekannte meldung_id"]})


def _koerper(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise Abgelehnt(["JSON-Objekt erwartet"])
    return body


def _widerspruch(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    b = _koerper(body)
    return 200, widerspruch.bestreiten(s, m["id"], b.get("rolle"), b.get("text"))


def _stellungnahme(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    b = _koerper(body)
    return 200, widerspruch.stellungnahme(s, m["id"], b.get("geheimnis"), b.get("text"))


def _rueckzug(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    b = _koerper(body)
    return 200, widerspruch.zurueckziehen(s, m["id"], b.get("geheimnis"), b.get("grund"))


def _korrektur(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    b = _koerper(body)
    return 200, widerspruch.korrigieren(s, m["id"], b.get("geheimnis"), b.get("meldung"))


def _fassungen(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    return 200, {"meldung_id": m["id"], "fassungen": widerspruch.fassungen(s, m["id"])}


def _melden(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    return 201, s.melde(body)


def _exponieren(s: Sammler, q: dict[str, str], body: Any, m: re.Match[str]) -> tuple[int, Any]:
    if isinstance(body, dict) and set(body) == {"geheimnis", "exposition"}:
        return 201, s.exponiere(body["exposition"], geheimnis=body["geheimnis"])
    return 201, s.exponiere(body)


_ID = r"(?P<id>M-[0-9a-f]{16})"

ROUTEN: list[tuple[str, re.Pattern[str], Route]] = [
    ("GET", re.compile(r"^/gesund$"), _gesund),
    ("GET", re.compile(r"^/rate$"), _rate),
    ("GET", re.compile(r"^/vergleich$"), _vergleich),
    ("GET", re.compile(r"^/klasse$"), _klasse),
    ("GET", re.compile(rf"^/meldung/{_ID}$"), _meldung_lesen),
    ("GET", re.compile(rf"^/meldung/{_ID}/fassungen$"), _fassungen),
    ("POST", re.compile(r"^/meldung$"), _melden),
    ("POST", re.compile(r"^/exposition$"), _exponieren),
    ("POST", re.compile(rf"^/meldung/{_ID}/widerspruch$"), _widerspruch),
    ("POST", re.compile(rf"^/meldung/{_ID}/stellungnahme$"), _stellungnahme),
    ("POST", re.compile(rf"^/meldung/{_ID}/rueckzug$"), _rueckzug),
    ("POST", re.compile(rf"^/meldung/{_ID}/korrektur$"), _korrektur),
]


def anwendung(sammler: Sammler, post_je_minute: int = POST_JE_MINUTE) -> Callable:
    drossel = Drossel(post_je_minute)

    def app(environ: dict[str, Any], start: Callable) -> Iterable[bytes]:
        methode = environ.get("REQUEST_METHOD", "GET")
        pfad = environ.get("PATH_INFO", "/")
        roh = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)
        doppelt = [k for k, v in roh.items() if len(v) > 1]
        if doppelt:
            return _antwort(start, 400, {"fehler": [f"Parameter doppelt: {k}" for k in doppelt]})
        q = {k: v[0] for k, v in roh.items()}
        passend = [(me, rx.match(pfad), fn) for me, rx, fn in ROUTEN if rx.match(pfad)]
        if not passend:
            return _antwort(start, 404, {"fehler": ["unbekannter Pfad"]})
        treffer = [(m, fn) for me, m, fn in passend if me == methode]
        if not treffer:
            return _antwort(start, 405, {"fehler": [f"{methode} nicht erlaubt"]})
        m, fn = treffer[0]
        fehler = _pruefe_abfrage(q)
        if fehler:
            return _antwort(start, 400, {"fehler": fehler})
        body = None
        if methode == "POST":
            if not drossel.erlaubt():
                return _antwort(start, 429, {"fehler": ["zu viele schreibende Aufrufe, später"]})
            try:
                laenge = int(environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                laenge = -1
            if laenge < 0:
                # read(-1) läse bis zum Ende des Stroms, an der Größengrenze vorbei.
                return _antwort(start, 400, {"fehler": ["Content-Length ungültig"]})
            if laenge > MAX_KOERPER:
                return _antwort(start, 413, {"fehler": ["Körper zu groß"]})
            try:
                body = json.loads(environ["wsgi.input"].read(laenge) or b"null")
            except (ValueError, UnicodeDecodeError, RecursionError):
                return _antwort(start, 400, {"fehler": ["kein gültiges JSON"]})
        try:
            status, daten = fn(sammler, q, body, m)
        except Abgelehnt as e:
            status, daten = e.status, {"fehler": e.fehler}
        except Exception:  # noqa: BLE001 - nach außen keine Einzelheiten, kein Protokoll
            status, daten = 500, {"fehler": ["interner Fehler"]}
        return _antwort(start, status, daten)

    return app
