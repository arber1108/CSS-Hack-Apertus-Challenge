# Pitch-Skript: RemontadAI, CSS-Voicebot (Hack Apertus Basel)

Grobes Skript für den Pitch: **7 Minuten inklusive Live-Demo, 9 Slides** (Maximum 10, eine bleibt als
Reserve). Pro Slide: Titel, Kernaussage, Sprechtext in Stichworten, Zeitbudget. Die Slides selbst
sind noch nicht gebaut. Zahlen stammen aus den verlinkten Dokumenten (Stand 5. Dez, Vormittag); vor
dem Pitch einmal gegen `docs/eval.md` prüfen.

| # | Slide | Zeit | Läuft bis |
|---|---|---|---|
| 1 | Titel + Hook | 0:20 | 0:20 |
| 2 | Problem und Kunde | 0:40 | 1:00 |
| 3 | Unsere Lösung | 0:40 | 1:40 |
| 4 | Live-Demo | 2:20 | 4:00 |
| 5 | Guardrails: Vertrauen statt Raten | 0:45 | 4:45 |
| 6 | Souverän zur Laufzeit | 0:40 | 5:25 |
| 7 | Ergebnisse | 0:45 | 6:10 |
| 8 | Ausblick und Empfehlung an CSS | 0:35 | 6:45 |
| 9 | Schluss | 0:15 | 7:00 |

Faustregel: Wenn die Demo länger dauert, kürzt Slide 8 (nur die erste Zeile sagen) und Slide 7 (nur
die drei fetten Zahlen).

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

## 3. Unsere Lösung (0:40)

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

## 4. Live-Demo (2:20)

**Titel:** «Live» (Slide zeigt nur den Titel und die zwei Fenster)
**Kernaussage:** Es funktioniert wirklich, und man sieht jeden Schritt.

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
     Mundart-Antwort den Satz tippen oder den Schalter «Mundart (experimentell)» (`?dialect=1`) vorher
     einschalten.
2. **Empfehlung (ca. 25 s):** «Welche Franchise söll i näh?»
   - Rechts: Regel stoppt vor dem Modell. Links: Faktoren und nächster Schritt, keine Empfehlung,
     kein Diagramm.
3. **Notfall (ca. 25 s):** «Ich ha starki Brustschmerze.»
   - Rechts: Guardrail «Medizin» stoppt sofort. Links: Hinweis auf 144 und die medizinische Beratung
     von CSS, keine Diagnose.
4. **Falls Zeit bleibt (ca. 30 s):** Szenario 8 Spital («Ich war 5 Tage im Spital. Die Rechnung ist
   8'000 Franken, meine Franchise 300.») → CHF 1'060 mit Spitalbeitrag, Tage-Regler.

**Backup, wenn Netz, Gateway oder Mikrofon ausfällt:**

- Auf der Pipeline-Seite **«▶ Demo abspielen»** drücken (fünf vorbereitete Durchläufe, ohne Server).
- Frage tippen statt sprechen (gleiche Pipeline ohne STT).
- Ohne Gateway: `uv run python -m manual_tests.pipeline` (echte Pipeline, Fake-Apertus).

**Vorbereitung:** Trockenlauf auf dem Demo-Rechner kurz vor dem Pitch. STT auf einem Mac mit MLX
(2,2 s pro Aufnahme) statt auf einem CPU-Laptop. Backend mit `PIPELINE_TRACE=1` starten.

## 5. Guardrails: Vertrauen statt Raten (0:45)

**Titel:** «Was der Bot nie tut»
**Kernaussage:** Sicherheit liegt in Code-Regeln, nicht im guten Willen des Modells.

- **Notfall:** medizinische Fragen gehen per Regel vor jedem Modell an 144 / medizinische Beratung.
  Einzige Weiterleitung an Menschen.
- **Keine Empfehlung** zu Franchise, Modell oder Versicherer: Faktoren nennen, nächsten Schritt zeigen.
- **Jede Aussage mit Quelle** aus der Wissensbasis; keine Quelle heisst: «Das weiss ich nicht sicher.»
- **Rückfragen** statt raten, wenn Betrag oder Franchise fehlt (Testfälle 4 und 8).
- **Deterministischer Rechner** statt LLM-Zahlen; der Output-Check verwirft eine Antwort mit falschen
  Beträgen und lässt neu schreiben.
- **Keine Personendaten:** Versichertennummer oder eigene Rechnung werden abgelehnt, der Server speichert
  kein Gespräch.

## 6. Souverän zur Laufzeit (0:40)

**Titel:** «Nur Apertus und offene Gewichte»
**Kernaussage:** Kein Kundensatz verlässt die Infrastruktur Richtung Closed-API.

- Sprachmodelle zur Laufzeit: **Apertus 8B** (Router, Extraktion, Smalltalk) und **Apertus 70B** (Antwort).
- Offene Hilfsmodelle, alle selbst gehostet: **Whisper** Swiss German (MIT), **bge-m3** Embeddings (MIT),
  **Qwen3-TTS** zum Vorlesen (Apache-2.0).
- Keine Closed-Models, keine proprietären APIs, keine CDNs, keine externen Fonts.
- ElevenLabs nur in der Entwicklung für synthetische Testaudios, nie zur Laufzeit.
- Jedes verwendete Modell mit Version und Lizenz in arc42 §8.6 dokumentiert.

## 7. Ergebnisse (0:45)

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

## 8. Ausblick und Empfehlung an CSS (0:35)

**Titel:** «Der nächste Schritt»
**Kernaussage:** Der Prototyp ist souverän; die nächsten Schritte machen ihn noch näher am Kunden.

- **Mundart-Antworten:** heute experimentell (14 von 15 Antworten auf Schweizerdeutsch); nächster
  Schritt eine Mundart-LoRA für Apertus, geprüft von Muttersprachlern.
- **Schweizerdeutsch-TTS:** offenes TTS auf lizenzierten Dialektdaten feintunen, in der CSS-Infrastruktur
  betrieben, statt ElevenLabs.
- **GPU für STT:** auf CPU ca. 12 s pro Aufnahme, auf GPU ca. 2 s.
- **Weitere Diagramme**, z. B. Jahresverlauf über mehrere Rechnungen.
- Optional: Laya als schneller Router gegen Apertus 8B evaluieren; Einbindung in myCSS mit Login.

## 9. Schluss (0:15)

**Titel:** «RemontadAI: Talking the customer language»
**Kernaussage:** Versteht Mundart, rechnet korrekt, belegt alles, empfiehlt nie, souverän.

- Ein Satz zum Mitnehmen: «Korrekte Zahlen aus dem Rechner, klare Sprache von Apertus, Sicherheit durch
  Regeln.»
- Repo-Link / QR-Code, Danke, Fragen.

---

## Quellen im Repo

- Scope, Must-haves, Pitch-Punkte §5/§6: [scope.md](scope.md)
- Eval-Zahlen, Qualitätsläufe, Latenz, Mundart-Experiment: [eval.md](eval.md), [edge-case-eval.md](edge-case-eval.md)
- Router 8B vs. 70B: [router-evaluation.md](router-evaluation.md), arc42 AD6
- Experiment ohne Router: arc42 AD24 (Rohdaten lokal in `results/no_router/`, nicht im Repo)
- Demo-Sätze mit Diagramm: `docs/pitch-chart-scenarios.md` (Branch `arber1108/pitch-chart-scenarios`)
- Live-Pipeline: [pipeline-live.md](pipeline-live.md)
- Modelle und Lizenzen: [arc42 §8.6](architecture/08-crosscutting-concepts.md)
- STT-Tempo: [performance.md](performance.md)
