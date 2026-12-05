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
