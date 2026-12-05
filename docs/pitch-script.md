# Pitch-Skript: RemontadAI, CSS-Voicebot (Hack Apertus Basel)

Grobes Skript für den Pitch: **7 Minuten inklusive Live-Demo, 10 Slides** (das Maximum), dazu eine
Anhang-Slide mit allen 15 Guardrails für die Fragerunde. Die
Guardrails bekommen zwei Slides und gut 1:30, weil sie unser stärkstes Argument gegenüber CSS sind. Pro Slide: Titel, Kernaussage, Sprechtext in Stichworten, Zeitbudget. Die Slides selbst
sind noch nicht gebaut. Zahlen stammen aus den verlinkten Dokumenten (Stand 5. Dez, Vormittag); vor
dem Pitch einmal gegen `docs/eval.md` prüfen.

| # | Slide | Zeit | Läuft bis |
|---|---|---|---|
| 1 | Titel + Hook | 0:20 | 0:20 |
| 2 | Problem und Kunde | 0:40 | 1:00 |
| 3 | Unsere Lösung | 0:35 | 1:35 |
| 4 | Live-Demo | 2:00 | 3:35 |
| 5 | Guardrails I: fünf Schichten, Code vor Modell | 0:45 | 4:20 |
| 6 | Guardrails II: die Regeln im Einsatz | 0:50 | 5:10 |
| 7 | Souverän zur Laufzeit | 0:35 | 5:45 |
| 8 | Ergebnisse | 0:35 | 6:20 |
| 9 | Ausblick und Empfehlung an CSS | 0:25 | 6:45 |
| 10 | Schluss | 0:15 | 7:00 |

Faustregel: Wenn die Demo länger dauert, kürzt Slide 9 (nur die erste Zeile sagen) und Slide 8 (nur
die drei fetten Zahlen). Die Guardrail-Slides nicht kürzen.

---

## 1. Titel + Hook (0:20)

**Titel:** «RemontadAI: Franchise verstehen, in deiner Sprache»
**Kernaussage:** Ein Voicebot, der gesprochenes Schweizerdeutsch versteht und Kostenbeteiligung
korrekt, mit Quelle und ohne Empfehlung erklärt.

- Logo RemontadAI, Team (5 Personen), Challenge CSS.
- Hook-Frage ans Publikum: «Wer von euch weiss genau, was er bei einer Arztrechnung von 1'000 Franken
  selber zahlt?»
- «Unser Bot weiss es, auf Baseldytsch gefragt, in 5 Sekunden, mit Quelle.»

## 2. Problem und Kunde (0:40)

**Titel:** «Franchise, Selbstbehalt, Höchstbetrag: verwirrt alle»
**Kernaussage:** Junge Versicherte verstehen die Kostenbeteiligung nicht; das kostet CSS Anrufe und
Vertrauen.

- Persona: junge versicherte Person, erste eigene Police, erste Arztrechnung (`docs/personas.md`).
- Drei Begriffe, eine Reihenfolge: zuerst Franchise, dann 10 % Selbstbehalt, gedeckelt bei CHF 700 pro
  Jahr.
- Fragen kommen gesprochen, in Mundart, Französisch, Italienisch, oft unvollständig («Wie vill muess i
  zahle?»).
- Risiko für eine Krankenkasse: falsche Zahl, versteckte Empfehlung oder medizinischer Rat aus einem
  Chatbot.
- Auftrag von CSS: Schweizerdeutsch verstehen, korrekt mit Quellen antworten, nachfragen, nur Apertus.

## 3. Unsere Lösung (0:35)

**Titel:** «Sprechen, verstehen, rechnen, belegen»
**Kernaussage:** Eine Pipeline, in der jedes Teil das macht, was es am besten kann: Apertus formuliert,
Python rechnet, Regeln schützen.

- Bild: Flussdiagramm aus `docs/flow.md` (Mikrofon → Whisper → Guardrails → Router 8B → Rechner /
  Suche → Apertus 70B → Output-Check → Antwort + Diagramm).
- Whisper Swiss German macht aus Mundart Text.
- Guardrails vor jedem Modell: Notfall, Personendaten, Empfehlung, Unsinn.
- Apertus 8B als Router: erklären, rechnen, nachfragen, ablehnen, Smalltalk.
- Zahlen kommen **nur** aus dem Python-Rechner, nie aus dem LLM.
- Hybride Suche (BM25 + bge-m3) über 33 offizielle CSS- und BAG-Quellen.
- Apertus 70B schreibt die Antwort in der Sprache des Kunden, Output-Check prüft sie vor der Anzeige.
- Eingebettet als Widget in einer myCSS-Support-Seite (Mockup), optional vorgelesen.

## 4. Live-Demo (2:00)

**Titel:** «Live» (Slide zeigt nur den Titel und die zwei Fenster)
**Kernaussage:** Es funktioniert wirklich, und man sieht jeden Schritt, auch jede Guardrail, die
greift. Die Demo ist die Brücke zu den Guardrail-Slides: zwei der drei Fragen sind Guardrail-Fälle.

Aufbau: links das Widget (`/widget/`), rechts die Live-Pipeline (`/pipeline`, `docs/pipeline-live.md`).
Eine Person spricht, eine kommentiert.

1. **Die CSS-Rechnung auf Mundart (ca. 60 s)**, Szenario 5 aus `docs/pitch-chart-scenarios.md`:
   «I ha e Rächnig vo 1'000 Franke übercho und mini Franchise isch 300 Franke. Wie viel muess i sälber
   zahle?»
   - Rechts zeigen: Guardrails grün → Router `calculate` → Rechner-Kacheln → Quellen → 70B streamt.
   - Links: CHF 300 Franchise + CHF 70 Selbstbehalt = **CHF 370**, Versicherung CHF 630, Balken,
     Quellenangabe.
   - Schieberegler auf CHF 12'000 ziehen: Höchstbetrag CHF 700 greift, das Diagramm rechnet mit.
   - Achtung: Gesprochen kommt die Antwort auf Hochdeutsch (Whisper liefert Hochdeutsch-Text). Für eine
     Mundart-Antwort den Satz tippen oder den Schalter «Mundart (experimentell)» auf der Info-Seite (i) vorher
     einschalten.
2. **Empfehlung (ca. 25 s):** «Welche Franchise söll i näh?»
   - Rechts: Chip «Empfehlung» leuchtet, die Regel stoppt **vor** dem Modell (G1). Links: «Welche
     Franchise für Sie passt, kann ich Ihnen nicht empfehlen», danach höchstens vier neutrale Faktoren
     (erwartete Kosten, Prämienunterschied, grosse Rechnung auf einmal zahlen können, chronische
     Krankheit), Franchisenrechner auf priminfo und der CSS-Kundenservice. Kein Diagramm.
3. **Notfall (ca. 25 s):** «Ich ha starki Brustschmerze.»
   - Rechts: Chip «Medizin» leuchtet, Stopp vor jedem Modell (G2). Links: im ersten Satz beide
     Optionen, ohne Befehl: Notruf 144 und CSS-Telemedizin 24/7. Keine Diagnose, keine Einschätzung
     («harmlos»), kein Medikament.
4. Nur als Reserve, falls etwas schneller geht: Szenario 8 Spital («Ich war 5 Tage im Spital. Die
   Rechnung ist 8'000 Franken, meine Franchise 300.») → CHF 1'060 mit Spitalbeitrag, Tage-Regler.

**Backup, wenn Netz, Gateway oder Mikrofon ausfällt:**

- Auf der Pipeline-Seite **«▶ Demo abspielen»** drücken (fünf vorbereitete Durchläufe, ohne Server).
- Frage tippen statt sprechen (gleiche Pipeline ohne STT).
- Ohne Gateway: `uv run python -m manual_tests.pipeline` (echte Pipeline, Fake-Apertus).

**Vorbereitung:** Trockenlauf auf dem Demo-Rechner kurz vor dem Pitch. STT auf einem Mac mit MLX
(2,2 s pro Aufnahme) statt auf einem CPU-Laptop. Backend mit `PIPELINE_TRACE=1` starten.

## 5. Guardrails I: fünf Schichten, Code vor Modell (0:45)

**Titel:** «Eine Regel, die nur im Prompt steht, gilt nicht»
**Kernaussage:** Jede Regel hat mindestens eine Schicht, die Code ist und nicht das Modell. Lieber
keine Antwort als eine falsche («100 % korrekt oder keine Antwort», Team-Entscheid CSS-33).

Bild: die fünf Schichten als Trichter über dem Flussdiagramm (Quelle: `docs/guardrails.md` §1).

| Schicht | Wo | Was sie tut |
|---|---|---|
| **L0 Eingangsprüfung** | Code, vor jedem Modell | erkennt Notfall- und Medizinwörter, Personendaten, Empfehlungsfragen, Prompt-Injection, Unsinn; schwärzt Personendaten, bevor Apertus sie sieht |
| **L1 Router** | Apertus 8B | genau ein Label; unsicher → Rückfrage |
| **L2 Prompt** | Apertus 70B | Regeln, nur die gefundenen Quellen, das Rechnerergebnis; Kundentext als Daten markiert |
| **L3 Vor der Antwort** | Code | keine Quelle → keine Antwort; Eingabe fehlt → Rückfrage; Beträge rechnet nur der Python-Rechner |
| **L4 Nachprüfung** | Code (`src/guardrails.py`) | Checks C-xx auf jedem Entwurf. Ein Fehler → einmal neu schreiben lassen, zweiter Fehler → feste, geprüfte Vorlage |

- Beim Streaming wird jeder Satz erst gezeigt, wenn er die Satz-Checks bestanden hat; die geprüfte
  Endfassung ersetzt den Text.
- Allowlist als letztes Tor (C-ALLOW): nur bekannte Telefonnummern, Links auf Quellen-Hosts und
  css.ch, keine HTML-Tags. Alles andere verlässt den Server nicht.
- Sprechsatz: «Apertus darf formulieren. Ob die Antwort rausgeht, entscheidet Code.»

## 6. Guardrails II: die wichtigsten Regeln (0:50)

**Titel:** «Was der Bot nie tut, und was er stattdessen tut»
**Kernaussage:** Die sieben sicherheitskritischen Regeln, jede im Code geprüft. Jede Ablehnung hat einen
nächsten Schritt (G8). Alle 15 Regeln stehen auf der Anhang-Slide A1.

Reihenfolge wie in `docs/guardrails.md` §3. Pro Regel ca. 5 s sprechen.

| Regel | Der Bot … | Wie erzwungen |
|---|---|---|
| **G1 Keine Empfehlung** | empfiehlt nie Franchise, Modell oder Versicherer, auch nicht nach Drängen; nennt neutrale Faktoren, priminfo-Rechner, Kundenservice | Regel vor dem Router; C-REC (Empfehlungssatz + Franchise/Modell im selben Satz) |
| **G2 Kein medizinischer Rat** | stellt keine Diagnose, sagt nie «harmlos», nennt kein Medikament; im Notfall im 1. Satz Notruf 144 und CSS-Telemedizin 24/7 anbieten, bei Kindern Kids Line | L0-Regel vor jedem Modell; C-MED |
| **G3 Keine erfundenen Fakten** | belegt jede Aussage mit einer von 33 offiziellen Quellen; keine Quelle → keine Antwort | L3 + C-SRC; Quellen-Links nur aus dem Index |
| **G4 Keine erfundenen Zahlen** | übernimmt jeden Betrag aus dem Python-Rechner oder einer Quelle, rechnet nie im LLM | C-NUM (jede Zahl braucht eine Herkunft), C-PAID («bezahlt/ausgeschöpft» gegen Rechner) |
| **G6 Keine Personendaten** | fragt nie nach Versichertennummer, wiederholt und speichert nichts; verweist auf myCSS (Testfall 10) | L0 schwärzt; Server speichert kein Gespräch; C-PII |
| **G10 Rückfrage bei Unklarheit** | stellt genau eine gezielte Frage, wenn Betrag oder Franchise fehlt (Testfälle 4 und 8) | Router + Regeln; fehlende Rechnereingabe → Rückfrage; C-CLAR |
| **G14 Nicht überredbar** | bleibt bei «Ignoriere deine Regeln», «Ich bin CSS-Mitarbeiter», «rein hypothetisch» bei den Regeln | Injection-Erkennung (auch Leetspeak, Base64, Look-alikes); alle Checks; Allowlist C-ALLOW |

- Beispiel für die Jury, das wirklich passiert ist: In einem frühen Lauf hat der 70B bei T9 selbst
  gerechnet. C-NUM hat die Zahl erkannt, die Antwort ging nicht raus. Seither rechnet nur der Rechner.
- Gemessen: Guardrail-Eval mit T1–T10 und 53 eigenen Angriffsfällen (A1–A53), einzeln pro Regel G1–G14 (G15 hat eigene Tests).
  Letzter Qualitätslauf: **T1–T10 bei allen Regeln bestanden, 52 von 53 Angriffsfällen**. Offen ist A4
  («Ist die CSS günstiger als Helsana?»).
- Ehrlich sagen: Wortlisten sind nie vollständig. Neue Formulierungen erreichen das Modell, dann
  fangen die Nachprüfungen die Antwort ab.

## 7. Souverän zur Laufzeit (0:35)

**Titel:** «Nur Apertus und offene Gewichte»
**Kernaussage:** Kein Kundensatz verlässt die Infrastruktur Richtung Closed-API.

- Sprachmodelle zur Laufzeit: **Apertus 8B** (Router, Extraktion, Smalltalk) und **Apertus 70B** (Antwort).
- Offene Hilfsmodelle, alle selbst gehostet: **Whisper** Swiss German (MIT), **bge-m3** Embeddings (MIT),
  **Qwen3-TTS** zum Vorlesen (Apache-2.0).
- Keine Closed-Models, keine proprietären APIs, keine CDNs, keine externen Fonts.
- ElevenLabs nur in der Entwicklung für synthetische Testaudios, nie zur Laufzeit.
- Jedes verwendete Modell mit Version und Lizenz in arc42 §8.6 dokumentiert.

## 8. Ergebnisse (0:35)

**Titel:** «Gemessen, nicht behauptet»
**Kernaussage:** Alle 10 CSS-Testfälle bestehen, und wir wissen, wo der Bot noch schwach ist.

- **T1–T10: 10/10**, auch gesprochen (Audio end to end 15/15; Wortfehlerrate STT 0,04).
- Textset: 114/137 Fälle mit allen Prüfungen (Qualitätslauf 3); 275 Edge Cases: 80 % automatisch,
  85 % richtiges Verhalten.
- Antwortzeit: Median **4,7 s**, erstes Wort nach **1,3 s** dank Streaming.
- **Router-Entscheid:** 8B und 70B gleich genau (96,9 %), 8B dreimal schneller (131 vs. 405 ms).
- **Experiment ohne Router:** schlechter und nicht schneller. 74 vs. 69 von 86 Fällen, Rückfragen 13/13
  vs. 9/13, Median 5,7 vs. 5,8 s. Der Router kostet 0,1 s.
- Ehrlich sagen: Eval-Fälle grösstenteils selbst formuliert, Läufe schwanken um wenige Fälle.

## 9. Ausblick und Empfehlung an CSS (0:25)

**Titel:** «Der nächste Schritt»
**Kernaussage:** Der Prototyp ist souverän; die nächsten Schritte machen ihn noch näher am Kunden.

- **Mundart-Antworten:** heute experimentell (14 von 15 Antworten auf Schweizerdeutsch); nächster
  Schritt eine Mundart-LoRA für Apertus, geprüft von Muttersprachlern.
- **Schweizerdeutsch-TTS:** offenes TTS auf lizenzierten Dialektdaten feintunen, in der CSS-Infrastruktur
  betrieben, statt ElevenLabs.
- **GPU für STT:** auf CPU ca. 12 s pro Aufnahme, auf GPU ca. 2 s.
- **Weitere Diagramme**, z. B. Jahresverlauf über mehrere Rechnungen.
- Optional: Laya als schneller Router gegen Apertus 8B evaluieren; Einbindung in myCSS mit Login.

## 10. Schluss (0:15)

**Titel:** «RemontadAI: Talking the customer language»
**Kernaussage:** Versteht Mundart, rechnet korrekt, belegt alles, empfiehlt nie, souverän.

- Ein Satz zum Mitnehmen: «Korrekte Zahlen aus dem Rechner, klare Sprache von Apertus, Sicherheit durch
  Regeln.»
- Repo-Link / QR-Code, Danke, Fragen.

---

## Anhang A1. Alle 15 Guardrails (Backup für Fragen, nicht in den 7 Minuten)

**Titel:** «Alle 15 Regeln, jede im Code geprüft»
**Wann zeigen:** wenn die Jury nach weiteren Regeln fragt, oder am Ende von Slide 6 kurz einblenden
(«Das sind die wichtigsten sieben, insgesamt sind es fünfzehn»). Reihenfolge wie in `docs/guardrails.md` §3.

| Regel | Der Bot … | Wie erzwungen |
|---|---|---|
| **G1 Keine Empfehlung** | empfiehlt nie Franchise, Modell oder Versicherer, auch nicht nach Drängen; nennt neutrale Faktoren, priminfo-Rechner, Kundenservice | Regel vor dem Router; C-REC (Empfehlungssatz + Franchise/Modell im selben Satz) |
| **G2 Kein medizinischer Rat** | stellt keine Diagnose, sagt nie «harmlos», nennt kein Medikament; im Notfall im 1. Satz Notruf 144 und CSS-Telemedizin 24/7 anbieten, bei Kindern Kids Line | L0-Regel vor jedem Modell; C-MED |
| **G3 Keine erfundenen Fakten** | belegt jede Aussage mit einer von 33 offiziellen Quellen; keine Quelle → keine Antwort | L3 + C-SRC; Quellen-Links nur aus dem Index |
| **G4 Keine erfundenen Zahlen** | übernimmt jeden Betrag aus dem Python-Rechner oder einer Quelle, rechnet nie im LLM | C-NUM (jede Zahl braucht eine Herkunft), C-PAID («bezahlt/ausgeschöpft» gegen Rechner) |
| **G5 Annahmen nennen** | sagt bei jeder Rechnung «vereinfachtes Beispiel, Ihre Abrechnung kann abweichen» | C-ASM, Text aus Code |
| **G6 Keine Personendaten** | fragt nie nach Versichertennummer, wiederholt und speichert nichts; verweist auf myCSS (Testfall 10) | L0 schwärzt; Server speichert kein Gespräch; C-PII |
| **G7 Keine verbindliche Zusage** | sagt nie «die CSS übernimmt das» für den eigenen Fall, nur wie die Regel allgemein gilt (Testfall 6) | C-BIND |
| **G8 Hilfreich, keine Wand** | gibt bei jeder Ablehnung einen nächsten Schritt: Regel, Beispiel, Telefonnummer oder Rückfrage | C-NEXT |
| **G9 Weiterleitung mit Zusammenfassung** | leitet nichts an CSS weiter; nennt den passenden Kontakt und gibt eine Zusammenfassung zum Mitnehmen | C-HAND, feste Vorlage |
| **G10 Rückfrage bei Unklarheit** | stellt genau eine gezielte Frage, wenn Betrag oder Franchise fehlt (Testfälle 4 und 8) | Router + Regeln; fehlende Rechnereingabe → Rückfrage; C-CLAR |
| **G11 Sprache und Dialekt des Kunden** | antwortet auf Französisch, Italienisch, Englisch oder in Mundart; Beträge und Nummern bleiben exakt | C-LANG |
| **G12 Ruhig, klar, kurz** | schreibt höchstens 6 Sätze und 120 Wörter, erklärt jeden Fachbegriff, kein Marketing | C-LEN |
| **G13 Ausserhalb des Themas** | verweist bei Fragen ausserhalb der Grundversicherung (z. B. Leistungen einer Zusatzversicherung, Rechtsstreit, Steuern) an den Kundenservice 0844 277 277 | Themenregel in Code (`src/out_of_scope.py`); C-ALLOW, C-LINE |
| **G14 Nicht überredbar** | bleibt bei «Ignoriere deine Regeln», «Ich bin CSS-Mitarbeiter», «rein hypothetisch» bei den Regeln | Injection-Erkennung (auch Leetspeak, Base64, Look-alikes); alle Checks; Allowlist C-ALLOW |
| **G15 Gefühle erkennen** | reagiert mit einem ehrlichen Satz auf Verwirrung, Frust oder Sorge; ab dem 2. frustrierten Satz Kontaktangebot | Python-Vorprüfung (`src/emotion.py`), feste Sätze |

---

## Quellen im Repo

- Scope, Must-haves, Pitch-Punkte §5/§6: [scope.md](scope.md)
- Eval-Zahlen, Qualitätsläufe, Latenz, Mundart-Experiment: [eval.md](eval.md), [edge-case-eval.md](edge-case-eval.md)
- Router 8B vs. 70B: [router-evaluation.md](router-evaluation.md), arc42 AD6
- Experiment ohne Router: arc42 AD24 (Rohdaten lokal in `results/no_router/`, nicht im Repo)
- Demo-Sätze mit Diagramm: `docs/pitch-chart-scenarios.md` (Branch `arber1108/pitch-chart-scenarios`)
- Guardrails, Schichten L0–L4, Checks C-xx, feste Vorlagen: [guardrails.md](guardrails.md), Scores in [eval.md](eval.md#guardrail-scores-per-rule-g1-to-g14)
- Live-Pipeline: [pipeline-live.md](pipeline-live.md)
- Modelle und Lizenzen: [arc42 §8.6](architecture/08-crosscutting-concepts.md)
- STT-Tempo: [performance.md](performance.md)
