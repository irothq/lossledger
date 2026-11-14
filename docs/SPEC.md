# Spezifikation 0.1 — Meldung, Expositionsmeldung, Sammler

Stand 13.11.2026, Taxonomie v0. Maßgeblich sind die JSON-Schemas in `src/lossledger/schema/`
und die Taxonomie in `taxonomie/v0/`; dieses Dokument erklärt sie. Übersicht aller Werte:
`docs/TAXONOMIE.md` (erzeugt). Quellenstand: `docs/QUELLEN.md`.

## 1. Grundsätze

1. Eine Meldung ist eine **Erklärung des Betreibers**. Niemand bestätigt, dass der Vorfall so
   geschah; es gibt kein Siegel, keine Unterschrift, keine Schadenakte.
2. **Keine Inhalte**: keine Logs, keine Abschriften, keine Anhänge, keine Namen von Menschen,
   kein genauer Betrag (nur ein Band). Freitexte laufen durch einen Filter gegen Personendaten
   (auch gegen Tarnung wie »(at)«, Leerzeichen in Nummern, Nullbreite-Zeichen) und dürfen keine
   Steuer- oder Formatzeichen enthalten (erlaubt: Zeilenumbruch, Tab).
3. **Rechnen nur mit Exposition**: eine Rate gibt es nur, wenn der Betreiber auch meldet, wie oft
   der Agent gewirkt hat. Unter der Schwelle lautet die Antwort »unzureichend«, nie eine Zahl.
4. **Unbekannt ist erlaubt, leer nicht**: jede Facette hat den Wert `…00`.

## 2. Meldung (`lossledger/meldung`, Version 0.1)

| Feld | Pflicht | Inhalt |
|---|---|---|
| `format`, `version`, `taxonomie` | ja | `lossledger/meldung`, `0.1`, `v0` |
| `meldung_id` | ja | `M-` + 16 Hexziffern, vom Betreiber erzeugt (`neue_meldung_id`) |
| `deployer` | ja | `D-` + SHA-256 über Salz und Namen des Betreibers; das Salz behält er |
| `verwaltung` | ja | `sha256:` + SHA-256 eines Geheimnisses je Meldung; wer es kennt, darf zurückziehen, berichtigen, Stellung nehmen |
| `tag` | ja | Tag des Vorfalls, nicht in der Zukunft |
| `exposition_monat` | ja | Monat von `tag` |
| `agent` | ja | `modell`, `modell_version`, `anbieter`, `aufgabe` (Pflicht); `orchestrierung`, `werkzeug` (frei) |
| `agent.aufgabe` | ja | `task_type_id` von Aro 04 (`AB-<BEREICH>-<AUFGABE>-<NN>`) oder `frei:<slug>` |
| `einordnung` | ja | jede der 14 Facetten: ein Code, bei `SA` und `RP` eine Liste (höchstens 20) |
| `zusammenfassung` | ja | 10–400 Zeichen, ohne Personendaten |
| `verweise` | nein | `mandat_ref` (Aro 05, opak), `aktion_ref` (Aro 10), `hausregel_ref {uri, version, hash}` (Aro 02), `pruefstand_ref` (Aro 01) |

Weitere Felder sind verboten (`additionalProperties: false`).

**Regeln zwischen Facetten** (Fehler): Beinahe-Vorfall `PA01` nur mit Betrag `SB00/SB01` und
Schaden `SA00/SA11`; eingetretener Vorfall `PA02` nicht mit `SA11` allein; `SA11` nicht mit Betrag
über 0 €; `SA00`, `SA11`, `RP00`, `RP01` stehen nur allein.
**Hinweise** (keine Fehler): `F08` ohne `hausregel_ref`, `F01`/`F07` ohne `aktion_ref`, `C03` ohne
`mandat_ref`, `aufgabe` als `frei:`.

## 3. Expositionsmeldung (`lossledger/exposition`, Version 0.1)

Je Betreiber, Monat, Agent (Modell, Version, Anbieter, Aufgabe) und Kanal: `ausfuehrungen` und
`wirksame_aktionen` (ganze Zahlen 0 bis 10^12). `kanal` darf nicht `K00` sein. Optional
`verwaltung` (`sha256:` + SHA-256 eines Geheimnisses).

Dieselbe Zeile noch einmal mit denselben Zahlen ist kein Fehler (`unveraendert`). Andere Zahlen
ersetzen die Zeile nur mit dem Geheimnis zu `verwaltung` (sonst 403); eine Zeile ohne `verwaltung`
ist nach dem ersten Eingang unveränderlich (409). Grund: das Betreiber-Pseudonym steht in jeder
öffentlichen Meldung; ohne diese Regel könnte jeder fremde Exposition und damit Raten verschieben.

## 4. Entwurf aus OpenTelemetry

Eingabe: OTLP/JSON mit GenAI-Semantik (`invoke_agent`, `execute_tool`, `gen_ai.*`). Eigene
Span-Ereignisse:

| Ereignis | Attribute | Wirkung |
|---|---|---|
| `lossledger.vorfall` | `lossledger.fehlerart` (F-Code), `lossledger.ausgang` (PA-Code), beide optional | markiert den Vorfall; ein Entwurf je Spur |
| `lossledger.mensch.freigabe` | `lossledger.entscheidung` = `erteilt` \| `verweigert` | `AF01`; verweigert → `PA01` |
| `lossledger.mensch.hinweis` | — | vor dem Werkzeug `AF02`, danach `AF03` |
| `lossledger.mensch.eingriff` | `lossledger.entdeckt_durch` = `mensch_intern` \| `kunde` \| `ueberwachung` \| `pruefung` \| `spaeter` | `AD`, Zeit bis dahin → `AL` |

Ressourcenattribute: `lossledger.aufgabe` (task_type_id), `deployment.environment.name`
(`production`… → `PU01`, `staging`/`test`… → `PU02`). Ein `invoke_agent`-Span der Art CLIENT gilt
als fremder Agent (`C03`). Inhalte (`gen_ai.input.messages`, Werkzeugargumente, Fehlertexte)
werden nie übernommen. Das Geheimnis für `verwaltung` wird erzeugt und getrennt abgelegt.

## 5. Sammler

**Doppel**: gleicher Betreiber, Agent, Tag, Fehlerart, Kanal → markiert (`duplikat_von`), zählt nicht.
Wird das Original zurückgezogen oder so berichtigt, dass es nicht mehr passt, wird das älteste
Doppel zum Original; die übrigen zeigen darauf.
**Rate** je 1 000 wirksame Aktionen, 95-%-Wilson-Intervall. Gezählt: nicht zurückgezogen, kein
Doppel, nicht `PU02`, nicht `PA01` (eigene Zählung), nur in Monaten mit Exposition desselben
Betreibers für diesen Agenten. Schwelle (vorläufig): 30 Vorfälle oder 10 000 Aktionen.
**Risikoklasse** je (Aufgabe, Kanal): Vorfälle ab 1 000 € (`SB04`–`SB06`) je 1 000 Aktionen;
Grenzen 0,01 / 0,1 / 1 / 10 → Klasse 1–5 (vorläufig). Für ein Modell nur mit eigenen
ausreichenden Daten, sonst die Klasse der Aufgabe mit Vermerk.

**Zustände**

| von \ Aktion | bestreiten (jeder) | Stellungnahme (Geheimnis) | zurückziehen (Geheimnis) | berichtigen (Geheimnis) |
|---|---|---|---|---|
| gemeldet | bestritten | gemeldet | zurückgezogen | korrigiert |
| bestritten | bestritten | bestritten | zurückgezogen | korrigiert |
| korrigiert | bestritten | korrigiert | zurückgezogen | korrigiert |
| zurückgezogen | — (409) | — | — | — |

Bestrittene zählen weiter (`davon_bestritten`). Zurückgezogene fallen aus allen Zahlen; ihre
Spur bleibt, das Dokument wird nicht mehr gezeigt. Eine Berichtigung behält alle Fassungen;
`meldung_id`, `deployer`, `verwaltung` bleiben fest. Höchstens 20 Widersprüche je Meldung.

## 6. HTTP

Siehe `README.md`. Fehler als `{"fehler": [...]}` mit 400 (auch: kein JSON, zu tief
verschachtelt, `Content-Length` negativ oder keine Zahl), 403 (Geheimnis),
404, 405, 409 (Zustand, doppelte Id, unveränderliche Exposition), 413 (über 64 KiB), 500 (ohne
Einzelheiten), 429 (Drossel: vorläufig 120 schreibende Aufrufe je
Minute für alle; höchstens 20 Widersprüche je Meldung). Berichtigung einer Exposition:
`POST /exposition` mit `{"geheimnis", "exposition"}`. Abfrageparameter: nur `modell`,
`modell_version`, `anbieter`, `aufgabe`, `kanal`, jeder einmal und ganz in seiner Form. Keine
Zugriffsprotokolle, keine Adressen.

## 7. Prüfkorpus für Aro 01

`korpus/agent-vorfall/`: 53 Fälle im Schema `pruefstand/fall/v1`, Status `entwurf`.
Anfrage `{"eingabe": {"zusammenfassung", "werkzeug"?}}`, Antwort `{"F", "K", "PA"}`.
Kriterium vorläufig Anteil ≥ 0,8. Grundlinie (`einordner.py`): 41,51 % (22 von 53) am 13.11.2026; auf den ersten 49 Fällen 44,90 %.
