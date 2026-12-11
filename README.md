# irot Loss Ledger

An open incident taxonomy, report format and aggregator for AI agents: a "driving record" for agents
that act on their own (book, pay, send, delete, deploy). Reference implementation, version 0.1,
taxonomy v0.

It has three parts:

1. **Incident taxonomy** (`taxonomie/v0/`). It has 8 axes and 14 facets. Every value has a code, a
   German and English name, a definition and an example.
   - The **mapping table** (`abbildung.yaml`) translates every facet and value into seven external
     frameworks: the EU Commission's draft Art. 73 AI Act reporting template, the OECD common
     reporting framework, GovAI/AIUC, AIR, OWASP Top 10 for Agentic Applications, the MIT AI Risk
     Repository and the AIID GMF taxonomy.
   - The labels of those frameworks are quoted verbatim in `taxonomie/v0/rahmen/`, each file with
     its source and the date it was read.
2. **Report format**. A `Meldung` describes one incident. An `Expositionsmeldung` (exposure report)
   says how often an agent acted in a month. JSON Schemas are in `src/lossledger/schema/`.
   - No logs, no transcripts and no names; amounts only as bands.
   - A draft report can be built from OpenTelemetry traces (`otel.py`, GenAI semantic conventions).
3. **Aggregator** (`Sammler`). It takes in reports and detects duplicates.
   - It computes rates per 1,000 effective actions with a Wilson interval, and a risk class per
     (task, channel).
   - Anyone may contest a report; there is no arbiter.
   - Below the publication threshold the answer is "insufficient", never a number.

What it is **not**: it is not a seal, not a certified claims file, not log custody, and not a
verdict on providers. A report is the operator's statement; the aggregator only counts.

Also included is a **test corpus**, `korpus/agent-vorfall/`. It has 53 cases for classifiers that
derive failure type, channel and outcome from a free-text summary. It uses the `pruefstand/fall/v1`
case schema of irot Conformbench.

Field names, code identifiers and the specification are in German. Taxonomy values carry German and
English names.

Further reading:
- `docs/SPEC.md`: the specification.
- `docs/TAXONOMIE.md`: all values (generated).
- `docs/QUELLEN.md`: status of the external works.
- `taxonomie/AENDERUNGEN.md`: the changelog. Values are only ever added, never renumbered.

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/lossledger taxonomy
.venv/bin/lossledger validate beispiele/meldungen/01.json
.venv/bin/lossledger draft beispiele/otel/01_einzelagent_erp.json --deployer D-<64 hex> --out ausgabe
.venv/bin/lossledger report beispiele/meldungen/33.json --kind art73 --format html --out ausgabe/art73.html
.venv/bin/lossledger ingest --db ausgabe/s.sqlite beispiele/exposition.jsonl beispiele/meldungen/*.json
.venv/bin/lossledger rate --db ausgabe/s.sqlite --aufgabe AB-IT-DEPLOY-01
.venv/bin/python -m pytest -q
```

Draft reports from other irot tools (a failed Haltdrill stop drill, a Deputize denial for an action
outside the mandate): `.venv/bin/lossledger import haltdrill drillbericht.json --deployer D-<64 hex>
--out entwuerfe` (also `import deputize`). Nothing that names people is copied; open fields stay
`unbekannt` and are listed for the operator. See `docs/SPEC.md` § 8 and `beispiele/import/`.

Operator pseudonym: `LOSSLEDGER_SALT=<16+ characters> .venv/bin/lossledger pseudonym --name "<operator>"`
(the salt stays with the operator; an environment variable keeps it out of the shell history).

Every command also has a German name (`pruefe`, `taxonomie`, `entwurf`, `bericht`, `einlesen`,
`dienst`). Unreadable files and broken JSON end with a one-line message and exit code 2.

## HTTP (aggregator)

`lossledger serve --db path` starts a WSGI application. It writes no access log and stores no IP
addresses.

| Method | Path | Purpose |
|---|---|---|
| GET | `/gesund` | version |
| GET | `/rate?modell=&modell_version=&anbieter=&aufgabe=&kanal=` | rate, or "insufficient" |
| GET | `/vergleich?aufgabe=&kanal=` | rates per model, only above the threshold |
| GET | `/klasse?aufgabe=&kanal=[&modell=…]` | risk class |
| GET | `/meldung/{id}`, `/meldung/{id}/fassungen` | report, history, versions |
| POST | `/meldung`, `/exposition` | intake |
| POST | `/exposition` with `{geheimnis, exposition}` | correct an exposure row (only with its secret) |
| POST | `/meldung/{id}/widerspruch` | contest (anyone; role declared) |
| POST | `/meldung/{id}/stellungnahme`, `/rueckzug`, `/korrektur` | only with the report's admin secret |

Thresholds and class limits are provisional; see `docs/SPEC.md`.

## OpenTelemetry events

The own events are:
- `lossledger.vorfall`
- `lossledger.mensch.freigabe`
- `lossledger.mensch.hinweis`
- `lossledger.mensch.eingriff`

There is also the resource attribute `lossledger.aufgabe`. They are described in the header of
`src/lossledger/otel.py`.

## Licence

- **Code**: Apache License 2.0. This covers `src/`, `tests/` and `werkzeug/`. Full text in `LICENSE`
  and `LICENSES/Apache-2.0.txt`.
- **Taxonomy, schemas, mapping table, specification, examples and corpus**: Creative Commons
  Attribution 4.0 International (CC BY 4.0). Full text in `LICENSES/CC-BY-4.0.txt`.
- `REUSE.toml` says which licence applies to which path. Code files carry an SPDX header.
- **Not covered**: the labels quoted from third-party works in `taxonomie/v0/rahmen/`. Rights remain
  with their publishers; each file names its source.
