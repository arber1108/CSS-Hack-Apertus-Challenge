# Fachliche Quellenprüfung

Stand: 4. Dezember 2026. Dieses Protokoll trennt die Prüfung einer **Aussage** von der
Prüfung einer **Bot-Antwort**. `data/` ist die unveränderte Testvorgabe. Eine URL oder ein
Abrufdatum allein beweist die Aussage nicht. Die zentralen Kostenregeln werden
mit einer eigenständigen Gegenprüfung bestätigt oder ausdrücklich offen gelassen.

Erstprüfung K01–K09 und C01–C04: Codex, 4. Dezember 2026, anhand der verlinkten
Originalseiten. Gegenprüfung K01–K09 und C03–C04: Codex, 4. Dezember 2026,
mit erneutem Zugriff auf die Originalquellen und eigenständigem Abgleich.
Der Auftraggeber hat diese Gegenprüfung am 4. Dezember 2026 als ausreichend
akzeptiert; eine weitere menschliche Prüfung ist nicht erforderlich.

## Vorgehen und Status

Pro Aussage erfassen wir: ID, Fundort im Projekt, genauen Abschnitt der Originalquelle,
Abrufdatum, Gültigkeitszeitraum, Bedingungen/Ausnahmen, Sprache, erste prüfende Person,
zweite prüfende Person (bei zentralen Kostenregeln) und Ergebnis. Die möglichen Ergebnisse
sind `belegt`, `widersprüchlich`, `veraltet` und `unklar`. Ein `belegt` in der Tabelle unten
bedeutet **Erstprüfung**, keine Freigabe ohne Gegenprüfung. Wo eine Quelle den konkreten
Fall nicht trägt, muss der Bot nachfragen oder an einen Menschen übergeben.

Die Prüfung erfolgt in dieser Reihenfolge: Originalquelle und Rechtsstand; korrekte
Übernahme in `src/knowledge/` inklusive Tabellen/PDFs; Konsistenz von `docs/`, Rechner
und festen Antworttexten; unabhängig gerechnete Beispiele; nach Integration tatsächliche
Antworten samt Quellen in DE/Dialekt, FR und IT. Automatische Tests sichern Formate und
bekannte Regressionen, ersetzen aber die fachliche Gegenprüfung nicht.

## Erste Aussageprüfung: allgemeine OKP, Schweiz

| ID | Aussage und Bedingungen | Originalstelle | Projektstellen | Erstprüfung | Gegenprüfung |
|---|---|---|---|---|---|
| K01 | Ordentliche Franchise: Erwachsene CHF 300, Kinder CHF 0 je Kalenderjahr | [BAG Kostenbeteiligung, «Kostenbeteiligung»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte) | `docs/domain.md`, `src/calculator.py`, `bag-kostenbeteiligung` | belegt | siehe Zweitbefund unten |
| K02 | Wahlfranchisen Erwachsene CHF 500/1000/1500/2000/2500, Kinder CHF 100/200/300/400/500/600; Versicherer müssen nicht alle anbieten | [KVV Art. 93](https://www.fedlex.admin.ch/eli/cc/1995/3867_3867_3867/de#art_93), [BAG Wahlfranchisen, «Was gilt es zu beachten»](https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen) | `law-kvv-art-93-103-104`, `src/calculator.py`, Priminfo-Extrakte | belegt; CSS nennt in seiner eigenen Angebotstabelle kein CHF 500 für Kinder, was die gesetzliche Möglichkeit nicht aufhebt | siehe Zweitbefund unten |
| K03 | Ordentlicher Selbstbehalt: 10 % der Kosten über der Franchise | [BAG Kostenbeteiligung, «Kostenbeteiligung»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte) | `docs/domain.md`, `src/calculator.py`, `bag-kostenbeteiligung` | belegt | siehe Zweitbefund unten |
| K04 | Jahreslimite des **ordentlichen** Selbstbehalts: CHF 700 Erwachsene, CHF 350 Kinder | [BAG Kostenbeteiligung, «Kostenbeteiligung»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte) | `docs/domain.md`, `src/calculator.py`, `bag-kostenbeteiligung` | belegt; Ausnahme K05 beachten | siehe Zweitbefund unten |
| K05 | Bestimmte Arzneimittel: 40 % Selbstbehalt; nur 25 % des Betrags oberhalb der Franchise werden an die Limite angerechnet, weshalb tatsächlich mehr als CHF 700/350 bezahlt werden können. Massgeblich ist die Spezialitätenliste beim Bezug | [BAG Arzneimittel, Fragen 7 und 12](https://www.bag.admin.ch/de/differenzierter-selbstbehalt-bei-arzneimitteln) | `bag-selbstbehalt-arzneimittel`, `docs/domain.md`; Rechner schliesst diese Fälle aus | belegt; die frühere unbedingte CHF-1000-Aussage in `docs/domain.md` wurde präzisiert | siehe Zweitbefund unten |
| K06 | Spitalbeitrag CHF 15 pro Tag, zusätzlich zur Franchise und zum Selbstbehalt; Ausnahmen für Kinder, junge Erwachsene in Ausbildung und Mutterschaft | [BAG Kostenbeteiligung, «Kostenbeteiligung»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte), [KVV Art. 104](https://www.fedlex.admin.ch/eli/cc/1995/3867_3867_3867/de#art_104) | `docs/domain.md`, `bag-kostenbeteiligung`; Rechner schliesst Spitalbeitrag aus | belegt; Art. 104 enthält zusätzliche Tagesausnahmen | siehe Zweitbefund unten |
| K07 | Bestimmte Mutterschaftsleistungen und ab der 13. Schwangerschaftswoche bis acht Wochen nach der Geburt auch allgemeine Krankheitsleistungen ohne Kostenbeteiligung | [BAG Kostenbeteiligung, «Von der Kostenbeteiligung ausgenommene Leistungen»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte) | `bag-kostenbeteiligung`, `docs/domain.md` | belegt; Zeitfenster muss bei Antworten genannt werden | siehe Zweitbefund unten |
| K08 | Behandlungsdatum bestimmt das Kalenderjahr der Franchise und des Selbstbehalts, nicht das Rechnungsdatum | [KVV Art. 103 Abs. 3](https://www.fedlex.admin.ch/eli/cc/1995/3867_3867_3867/de#art_103), [BAG FAQ Kostenbeteiligung, «Was versteht man unter Kostenbeteiligung?»](https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung) | `docs/domain.md`, Priminfo FAQ DE/FR/IT | belegt | siehe Zweitbefund unten |
| K09 | Franchise kann nur auf Beginn eines Kalenderjahres gewechselt werden | [BAG Wahlfranchisen, «Was gilt es zu beachten»](https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen) | `docs/domain.md`, `bag-wahlfranchisen` | belegt; konkrete Meldefristen je Wechselrichtung separat prüfen | siehe Zweitbefund unten |

CSS-spezifische Aussagen erhalten eine dokumentierte Einzelprüfung; sie ersetzen die
gesetzlichen Standardregeln nicht:

| ID | Aussage und Bedingungen | Originalstelle | Projektstellen | Erstprüfung |
|---|---|---|---|---|
| C01 | CSS Kundenservice 0844 277 277, Montag bis Freitag 8–18 Uhr, in DE/FR/IT | [CSS DE Kontakt](https://www.css.ch/de/privatkunden/schnell-erledigt/kontakt.html), [FR Kontakt](https://www.css.ch/fr/clients-prives/vite-regle/contact.html), [IT Kontakt](https://www.css.ch/it/clienti-privati/presto-fatto/contatto.html) | `docs/domain.md`, CSS-Kontaktdateien | belegt |
| C02 | Medizinische Beratung +41 58 277 77 77 rund um die Uhr; Kids Line 0800 444 333 für Kinder bis 18 | [CSS DE medizinischer Rat](https://www.css.ch/de/privatkunden/meine-gesundheit/beratung/medizinischer-rat-24h.html), [FR](https://www.css.ch/fr/clients-prives/ma-sante/conseil/conseil-medical-24h.html), [IT](https://www.css.ch/it/clienti-privati/mia-salute/consulenza/consiglio-medico-24-7.html) | `docs/domain.md`, CSS-Kontaktdateien | belegt; erste Beratung kostenlos für CSS-Versicherte, weitere Bedingungen separat |
| C03 | CSS Multimed: ordentlicher Selbstbehalt bis CHF 400 für Erwachsene, CHF 200 für Kinder; Modellbedingungen beachten | [CSS Multimed-PDF, Seite 1](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/571_d_multimed_berechnung_kostenbeteiligung.pdf), [FR-PDF, Seite 1](https://www.css.ch/content/dam/css/fr/documents/privatkunden/richtig-versichert/571_f_multimed_berechnung_kostenbeteiligung.pdf) | `docs/domain.md`, `css-multimed-kostenbeteiligung`, CSS-Auszüge DE/FR | belegt für die genannten Grenzen; Familien- und Arzneimittelbedingungen offen |
| C04 | CSS-Beispiel: CHF 450 Rechnung, CHF 300 Franchise, CHF 15 ordentlicher Selbstbehalt, total CHF 315 | [CSS PDF, Seite 1](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/96_d_berechnung_kostenbeteiligung.pdf) | `css-berechnung-kostenbeteiligung`, `docs/domain.md`, `src/calculator.py` | belegt, unabhängig nachgerechnet |

## Gegenprüfung der zentralen Regeln

**Prüfer: Codex; Prüf- und Abrufdatum: 4. Dezember 2026; Sprache: DE, bei C03 zusätzlich FR.**
Die BAG-Webseiten geben keinen expliziten Beginn der Geltung an; ihr hier
festgehaltener Stand ist der Abruf am Prüfdatum. Die CSS-PDFs tragen dagegen
«gültig ab» 01.01.2023 bzw. 01.01.2024. Die Fedlex-HTML-Ansicht war ohne
JavaScript nicht lesbar. Für K02 und K08 stützt sich der unabhängige Befund
daher auf die zugänglichen amtlichen BAG-Stellen; für K06 zusätzlich auf das
[BAG-Informationsschreiben vom 17.12.2021, Ziff. 1.1](https://www.bag.admin.ch/dam/de/sd-web/D-L20HZEm-hT/infoschreiben-kassen-022.pdf)
zur seit 01.01.2022 geltenden Tagesausnahme. Der Rechtsstand des lokal
übernommenen KVV-Wortlauts wurde damit nicht separat aus Fedlex bestätigt.

| ID | Genaue Fundstelle und Zeitraum | Zweiter Befund, Abgleich und Bedingungen | Ergebnis / Freigabe |
|---|---|---|---|
| K01 | [BAG Kostenbeteiligung, Abschnitt «Kostenbeteiligung», Punkt «Ordentliche Franchise»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte); Stand 04.12.2026 | CHF 300 Erwachsene je Jahr, CHF 0 Kinder/Jugendliche. Höhere Wahlfranchise möglich. `bag-kostenbeteiligung`, `docs/domain.md` und `src/calculator.py` stimmen überein. | belegt; Gegenprüfung abgeschlossen |
| K02 | [BAG Wahlfranchisen, Tabelle und «Was gilt es zu beachten»](https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen), [BAG FAQ «Was bringt mir eine erhöhte Jahresfranchise?»](https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung); Stand 04.12.2026 | Erwachsene 500/1000/1500/2000/2500, Kinder 100/200/300/400/500/600; Angebot nicht bei jeder Kasse vollständig. `law-kvv-art-93-103-104` und Rechner stimmen überein. CSS-Angebotstabellen ohne Kinderstufe 500 beschreiben nur CSS. | belegt nach BAG; direkter KVV-Rechtsstand offen, Gegenprüfung abgeschlossen |
| K03 | [BAG Kostenbeteiligung, Punkt «Selbstbehalt»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte); Stand 04.12.2026 | 10 % nur vom Betrag oberhalb der Franchise. `bag-kostenbeteiligung`, Domain und Rechner stimmen überein; Ausnahmen K05/K07 und Modell C03 beachten. | belegt; Gegenprüfung abgeschlossen |
| K04 | [BAG Kostenbeteiligung, Punkt «Selbstbehalt»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte); Stand 04.12.2026 | CHF 700 Erwachsene, CHF 350 Kinder bis 18 pro Jahr für die ordentliche Regel. `bag-kostenbeteiligung`, Domain und Rechner stimmen überein. Tatsächlich gezahlter Betrag kann bei K05 höher sein; C03 hat Modellgrenzen. | belegt für ordentliche Regel; Gegenprüfung abgeschlossen |
| K05 | [BAG Arzneimittel, Einleitung sowie Fragen 3, 7, 9 und 12](https://www.bag.admin.ch/de/differenzierter-selbstbehalt-bei-arzneimitteln); Stand 04.12.2026, SL-Angaben zum Bezugszeitpunkt | 40 % der die Franchise übersteigenden Kosten bei gekennzeichneten OKP-Arzneimitteln; **25 Prozentpunkte des massgeblichen Betrags**, nicht 25 % des bezahlten 40-%-Selbstbehalts, werden an die Jahreslimite angerechnet (10 % + Hälfte von 30 %). Daher kann der bezahlte Selbstbehalt CHF 700/350 übersteigen; nach Erreichen der angerechneten Limite entfällt weiterer Selbstbehalt. Medizinisch begründeter Substitutionsverzicht oder Lieferengpass können den Satz auf 10 % senken; Modellregeln können abweichen. `bag-selbstbehalt-arzneimittel` deckt dies ab; Domain nennt nur die Kurzfassung, Rechner schliesst den Fall aus. | belegt für BAG-Standard; Modellfall offen, Gegenprüfung abgeschlossen |
| K06 | [BAG Kostenbeteiligung, Punkt «Beitrag»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte), [BAG-Schreiben Ziff. 1.1](https://www.bag.admin.ch/dam/de/sd-web/D-L20HZEm-hT/infoschreiben-kassen-022.pdf); Tagesausnahme seit 01.01.2022 | CHF 15 je beitragspflichtigem Tag zusätzlich; Kinder, junge Erwachsene bis 25 in Ausbildung und Mutterschaft befreit. Austrittstag und Urlaubstage zählen nicht. Domain/`bag-kostenbeteiligung` nennen die persönlichen Ausnahmen; `law-kvv-art-93-103-104` enthält die Tagesausnahmen. CSS-Seiten/PDFs sagen pauschal «sämtliche Aufenthaltstage»; der abrufbare CSS-Auszug wurde präzisiert. Rechner schliesst Spital aus. | **widersprüchliche CSS-Formulierung; Tageszählung nicht freigegeben** |
| K07 | [BAG Kostenbeteiligung, «Von der Kostenbeteiligung ausgenommene Leistungen»](https://www.bag.admin.ch/de/krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte), [BAG FAQ Schwangerschaft](https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung); Stand 04.12.2026 | Besondere Mutterschaftsleistungen immer befreit; allgemeine Krankheits- und Pflegeleistungen erst ab 13. Schwangerschaftswoche bis acht Wochen nach Geburt. Domain/`bag-kostenbeteiligung` nennen die Regel, der Rechner schliesst sie aus. Für Krankheit in den ersten zwölf Wochen gilt die allgemeine Kostenbeteiligung. | belegt; Gegenprüfung abgeschlossen |
| K08 | [BAG FAQ «Was versteht man unter Kostenbeteiligung?»](https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung), [CSS-PDF S. 2, Beispiel 2](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/96_d_berechnung_kostenbeteiligung.pdf); BAG-Stand 04.12.2026, CSS gültig ab 01.01.2024 | Behandlungsdatum entscheidet über das Kalenderjahr, unabhängig von Rechnungseingang. CSS berechnet innerhalb eines Jahres nach Reihenfolge der Rechnungseingänge. Domain, Priminfo-Auszüge und `law-kvv-art-93-103-104` stimmen mit der Jahresregel überein; Rechner erhält keinen Behandlungstag und muss deshalb mit Jahreswerten beschickt werden. | belegt nach BAG/CSS; direkter KVV-Rechtsstand offen, Gegenprüfung abgeschlossen |
| K09 | [BAG Wahlfranchisen, «Was gilt es zu beachten»](https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen), [BAG FAQ «Kann ich ... anpassen?»](https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung); Stand 04.12.2026 | Wechsel nur zum Jahresbeginn. Die FAQ nennt für Senkung Mitteilung bis 30. November und für Erhöhung eine Empfehlung bis Mitte Dezember; CSS nennt eigene Fristen. Domain/`bag-wahlfranchisen` enthalten nur die sichere Grundregel; Rechner modelliert keine Fristen. | belegt für Jahresbeginn; Einzelfristen nicht freigegeben |
| C03 | [CSS Multimed-PDF DE S. 1 «Selbstbehalt», «Ausnahmen» und S. 2 Familientabelle](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/571_d_multimed_berechnung_kostenbeteiligung.pdf), [FR-PDF S. 1–2](https://www.css.ch/content/dam/css/fr/documents/privatkunden/richtig-versichert/571_f_multimed_berechnung_kostenbeteiligung.pdf); gültig ab 01.01.2023 | Ordentlicher Selbstbehalt CHF 400 Erwachsene, CHF 200 Kinder bis 18. PDF S. 1 nennt bei bestimmten Arzneimitteln nur 50 % Vergütung und eine medizinische Ausnahme; S. 2 gesonderte Familiengrenzen. Die allgemeinen CSS-Webseiten behaupten dagegen «Kinder ... immer CHF 350». `css-kostenbeteiligung`, `css-fr-participation-couts`, `css-krankenkasse-erklaert` wurden für den Laufzeitkontext korrigiert; Domain/Rechner behandeln den Modellfall nicht als Standard. | **Quellenwiderspruch und Detailbedingungen offen; nicht freigegeben** |
| C04 | [CSS Berechnungs-PDF S. 1, Beispiel 1](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/96_d_berechnung_kostenbeteiligung.pdf); gültig ab 01.01.2024 | CHF 450 − CHF 300 = CHF 150; 10 % = CHF 15; versicherte Person CHF 315, Versicherer CHF 135. Gilt für erwachsene Person mit ordentlicher Franchise, ohne bereits angerechnete Beträge und ohne Sonderfall. `css-berechnung-kostenbeteiligung`, Domain und Rechner stimmen. | belegt; Gegenprüfung abgeschlossen |

**Rechenkontrolle unabhängig vom Python-Rechner:** CHF 1'000 bei CHF 300
Franchise → 300 + 0,10 × 700 = CHF 370 (Versicherer CHF 630);
CHF 1'200 bei CHF 500 → CHF 570 (Versicherer CHF 630);
CHF 1'200 bei CHF 2'500 → CHF 1'200 (offene Franchise CHF 1'300);
CHF 20'000 bei CHF 300 → 300 + min(1'970, 700) = CHF 1'000.
Das [CSS Multimed-PDF S. 1](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/571_d_multimed_berechnung_kostenbeteiligung.pdf)
zeigt für seinen Beispielfall 300 Franchise + (55 + 192,50 + 75 + 77,50)
Selbstbehalt + (75 + 150) Spitalbeitrag = CHF 925;
CHF 10'100 Gesamtleistungen − CHF 925 = CHF 9'175 Versicherer.
Die CHF 400 Selbstbehalt entsprechen der Modellgrenze. Ob die im PDF
verwendeten fünf bzw. zehn Spitaltage beitragspflichtige Tage sind, geht
aus der Tabelle nicht hervor; daraus wird keine allgemeine Tageszählregel
abgeleitet.

Der Python-Rechner bildet ausschliesslich K01–K04 für gewöhnliche gedeckte Leistungen ab.
K05–K07 sowie Versicherungsmodelle sind ausdrücklich ausserhalb seines Rechenumfangs.
Eine Rechnung über CHF 1000 bei Franchise CHF 300 ergibt für einen Erwachsenen ohne
vorherige Kostenbeteiligung CHF 300 Franchise + CHF 70 Selbstbehalt = CHF 370; das ist
ein rechnerisch unabhängiger Kontrollfall zu K01/K03.

## Übernahme- und Konsistenzbefunde

| Befund | Nachweis und Folgerung | Stand |
|---|---|---|
| B01: Fehlende BAG-Tabelle | [BAG Wahlfranchisen](https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen) verweist auf eine Tabelle mit Höchstrabatten. Sie fehlt in der HTML-Textansicht. Die Datei `bag-wahlfranchisen.md` ist nun kuratiert und enthält keinen Verweis auf die fehlende Tabelle; die erlaubten Franchise-Beträge sind in KVV Art. 93 separat belegt. | Laufzeitkontext korrigiert; konkrete Tabellenwerte bleiben ausser Umfang bis zur visuellen Prüfung |
| B02: CSS-PDF fehlte | Die alte `consent-rm1.css.ch`-URL wurde entfernt. Das [CSS-PDF «Berechnung der Kostenbeteiligung», gültig ab 01.01.2024](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/96_d_berechnung_kostenbeteiligung.pdf) ist als kuratierter Auszug `css-berechnung-kostenbeteiligung.md` mit Seitenangaben im Index. Die komplexe Tabelle auf Seite 2 wurde wegen unklarer Extraktion nicht übernommen. | Behandlungsdatum und einfaches CHF-450-Beispiel erstgeprüft; komplexe Tabelle bleibt offen |
| B03: Empfehlungen im Kontext | Die offiziellen Priminfo-Seiten [DE](https://www.priminfo.admin.ch/de/sparen/grundversicherung), [FR](https://www.priminfo.admin.ch/fr/sparen/grundversicherung), [IT](https://www.priminfo.admin.ch/it/sparen/grundversicherung) enthalten Formulierungen, die eine Franchise nahelegen. Die kuratierten Auszüge nennen nun nur die Faktoren Besuchshäufigkeit, finanzielle Reserve und Prämie. | korrigiert; fachliche Erstreview erfolgt |
| B04: Personendaten | `AGENTS.md` und `docs/guardrails.md` untersagen Annahme und Speicherung; `docs/flow.md`, `docs/scope.md` und arc42 AD4 erlaubten sie bisher. | Dokumente an die Projektregel angepasst; Laufzeitverhalten erst nach Integration prüfbar |
| B05: Veralteter offener Punkt | `docs/guardrails.md` bezeichnete die bereits korrigierte 20-%-Angabe in der Stage-2-Spezifikation weiter als offen. | korrigiert |
| B06: Multimed bei Kindern | Die allgemeine [CSS-Seite zur Kostenbeteiligung](https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/kostenbeteiligung.html) nennt CHF 350 für Kinder. Das [spezifische Multimed-PDF, Seite 1](https://www.css.ch/content/dam/css/de/documents/privatkunden/richtig-versichert/571_d_multimed_berechnung_kostenbeteiligung.pdf) und die [französische Fassung](https://www.css.ch/content/dam/css/fr/documents/privatkunden/richtig-versichert/571_f_multimed_berechnung_kostenbeteiligung.pdf) nennen CHF 200 für Kinder im Modell. | modellbezogene Grenze geklärt und als eigene Quelle aufgenommen; Familien- und Arzneimittelbedingungen bleiben offen |
| B07: Widerspruch im Laufzeitkontext | Die allgemeinen CSS-Auszüge `css-kostenbeteiligung`, `css-fr-participation-couts` und `css-krankenkasse-erklaert` enthielten neben dem spezifischen Multimed-Auszug weiterhin die pauschale Kinderlimite CHF 350. Zudem nannte ein Auszug den Spitalbeitrag fälschlich «Selbstbehalt». | Auszüge präzisiert; Widerspruch in den CSS-Originalwebseiten und pauschale Spitaltag-Aussage in CSS-PDFs bleiben offen |

## Prüfung der Beispiele und Tests

Die Rechenwege der allgemeinen Beispiele und der Multimed-PDF-Tabelle stehen
unter der Gegenprüfung oben. Fünf allgemeine Fälle wurden zusätzlich direkt
mit `src.calculator.calculate` abgeglichen; alle fünf lieferten die unabhängig
berechneten Werte. `git diff --check` meldete keine Formatfehler und
`git diff -- data/` keine Änderung unter `data/`.

`uv run pytest` wurde am 04.12.2026 auf dem mit `origin/main` abgeglichenen
Branch mit temporär bereitgestelltem `uv` und `ffmpeg` unter Python 3.12.16
ausgeführt: **544 bestanden, 10 Modelltests gemäss `pyproject.toml`
abgewählt, 1 Umgebungswarnung** (optionales PySocks für urllib3).

## Noch zu prüfen und Freigabe

Das Quellenregister umfasst derzeit **27 Wissensdateien**. Die Aussageprüfung K01–K09
und C01–C04 deckt deren zentrale Kosten- und Kontaktregeln ab, aber nicht jede Passage:

| Quellen | Stand |
|---|---|
| `bag-kostenbeteiligung`, `bag-selbstbehalt-arzneimittel`, `bag-wahlfranchisen`, `law-kvv-art-93-103-104`, `priminfo-faq-kostenbeteiligung`, `priminfo-fr-faq-participation-couts`, `priminfo-it-faq-partecipazione-costi` | K01–K09 mit dokumentiertem Zweitbefund; direkter Fedlex-Abgleich und weitere Passagen offen |
| `css-kostenbeteiligung`, `css-fr-participation-couts`, `css-berechnung-kostenbeteiligung`, `css-multimed-kostenbeteiligung`, `css-kontakt-medizinischer-rat`, `css-fr-contact`, `css-it-contatto` | C03/C04 mit dokumentiertem Zweitbefund; C01/C02 erstgeprüft. CSS-Widerspruch bei Kinder-Multimed und weitere Familien- und Arzneimittelbedingungen offen |
| `priminfo-franchise-faktoren`, `priminfo-fr-franchise-facteurs`, `priminfo-it-franchigia-fattori` | Empfehlungssprache entfernt; Faktoren mit den amtlichen Sprachseiten abgeglichen; übrige Angaben offen |
| `bag-faq-praemien-kosten` | Die 2027-Zahlen (5,0 % und CHF 412 mittlere Monatsprämie) stehen auf der [BAG-Seite](https://www.bag.admin.ch/de/praemien-und-kosten-antworten-auf-haeufige-fragen); sie gelten ausdrücklich für 2027. Weitere Passagen offen |
| `bag-fr-participation-aux-couts`, `bag-praemien-kostenbeteiligung`, `bag-wichtigste-in-kuerze`, `css-krankenkasse-erklaert`, `law-kvg-art-64`, `challenge-sample-bills` | Vollständiger Passagenabgleich noch offen; die synthetischen Rechnungen werden gegen unveränderte `data/` geprüft |

Kein Status in diesem Register bedeutet, dass eine ganze Quelldatei pauschal als
fehlerfrei oder vollständig bestätigt wäre.

- CSS-spezifische Kontaktkanäle sind erstgeprüft (C01/C02). Weitere Modellregeln,
  insbesondere für Familien und Arzneimittel, brauchen eine separate Prüfung.
- Die übrigen Wissensdateien (Prämien, Versicherungsmodelle, Prävention, allgemeine
  Hinweise) brauchen Aussage für Aussage eine Fundstelle. Zeitgebundene Zahlen wie
  Durchschnittsprämien 2027 erhalten ein Gültigkeitsdatum oder werden aus dem
  Laufzeitkontext entfernt.
- K01–K09 und C03–C04 haben einen zweiten, eigenständig recherchierten Befund von Codex.
  Der Auftraggeber hat die Gegenprüfung ohne weitere menschliche Prüfung akzeptiert.
  K06 und C03 bleiben wegen der dokumentierten Widersprüche nicht freigegeben;
  K02/K08 stützen sich auf BAG-Stellen, der direkte Fedlex-Abgleich blieb technisch offen.
- Die Haupt-API bietet inzwischen eine Antwortstufe. Die Prüfung tatsächlicher
  Bot-Antworten samt Quellen ist ein separater Folgeschritt: alle zehn vorgegebenen
  Fälle und Grenzfälle satzweise prüfen und die Resultate in `docs/eval.md` festhalten.
