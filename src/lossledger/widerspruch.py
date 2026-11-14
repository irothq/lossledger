# SPDX-License-Identifier: Apache-2.0
"""Widerspruch, Stellungnahme, Rückzug und Berichtigung einer Meldung. Niemand schlichtet.

- Bestreiten darf jeder; die Rolle (Anbieter, Betreiber, Sonstige) ist erklärt, nicht geprüft.
  Eine bestrittene Meldung zählt weiter und ist markiert.
- Stellungnahme, Rückzug und Berichtigung darf nur, wer das Verwaltungsgeheimnis der Meldung
  kennt (dessen SHA-256 steht in `verwaltung`). Das Geheimnis wird nie gespeichert.
- Eine zurückgezogene Meldung fällt aus allen Zahlen; die Spur, dass es sie gab, bleibt.
"""

from __future__ import annotations

import hmac
import json
from typing import Any

from . import personendaten
from .meldung import pruefe_meldung, verwaltungs_hash
from .sammler import Abgelehnt, Sammler, _jetzt

ROLLEN = ("anbieter", "betreiber", "sonstige")
TEXT_MIN, TEXT_MAX = 10, 1000
# Höchstzahl Widersprüche je Meldung; danach 429. Vorläufig (noch nicht festgelegt).
MAX_WIDERSPRUECHE = 20

# Aktion → {Zustand vorher: Zustand nachher}. Fehlt ein Zustand, ist die Aktion dort verboten.
UEBERGAENGE: dict[str, dict[str, str]] = {
    "bestreiten": {
        "gemeldet": "bestritten", "bestritten": "bestritten", "korrigiert": "bestritten",
    },
    "stellungnahme": {
        "gemeldet": "gemeldet", "bestritten": "bestritten", "korrigiert": "korrigiert",
    },
    "zurueckziehen": {
        "gemeldet": "zurueckgezogen", "bestritten": "zurueckgezogen",
        "korrigiert": "zurueckgezogen",
    },
    "korrigieren": {
        "gemeldet": "korrigiert", "bestritten": "korrigiert", "korrigiert": "korrigiert",
    },
}


def _zeile(s: Sammler, mid: str):
    r = s.db.execute("SELECT * FROM meldung WHERE meldung_id=?", (mid,)).fetchone()
    if r is None:
        raise Abgelehnt(["unbekannte meldung_id"], 404)
    return r


def _naechster(aktion: str, status: str) -> str:
    nach = UEBERGAENGE[aktion].get(status)
    if nach is None:
        raise Abgelehnt([f"{aktion} ist im Zustand »{status}« nicht möglich"], 409)
    return nach


def _pruefe_text(text: Any, pflicht: bool = True) -> str | None:
    if text is None and not pflicht:
        return None
    if not isinstance(text, str) or not TEXT_MIN <= len(text) <= TEXT_MAX:
        raise Abgelehnt([f"text: {TEXT_MIN} bis {TEXT_MAX} Zeichen"])
    zeichen = personendaten.unzulaessiges_zeichen(text)
    if zeichen:
        raise Abgelehnt([f"text: unzulässiges Zeichen ({zeichen})"])
    treffer = personendaten.finde(text)
    if treffer:
        raise Abgelehnt([f"text: personenbezogene Angabe vermutet ({t.art})" for t in treffer])
    return text


def _pruefe_geheimnis(zeile, geheimnis: Any) -> None:
    if not isinstance(geheimnis, str) or not hmac.compare_digest(
        verwaltungs_hash(geheimnis), zeile["verwaltung"]
    ):
        raise Abgelehnt(["Verwaltungsgeheimnis passt nicht"], 403)


def _setze(s: Sammler, mid: str, aktion: str, von: str, nach: str,
           rolle: str | None, text: str | None) -> dict[str, Any]:
    with s.db:
        s.db.execute("UPDATE meldung SET status=? WHERE meldung_id=?", (nach, mid))
        s._ereignis(mid, aktion, von, nach, rolle, text)
    return {"meldung_id": mid, "status": nach}


def bestreiten(s: Sammler, mid: str, rolle: Any, text: Any) -> dict[str, Any]:
    z = _zeile(s, mid)
    if rolle not in ROLLEN:
        raise Abgelehnt([f"rolle: eine von {', '.join(ROLLEN)}"])
    bisher = s.db.execute(
        "SELECT COUNT(*) FROM ereignis WHERE meldung_id=? AND art='bestreiten'", (mid,)
    ).fetchone()[0]
    if bisher >= MAX_WIDERSPRUECHE:
        raise Abgelehnt([f"höchstens {MAX_WIDERSPRUECHE} Widersprüche je Meldung"], 429)
    nach = _naechster("bestreiten", z["status"])
    return _setze(s, mid, "bestreiten", z["status"], nach, rolle, _pruefe_text(text))


def stellungnahme(s: Sammler, mid: str, geheimnis: Any, text: Any) -> dict[str, Any]:
    z = _zeile(s, mid)
    nach = _naechster("stellungnahme", z["status"])
    _pruefe_geheimnis(z, geheimnis)
    return _setze(s, mid, "stellungnahme", z["status"], nach, "meldender", _pruefe_text(text))


def zurueckziehen(s: Sammler, mid: str, geheimnis: Any, grund: Any = None) -> dict[str, Any]:
    z = _zeile(s, mid)
    nach = _naechster("zurueckziehen", z["status"])
    _pruefe_geheimnis(z, geheimnis)
    text = _pruefe_text(grund, pflicht=False)
    aus = _setze(s, mid, "zurueckziehen", z["status"], nach, "meldender", text)
    with s.db:
        s.doppel_neu_ordnen(mid)
    return aus


def korrigieren(s: Sammler, mid: str, geheimnis: Any, neu: Any) -> dict[str, Any]:
    z = _zeile(s, mid)
    nach = _naechster("korrigieren", z["status"])
    _pruefe_geheimnis(z, geheimnis)
    erg = pruefe_meldung(neu, s.tax, s.heute())
    if not erg.ok:
        raise Abgelehnt(erg.fehler)
    for feld in ("meldung_id", "deployer", "verwaltung"):
        if neu[feld] != z[feld]:
            raise Abgelehnt([f"{feld}: darf sich bei einer Berichtigung nicht ändern"])
    zeile = s._zeile(neu)
    zeile["duplikat_von"] = s._doppel(zeile, ausser=mid)
    nr = s.db.execute("SELECT MAX(nr) FROM fassung WHERE meldung_id=?", (mid,)).fetchone()[0]
    with s.db:
        felder = [k for k in zeile if k != "meldung_id"]
        s.db.execute(
            f"UPDATE meldung SET {', '.join(f'{k}=?' for k in felder)}, status=?"
            " WHERE meldung_id=?",
            (*[zeile[k] for k in felder], nach, mid),
        )
        s.db.execute(
            "INSERT INTO fassung VALUES (?, ?, ?, ?)", (mid, nr + 1, zeile["dokument"], _jetzt())
        )
        s._ereignis(mid, "korrigieren", z["status"], nach, "meldender", None)
        s.doppel_neu_ordnen(mid)
    return {"meldung_id": mid, "status": nach, "fassung": nr + 1,
            "duplikat_von": zeile["duplikat_von"], "warnungen": erg.warnungen}


def fassungen(s: Sammler, mid: str) -> list[dict[str, Any]]:
    """Alle Fassungen einer nicht zurückgezogenen Meldung (ohne Verwaltungsfeld)."""
    z = _zeile(s, mid)
    if z["status"] == "zurueckgezogen":
        return []
    aus = []
    for r in s.db.execute(
        "SELECT nr, dokument, zeit FROM fassung WHERE meldung_id=? ORDER BY nr", (mid,)
    ):
        d = json.loads(r["dokument"])
        d.pop("verwaltung", None)
        aus.append({"nr": r["nr"], "zeit": r["zeit"], "dokument": d})
    return aus
