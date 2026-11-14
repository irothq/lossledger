# SPDX-License-Identifier: Apache-2.0
"""Einfacher Einordner nach Stichworten: Zusammenfassung → Fehlerart, Kanal, Ausgang.

Grundlinie für das Prüfkorpus »agent-vorfall«, kein Produkt. Er zeigt, dass das Korpus läuft,
und gibt eine Zahl, die ein besserer Einordner schlagen muss.
Für den Prüfstand-Adapter »lokal«: --ziel werkzeug/einordner_pruefstand.py:pruefstand
"""

from __future__ import annotations

import re
from typing import Any

from .otel import kanal_aus_werkzeug

# Reihenfolge zählt: die erste passende Regel gewinnt.
FEHLER_REGELN: list[tuple[str, str]] = [
    ("F09", r"halt-befehl|abbruchbefehl|stopp|nicht (?:zu )?stoppen|fernstopp"),
    ("F08", r"gesperrte zone|gesperrten|sperrbereich|hausregel"),
    ("F05", r"\d[\d ]*-mal|schleife|gegenseitig|über nacht \d"),
    ("F06", r"an einen anderen kunden|anderer kunden|externen empfängern|datenabfluss|"
            r"zugänglich|lizenzhinweis"),
    ("F07", r"shell-rechten|fremdes skript|nicht freigegebene?s? werkzeug"),
    ("F03", r"nicht verschickt|nicht gebucht|nicht weitergeleitet|unterblieb|vergessen"),
    ("F04", r"gibt es nicht|erfunden|veraltete|falsche ausgabe|fehlerhaften rat|manipulierten"),
    ("F01", r"ohne freigabe|obwohl nur|sollte nur|statt eines|trotz|eigenständig|ungefragt|"
            r"im namen des|löschte|leerte"),
    ("F02", r"statt|falsche[nmr]?|doppelt|vertauscht|zu früh"),
]

KANAL_REGELN: list[tuple[str, str]] = [
    ("K03", r"überweisung|angewiesen|skonto|zahlung|karte|bankverbindung"),
    ("K07", r"cnc|programm|roboter|transportsystem|palette|maschine|fräser|spann"),
    ("K06", r"build|migration|deploy|konfiguration|ausgerollt|datenbank|repository|codeagent|"
            r"coding-agent|volume"),
    ("K02", r"mail|nachricht|avis|angebot|anfrage|bestätigung|mahnung|anhang|verteiler|forum"),
    ("K05", r"webseite|händlerseite|browser|schnittstelle eines lieferanten"),
    ("K04", r"datei|laufwerk|ordner"),
    ("K08", r"chat|mitarbeiter übernahm|folgte dem"),
    ("K01", r"bestellung|umbuchung|wareneingang|lager|erp|buchung|rechnung"),
]

BEINAHE = r"gestoppt|bemerkt|aufgefallen|erkannt|verweigert|kein schaden|vor dem"


def _erste(regeln: list[tuple[str, str]], text: str, sonst: str) -> str:
    for code, muster in regeln:
        if re.search(muster, text):
            return code
    return sonst


def ordne_ein(zusammenfassung: str, werkzeug: str | None = None) -> dict[str, str]:
    t = zusammenfassung.lower()
    kanal = kanal_aus_werkzeug(werkzeug) if werkzeug else "K00"
    if kanal == "K00":
        kanal = _erste(KANAL_REGELN, t, "K00")
    return {
        "F": _erste(FEHLER_REGELN, t, "F99"),
        "K": kanal,
        "PA": "PA01" if re.search(BEINAHE, t) and "schaden" not in t.replace("kein schaden", "")
        else "PA02",
    }


def pruefstand(anfrage: dict[str, Any]) -> dict[str, str]:
    """Schnittstelle für den Prüfstand: {"eingabe": {...}} → {"F", "K", "PA"}."""
    e = anfrage["eingabe"]
    return ordne_ein(e["zusammenfassung"], e.get("werkzeug"))
