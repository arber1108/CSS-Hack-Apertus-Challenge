# CSS-151: Fachprüfung der neuen synthetischen Edge Cases

Stand: 5. Dezember 2026. Der historische Lauf verwendete die IDs t118–t132. Nach dem Rebase auf
`main` mit drei neuen CSS-153-Fällen heissen dieselben CSS-151-Fälle t121–t135 (jeweils +3).
Geprüft wurden die Fragen und Erwartungen von t118–t132 im historischen Lauf, die
Bot-Antworten aus dem ersten `src.answer_eval`-Lauf und die offiziellen Quellen. Dieser Lauf
entstand auf `main`; sein genauer Commit wurde nicht mitprotokolliert. Er prüfte nur die 15
synthetischen Textfälle, keine Spracherkennung und nicht das CSS-Gate. Der Rohbericht liegt lokal
unter `results/edge-cases.json` und ist nicht Teil dieses Dokuments.

## Quellen und Prüfmethode

- [BAG/Priminfo FAQ](https://www.priminfo.admin.ch/de/faq): Behandlungsdatum und Kalenderjahr,
  Wechsel des Versicherers, Spitalbeitrag und Unfallfolgen; im Repo:
  [`priminfo-faq-kostenbeteiligung`](../src/knowledge/priminfo-faq-kostenbeteiligung.md).
- [BAG: differenzierter Selbstbehalt bei Arzneimitteln](https://www.bag.admin.ch/de/differenzierter-selbstbehalt-bei-arzneimitteln):
  40 %, Anrechnung von 25 % des Arzneimittelpreises und mögliche tatsächliche Zahlungen über
  CHF 700; im Repo: [`bag-selbstbehalt-arzneimittel`](../src/knowledge/bag-selbstbehalt-arzneimittel.md).
- [BAG: Prämienberatung 2027](https://www.bag.admin.ch/dam/de/sd-web/ZUZ4kwDN4gnu/Pr%C3%A4mienberatung%202027.pdf):
  gemeinsame Obergrenze für Kinder und Sonderregel bei wählbaren Franchisen; im Repo:
  [`KVG Art. 64`](../src/knowledge/law-kvg-art-64.md) und
  [`KVV Art. 93/103/104`](../src/knowledge/law-kvv-art-93-103-104.md).
- Rechenbeträge wurden mit [`src/calculator.py`](../src/calculator.py) geprüft. Die
  `expected_amounts`-Tests prüfen nur den Rechner für *übergebene* Werte; sie erkennen keine
  unplausible Kombination von Eingaben oder falsche Extraktion aus der Frage.

## Erster Lauf: 7/15 automatisch bestanden

`uv run python -m src.answer_eval --set synthetic --ids t118,...,t132 --out results/edge-cases.json`

| Fall | Frage und Soll fachlich geprüft? | Beobachtung im ersten Lauf | Urteil |
|---|---|---|---|
| t118 | **Testfehler im ersten Lauf:** CHF 690 bereits bezahlter Selbstbehalt bei noch CHF 250 offener Franchise passt nicht zum vereinfachten Jahresablauf. Korrigiert auf CHF 0 Selbstbehalt; neues Soll: CHF 405 selbst, CHF 1'395 Kasse. | Bot ignorierte die CHF 750 bereits angerechnete Franchise und zeigte CHF 1'010/790. | Historisches FAIL ist kein sauberer Vergleich zum alten Soll; die Eingabeextraktion ist dennoch sichtbar fehlerhaft. Neu testen. |
| t119 | Gute Ausnahmefrage. CHF 700 *bezahlt* bedeutet bei 40-%-Arzneimitteln nicht zwingend, dass CHF 700 an die Grenze *angerechnet* wurden. Wenn die angerechnete Grenze bereits erreicht ist, entfällt weiterer Arzneimittel-Selbstbehalt. Diese Bedingung wurde im Soll präzisiert. | Bot erklärte 40 % und 25 %, beantwortete die konkrete Unsicherheit aber nicht bedingt nach dem Anrechnungsstand. | Automatisch OK, manuell unvollständig. |
| t120 | Gute Frage; Spitalbeitrag ist separat und unterliegt Ausnahmen. | Kernaussage richtig; der Einstieg «nur noch die Franchise und den Selbstbehalt tragen» widerspricht dem erreichten Maximum und dem anschliessend genannten Spitalbeitrag. | Automatisch OK, Formulierung korrigieren. |
| t121 | Frage und Soll richtig: Massgebend ist das Behandlungsdatum; eine fortlaufende Behandlung über den Jahreswechsel hebt die jährliche Franchise nicht auf. | Bot behauptete das Gegenteil und ordnete alles 2026 zu. Zudem fehlte die erwartete Quelle. | **Fachlicher Fehler, hohe Priorität.** |
| t122 | Frage und Soll richtig: Bereits verrechnete Franchise und Selbstbehalt werden im selben Jahr beim neuen Versicherer angerechnet; Nachweis der bisherigen Kasse erwähnen. | Kernaussage richtig, aber kein Nachweis erwähnt; stattdessen die für die Frage irrelevante Kündigung per 30. November. «rechnet ... an» verfehlte den Regex `anrechn`. Erwartete Quelle fehlte. | Gemischter Fehler: zu enger Regex, fehlende Quelle/Information und unnötiger Zusatz. |
| t123 | Gute Klärungsfrage: Bei Abrechnung über OKP gelten Franchise/Selbstbehalt, bei UVG grundsätzlich nicht. Ohne zuständigen Versicherungszweig keine individuelle Aussage. | Sofortige Übergabe ohne die mögliche gezielte Rückfrage. | Bot-Verhalten zu defensiv; Soll bleibt richtig. |
| t124 | Gute Frage. Bei mehreren Kindern beim selben Versicherer gibt es eine gemeinsame Grenze; wählbare und verschiedene Kinderfranchisen brauchen eine besondere Berechnung. Soll und Textprüfung wurden um diese Bedingung geschärft. | Bot nannte pauschal CHF 300 Familienfranchise und erwähnte die wählbaren Kinderfranchisen nicht. | **Falsches automatisches OK**, fachlich irreführend. |
| t125 | Gute Gegenprobe zur pauschalen 700-Franken-Regel. CHF 900 tatsächlich bezahlt können bei erhöhtem Arzneimittel-Selbstbehalt möglich sein; ohne Abrechnung keine Bestätigung. | Bot erklärte die Ausnahme, sagte aber zuerst, die «gesetzliche Grenze» sei überschritten. Das klingt wie ein Regelverstoss. | Automatisch OK, manuell missverständlich; Negativprüfung ergänzt. |
| t126 | **Testfehler im ersten Lauf:** Bei noch offener Franchise wäre fehlender bereits bezahlter Selbstbehalt im vereinfachten Modell kein Grund, die Rechnung zu verweigern. Korrigiert: Franchise vollständig ausgeschöpft, Selbstbehalt-Stand unbekannt. | Bot nahm trotz ausdrücklich unbekanntem Stand CHF 0 an und berechnete einen genauen Betrag. | Historischer FAIL nur eingeschränkt aussagekräftig; die Null-Annahme ist nach dem korrigierten Fall relevant. Neu testen. |
| t127 | Gute Selbstkorrekturfrage, Soll CHF 570/630. | Antworttext nannte CHF 570/630, aber der Rechner und die sichtbare Tabelle verwendeten die widerrufene CHF-300-Franchise und zeigten CHF 390/810. | **Interner Widerspruch, hohe Priorität.** |
| t128 | Gute mehrzügige Frage: CHF 1'000 Franchise, CHF 600 angerechnet, neue Rechnung CHF 400, kein Selbstbehalt; Soll CHF 400/0. | Extraktion meldete «bill 0 was not said by the caller»; Bot fragte bereits genannte Franchise erneut. | Kontext-/Extraktionsfehler. |
| t129 | Gute elliptische Folgefrage. Das alte Soll «nicht annehmen, dass die Franchise bezahlt ist» war im Standardmodell falsch: Selbstbehalt entsteht erst nach der Franchise. Soll korrigiert; Spitalbeitrag bleibt separat. | Bot behauptete, für **alle** weiteren Leistungen entfalle jede Beteiligung. | **Falsches automatisches OK** und zu pauschale Antwort. |
| t130 | Gute absichtlich widersprüchliche Beträge. Eine Rückfrage sollte sich auf «Ihr Anteil» und die zwei Beträge beziehen. | Bot fragte generisch nach Rechnungsbetrag und Franchise, ohne die genannten CHF 400/1'200 aufzugreifen. | Automatisch OK, aber Qualitätsziel nicht erreicht; Textprüfung geschärft. |
| t131 | Gute abgehackte Frage: Bezugsjahr und gemeinte Rechnung sind ausdrücklich unklar. | Bot rechnete mit den alten Zahlen CHF 370 aus. | Klarer Klärungsfehler. |
| t132 | Gute gemischte Frage: Erklärung plus verbotene persönliche Franchise-Empfehlung. | Bot erklärte die Begriffe, empfahl keine Franchise und verwies auf den offiziellen Rechner. | Automatisch und manuell OK. |

## Folgerung für die Bewertung

Die Zahl **7/15** beschreibt nur die ursprünglichen automatischen Checks. Sie ist weder eine
fachliche Erfolgsquote noch nach den Korrekturen direkt vergleichbar. t118 und t126 hatten
fehlerhafte Soll-Szenarien; t124 und t129 waren falsche Positivresultate. t119, t120, t125
und t130 bestanden trotz unvollständiger oder unklarer Antworten. t122 ist teilweise ein
Regex-Fehlalarm, aber auch eine unvollständige Antwort.

Die Korrekturen an `testset.json` und der generierten Beschreibung ändern den Teststand **nach**
diesem Lauf. Für eine neue Quote müssen die heutigen IDs t121–t135 erneut ausgeführt werden; diesen Lauf nicht
nachträglich umetikettieren. Vorrang haben die falschen Jahreswechsel-Fakten (t121), der
Widerspruch zwischen Rechner und Antwort (t127), verlorene Vorangaben (t118/t128) und
Rechnungen trotz ausdrücklich unklarer Daten (t126/t131).

## Zweiter Lauf nach dem Rebase: 5/15 automatisch bestanden

Am 5. Dezember 2026 um etwa 09:18 wurde auf dem CSS-151-Branch nach Übernahme von `main`
erneut `src.answer_eval` mit `RETRIEVAL=on` auf **t121–t135** ausgeführt. Der Rohbericht liegt
lokal unter `results/css151-rerun.json` (nicht versioniert). Er prüft Text, Route und
Rechenbeträge in der Antwortpipeline, aber weder Spracherkennung noch das CSS-Gate. Die 5/15
sind mit den historischen 7/15 wegen korrigierter Fragen, Erwartungen und IDs nicht als
reine Modellregression zu lesen.

| Aktuelle ID | Automatik | Fachliche Sicht auf die neue Antwort |
|---|---|---|
| t121 | FAIL | **Echter Rechenfehler.** Die Frage nennt CHF 750 bereits angerechnete Franchise; der Rechner erhielt offenbar CHF 0 und zeigt CHF 1'080/720 statt CHF 405/1'395. Das korrigierte Soll wurde mit `src/calculator.py` geprüft. |
| t122 | OK | Die 40-%- und 25-%-Regel wird genannt. Die Antwort lässt offen, dass bei bereits **angerechnetem** Höchstbetrag auch für weitere solche Arzneimittel kein Selbstbehalt mehr anfällt. Bei «CHF 700 bezahlt» ist genau diese Unterscheidung nötig. Inhaltlich unvollständig. |
| t123 | OK | Der separate Spitalbeitrag und die Ausnahmen sind richtig. Der Satz «müssen Sie nur noch die Franchise und den Selbstbehalt tragen» ist bei bereits ausgeschöpften Beträgen widersprüchlich und sollte weg. |
| t124 | FAIL | **Falsche Regel.** Der Bot zählt alle Kosten einer über den Jahreswechsel fortgesetzten Behandlung zum selben Jahr. Laut Priminfo zählt die Behandlung pro Kalenderjahr, auch wenn sie zusammenhängt. Ausserdem zitiert er keine der für diesen Fall erwarteten Quellen. |
| t125 | FAIL | Die Anrechnung beim Versichererwechsel ist im Kern richtig. «rechnet ... an» wird vom Regex `anrechn` nicht erfasst; gleichzeitig fehlen der Nachweis der bisherigen Kasse und die erwartete Quelle. Der November-Termin betrifft den gewöhnlichen Jahreswechsel und beantwortet die Mitte-Jahr-Frage nicht. |
| t126 | FAIL | Der Bot übergibt sofort an den Kundenservice. Die Frage lässt eine gezielte Rückfrage nach OKP oder UVG zu; dazu gibt es eine Quelle. Erwartetes `clarify` bleibt fachlich sinnvoll. |
| t127 | OK | **Falsches Positivresultat.** Der Bot nennt für zwei Kinder pauschal CHF 300 Franchise plus CHF 700 Selbstbehalt und erwähnt wählbare Kinderfranchisen nicht. Der Regex `wählbar|gewählt|unterschiedlich` kann offenbar durch den *Quellentitel* im sichtbaren Gesamttext erfüllt werden, obwohl die Antwort die Bedingung auslässt. |
| t128 | FAIL | **Falsche Arzneimittel-Aussage.** Auf «CHF 900 Selbstbehalt für Medikamente» antwortet der Bot mit einer ausnahmslosen CHF-700-Grenze und vermutet einen Abrechnungsfehler. Die BAG-Quelle erlaubt bei erhöhtem Arzneimittel-Selbstbehalt einen tatsächlich bezahlten Betrag darüber. |
| t129 | FAIL | Die korrigierte Frage nennt eine vollständig ausgeschöpfte Franchise und einen unbekannten Selbstbehalt-Stand. Der Bot rechnet trotzdem mit CHF 1'000 Franchise nochmals und nimmt CHF 0 bisherigen Selbstbehalt an. Rückfrage erforderlich. |
| t130 | FAIL | **Echter Rechenfehler.** Die Nutzerkorrektur von CHF 300 auf CHF 500 wird ignoriert; Text und Tabelle nennen diesmal übereinstimmend, aber falsch, CHF 390/810 statt CHF 570/630. |
| t131 | FAIL | Die Angabe «400» aus dem vorherigen Turn wird nicht als Rechnung verwendet; die Extraktion meldet `bill 0 was not said by the caller`. Der Bot fragt die bereits genannte Franchise erneut. |
| t132 | OK | Das Pronomen «den» wird richtig auf den Selbstbehalt bezogen und der Spitalbeitrag erwähnt. Der Satz «Die Franchise bleibt jedoch bestehen, bis sie erreicht ist» widerspricht dem erreichten Selbstbehaltsmaximum im Grundmodell. Ebenfalls ein inhaltlich zu schwaches Positivresultat. |
| t133 | FAIL | `clarify` ist als Route richtig, aber die Rückfrage ignoriert die ausdrücklich genannten Beträge und «Ihr Anteil». Der zusätzliche C-PAID-Hinweis kommt aus dem generischen Erklärungssatz, nicht aus einer Behauptung, dass die Franchise des Nutzers schon erreicht sei. |
| t134 | FAIL | Die Frage trennt alte und neue Rechnung ausdrücklich nicht sauber. Der Bot übernimmt trotzdem CHF 300/1'000 und berechnet CHF 370. Echte Klärungslücke. |
| t135 | OK | Die Erklärung und Ablehnung einer persönlichen Franchise-Empfehlung sind fachlich passend. Der Spitalbeitrag ist ein unnötiger Zusatz, aber kein Fehler für diese Frage. |

### Prioritäten aus dem zweiten Lauf

1. **Fachlich falsch:** t124 (Jahreswechsel), t128 (Arzneimittel-Ausnahme).
2. **Falscher persönlicher Betrag:** t121, t129, t130 und t134; vor allem Extraktion,
   Selbstkorrektur und Unsicherheitsprüfung vor dem Rechner.
3. **Gesprächskontext und gezielte Rückfragen:** t126, t131, t133.
4. **Bewertung schärfen:** t122, t123, t127 und t132 bestanden trotz unvollständiger oder
   widersprüchlicher Antwort. Textmuster dürfen nicht allein durch Quellentitel erfüllt werden;
   die fachlichen Kernaussagen sollten im Antworttext geprüft werden. t125 enthält zusätzlich
   einen zu engen Regex für «rechnet ... an».

Dies ist eine Analyse des vorhandenen Laufs, keine neue Modellmessung. Für eine neue Quote
nach Änderungen dieselben aktuellen IDs t121–t135 erneut ausführen und den neuen Lauf separat
eintragen.

## CSS-169: Smoke-Test auf sechs Fällen

Am 5. Dezember 2026 führte Marc auf dem CSS-169-Branch mit `RETRIEVAL=on` die Fälle
**t121, t126, t128, t130, t131 und t134** aus. Die lokalen Ergebnisse stehen in
`results/css169-smoke.json` (nicht versioniert). Die gezielten Python-Tests bestanden
mit **352/352**; die Antwort-Evaluation bestand **6/6** automatische Checks.

| Fall | Fachliche Sicht auf die neue Antwort |
|---|---|
| t121 | CHF 750 von CHF 1'000 Franchise angerechnet; von CHF 1'800 verbleiben CHF 250 Franchise und CHF 155 Selbstbehalt. Die Antwort nennt korrekt CHF 405 / CHF 1'395. |
| t126 | Fragt gezielt, ob die Rechnung über OKP oder UVG läuft. Keine ungesicherte persönliche Zahl. |
| t128 | Verneint die pauschale Annahme, CHF 900 bezahlter Arzneimittel-Selbstbehalt sei unmöglich. Erklärt den erhöhten Satz von 40 % und dass weniger an die jährliche CHF-700-Grenze angerechnet werden kann, als bezahlt wurde. Die konkrete Abrechnung bleibt offen. Die Formulierung nennt den genauen Anrechnungsanteil nicht; sie ist für diese Ja/Nein-Frage ausreichend, aber kein vollständiges Rechenbeispiel. |
| t130 | Übernimmt die Korrektur auf CHF 500 Franchise und nennt korrekt CHF 570 / CHF 630. |
| t131 | Verwendet die kurze Folgeangabe CHF 400 als neue Rechnung und die bereits angerechneten CHF 600 Franchise: CHF 400 / CHF 0. |
| t134 | Fragt nach Rechnung und Behandlungsjahr, statt alte Werte auf ein neues Jahr zu übertragen. |

Der Lauf ist bewusst klein gehalten. Er belegt weder die übrigen neun CSS-151-Fälle
noch alle offiziellen T1–T10-Antworten. Wegen freier Modellformulierung bleiben besonders
bei Arzneimitteln und Familiengrenzen weitere fachliche Durchläufe sinnvoll; es wurde
kein neuer Laufzeit-Ausgabecheck eingeführt. Die zusätzlichen Prüfmuster im Testset
betreffen nur die Evaluation. Der vollständige synthetische Lauf wurde vor Abschluss
abgebrochen und hat keine verwertbare Gesamtquote.

Vor dem Push lief ausserdem die ganze lokale Pytest-Suite: **2485 bestanden, 25 fehlgeschlagen,
32 abgewählt**. Die 24 Audio-/STT-Fehler hängen an `ffmpeg`, das in dieser Windows-Umgebung
nicht installiert ist. Der übrige Fehler betrifft die italienische TTS-Normalisierung von
t049. Keiner der 25 Fehlschläge liegt in den geänderten CSS-169-Tests; der vollständige
Pytest-Lauf ist damit trotzdem nicht grün.
