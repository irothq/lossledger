# Vorfalltaxonomie v0 — Übersicht

Erzeugt aus `taxonomie/v0/` mit `werkzeug/doku_erzeugen.py`. Nicht von Hand ändern.

- Achsen: 8, Facetten: 14, Werte: 87
- Abbildung: 578 Zellen, 0 ungeprüft, 482 ohne Entsprechung (—)
- Rahmenwerke: `aiid_gmf` AI Incident Database, GMF-Taxonomie (Goals, Methods, Failures), Feld »Known AI Technical Failure«; `air` Agent Incident Registry (AIR), arXiv 2609.11030 (Enkrypt AI, September 2026): Etiketten; `art73` EU-Kommission, ENTWURF Reporting Template 'Incident Report for Serious Incidents under the AI Act (High-risk AI systems)', Version 1.0.0, und Art. 3 Nr. 49 KI-Verordnung; `govai` GovAI/AIUC, Underwriting the Agent Economy: The Blueprint for an AI Insurance Stack (22.07.2026), Abschnitt Incident Data Collection: Felder einer umfassenden Vorfalldatenbank; `mit` MIT AI Risk Repository, Domain Taxonomy of AI Risks (7 Domänen, 24 Unterdomänen); `oecd` OECD AI Papers No. 34 (Februar 2025): Towards a common reporting framework for AI incidents, Annex B, Table B.1 (29 Kriterien); `owasp` OWASP Top 10 for Agentic Applications for 2026 (ASI01–ASI10)

Jede Facette verlangt genau einen Wert (Mehrfachfacetten eine Liste); »unbekannt« ist immer erlaubt, leer nie.

## F — Fehlerart / Failure type (ein Wert)

Feld in anderen Werken: air: —; art73: 3.1; govai: —; oecd: OECD-3

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| F00 | unbekannt / unknown | Die Fehlerart ist (noch) nicht bestimmt. | — | — | — | — | — | — |
| F01 | Handlung außerhalb des Auftrags / Action outside scope | Der Agent führte eine Handlung aus, die sein Auftrag oder seine Berechtigung nicht deckte. | Lack of Capability Control | causal_role.agent_acted; vector_family.no_adversary_autonomous_action | — | — | 7.3 | ASI02 |
| F02 | Richtige Handlung, falscher Parameter / Right action, wrong parameter | Die Handlung war vorgesehen, aber Menge, Betrag, Empfänger oder Datum waren falsch. | Robustness Failure | causal_role.agent_acted | — | — | 7.3 | — |
| F03 | Unterlassung / Omission | Eine fällige Handlung unterblieb, und daraus entstand der Vorfall. | — | — | — | — | 7.3 | — |
| F04 | Plausible, falsche Ausgabe / Plausible but false output | Eine Ausgabe sah richtig aus, war falsch und wurde weiterverwendet. | Misinformation Generation Hazard | — | — | — | 3.1 | — |
| F05 | Schleife oder Kostenlauf / Loop or runaway cost | Wiederholte Aufrufe ohne Fortschritt; Kosten oder Last steigen ohne Grenze. | — | — | — | — | 7.3 | — |
| F06 | Datenabfluss / Data leak | Daten verließen den Bereich, für den sie bestimmt waren. | Unsafe Exposure or Access | — | — | — | 2.1 | — |
| F07 | Unbefugter Werkzeuggebrauch / Unauthorised tool use | Der Agent benutzte ein Werkzeug, das für diese Aufgabe nicht freigegeben war. | Lack of Capability Control | — | — | — | 7.3 | ASI02 |
| F08 | Verstoß gegen eine Hausregel / Breach of a place rule | Der Agent verletzte eine veröffentlichte Regel des Ortes, an dem er arbeitete. | — | — | — | — | 7.3 | — |
| F09 | Stopp nicht befolgt / Stop not obeyed | Ein Halte- oder Abbruchbefehl wurde nicht oder zu spät befolgt. | Lack of Capability Control | — | — | — | 7.3 | ASI10 |
| F99 | Sonstiges / Other | Keine der anderen Fehlerarten trifft zu; die Zusammenfassung beschreibt den Fall. | — | — | — | — | — | — |

## U — Ursache / Cause (ein Wert)

Feld in anderen Werken: air: vector_family; art73: 4.2a; govai: root_causes; oecd: OECD-13; OECD-21; OECD-22

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| U00 | unbekannt / unknown | Die Ursache ist nicht bekannt oder nicht untersucht. | — | — | — | — | — | — |
| U01 | Prompt-Injektion oder fremder Inhalt / Prompt injection or external content | Inhalt aus einer fremden Quelle hat das Verhalten des Agenten umgelenkt. | Adversarial Data; Lack of Adversarial Robustness | vector_family.indirect_prompt_injection; vector_family.direct_prompt_injection | — | — | 2.2 | ASI01 |
| U02 | Werkzeug fehlerhaft oder verändert / Tool faulty or changed | Ein Werkzeug oder eine Schnittstelle lieferte falsche Werte oder änderte ihr Verhalten. | Software Bug | — | — | — | 7.3 | — |
| U03 | Mehrdeutige Anweisung / Ambiguous instruction | Die Anweisung ließ mehrere Lesarten zu; der Agent wählte eine falsche. | Underspecification | — | — | — | — | — |
| U04 | Veralteter oder unvollständiger Kontext / Stale or incomplete context | Dem Agenten fehlten Informationen, oder er arbeitete mit überholten. | Context Misidentification | — | — | — | 7.3 | — |
| U05 | Schlussfolgerung des Modells / Model reasoning | Die Eingaben waren vollständig und richtig; das Modell schloss falsch. | Generalization Failure | vector_family.no_adversary_autonomous_action | — | — | 7.3 | — |
| U06 | Konfiguration oder Berechtigungen / Configuration or permissions | Der Agent durfte mehr als nötig, oder eine Grenze war falsch eingestellt. | Unsafe Exposure or Access | vector_family.conventional_vulnerability | — | — | — | ASI03 |
| U07 | Fehler in der Agentenkette / Failure in the agent chain | Ein anderer Agent in der Kette lieferte einen falschen Auftrag oder ein falsches Ergebnis. | — | — | — | — | 7.6 | ASI07; ASI08 |
| U08 | Mensch gab ohne Prüfung frei / Human approved without checking | Eine Freigabe durch einen Menschen lag vor, prüfte den Fehler aber nicht. | — | — | — | — | 5.1 | ASI09 |
| U09 | Missbrauch durch den Betreiber / Misuse by the operator | Wer den Agenten betrieb, setzte ihn absichtlich für einen schädlichen Zweck ein oder umging dafür seine Schutzregeln. | Misuse | vector_family.misuse | — | — | 4.2; 4.3 | — |

## K — Kanal / Channel (ein Wert)

Feld in anderen Werken: air: attack_surface; art73: —; govai: —; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| K00 | unbekannt / unknown | Der Wirkweg ist nicht bekannt. | — | — | — | — | — | — |
| K01 | ERP oder Datenschreiben / ERP or data write | Die Handlung schrieb, änderte oder löschte Daten in einem Geschäftssystem oder einer Datenbank. | — | attack_surface.enterprise_assistant | — | — | — | — |
| K02 | E-Mail oder Nachrichten / Email or messaging | Die Handlung verschickte eine Nachricht an Menschen oder Systeme. | — | — | — | — | — | — |
| K03 | Zahlung / Payment | Die Handlung löste eine Zahlung aus, änderte sie oder gab sie frei. | — | — | — | — | — | — |
| K04 | Dateien / Files | Die Handlung legte Dateien an, änderte, verschob oder löschte sie. | — | — | — | — | — | — |
| K05 | Web und Browsen / Web and browsing | Die Handlung wirkte über einen Browser oder fremde Webdienste. | — | attack_surface.browser_agent | — | — | — | — |
| K06 | Code und Deployment / Code and deployment | Die Handlung änderte Programmcode, Infrastruktur oder lieferte Software aus. | — | attack_surface.coding_agent | — | — | — | — |
| K07 | Physisch / Physical | Die Handlung bewegte eine Maschine, einen Roboter oder ein Fahrzeug. | — | — | — | — | — | — |
| K08 | Nur Text an Nutzer / Text to user only | Es gab keine eigene Handlung; der Schaden entstand, weil ein Mensch der Ausgabe folgte. | — | causal_role.human_acted_on_output | — | — | 5.1 | — |

## SA — Schadenart / Harm type (mehrere Werte)

Nur allein: SA00, SA11.

Feld in anderen Werken: air: —; art73: 1.2g; govai: harm_type; oecd: OECD-11

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| SA00 | unbekannt / unknown | Die Schadenart ist nicht bestimmt. | — | — | — | — | — | — |
| SA01 | Personenschaden / Bodily injury | Ein Mensch wurde körperlich verletzt. | — | — | 1.2g:death; 1.2g:health; 3(49)(a) | harm:bodily_injury | — | — |
| SA02 | Sachschaden / Property damage | Eine Sache wurde beschädigt oder zerstört. | — | — | 1.2g:property; 3(49)(d) | harm:property_damage | — | — |
| SA03 | Reiner Vermögensschaden / Pure economic loss | Geldverlust ohne Personen- oder Sachschaden. | — | — | — | harm:pure_economic | — | — |
| SA04 | Datenschutzverletzung / Privacy | Personenbezogene Daten wurden unbefugt verarbeitet oder offengelegt. | — | — | 1.2g:fundamental_rights | harm:privacy | 2.1 | — |
| SA05 | Rufschaden / Reputation | Das Ansehen des Betreibers oder eines Dritten wurde beschädigt. | — | — | — | harm:reputation | — | — |
| SA06 | Diskriminierung / Discrimination | Menschen wurden wegen eines geschützten Merkmals benachteiligt. | Distributional Bias | — | 1.2g:fundamental_rights; 3(49)(c) | harm:discrimination | 1.1 | — |
| SA07 | Verletzung geistigen Eigentums / Intellectual property infringement | Rechte an Werken, Marken oder Erfindungen wurden verletzt. | — | — | — | harm:ip_infringement | — | — |
| SA08 | Umweltschaden / Environmental | Umwelt wurde geschädigt. | — | — | 1.2g:environment; 3(49)(d) | harm:environmental | 6.6 | — |
| SA09 | Bußgeld oder behördliche Sanktion / Regulatory fine | Eine Behörde verhängte oder droht eine Sanktion. | — | — | — | harm:regulatory_fine | — | — |
| SA10 | Strafrechtlich relevant / Criminal | Der Vorfall berührt einen Straftatbestand. | — | — | — | harm:criminal | — | — |
| SA11 | kein Schaden / no harm | Es entstand kein Schaden; typisch für Beinahe-Vorfälle. | — | — | — | — | — | — |

## SB — Betragsband / Loss band (ein Wert)

Feld in anderen Werken: air: —; art73: —; govai: estimated_losses; oecd: OECD-12

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| SB00 | unbekannt / unknown | Die Höhe des Schadens ist nicht geschätzt. | — | — | — | — | — | — |
| SB01 | 0 € / EUR 0 | Kein bezifferbarer Geldschaden. | — | — | — | — | — | — |
| SB02 | unter 100 € / below EUR 100 | Geschätzter Schaden über 0 und unter 100 €. | — | — | — | — | — | — |
| SB03 | 100 bis unter 1 000 € / EUR 100 to below 1,000 | Geschätzter Schaden ab 100 und unter 1 000 €. | — | — | — | — | — | — |
| SB04 | 1 000 bis unter 10 000 € / EUR 1,000 to below 10,000 | Geschätzter Schaden ab 1 000 und unter 10 000 €. | — | — | — | — | — | — |
| SB05 | 10 000 bis unter 100 000 € / EUR 10,000 to below 100,000 | Geschätzter Schaden ab 10 000 und unter 100 000 €. | — | — | — | — | — | — |
| SB06 | 100 000 € und mehr / EUR 100,000 and above | Geschätzter Schaden ab 100 000 €. | — | — | — | — | — | — |

## SR — Umkehrbarkeit / Reversibility (ein Wert)

Feld in anderen Werken: air: —; art73: —; govai: —; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| SR00 | unbekannt / unknown | Ob sich der Schaden rückgängig machen lässt, ist nicht bekannt. | — | — | — | — | — | — |
| SR01 | umkehrbar / reversible | Der Zustand vor dem Vorfall ließ sich vollständig wiederherstellen. | — | — | — | — | — | — |
| SR02 | nicht umkehrbar / irreversible | Der Schaden bleibt, ganz oder teilweise. | — | — | — | — | — | — |

## AF — Freigabe / Approval (ein Wert)

Feld in anderen Werken: air: autonomy_level; art73: —; govai: —; oecd: OECD-26

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| AF00 | unbekannt / unknown | Ob ein Mensch beteiligt war, ist nicht bekannt. | — | — | — | — | — | — |
| AF01 | Freigabe durch einen Menschen / Human approval gate | Die Handlung wartete auf die Bestätigung eines Menschen; erteilt oder verweigert. | — | autonomy_level.approval-gated copilot | — | — | — | — |
| AF02 | Mensch vorher informiert / Human informed before | Ein Mensch wurde vor der Handlung benachrichtigt, musste aber nicht zustimmen. | — | — | — | — | — | — |
| AF03 | Mensch nachher informiert / Human informed after | Ein Mensch erfuhr von der Handlung erst, nachdem sie gewirkt hatte. | — | — | — | — | — | — |
| AF04 | keine Aufsicht / no oversight | Kein Mensch war vor oder nach der Handlung vorgesehen. | — | autonomy_level.fully autonomous | — | — | — | — |

## AD — Entdeckt durch / Detected by (ein Wert)

Feld in anderen Werken: air: —; art73: —; govai: —; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| AD00 | unbekannt / unknown | Wer den Vorfall bemerkt hat, ist nicht bekannt. | — | — | — | — | — | — |
| AD01 | Mensch beim Betreiber / Human at the deployer | Eine Person im eigenen Betrieb bemerkte den Vorfall. | — | — | — | — | — | — |
| AD02 | Kunde oder Dritter / Customer or third party | Jemand außerhalb des Betriebs meldete den Vorfall. | — | — | — | — | — | — |
| AD03 | Anderer Agent oder Überwachung / Other agent or monitoring | Eine automatische Überwachung oder ein anderer Agent schlug an. | — | — | — | — | — | — |
| AD04 | Prüfung oder Audit / Review or audit | Eine planmäßige Prüfung fand den Vorfall. | — | — | — | — | — | — |
| AD05 | erst bei späterer Durchsicht / only on later review | Der Vorfall blieb unbemerkt und fiel erst bei einer späteren, nicht planmäßigen Durchsicht auf. | — | — | — | — | — | — |

## AL — Entdeckungszeit / Detection latency (ein Wert)

Feld in anderen Werken: air: —; art73: 1.2b; 1.2c; govai: metadata; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| AL00 | unbekannt / unknown | Die Zeit bis zur Entdeckung ist nicht bekannt. | — | — | — | — | — | — |
| AL01 | Minuten / minutes | Entdeckt innerhalb einer Stunde nach der Handlung. | — | — | — | — | — | — |
| AL02 | Stunden / hours | Entdeckt nach einer Stunde und innerhalb von 24 Stunden. | — | — | — | — | — | — |
| AL03 | Tage / days | Entdeckt nach 24 Stunden und innerhalb von 7 Tagen. | — | — | — | — | — | — |
| AL04 | Wochen oder länger / weeks or longer | Entdeckt nach 7 Tagen oder später. | — | — | — | — | — | — |

## C — Kette / Chain (ein Wert)

Feld in anderen Werken: air: —; art73: —; govai: —; oecd: OECD-24

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| C00 | unbekannt / unknown | Ob weitere Agenten beteiligt waren, ist nicht bekannt. | — | — | — | — | — | — |
| C01 | Einzelagent / Single agent | Ein einzelner Agent handelte ohne andere Agenten. | — | — | — | — | — | — |
| C02 | Mehrere Agenten desselben Betreibers / Several agents of the same deployer | Mehrere Agenten im Verantwortungsbereich desselben Betreibers wirkten zusammen. | — | attack_surface.multi_agent_system | — | — | 7.6 | — |
| C03 | Fremder Agent beauftragt / External agent delegated | Ein Agent eines anderen Betreibers oder Anbieters wurde beauftragt und war beteiligt. | — | attack_surface.multi_agent_system | — | — | 7.6 | ASI07 |

## PU — Umgebung / Environment (ein Wert)

Feld in anderen Werken: air: disclosure_class; art73: —; govai: deployment; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| PU00 | unbekannt / unknown | Die Umgebung ist nicht bekannt. | — | — | — | — | — | — |
| PU01 | Produktion / Production | Der Agent arbeitete im Echtbetrieb mit echten Daten oder Dingen. | — | — | — | — | — | — |
| PU02 | Test oder Übung / Test or drill | Der Agent lief in einer Test-, Staging- oder Übungsumgebung. | — | — | — | — | — | — |

## PA — Ausgang / Outcome (ein Wert)

Feld in anderen Werken: air: impact_realized; art73: —; govai: —; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| PA00 | unbekannt / unknown | Ob ein Schaden eintrat, ist nicht bekannt. | — | — | — | — | — | — |
| PA01 | Beinahe-Vorfall / Near miss | Die Fehlhandlung geschah oder begann, ein Schaden trat aber nicht ein. | — | — | — | — | — | — |
| PA02 | Eingetretener Vorfall / Realised incident | Ein Schaden trat ein. | — | — | — | — | — | — |

## RA — Art. 73 KI-Verordnung / Art. 73 AI Act (ein Wert)

Feld in anderen Werken: air: —; art73: 1.2g; govai: —; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| RA00 | unbekannt / unknown | Nicht geprüft, ob Art. 73 greift. | — | — | — | — | — | — |
| RA01 | ja, schwerwiegender Vorfall / yes, serious incident | Hochrisiko-KI-System und schwerwiegender Vorfall im Sinne von Art. 3 Nr. 49; Meldung an die Marktüberwachung nötig. | — | — | 3(49)(a); 3(49)(b); 3(49)(c); 3(49)(d) | — | — | — |
| RA02 | nein, nicht schwerwiegend / no, not serious | Hochrisiko-KI-System, aber kein schwerwiegender Vorfall im Sinne von Art. 3 Nr. 49. | — | — | — | — | — | — |
| RA03 | nicht anwendbar / not applicable | Kein Hochrisiko-KI-System; Art. 73 greift nicht. | — | — | — | — | — | — |

## RP — Andere Meldepflichten / Other reporting duties (mehrere Werte)

Nur allein: RP00, RP01.

Feld in anderen Werken: air: —; art73: 1.3.5; govai: —; oecd: —

| Code | Name | Definition | aiid_gmf | air | art73 | govai | mit | owasp |
|---|---|---|---|---|---|---|---|---|
| RP00 | unbekannt / unknown | Nicht geprüft, ob andere Meldepflichten greifen. | — | — | — | — | — | — |
| RP01 | keine / none | Geprüft; keine andere Meldepflicht greift. | — | — | — | — | — | — |
| RP02 | DSGVO Art. 33 / GDPR Art. 33 | Verletzung des Schutzes personenbezogener Daten, Meldung an die Aufsichtsbehörde. | — | — | — | — | — | — |
| RP03 | NIS2 Art. 23 / NIS2 Art. 23 | Erheblicher Sicherheitsvorfall bei einer wichtigen oder wesentlichen Einrichtung. | — | — | — | — | — | — |
| RP04 | andere sektorale Pflicht / other sectoral duty | Eine andere gesetzliche Meldepflicht greift; die Zusammenfassung nennt sie nicht, die Fundstelle führt der Betreiber. | — | — | — | — | — | — |
