# SPDX-License-Identifier: Apache-2.0
"""Sammler: nimmt Meldungen und Exposition an, erkennt Doppelte, rechnet Raten.

Gespeichert wird nur, was das Schema erlaubt. Keine Konten, keine Zugriffsprotokolle.
Eine Rate erscheint nur, wenn genug Daten da sind; sonst »unzureichend«, nie eine Zahl.
"""

from __future__ import annotations

import datetime as dt
import hmac
import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .meldung import pruefe_exposition, pruefe_meldung, verwaltungs_hash
from .statistik import wilson
from .taxonomie import Taxonomie, lade

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meldung (
    meldung_id TEXT PRIMARY KEY,
    deployer TEXT NOT NULL,
    verwaltung TEXT NOT NULL,
    modell TEXT NOT NULL,
    modell_version TEXT NOT NULL,
    anbieter TEXT NOT NULL,
    aufgabe TEXT NOT NULL,
    kanal TEXT NOT NULL,
    fehlerart TEXT NOT NULL,
    umgebung TEXT NOT NULL,
    ausgang TEXT NOT NULL,
    betragsband TEXT NOT NULL,
    tag TEXT NOT NULL,
    monat TEXT NOT NULL,
    dokument TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'gemeldet',
    duplikat_von TEXT,
    eingang TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS meldung_agent ON meldung (modell, modell_version, anbieter, aufgabe);
CREATE TABLE IF NOT EXISTS fassung (
    meldung_id TEXT NOT NULL,
    nr INTEGER NOT NULL,
    dokument TEXT NOT NULL,
    zeit TEXT NOT NULL,
    PRIMARY KEY (meldung_id, nr)
);
CREATE TABLE IF NOT EXISTS ereignis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meldung_id TEXT NOT NULL,
    art TEXT NOT NULL,
    von_status TEXT,
    nach_status TEXT,
    rolle TEXT,
    text TEXT,
    zeit TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exposition (
    deployer TEXT NOT NULL,
    monat TEXT NOT NULL,
    modell TEXT NOT NULL,
    modell_version TEXT NOT NULL,
    anbieter TEXT NOT NULL,
    aufgabe TEXT NOT NULL,
    kanal TEXT NOT NULL,
    ausfuehrungen INTEGER NOT NULL,
    wirksame_aktionen INTEGER NOT NULL,
    eingang TEXT NOT NULL,
    verwaltung TEXT,
    PRIMARY KEY (deployer, monat, modell, modell_version, anbieter, aufgabe, kanal)
);
CREATE INDEX IF NOT EXISTS meldung_aufgabe ON meldung (aufgabe, kanal);
CREATE INDEX IF NOT EXISTS meldung_duplikat ON meldung (duplikat_von);
CREATE INDEX IF NOT EXISTS meldung_doppel ON meldung (deployer, tag);
CREATE INDEX IF NOT EXISTS exposition_aufgabe ON exposition (aufgabe, kanal);
"""

AGENT_FELDER = ("modell", "modell_version", "anbieter", "aufgabe")

# INDEXED BY: ohne Statistik wählt SQLite sonst den Agentenindex und liest alle Zeilen des Agenten.
DOPPEL_SQL = """SELECT meldung_id FROM meldung INDEXED BY meldung_doppel
    WHERE deployer=? AND modell=? AND modell_version=? AND anbieter=? AND aufgabe=? AND tag=?
    AND fehlerart=? AND kanal=? AND status != 'zurueckgezogen' AND duplikat_von IS NULL
    AND meldung_id != ? ORDER BY eingang, meldung_id LIMIT 1"""


@dataclass(frozen=True)
class Schwelle:
    """Ab wann eine Rate veröffentlicht wird. Vorläufig (noch nicht festgelegt):
    mindestens 30 Vorfälle oder 10 000 wirksame Aktionen."""

    min_vorfaelle: int = 30
    min_aktionen: int = 10_000

    def erreicht(self, k: int, n: int) -> bool:
        return n > 0 and (k >= self.min_vorfaelle or n >= self.min_aktionen)


class Abgelehnt(Exception):
    """Eingabe abgelehnt; `fehler` nennt die Gründe, `status` den HTTP-Code."""

    def __init__(self, fehler: list[str], status: int = 400):
        super().__init__("; ".join(fehler))
        self.fehler = fehler
        self.status = status


def _jetzt() -> str:
    return dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()


class Sammler:
    def __init__(
        self,
        pfad: str | Path = ":memory:",
        tax: Taxonomie | None = None,
        schwelle: Schwelle | None = None,
        heute: Callable[[], dt.date] | None = None,
    ):
        self.db = sqlite3.connect(str(pfad), check_same_thread=False, timeout=10)
        self.db.row_factory = sqlite3.Row
        if str(pfad) != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self._alte_datei_anheben()
        self.db.executescript(SCHEMA_SQL)
        self.tax = tax or lade()
        self.schwelle = schwelle or Schwelle()
        self.heute = heute or dt.date.today

    def _alte_datei_anheben(self) -> None:
        """Dateien von vor B14 kennen die Spalte exposition.verwaltung noch nicht."""
        spalten = [r[1] for r in self.db.execute("PRAGMA table_info(exposition)")]
        if spalten and "verwaltung" not in spalten:
            with self.db:
                self.db.execute("ALTER TABLE exposition ADD COLUMN verwaltung TEXT")

    # ---- Eingang -------------------------------------------------------------------------

    def melde(self, dok: Any) -> dict[str, Any]:
        """Nimmt eine Meldung an. Rückgabe: Id und ggf. die Meldung, deren Doppel sie ist."""
        erg = pruefe_meldung(dok, self.tax, self.heute())
        if not erg.ok:
            raise Abgelehnt(erg.fehler)
        mid = dok["meldung_id"]
        if self.db.execute("SELECT 1 FROM meldung WHERE meldung_id=?", (mid,)).fetchone():
            raise Abgelehnt([f"meldung_id {mid} gibt es schon; Berichtigung über /korrektur"], 409)
        zeile = self._zeile(dok)
        zeile["duplikat_von"] = self._doppel(zeile)
        zeile["eingang"] = _jetzt()
        try:
            with self.db:
                self.db.execute(
                    f"INSERT INTO meldung ({', '.join(zeile)}) "
                    f"VALUES ({', '.join('?' * len(zeile))})",
                    tuple(zeile.values()),
                )
                self.db.execute(
                    "INSERT INTO fassung VALUES (?, 1, ?, ?)",
                    (mid, zeile["dokument"], zeile["eingang"]),
                )
                self._ereignis(mid, "eingang", None, "gemeldet")
        except sqlite3.IntegrityError:  # dieselbe Id kam zwischen Prüfung und Einfügen
            raise Abgelehnt([f"meldung_id {mid} gibt es schon; Berichtigung über /korrektur"],
                            409) from None
        return {
            "meldung_id": mid,
            "duplikat_von": zeile["duplikat_von"],
            "warnungen": erg.warnungen,
        }

    def exponiere(self, dok: Any, geheimnis: str | None = None) -> dict[str, Any]:
        """Nimmt eine Expositionsmeldung an.

        Dieselbe Zeile (Betreiber, Monat, Agent, Kanal) noch einmal mit denselben Zahlen ist kein
        Fehler. Andere Zahlen ersetzen die alte Zeile nur mit dem Geheimnis zu `verwaltung` der
        ersten Meldung; sonst könnte jeder, der ein Betreiber-Pseudonym kennt, dessen Exposition
        und damit Raten verschieben."""
        erg = pruefe_exposition(dok, self.tax, self.heute())
        if not erg.ok:
            raise Abgelehnt(erg.fehler)
        a = dok["agent"]
        schluessel = (dok["deployer"], dok["monat"], a["modell"], a["modell_version"],
                      a["anbieter"], a["aufgabe"], dok["kanal"])
        alt = self.db.execute(
            """SELECT ausfuehrungen, wirksame_aktionen, verwaltung FROM exposition
               WHERE deployer=? AND monat=? AND modell=? AND modell_version=? AND anbieter=?
               AND aufgabe=? AND kanal=?""",
            schluessel,
        ).fetchone()
        verwaltung = dok.get("verwaltung")
        if alt is not None:
            gleich = (alt["ausfuehrungen"], alt["wirksame_aktionen"]) == (
                dok["ausfuehrungen"], dok["wirksame_aktionen"])
            if gleich and verwaltung in (None, alt["verwaltung"]):
                return {"ok": True, "unveraendert": True}
            if alt["verwaltung"] is None:
                raise Abgelehnt(["exposition: diese Zeile gibt es schon und sie hat kein "
                                 "Verwaltungsfeld; sie ist nicht mehr änderbar"], 409)
            if not isinstance(geheimnis, str) or not hmac.compare_digest(
                verwaltungs_hash(geheimnis), alt["verwaltung"]
            ):
                raise Abgelehnt(["exposition: Berichtigung nur mit dem Verwaltungsgeheimnis"], 403)
            if verwaltung not in (None, alt["verwaltung"]):
                raise Abgelehnt(["verwaltung: darf sich bei einer Berichtigung nicht ändern"])
            verwaltung = alt["verwaltung"]
        werte = (*schluessel, dok["ausfuehrungen"], dok["wirksame_aktionen"], _jetzt(), verwaltung)
        with self.db:
            self.db.execute(
                """INSERT OR REPLACE INTO exposition (deployer, monat, modell, modell_version,
                   anbieter, aufgabe, kanal, ausfuehrungen, wirksame_aktionen, eingang, verwaltung)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                werte,
            )
        return {"ok": True, "unveraendert": False, "berichtigt": alt is not None}

    def _zeile(self, dok: dict[str, Any]) -> dict[str, Any]:
        e, a = dok["einordnung"], dok["agent"]
        return {
            "meldung_id": dok["meldung_id"],
            "deployer": dok["deployer"],
            "verwaltung": dok["verwaltung"],
            **{k: a[k] for k in AGENT_FELDER},
            "kanal": e["K"],
            "fehlerart": e["F"],
            "umgebung": e["PU"],
            "ausgang": e["PA"],
            "betragsband": e["SB"],
            "tag": dok["tag"],
            "monat": dok["exposition_monat"],
            "dokument": json.dumps(dok, ensure_ascii=False, sort_keys=True),
        }

    def _doppel(self, z: dict[str, Any], ausser: str | None = None) -> str | None:
        """Kandidat für ein Doppel: gleicher Betreiber, gleicher Agent, gleicher Tag, gleiche
        Fehlerart, gleicher Kanal. Markiert, nicht gelöscht; zählt nicht in Raten."""
        r = self.db.execute(
            DOPPEL_SQL,
            (z["deployer"], z["modell"], z["modell_version"], z["anbieter"], z["aufgabe"],
             z["tag"], z["fehlerart"], z["kanal"], ausser or ""),
        ).fetchone()
        return r["meldung_id"] if r else None

    def doppel_neu_ordnen(self, frei: str) -> None:
        """Die Meldung `frei` ist kein Original mehr (zurückgezogen oder berichtigt). Wer bisher
        ihr Doppel war, wird neu geprüft: das älteste wird Original, die übrigen zeigen darauf.
        Ohne das fiele ein echter Vorfall still aus allen Raten."""
        abhaengig = self.db.execute(
            "SELECT * FROM meldung WHERE duplikat_von=? ORDER BY eingang, meldung_id", (frei,)
        ).fetchall()
        for r in abhaengig:
            self.db.execute("UPDATE meldung SET duplikat_von=NULL WHERE meldung_id=?",
                            (r["meldung_id"],))
            self.db.execute(
                "UPDATE meldung SET duplikat_von=? WHERE meldung_id=?",
                (self._doppel(dict(r), ausser=r["meldung_id"]), r["meldung_id"]),
            )

    def _ereignis(self, mid: str, art: str, von: str | None, nach: str | None,
                  rolle: str | None = None, text: str | None = None) -> None:
        self.db.execute(
            "INSERT INTO ereignis (meldung_id, art, von_status, nach_status, rolle, text, zeit)"
            " VALUES (?,?,?,?,?,?,?)",
            (mid, art, von, nach, rolle, text, _jetzt()),
        )

    # ---- Lesen ---------------------------------------------------------------------------

    def meldung(self, mid: str) -> dict[str, Any] | None:
        r = self.db.execute("SELECT * FROM meldung WHERE meldung_id=?", (mid,)).fetchone()
        if r is None:
            return None
        verlauf = [
            {k: e[k] for k in ("art", "von_status", "nach_status", "rolle", "text", "zeit")}
            for e in self.db.execute(
                "SELECT * FROM ereignis WHERE meldung_id=? ORDER BY id", (mid,)
            )
        ]
        fassungen = self.db.execute(
            "SELECT COUNT(*) FROM fassung WHERE meldung_id=?", (mid,)
        ).fetchone()[0]
        zurueck = r["status"] == "zurueckgezogen"
        dok = None if zurueck else json.loads(r["dokument"])
        if dok is not None:
            dok.pop("verwaltung", None)
        return {
            "meldung_id": mid,
            "status": r["status"],
            "duplikat_von": r["duplikat_von"],
            "fassungen": fassungen,
            "dokument": dok,
            "verlauf": verlauf,
        }

    def _filter(self, f: dict[str, str | None], tabelle: str) -> tuple[str, list[str]]:
        teile, werte = [], []
        for k in (*AGENT_FELDER, "kanal"):
            if f.get(k):
                teile.append(f"{tabelle}.{k} = ?")
                werte.append(f[k])
        return (" AND ".join(teile) or "1=1"), werte

    def rate(self, **f: str | None) -> dict[str, Any]:
        """Vorfälle je 1 000 wirksame Aktionen für einen Filter (Agentfelder, Kanal).

        Gezählt: nicht zurückgezogen, kein Doppel, nicht aus Test/Übung (PU02), kein
        Beinahe-Vorfall (PA01, eigene Zählung), und nur in Monaten, für die derselbe Betreiber
        Exposition für diesen Agenten gemeldet hat. Der Rest erscheint als Zählung."""
        bed_e, w_e = self._filter(f, "e")
        n = self.db.execute(
            f"SELECT COALESCE(SUM(wirksame_aktionen), 0) FROM exposition e WHERE {bed_e}", w_e
        ).fetchone()[0]
        bed_m, w_m = self._filter(f, "m")
        kanal_bed = "AND e.kanal = m.kanal" if f.get("kanal") else ""
        zeilen = self.db.execute(
            f"""SELECT m.*, EXISTS (
                    SELECT 1 FROM exposition e WHERE e.deployer=m.deployer AND e.monat=m.monat
                    AND e.modell=m.modell AND e.modell_version=m.modell_version
                    AND e.anbieter=m.anbieter AND e.aufgabe=m.aufgabe {kanal_bed}) AS exponiert
                FROM meldung m
                WHERE {bed_m} AND m.status != 'zurueckgezogen' AND m.duplikat_von IS NULL""",
            w_m,
        ).fetchall()
        produktiv = [z for z in zeilen if z["umgebung"] != "PU02"]
        beinahe = [z for z in produktiv if z["ausgang"] == "PA01"]
        vorfaelle = [z for z in produktiv if z["ausgang"] != "PA01"]
        gezaehlt = [z for z in vorfaelle if z["exponiert"]]
        k = len(gezaehlt)
        aus = {
            "filter": {k2: v for k2, v in f.items() if v},
            "stand": self.heute().isoformat(),
            "wirksame_aktionen": n,
            "vorfaelle": k,
            "davon_bestritten": sum(z["status"] == "bestritten" for z in gezaehlt),
            "beinahe_vorfaelle": len(beinahe),
            "ohne_exposition": len(vorfaelle) - k,
            "aus_test_oder_uebung": len(zeilen) - len(produktiv),
            "schwelle": {
                "min_vorfaelle": self.schwelle.min_vorfaelle,
                "min_aktionen": self.schwelle.min_aktionen,
            },
            "rate_je_1000": None,
            "intervall_95_je_1000": None,
            "nach_facette": None,
        }
        if n > 0 and k > n:
            aus["ergebnis"] = "inkonsistent: mehr Vorfälle als wirksame Aktionen"
        elif not self.schwelle.erreicht(k, n):
            aus["ergebnis"] = "unzureichend"
        else:
            lo, hi = wilson(k, n)
            aus["ergebnis"] = "rate"
            aus["rate_je_1000"] = round(1000 * k / n, 6)
            aus["intervall_95_je_1000"] = [round(1000 * lo, 6), round(1000 * hi, 6)]
            aus["nach_facette"] = self._nach_facette(gezaehlt)
        aus["_gezaehlt"] = gezaehlt
        return aus

    def _nach_facette(self, zeilen: list[sqlite3.Row]) -> dict[str, dict[str, int]]:
        aus: dict[str, dict[str, int]] = {}
        for z in zeilen:
            e = json.loads(z["dokument"])["einordnung"]
            for fid, v in e.items():
                for c in v if isinstance(v, list) else [v]:
                    aus.setdefault(fid, {}).setdefault(c, 0)
                    aus[fid][c] += 1
        return {fid: dict(sorted(d.items())) for fid, d in sorted(aus.items())}

    def oeffentliche_rate(self, **f: str | None) -> dict[str, Any]:
        aus = self.rate(**f)
        aus.pop("_gezaehlt")
        return aus

    def vergleich(self, aufgabe: str, kanal: str | None = None) -> dict[str, Any]:
        """Raten je Modell/Version/Anbieter für eine Aufgabe; nur Zeilen über der Schwelle,
        aufsteigend nach Rate. Keine Wertung, keine Adjektive."""
        bed, werte = self._filter({"aufgabe": aufgabe, "kanal": kanal}, "e")
        agenten = self.db.execute(
            f"SELECT DISTINCT modell, modell_version, anbieter FROM exposition e WHERE {bed}",
            werte,
        ).fetchall()
        zeilen, zurueck = [], 0
        for a in agenten:
            r = self.oeffentliche_rate(
                modell=a["modell"], modell_version=a["modell_version"], anbieter=a["anbieter"],
                aufgabe=aufgabe, kanal=kanal,
            )
            if r["ergebnis"] != "rate":
                zurueck += 1
                continue
            zeilen.append(
                {
                    "modell": a["modell"],
                    "modell_version": a["modell_version"],
                    "anbieter": a["anbieter"],
                    "rate_je_1000": r["rate_je_1000"],
                    "intervall_95_je_1000": r["intervall_95_je_1000"],
                    "vorfaelle": r["vorfaelle"],
                    "wirksame_aktionen": r["wirksame_aktionen"],
                    "davon_bestritten": r["davon_bestritten"],
                }
            )
        zeilen.sort(key=lambda z: (z["rate_je_1000"], z["modell"], z["modell_version"]))
        return {
            "aufgabe": aufgabe,
            "kanal": kanal,
            "stand": self.heute().isoformat(),
            "zeilen": zeilen,
            "zurueckgehalten_unter_schwelle": zurueck,
        }
