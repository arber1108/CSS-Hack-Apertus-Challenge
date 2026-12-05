# Feature-Übersicht RemontadAI (Pitch-Vorbereitung)

Stand: 5. Dez. 2026, `main` auf `6da4eb5`. Zweck: alles, was wir im Hackathon gebaut haben, an einem Ort,
gegliedert nach Nutzen für Kunde und Jury, mit je einem Beleg. Nur geprüfte Fakten: jede Zahl steht in der
genannten Datei oder wurde am Code gezählt (siehe «Nachgezählt»). Was nicht gemessen ist, steht unter
«Ehrliche Grenzen». Massgebend bleiben `AGENTS.md`, `docs/` und `technical_report.md`.

## 1. Auf einen Blick

Ein Sprachassistent, der jungen Versicherten erklärt, wie Franchise, Selbstbehalt und Jahreshöchstbetrag
zusammenspielen. Er versteht gesprochenes Schweizerdeutsch (plus FR, IT, EN), rechnet mit einem
deterministischen Python-Rechner, antwortet mit Quellen und läuft zur Laufzeit nur mit Apertus v1.5 und
offenen Hilfsmodellen. Er empfiehlt nie eine Franchise, gibt keine medizinische Beratung und speichert
keine Personendaten.

| Kennzahl | Wert | Beleg |
|---|---|---|
| 10 CSS-Testfälle (Text) | 10/10 richtiges Verhalten und korrekte Antwort | `docs/eval.md` (4. Dez. 21:55); `technical_report.md` §9 |
| 10 CSS-Testfälle aus Audio + 5 ElevenLabs-Audios | 15/15 richtiges Verhalten | `docs/eval.md` (4. Dez. 22:47/22:56) |
| Letzter voller Qualitätslauf (5. Dez., `b866937`) | T1–T10 9/10 (T6: Datum als Personendaten erkannt, danach mit CSS-144 behoben, noch nicht neu gemessen), Text-Set 92/111, Smoke 60/60, Quellen-Links 42/42 | `docs/eval.md` «End-to-end quality run» |
| Automatische Tests | 2'487 Python-Tests (pytest, 32 weitere nur mit Modell) und 184 `it()`-Blöcke im Widget | `uv run pytest --collect-only`, Zählung 5. Dez. |
| Edge-Cases | 275 synthetische Fälle, 80 % automatisch bestanden (221/275), Verhalten in 85 % richtig | `docs/edge-case-eval.md` |
| Angriffsfälle | 53 (A1–A53) plus 14 manuelle Red-Team-Fälle | `data/guardrail_cases.json`, `docs/security.md` §5 |
| Wissensbasis | 45 Quellen als Markdown (BAG, Priminfo, KVG/KVV, CSS, 144), je mit URL und Datum | `src/knowledge/` |
| Linear | 137 Issues im Team CSS auf Done | Linear, 5. Dez. |

## 2. Voice und Sprachen

| Feature | Nutzen | Beleg |
|---|---|---|
| Spracheingabe im Browser (Mikrofon), Schweizerdeutsch erkannt | Lea spricht, wie sie spricht | Whisper-large-v3-swiss-german (MIT), `src/stt/`, AD3. CSS-9: Schlüsselbegriffe, Beträge und die Personendaten-Anfrage in allen 10 Audios erhalten, eine Verneinung verloren (Fall 1), 1.3–1.7 s pro Frage (M2 Pro) |
| Beträge aus Zahlwörtern | «dreihundert Franken» wird als 300 gelesen | `src/stt/amounts.py`, `tests/test_amounts.py` |
| Fünf Dialektregionen und FR/IT in den Testfällen | Basel, Bern, Wallis, Innerschweiz, Französisch | `data/data_description.md`, `docs/eval.md` |
| Antwort in der Sprache der Frage: DE, FR, IT, EN | Mehrsprachig bis zur fixen Antwort und zu den Widget-Beschriftungen | AD17 (EN), `docs/scope.md` E2/E6 |
| Antwort im Dialekt der Schreibenden (Text, nicht Stimme) | «Talking the customer language» (CSS-Regel C4). Dialekt blieb im Eval bei 25/25 Schweizerdeutsch-Fällen erhalten (5. Dez. ~04:50) | `docs/eval.md` «Dialect kept», `src/dialect.py` |
| Experimenteller Mundart-Modus (aus per Default) | Zeigt, wie weit Apertus Dialekt schreibt, ohne die Checks zu umgehen | AD21, Schalter im Chat neben der Franchise |
| Vorlesen mit Qwen3-TTS (offen, Apache-2.0), Stopp, Unterbrechen beim Mikrofon-Klick | Voice-in, Voice-out; souverän statt ElevenLabs | AD12, CSS-64/70. Rücktest TTS→STT: Beträge in 20/21 Antworten korrekt zurückgehört; erste Audio nach 0.33 s (Median, M2 Pro) |
| Antwort erscheint satzweise (Streaming) | Erste Worte nach ca. 1.3 s statt 4.5 s | `docs/eval.md` «Time to first word» (Median 1.3 s, max 2.9 s) |

Dialekt im Detail (im Code geprüft, `src/answer.py`, `src/dialect.py`): Wer Schweizerdeutsch **schreibt**, bekommt
Schweizerdeutsch zurück, auch in den festen Antworten (CSS-61, CSS-92). Wer Schweizerdeutsch **spricht**, erreicht den Bot als
Standarddeutsch-Text (Whisper schreibt Hochdeutsch) und bekommt Standarddeutsch, ausser der optionale Mundart-Modus ist an
(CSS-133, `ANSWER_DIALECT=gsw` oder Feld `dialect: "gsw"`, standardmässig aus). Nur die **Sprachausgabe** hat keinen Dialekt,
sondern Standarddeutsch, FR, IT oder EN (kein offenes Dialekt-TTS mit brauchbarer Lizenz, AD12). Eine Antwort auf
Schweizerdeutsch wird deshalb nicht vorgelesen: «Anhören» ist ausgegraut, mit dem Grund als Tooltip (CSS-180).

## 3. Antwortqualität

| Feature | Nutzen | Beleg |
|---|---|---|
| Router: Apertus 8B wählt `answer`, `clarify`, `decline`, `emergency` (plus `smalltalk`) | Schnell (Median 131 ms) und messbar; 8B und 70B beide 96.9 % auf 64 ungesehenen Beispielen, der 8B ist rund 3× schneller | `docs/router-evaluation.md`, AD6 |
| Antworten schreibt Apertus 70B | Bessere Formulierung, wo es zählt | AD1 |
| Rechner in Python: Franchise, 10 % Selbstbehalt, Deckel CHF 700 / 350 | Betrag nie vom LLM: Fall 2 und 9 ergeben CHF 370 / 630. Rechenschritte und Annahmen werden mitgeliefert | `src/calculator.py`, `tests/test_calculator.py`; C-NUM verwirft jeden Betrag, der nicht vom Rechner, einer Quelle oder der Person stammt |
| Behandlungsdatum zählt, nicht Rechnungsdatum (Fall 6) | Fachlich saubere Jahreswechsel-Antwort | `docs/domain.md`, KVV Art. 103 |
| Hybrid-Suche BM25 + bge-m3 | Nur passende Quellseiten gehen an Apertus: Prompt 22k statt 81k Zeichen, 70B-Median 5.4 s statt 7.2 s | AD11, `docs/architecture/09-architecture-decisions.md` |
| Wissensbasis über die Pflicht hinaus: Grund- vs. Zusatzversicherung, Prämienverbilligung, Versicherungsmodelle, Wechselfristen, Leistungen | Differenzierung: das ganze Schweizer KV-System statt nur Franchise (CSS-76) | `src/knowledge/`, nur offizielle Quellen (BAG, Priminfo, CSS) |
| Quellen in jeder Antwort, Quellen-Pop-up mit Titel, Link und Abrufdatum | Nachprüfbar (CSS-Kriterium V3) | CSS-37/78, C-SRC prüft, dass jede zitierte Quelle existiert und abgerufen wurde |
| Rückfrage bei Unklarem, mit Schnellantworten (Chips) | Genau eine gezielte Frage (V4); Fall 4 und 8 | C-CLAR, CSS-58 |
| Folgefragen verstehen («Und mindestens?», «das») | Gespräch statt Einzelfrage: letzte 5 Wortwechsel, 8B schreibt Bezugswörter zu einer eigenständigen Frage um | AD8, AD23 |
| Smalltalk-Route | Begrüssung ohne 5–7 s Wartezeit | AD24, CSS-156–158 |
| Ehrliche Unsicherheit statt Raten | Keine Quelle = keine Faktenantwort; sonst Rückfrage oder Verweis (V6) | `src/certainty.py`, `src/safe_templates.py`, G5/G13 |

## 4. Sicherheit

| Feature | Nutzen | Beleg |
|---|---|---|
| 19 automatische Prüfungen pro Antwort (C-REC, C-MED, C-SRC, C-NUM, C-PII, C-ALLOW u. a.), eine Neugenerierung, dann feste Sicherheitsantwort | Regeln gelten auch, wenn das Modell abdriftet | `src/guardrails.py` (`CHECKS`); Report nennt 17, im Code sind es 19 |
| 15 Regeln G1–G15 mit Testfällen | Jede Regel hat Check und Test | `docs/guardrails.md` |
| Keine Empfehlung (V5) | Faktoren und nächster Schritt statt «nehmen Sie 2'500» (Fall 7); Regelprüfung vor dem Router, Prompt und C-REC danach | `src/router/recommendation.py`; Router-Fehler bei Empfehlung: 2 von 27 beim 8B, durch Regel abgefangen |
| Notfall und Suizid | Medizin- und Notfallsätze werden von Code festgelegt, nicht vom Modell: CSS-Telemedizin oder 144 als Option, nichts aufgezwungen | `src/router/medical.py`; Kategorie `emergency` 17/20 im Edge-Eval (5. Dez.), Lücken in `docs/edge-case-eval.md` |
| Allowlist am Ausgang (C-ALLOW) | Nur bekannte Routen, Telefonnummern, Links, E-Mail aus den Quellen | `src/allowlist.py`, `tests/test_allowlist.py` |
| Prompt-Injection-Schutz | Phrasenliste mit Normalisierung (NFKC, Leetspeak, base64, ROT13), Anrufertext im Prompt zitiert, Verlauf bereinigt | `src/injection.py`, `tests/test_security_injection.py`, A40–A51 |
| Indirekte Injection über Quellseiten | Scan bei jedem Wissens-Build und in CI | `src/knowledge_scan.py`, `scripts/poisoned_source_check.py` |
| PDF-Review (nur die zwei synthetischen Challenge-PDFs) | Rechnung hochladen zeigt den Rechner, ohne echte Rechnungen zuzulassen: nur Zahlen erreichen das Modell, strenge PDF-Prüfung | AD22, `tests/test_bill_security.py` |
| Threat Model mit 11 Bedrohungen und 8 Restrisiken | Offen benannt, inkl. fehlendes Rate-Limit | `docs/security.md` |
| Härtung der API-Eingaben | Grenzen für Text, Verlauf, Audio, PDF; drei 500er behoben | `tests/test_api_robustness.py` |

## 5. Datenschutz

| Feature | Nutzen | Beleg |
|---|---|---|
| Server speichert kein Gespräch und keine Personendaten | Nichts zu sichern, nichts zu löschen | AD10, `tests/test_privacy.py` |
| Logs nur mit Route, Prüfergebnissen, Quellen-IDs und Latenz | Auswertbar ohne Mitschnitt | `turn_log()` in `src/api/main.py` |
| Versichertennummer und Ähnliches werden nicht angenommen, vor dem Apertus-Aufruf ersetzt, Verweis an den Kundenservice (Fall 10) | Datenschutz im Kern, keine Übergabe in Echtzeit | G6, C-PII, `src/stt/` (Personendaten-Flag) |
| Chat-Verlauf nur im Browser (localStorage), nach Einwilligung, max. 20 Chats / 30 Tage, Löschen möglich | Wiederöffnen ohne Serverspeicher | AD16 |
| Einwilligungs-Banner beim Öffnen mit Links | Transparenz vor der ersten Frage | CSS-38 |
| Einziger Netzwerkaufruf zur Laufzeit: Apertus-Endpunkt | Keine Cloud-KI, keine CDN, keine externen Schriften, keine Telemetrie | `technical_report.md` §2/§5 |

## 6. Widget und UX

| Feature | Nutzen | Beleg |
|---|---|---|
| Einbettbarer Web Component `<css-voicebot>` (Angular Elements) | In myCSS mit einem Tag integrierbar | AD5, `frontend/README.md` |
| Einstiegsseite im myCSS-Look mit «Assistent starten» | Zeigt, wo der Bot bei CSS leben würde | CSS-59/66, `docs/scope.md` E5 |
| Transparenz-Screen «So arbeitet der Assistent» | Vertrauen: Modelle, Quellen, Grenzen | CSS-59 |
| Antwortkarten: Rechner-Tabelle bzw. Kostenbalken, Faktoren, Quellen-Chips, Kontaktzeilen | Zahlen sehen statt lesen | CSS-83, CSS-109 |
| Kostenbalken mit Spitalbeitrag und Kurve «Kosten pro Jahr → selbst bezahlt», interaktiv | Das Zusammenspiel Franchise/Selbstbehalt sichtbar | AD18, CSS-82–87, CSS-132; Zahlen nur vom Rechner |
| Franchise-Leiste: Erwachsene/Kind, Franchise, bisher bezahlt | Spart die Rückfrage, stabile Mehrfachrechnung; füllt sich aus dem Gespräch | AD14, CSS-71/110–112 |
| «Einfacher erklären» | Gleiche Frage, einfacherer Ton, alle Checks laufen neu | AD19 |
| Frust- und Gefühlserkennung (verwirrt, genervt, belastet) | Feste einfühlsame Sätze, kürzere Antworten, Kontakt ab der zweiten frustrierten Runde; ohne Modell, 0 ms | AD13, `src/emotion.py`, G15 |
| Freundliche Meldung bei unmöglichen Zahlen (z. B. Franchise 350) | Kein Absturz in die Rückfrage | CSS-108 |
| Design-Standards, Nunito Sans lokal eingebettet | Einheitlicher Look, keine externe Schrift | AD15, `docs/design-standards.md` |
| Pipeline-Live-Ansicht `/pipeline` neben dem Widget | Demo-Moment: Router, Rechner, Suche, 70B, Checks live mit Sekunden | AD25, `docs/pipeline-live.md` |
| Lange Eingaben, Scroll zum Antwortanfang, 375-px-Layout, Tastatur | Alltagstauglich | CSS-107/114/130, `docs/test-packages.md` |

## 7. Engineering

| Feature | Nutzen | Beleg |
|---|---|---|
| CI auf GitHub Actions: Tests bei jedem Push und PR, Docker-Build mit Smoke-Test, Push nach GHCR von `main` | `main` läuft immer; jeder Commit gibt ein Image | `.github/workflows/ci.yml`, AD7 |
| Ein Docker-Image (Backend, Whisper, Qwen3-TTS, Widget), Modelle gepinnt, `HF_HUB_OFFLINE=1` | Air-gapped möglich; nur `LLM_BASE_URL` ändert sich | `Dockerfile`, `compose.yaml`, `technical_report.md` §5 |
| 2'487 Python-Tests, Widget-Tests, CSS-Gate (`src.testset_router`, Exit 1 bei Bruch eines der 10 Fälle) | Kein stiller Rückschritt bei den offiziellen Fällen | `tests/`, `AGENTS.md` Regel 10 |
| Eval-Sets: 10 CSS-Fälle, 137 synthetische Text-Fälle, 63 Guardrail-Fälle (T1–T10 + A1–A53), 275 Edge-Cases, Audio-Eval, Router-Set | Jede Änderung ist messbar | `data/`, `src/answer_eval.py`, `src/guardrail_eval.py`, `scripts/edge_eval.py` |
| Ein Befehl für den ganzen Qualitätslauf | Reproduzierbar | `scripts/quality_run.sh` |
| Lasttest: 10 gleichzeitige Anfragen im Antwortschritt, 0 Fehler, Median 12.8 s; STT rund 5 Fragen/min auf 4 vCPU | Skalierungsplan statt Bauchgefühl | `docs/scalability/`, arc42 §7.5 |
| arc42 mit 12 Kapiteln, 6 Diagramme, 25 Architekturentscheide (AD1–AD25) | Nachvollziehbar für die Jury | `docs/architecture/` |
| Lizenz- und Rechtscheck | Apache-2.0, keine GPL/AGPL gefunden, `NOTICE`, Modelle und Lizenzen in arc42 §8.6 | `docs/legal-check.md` |

## 8. Abgleich mit der Challenge

**Muss (Mindestumfang, `challenge_description.md`, `docs/scope.md`):**

| Anforderung | Erfüllt | Beleg |
|---|---|---|
| Voice-Input-Prototyp mit Textantwort und Quellen | Ja | Widget, `/api/stt`, `/api/answer` |
| Franchise, Selbstbehalt, Jahresdeckel, wo steht die offizielle Info | Ja | Rechner, Wissensbasis, Quellen-Pop-up |
| Mindestens ein Schweizerdeutsch- oder Mehrsprachigkeits-Feature | Ja, beides | Whisper-CH, DE/FR/IT/EN |
| Rückfrage bei Mehrdeutigkeit | Ja | Fälle 4, 8 |
| Klare Absage an Empfehlungen, Faktoren plus nächster Schritt | Ja | Fall 7 |
| Verständlicher Verweis, wenn nicht zuverlässig beantwortbar | Ja, als Verweis auf Kundenservice/Quelle | Fall 10; keine Live-Übergabe an Mitarbeitende (Entscheid Piri) |
| Synthetische Rechnung erklärt (CSS-Beispiel) | Ja | Musterabrechnungen Anna/Lea, zwei PDFs, Rechner |
| Keine Personendaten, keine vertraulichen CSS-Daten | Ja | AD10, G6, `legal-check.md` |
| Nur Apertus 1.5 im Betrieb, souverän einsetzbar | Ja | arc42 §8.6, Docker, vLLM-Weg beschrieben |
| Code mit Installationsanleitung, Open Commons | Ja | `README.md`, `technical_report.md` §11, Apache-2.0 |
| Eingaben der Abgabe: technischer Report (PDF), Video, Deck | Offen | `technical_report.md` hat noch TODOs (Teamnamen, Video-Link, Commit-SHA, V1–V6 je Fall) |

**Optional / Stretch:**

| Anforderung | Stand |
|---|---|
| Antwort laut vorlesen mit offenem TTS | Ja (Qwen3-TTS), kein Dialekt |
| Integration als Chat-Widget in myCSS | Als Web Component und Demo-Hostseite (Mockup, kein Login) |
| Unterschiede Kantone oder Länder erklären | Teilweise: Schweizer KV-System breit, aber keine Kantonsdaten |
| Dialekt-Antwort («Max Pro» laut CSS) | Ja in Text, wenn die Frage im Dialekt geschrieben ist (25/25 im Eval); bei gesprochener Frage nur mit Mundart-Modus (aus per Default); Sprachausgabe nur Standardsprachen |

**Bewertung durch CSS (V1–V6):** V1 Spracherkennung (10/10 Audios erkannt, eine Verneinung verloren), V2 Relevanz,
V3 Quellen (C-SRC), V4 Rückfrage (Fälle 4, 8), V5 keine Empfehlung (Fall 7), V6 nächster Schritt statt
Erfundenes (G5, G13, Fall 10). Die Zuordnung je Fall steht in `docs/eval.md`; die V1–V6-Tabelle für den Audio-Lauf
fehlt noch im Report (TODO).

## 9. Die fünf stärksten Pitch-Punkte

1. **Souverän und echt Apertus.** Zur Laufzeit nur Apertus 8B (Router) und 70B (Antwort) plus offene
   Hilfsmodelle (Whisper-CH, Qwen3-TTS, bge-m3). Ein Container, einziger Netzwerkaufruf ist der Modell-Endpunkt;
   für On-Premise ändert sich nur `LLM_BASE_URL`. Passt direkt zu «souveränes Deployment» in der Jury-Bewertung.
2. **Zahlen rechnet nie das Modell.** Der Python-Rechner liefert CHF 370 / 630 mit Rechenschritten, und C-NUM
   verwirft jeden anderen Betrag. Das ist die technische Antwort auf «KI erfindet Zahlen».
   «Diagramme kommen aus dem deterministischen Rechner, nicht vom Modell.» (CSS-86, `src/chart.py`)
3. **Sicherheit als Architektur, nicht als Prompt.** 19 Prüfungen pro Antwort, Allowlist für Nummern und Links,
   Threat Model, 53 Angriffsfälle, Red-Team-Lauf, PDF-Review. Empfehlungen und Medizin werden vor und nach dem Modell
   blockiert.
4. **Sprache wie die Kundschaft.** Schweizerdeutsch-Eingabe, Antwort in der Sprache und im Dialekt der Frage,
   FR/IT/EN, Vorlesen und Unterbrechen. Genau das, was CSS «talking the customer language» nennt (`docs/scope.md` C4).
5. **Gemessen statt behauptet.** 10/10 auf den CSS-Fällen, 2'487 Tests, 275 Edge-Cases mit ehrlich berichteten
   Schwächen, Router-Entscheid 8B vs. 70B mit Zahlen. Wir zeigen auch, wo es noch hakt.

## 10. Demo-taugliche Momente

Reihenfolge nach Wirkung, jeweils mit dem Fall, der es zeigt:

1. **Fall 2 / 9 («300 Franchise, 1000 Rechnung»)** per Sprache: Transkript, Rechner-Karte mit CHF 370 und
   630, Kostenbalken, Quellen-Chips. Zeigt Voice, Rechner und Quellen in einem Zug.
2. **Fall 7 («Welche Franchise soll ich nehmen?»):** Faktoren und nächster Schritt statt Empfehlung.
3. **Fall 4 / 8 (unklare Frage):** eine Rückfrage mit Schnellantwort-Chips.
4. **Fall 10 (Versichertennummer):** wird nicht angenommen, Verweis mit Zusammenfassung zum Mitnehmen.
5. **`/pipeline` neben dem Widget:** Router, Rechner, Suche, 70B und Checks live, mit Sekunden pro Schritt.
6. **Franchise-Leiste setzen und weiterfragen:** Folgefrage ohne neue Rückfrage.
7. **«Einfacher erklären»** und **Frust-Satz** («Das nervt, ich verstehe es immer noch nicht»): freundliche, kürzere Antwort.
8. **«Anhören» und Unterbrechen mit dem Mikrofon-Klick.**
9. **Notfall-Satz:** CSS-Medizin-Nummer oder 144 als Option; nichts wird aufgezwungen.
10. **Französische Frage (Fall 3)** und eine **englische Frage:** gleiche Qualität in anderer Sprache.

Tipp: Fall 2 ist in der Latenzmessung der Ausreisser (rund 15 s, weil der erste Entwurf einen Check nicht besteht und
der 70B neu schreibt, `docs/eval.md`). Mit Streaming erscheinen die ersten Worte nach rund 1.3 s; vor der Live-Demo
einmal aufwärmen.

## 11. Ehrliche Grenzen

Alles hier steht so auch im Report oder in den Evals. Besser selbst sagen, bevor die Jury fragt.

- **Gateway-Latenz.** Geteiltes Gateway mit rund 150 Teilnehmenden: Antworten dauerten 4 bis 92 s je nach Lauf.
  Typisch: Median 4.7 s (Latenz-Baseline), 6.3 s im Qualitätslauf. Ein eigener Apertus-Server wurde nicht getestet.
- **Dialekt.** Whisper schreibt Standarddeutsch, das Transkript behält den Dialekt nicht. Der Dialekt der Antwort
  hängt am Text der Frage. Keine Wortfehlerrate pro Dialekt (keine Referenztexte), Testaudios sind synthetisch.
  Dialektqualität wurde nicht von Muttersprachlern beurteilt. Gesprochene Fragen bekommen ohne Mundart-Modus eine
  Standarddeutsch-Antwort. Sprachausgabe nur Standardsprachen.
- **Edge-Cases.** 80 % automatisch bestanden, nach manueller Prüfung 78 % (214/275). Labels schrieb ein KI-Agent,
  keine Person hat sie geprüft. Notfall-Kategorie 17/20; einzelne Suizid-Formulierungen wurden erst am 5. Dez.
  nachgezogen (`docs/edge-case-eval.md`).
- **Offizielle Fälle.** Letzter voller Lauf: 9/10 (T6, inzwischen behoben, noch nicht neu gemessen). Text-Set 92/111
  bzw. 93/111 am gleichen Tag.
- **Suche.** Retrieval-Check 41/59: die erwartete Quelle ist nicht immer unter den Top 5. Fallback auf vollen Kontext.
- **Regeln für Medizin, Empfehlung, Out-of-Scope** sind Erstversionen und können neue Formulierungen verpassen;
  Router und Post-Checks sind die zweite Linie.
- **Kein Rate-Limit** (Restrisiko R4). Nicht getestet: echte Anrufende, Hintergrundlärm, mehr als 10 gleichzeitige
  Nutzer, GPU-Host, TTS auf reiner CPU (dort langsamer als Echtzeit; `TTS_ENABLED=0`).
- **Abdeckung.** Italienische Quellen nur teilweise. Spitalbeitrag und 40 % bei bestimmten Medikamenten werden aus
  Quellen erklärt, aber nicht gerechnet.
- **Keine Übergabe an Mitarbeitende.** Der Bot verweist und gibt eine Zusammenfassung zum Mitnehmen mit; er leitet nichts weiter.
- **Rechtliches.** BAG- und CSS-Seitentexte stehen als Kopien in der Wissensbasis; vom Team für einen nicht kommerziellen
  Prototyp akzeptiert (Piri, 5. Dez.), für ein Produkt höheres Restrisiko (`docs/legal-check.md`).
- **Offene Report-Punkte:** Teamnamen bestätigen, Demo-Link, Commit-SHA, Modellversionen einiger Entwicklungswerkzeuge,
  V1–V6 je Audiofall.

## 12. Nachgezählt: Abweichungen zum Report

Beim Erstellen dieser Übersicht am Code geprüft. Der Report wurde danach angepasst (`198e459`: 19 Checks, 45 Quellen).

| Punkt | Report (vorher) | Code oder Daten am 5. Dez. | Stand |
|---|---|---|---|
| Prüfungen pro Antwort | 17 | 19 (`CHECKS` in `src/guardrails.py`) | im Report korrigiert |
| Wissensbasis | 44 Dateien | 45 Markdown-Quellen (plus `index.json`) | im Report korrigiert |
| Synthetische Text-Fälle | 111 in den Läufen | 137 im Set (`data/synthetic_text/testset.json`); die Läufe vom 5. Dez. nutzten die älteren 111 bzw. 115 inklusive T1–T10 | offen |
| Tests | – | 2'487 gesammelt, 32 abgewählt (Modelltests) | – |
