# SPDX-License-Identifier: Apache-2.0
"""Filter gegen personenbezogene Daten in Freitexten.

Absichtlich streng: lieber eine Meldung zurückweisen als einen Namen speichern. Der Filter
ersetzt keine Prüfung durch den Betreiber; er fängt die häufigsten Muster ab.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Treffer:
    art: str
    ausschnitt: str


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_IBAN = re.compile(r"\b[A-Z]{2}[0-9]{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,4})?\b")
_TRENNER = r"(?: ?[/-]? ?)"
_TELEFON_INT = re.compile(
    rf"(?:\+|\b00)[1-9][0-9]{{0,2}}{_TRENNER}\(?[0-9]{{1,5}}\)?(?:{_TRENNER}[0-9]{{2,}}){{1,4}}"
)
_TELEFON_NAT = re.compile(rf"(?<![0-9.,-])0[1-9][0-9]{{1,4}}(?:{_TRENNER}[0-9]{{2,}}){{1,4}}\b")
# Ziffern einzeln oder in kleinen Gruppen durch Leerzeichen getrennt, mit 0 oder + am Anfang.
_TELEFON_GETRENNT = re.compile(r"(?<![0-9.,-])(?:\+|0)(?: ?[0-9]){8,}\b")
_KARTE = re.compile(r"\b(?:[0-9][ -]?){12,18}[0-9]\b")
_OKTETT = r"(?:25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])"
_IPV4 = re.compile(rf"\b(?:{_OKTETT}\.){{3}}{_OKTETT}\b")
_ANREDE = re.compile(
    r"\b(?:Herrn?|Frau|Hr\.|Fr\.|Mr\.?|Mrs\.?|Ms\.?|Dr\.|Prof\.)\s+[A-ZÄÖÜ][a-zäöüß]+"
)
_ETIKETT = re.compile(
    r"\b(?i:Name|Kunde|Kundin|Mitarbeiter(?:in)?|Ansprechpartner(?:in)?|Empfänger(?:in)?"
    r"|Customer|Client|Employee|Contact|Recipient|Patient|Applicant)"
    r"\s*:\s*[A-ZÄÖÜ][a-zäöüß]+"
)
_STRASSE = re.compile(
    r"\b[A-ZÄÖÜ][a-zäöüß]+(?:straße|strasse|str\.|weg|allee|platz|gasse|ring)\s+[0-9]+[a-z]?\b"
)
_GEBURT = re.compile(
    r"\b(?:geb\.|geboren am|Geburtsdatum|(?i:DOB|date of birth|birth date|born on))\s*:?\s*"
    r"[0-9]{1,4}[./-][0-9]{1,2}[./-][0-9]{1,4}"
)
# Englische Anschrift: Hausnummer vor dem Straßennamen.
_STRASSE_EN = re.compile(
    r"\b[0-9]{1,5}\s+(?:[A-Z][a-z]+\s+){1,3}"
    r"(?:Street|St\.|Road|Rd\.|Avenue|Ave\.|Lane|Drive|Boulevard|Close|Court|Place)\b"
)
_HEX = r"[0-9a-fA-F]{1,4}"
# IPv6 voll oder mit »::«; Kandidaten mit weniger als drei Doppelpunkten (Uhrzeiten) fallen weg.
_IPV6 = re.compile(
    rf"(?<![0-9A-Za-z:])(?:(?:{_HEX}:){{7}}{_HEX}|(?:{_HEX}:){{1,6}}:(?:{_HEX}(?::{_HEX}){{0,5}})?)"
    rf"(?![0-9A-Za-z:])"
)
_SVNR = re.compile(r"\b[0-9]{2}[ ]?[0-9]{6}[ ]?[A-Z][ ]?[0-9]{3}\b")


def _iban_gueltig(text: str) -> bool:
    s = text.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    umgestellt = s[4:] + s[:4]
    ziffern = "".join(str(int(c, 36)) for c in umgestellt)
    return int(ziffern) % 97 == 1


def _luhn(text: str) -> bool:
    ziffern = [int(c) for c in text if c.isdigit()]
    if not 13 <= len(ziffern) <= 19:
        return False
    summe = 0
    for i, z in enumerate(reversed(ziffern)):
        if i % 2 == 1:
            z *= 2
            if z > 9:
                z -= 9
        summe += z
    return summe % 10 == 0


def _ziffern(text: str) -> int:
    return sum(c.isdigit() for c in text)


# Nur diese Steuerzeichen sind im Freitext erlaubt.
_ERLAUBT_STEUER = {"\n", "\t"}


def unzulaessiges_zeichen(text: str) -> str | None:
    """Erstes Steuer- oder Formatzeichen (NUL, Umkehr der Schreibrichtung, Nullbreite, …) in
    `text`, als Unicode-Name; sonst None. Solche Zeichen haben im Freitext nichts verloren: sie
    verfälschen Berichte (Umkehr der Schreibrichtung) und tarnen Angaben vor dem Filter."""
    for c in text:
        if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co") and c not in _ERLAUBT_STEUER:
            return unicodedata.name(c, f"U+{ord(c):04X}")
    return None


def _normal(text: str) -> str:
    """Text für die Suche: Formatzeichen entfernt, Zeichen vereinheitlicht (NFKC), Verschleierung
    von E-Mail-Adressen (»at«, »dot«, Leerzeichen um @ und Punkt) aufgelöst."""
    t = "".join(c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf")
    t = re.sub(r"\s*[\[(]\s*at\s*[\])]\s*", "@", t, flags=re.I)
    t = re.sub(r"\s*[\[(]\s*dot\s*[\])]\s*", ".", t, flags=re.I)
    t = re.sub(r"(?<=\w)\s*@\s*(?=\w)", "@", t)
    return re.sub(r"(?<=\w)\s+\.\s+(?=\w)", ".", t)


def _maskiere(s: str) -> str:
    return s[:2] + "…" if len(s) > 2 else "…"


def finde(text: str) -> list[Treffer]:
    """Alle vermuteten personenbezogenen Angaben in `text`."""
    treffer: list[Treffer] = []
    text = _normal(text)

    def add(art: str, s: str) -> None:
        treffer.append(Treffer(art, _maskiere(s)))

    for m in _EMAIL.finditer(text):
        add("E-Mail", m.group())
    for m in _IBAN.finditer(text):
        if _iban_gueltig(m.group()):
            add("IBAN", m.group())
    for m in _KARTE.finditer(text):
        if _luhn(m.group()):
            add("Kartennummer", m.group())
    for rx in (_TELEFON_INT, _TELEFON_NAT, _TELEFON_GETRENNT):
        for m in rx.finditer(text):
            if _ziffern(m.group()) >= 7:
                add("Telefon", m.group())
    for m in _IPV4.finditer(text):
        add("IP-Adresse", m.group())
    for m in _IPV6.finditer(text):
        if m.group().count(":") >= 3:
            add("IP-Adresse", m.group())
    for art, rx in (
        ("Name mit Anrede", _ANREDE),
        ("Name mit Etikett", _ETIKETT),
        ("Anschrift", _STRASSE),
        ("Anschrift", _STRASSE_EN),
        ("Geburtsdatum", _GEBURT),
        ("Sozialversicherungsnummer", _SVNR),
    ):
        for m in rx.finditer(text):
            add(art, m.group())
    return treffer
