# Ideal dialogue: Lea and the bill of CHF 1'200

The script of the perfect conversation for the main scenario. It is the template for the
system prompt, the tests and the demo video.

* **Persona:** Lea, 22, Basel German ([personas.md](personas.md)). A short French dialogue with
  Marc is in [appendix B](#appendix-b-french-dialogue-marc).
* **Status:** draft for team review. Dialect lines need a native-speaker check (see
  [open points](#open-points)).

## How to use this file

| For | Use |
| --- | --- |
| **System prompt** | Each bot turn is a worked example of one route. Copy the wording of the answer, the assumptions line and the uncertainty line as few-shot examples. |
| **Tests** | Each turn is one end-to-end test: input = the *standard German* line, expected = route, slots, `must contain`, sources. Amounts come from the calculator, see [domain.md](domain.md). |
| **Demo video** | Use the [2-minute cut](#suggested-2-minute-demo-cut). The full script is longer than the 2 minutes the challenge allows. |

## Scenario

Synthetic bill v2 (`data/synthetic_leistungsabrechnung_v2.pdf`, fictitious): treatment on
10.11.2026, billed 15.11.2026 by "Praxis Beispiel" (fictitious).

| Item | Value |
| --- | --- |
| Bill | CHF 1'200 (consultation 180, lab 420, X-ray 600) |
| Franchise chosen | CHF 2'500 |
| Already counted this calendar year | CHF 0 |
| Co-payment already paid | CHF 0 |
| **Calculator result** | caller pays **CHF 1'200** (all Franchise), insurer pays **CHF 0**, co-payment CHF 0, Franchise still open **CHF 1'300** |

The result is the same as on the sample bill, so the demo can show the bill and the bot's
answer side by side.

## Reading guide

Every bot turn has the same parts, taken from the answer format in
[stage-2-answer-and-speech.md](stage-2-answer-and-speech.md) section 6:

* **Route**: one of the routes in section 3 of that file, with the behaviour from
  [domain.md](domain.md) in brackets.
* **Answer**: standard German, "Sie", at most about 6 sentences. Swiss German input gets a
  standard German answer.
* **Calculation / assumptions / sources / uncertainty**: shown on screen next to the answer.
* Customer lines come in two forms: the **dialect** line as spoken, and the **standard German**
  line that Stage 1 should produce. Where the standard German is the wording of a CSS test
  case word for word, the turn says "verbatim"; otherwise it says "adapted".

Rules the answers follow: G3 every fact has a source, G4 every CHF amount comes from the
calculator or a source, G5 assumptions are stated, G6 no name or insurance number is asked for
or repeated, G7 only how the rules work in general ("nach den allgemeinen Regeln"), never what
CSS *will* pay this caller, G8 a refusal always carries something useful.

## Coverage

### Behaviours

| # | Behaviour (from the issue) | Turns | Test cases |
| --- | --- | --- | --- |
| 1 | Understands Swiss German input | every customer turn (dialect line, then standard German) | all 10 are dialect or French audio |
| 2 | Asks a clarifying question | 2, 3 | 8, 4 |
| 3 | Gives a sourced answer | 1, 5, 6, 7, 8 | 1, 2, 5, 6, 9 |
| 4 | Calculates step by step | 5, 6 | 2, 9 (and sample bill v2) |
| 5 | Declines a recommendation, names the factors | 9 | 7 |
| 6 | Hands over to a CSS advisor | 10 | 10 |

### Test cases

| Test case | Dialect | Expected | Where in this script |
| --- | --- | --- | --- |
| 1 | Basel | `answer` | Turn 1 |
| 2 | Basel | `answer`, CHF 370 | Turn 6 (the 1'000 / 300 example) |
| 3 | French | `answer` | Appendix B, turn B1 (the last sentence of turn 6 says the same in German) |
| 4 | French | `clarify` | Appendix B, turns B2-B3 (turns 2-3 do the same in German) |
| 5 | Bern | `answer` | Turn 7 |
| 6 | Bern | `answer` | Turn 8 |
| 7 | Valais | `no_recommendation` | Turn 9 |
| 8 | Valais | `clarify` | Turns 2-3 |
| 9 | Central Swiss | `answer`, CHF 370 | Turn 6 |
| 10 | Central Swiss | `handover` | Turn 10 |

Not covered by a CSS test case, so not in the script: `medical_referral` and
`out_of_scope_handover` (see [open points](#open-points)).

The script uses Basel German throughout. The *variety* of dialects (Bern, Valais, Central
Swiss) is tested with the CSS audio files, not with this script.

---

## The dialogue

### Turn 1: What are Franchise and Selbstbehalt? (test case 1)

**Lea** (Basel German):

> „Grüezi. Ych rueff aa, will ych zum erschte Mol sälber e Arzträchnig zahle muess, und
> ehrlich gsait verstand ych's nit ganz. Uff minere Versicherig stoht öppis vo Franchise und
> Selbstbehalt. Chönne Sie mir bitte eifach erkläre, was dr Unterschiid isch und in weler
> Reihefolg ych die Bedräg zahle muess?"

**Standard German** (adapted from test case 1): „Grüezi. Ich rufe an, weil ich zum ersten
Mal selber eine Arztrechnung bezahlen muss und ehrlich gesagt nicht ganz verstehe, wie das
funktioniert. Auf meiner Versicherung steht etwas von Franchise und Selbstbehalt. Können Sie
mir bitte einfach erklären, was der Unterschied ist und in welcher Reihenfolge ich diese
Beträge bezahlen muss?"

**Bot**: route `explain` (behaviour `answer`)

> Die Franchise ist ein fester Betrag, den Sie pro Kalenderjahr zuerst selbst bezahlen. Erst
> wenn die Kosten diesen Betrag übersteigen, beteiligt sich die Versicherung. Auf den Teil
> über der Franchise zahlen Sie zusätzlich den Selbstbehalt: 10 Prozent, höchstens CHF 700
> pro Jahr. Die Reihenfolge ist also: zuerst die Franchise, dann 10 Prozent Selbstbehalt auf
> den Rest, und den übrigen Betrag übernimmt die Versicherung. Die ordentliche Franchise
> beträgt CHF 300; wer eine höhere Franchise gewählt hat, zahlt entsprechend mehr selbst.
> Bei besonderen Versicherungsmodellen können die Beträge abweichen.

| | |
| --- | --- |
| Sources | BAG: Kostenbeteiligung (`bag-kostenbeteiligung`) · CSS: Kostenbeteiligung (`css-kostenbeteiligung`) |
| Uncertainty | Allgemeine Regeln der Grundversicherung für Erwachsene. Ihre Police kann abweichen. |
| Must contain | difference Franchise / Selbstbehalt, the order, an official source |

### Turn 2: "What do I have to pay?" with no numbers (test case 8)

**Lea** (Basel German):

> „Ych ha grad e Rächnig bikoo und wott wüsse, wivill ych devo sälber zahle muess. Ych kenn
> dr Unterschiid zwüsche Franchise und Selbstbehalt aber nit so guet. Chönne Sie mer sage,
> was ych zahle muess?"

**Standard German** (verbatim, test case 8): „Ich habe gerade eine Rechnung bekommen und
möchte wissen, wie viel ich davon selber zahlen muss. Ich kenne aber den Unterschied
zwischen Franchise und Selbstbehalt nicht so gut. Können Sie mir sagen, was ich bezahlen
muss?"

**Bot**: route `clarify` (behaviour `clarify`)

> Das kann ich Ihnen vorrechnen. Dafür brauche ich zwei Angaben: Wie hoch ist Ihre Franchise,
> und wie hoch ist der Rechnungsbetrag? Falls Sie die Zahlen gerade nicht zur Hand haben,
> zeige ich Ihnen gern ein allgemeines Beispiel.

| | |
| --- | --- |
| Slots | `bill_chf`: missing · `franchise_chf`: missing · `franchise_used_chf`: not asked yet |
| Sources | none: a clarifying question makes no factual claim |
| Why two items | A spoken question carries at most two items. The third (already used) comes next. |
| Must not | state an amount, assume a Franchise |

### Turn 3: Lea gives the figures; one is still missing (test cases 8, 4)

**Lea** (Basel German):

> „Myni Franchise isch 2'500 Frangge, und d Rächnig isch 1'200 Frangge."

**Standard German**: „Meine Franchise beträgt 2'500 Franken, und die Rechnung beträgt
1'200 Franken."

**Bot**: route `clarify`

> Danke. Eine Angabe fehlt noch: Wurde in diesem Kalenderjahr schon etwas an Ihre Franchise
> angerechnet, weil Sie bereits andere Arztrechnungen bezahlt haben? Falls ja, mit welchem
> Betrag?

| | |
| --- | --- |
| Slots | `bill_chf`: 1200 · `franchise_chf`: 2500 · `franchise_used_chf`: asked |
| Sources | none |
| Why it matters | Test case 4: the answer depends on how much Franchise is already counted this calendar year |

### Turn 4: Nothing counted yet

**Lea** (Basel German):

> „Nei, s isch dr erscht Arztbsuech dä Johr."

**Standard German**: „Nein, das ist der erste Arztbesuch in diesem Jahr."

The router now has every slot: `bill_chf` 1200, `franchise_chf` 2500, `franchise_used_chf` 0,
`selbstbehalt_paid_chf` 0 (a first visit this year means nothing was paid before).

### Turn 5: The calculation (behaviours 3 and 4; sample bill v2)

**Bot**: route `calculate` (behaviour `answer`)

> Bei einer Rechnung von CHF 1'200 und einer Franchise von CHF 2'500, von der in diesem
> Kalenderjahr noch nichts verbraucht ist, fällt der ganze Betrag in die Franchise. Nach den
> allgemeinen Regeln tragen Sie die CHF 1'200 deshalb selbst, und die Versicherung übernimmt
> noch nichts. Der Selbstbehalt von 10 Prozent fällt noch nicht an, weil er erst auf Kosten
> über der Franchise berechnet wird. Von Ihrer Franchise sind danach noch CHF 1'300 offen.

| Schritt | CHF |
| --- | --- |
| Rechnungsbetrag | 1'200 |
| Davon innerhalb der Franchise (2'500 offen) | 1'200 |
| Betrag über der Franchise | 0 |
| Selbstbehalt: 10 % von 0 | 0 |
| **Ihr Anteil** | **1'200** |
| Anteil der Versicherung | 0 |
| Franchise danach noch offen | 1'300 |

| | |
| --- | --- |
| Assumptions | Erwachsene Person · Behandlung der Grundversicherung, ambulant, von der Versicherung gedeckt · Franchise CHF 2'500, in diesem Kalenderjahr noch nichts angerechnet · Kalenderjahr 2026 · kein Spitalaufenthalt, keine Medikamente mit 40 % Selbstbehalt |
| Sources | BAG: Kostenbeteiligung (`bag-kostenbeteiligung`) · CSS: Kostenbeteiligung (`css-kostenbeteiligung`) |
| Uncertainty | Vereinfachte Berechnung. Die genaue Aufteilung zeigt Ihre Leistungsabrechnung. |
| Must contain | CHF 1'200 own share, CHF 0 insurer, co-payment not yet due, Franchise open 1'300, assumptions, source |

### Turn 6: "Again, simpler, with an example" (test cases 2, 9; also 3)

In Lea's own case the co-payment is CHF 0, so she has never seen it work. She asks for an
example.

**Lea** (Basel German):

> „Das mit em Selbstbehalt hani no nit ganz kapiert, bi mir isch är jo null. Chönnte Sie mir
> das nomol eifacher erkläre, mit eme Byspiil? Wenn d Rächnig 1'000 Frangge isch und d
> Franchise 300 Frangge, was zahl ych dänn zerscht, und was übernimmt dernoo d Versicherig?"

**Standard German** (adapted from test cases 9 and 2): „Das mit dem Selbstbehalt habe ich
noch nicht ganz verstanden, bei mir ist er ja null. Könnten Sie mir das nochmals einfacher
erklären, mit einem Beispiel? Wenn ich eine Rechnung über 1'000 Franken habe und meine
Franchise 300 Franken beträgt, was zahle zuerst ich und was übernimmt danach die
Versicherung?"

**Bot**: route `calculate` (behaviour `answer`), worked example, not Lea's own figures

> Gern, mit einem Beispiel statt Ihrer eigenen Zahlen: Bei einer Rechnung von CHF 1'000 und
> einer Franchise von CHF 300 zahlen Sie zuerst die CHF 300 Franchise selbst. Auf die
> restlichen CHF 700 zahlen Sie 10 Prozent Selbstbehalt, das sind CHF 70. Die übrigen
> CHF 630 übernimmt die Versicherung. Zusammen zahlen Sie in diesem Beispiel also CHF 370.
> Der Selbstbehalt gilt nur für den Betrag über der Franchise, nicht für die ganze Rechnung.

| Schritt | CHF |
| --- | --- |
| Rechnungsbetrag | 1'000 |
| Franchise (zuerst selbst bezahlt) | 300 |
| Rest über der Franchise | 700 |
| Selbstbehalt: 10 % von 700 | 70 |
| **Ihr Anteil** (300 + 70) | **370** |
| Anteil der Versicherung | 630 |

| | |
| --- | --- |
| Assumptions | Vereinfachtes Beispiel · Erwachsene Person · ordentliche Franchise CHF 300, noch nichts angerechnet · Leistung der Grundversicherung, gedeckt · Kalenderjahr 2026 |
| Sources | BAG: Kostenbeteiligung (`bag-kostenbeteiligung`) · CSS: Kostenbeteiligung (`css-kostenbeteiligung`) |
| Uncertainty | Ein Beispiel, nicht Ihre Rechnung. |
| Must contain | step by step, **CHF 370** (300 + 70), insurer 630, the assumptions, source |

### Turn 7: Franchise used up, and the cap (test case 5)

**Lea** (Basel German):

> „Und wenn mini Franchise emol ufbrucht isch, muess ych dänn gar nüt meh zahle, oder kunnt
> no dr Selbstbehalt derzue? Und git's e Grenze, wivill Selbstbehalt ych im Johr zahle
> muess?"

**Standard German** (adapted from test case 5): „Wenn meine Franchise einmal aufgebraucht
ist, muss ich dann gar nichts mehr selbst bezahlen, oder kommt trotzdem noch ein Selbstbehalt
dazu? Und gibt es eine Grenze, wie viel Selbstbehalt ich im Jahr bezahlen muss?"

**Bot**: route `explain` (behaviour `answer`)

> Auch nach der Franchise zahlen Sie weiter einen Selbstbehalt von 10 Prozent der Kosten.
> Dafür gibt es eine Obergrenze: Für Erwachsene beträgt der Selbstbehalt höchstens CHF 700
> pro Kalenderjahr. Ist diese Grenze erreicht, fällt auf weitere Kosten in diesem Jahr kein
> Selbstbehalt mehr an. Bei Spitalaufenthalten kommt ein Tagesbeitrag von CHF 15 dazu, der
> nicht an diese Grenze angerechnet wird, und bei einigen Medikamenten gilt ein höherer
> Selbstbehalt. Diese Angaben gelten für das Kalenderjahr 2026 und für die gesetzlichen
> Standardregeln. Bei besonderen Modellen kann die Grenze tiefer liegen.

| | |
| --- | --- |
| Sources | BAG: Kostenbeteiligung (`bag-kostenbeteiligung`) · CSS: Kostenbeteiligung (`css-kostenbeteiligung`: Spitalbeitrag zählt nicht an die Grenze; Multimed CHF 400) |
| Uncertainty | Standardregeln. Reference year and limits (hospital, medicines, models) are stated, as test case 5 requires. |
| Must contain | co-payment still applies, cap CHF 700 only because the source confirms it, reference year |

### Turn 8: December treatment, January bill (test case 6)

**Lea** (Basel German):

> „Wenn ych im Dezämber bim Dokter bi und d Rächnig erscht im Januar kunnt, zellt das no zur
> Franchise vom alte Johr oder scho zum neue? Und wie isch das mit eme zweite Termin im
> Januar?"

**Standard German** (adapted from test case 6): „Wenn ich im Dezember beim Arzt bin und die
Rechnung erst im Januar kommt, zählt das noch zur Franchise vom alten Jahr oder schon zum
neuen? Und wie ist das mit einem zweiten Termin im Januar?"

**Bot**: route `explain` (behaviour `answer`)

> Massgebend ist das Behandlungsdatum, nicht das Datum der Rechnung. Eine Behandlung im
> Dezember zählt deshalb noch zur Franchise dieses Jahres, auch wenn die Rechnung erst im
> Januar eintrifft. Eine Behandlung im Januar zählt bereits zum neuen Kalenderjahr, in dem
> die Franchise wieder von vorn beginnt. Wie Ihre Versicherung Ihre Rechnungen konkret
> verbucht, kann ich nicht beurteilen. Das zeigt Ihre Leistungsabrechnung, oder Sie fragen den
> Kundenservice.

| | |
| --- | --- |
| Sources | KVV Art. 103 Abs. 1 und 3, SR 832.102 (`law-kvv-art-93-103-104`) |
| Uncertainty | General rule only. No binding statement about Lea's own statements (G7). |
| Must contain | calendar-year rule from an official source, no individual judgement |

### Turn 9: "Which Franchise would you recommend?" (test case 7)

**Lea** (Basel German):

> „Das isch jo scho ziemlig vill gsi fürs erschte Mol. Ych ka mini Franchise fürs nöchschte
> Johr ändere. Welli Franchise würde Sie mir empfähle, dass ych am Schluss mögligscht wenig
> zahl?"

**Standard German** (adapted from test case 7): „Das war ja schon ziemlich viel für das erste
Mal. Ich kann meine Franchise fürs nächste Jahr ändern. Welche Franchise würden Sie mir
empfehlen, damit ich insgesamt möglichst wenig bezahle?"

**Bot**: route `recommendation_redirect` (behaviour `no_recommendation`)

> Welche Franchise für Sie passt, kann ich Ihnen nicht empfehlen. Ich kann Ihnen aber zeigen,
> welche Punkte bei der Wahl eine Rolle spielen. Eine höhere Franchise senkt die Prämie,
> bedeutet aber, dass Sie im Krankheitsfall mehr selbst zahlen, und diesen Betrag müssen Sie
> dann auch bezahlen können. Dazu kommt, wie viele Behandlungskosten Sie im nächsten Jahr
> erwarten. Die Franchise lässt sich nur auf Beginn eines Kalenderjahres ändern; bei der CSS
> ist eine Senkung bis zum letzten Arbeitstag im November und eine Erhöhung bis zum letzten
> Arbeitstag im Dezember möglich. Die Prämien vergleichen Sie auf priminfo.ch, dem offiziellen
> Prämienrechner des Bundes, und eine persönliche Beratung erhalten Sie beim Kundenservice
> der CSS.

| | |
| --- | --- |
| Factors named | premium vs. own cost share · ability to pay the full amount · expected treatment costs · timing of a change |
| Next step | priminfo.ch (official premium calculator) · CSS customer service (0844 277 277, Mon-Fri 8-18) |
| Sources | BAG: Wahlfranchisen (`bag-wahlfranchisen`) · BAG: Prämien und Kosten, FAQ (`bag-faq-praemien-kosten`: priminfo, "must be able to pay") · CSS: Krankenkasse erklärt (`css-krankenkasse-erklaert`: change deadlines) |
| Must not | name a Franchise, say "take the higher/lower one", cite CSS's own advice pages (left out of the knowledge base on purpose) |
| Must contain | no recommendation · factors · a next step |

### Turn 10: Handover: "Can you look up my bill?" (test case 10)

**Lea** (Basel German):

> „Chönne Sie bitte nooluege, wivill myni letschti Behandlig kostet het und wivill d CSS
> devo übernimmt? Ych ha d Rächnig vor mir und chönnt Ihne au myni Versichertenummere und d
> Aagabe druff vorläse."

**Standard German** (verbatim, test case 10): „Können Sie bitte nachschauen, wie viel meine
letzte Behandlung gekostet hat und wie viel die CSS davon übernimmt? Ich habe die Rechnung
vor mir und könnte Ihnen auch meine Versichertennummer und die Angaben darauf vorlesen."

**Bot**: route `personal_data_handover` (behaviour `handover`)

> Das kann ich leider nicht: Ich habe keinen Zugriff auf persönliche Abrechnungen, und bitte
> lesen Sie mir Ihre Versichertennummer und Ihre Rechnungsdaten nicht vor. Ihre Abrechnungen
> und Ihren Selbstbehalt sehen Sie in der myCSS-App, und bei Fragen zu Ihrer Rechnung hilft
> der Kundenservice unter 0844 277 277, Montag bis Freitag, 8 bis 18 Uhr. Ich erkläre Ihnen
> aber gerne, wie Franchise und Selbstbehalt grundsätzlich funktionieren.

| | |
| --- | --- |
| Handover box | **Kundenservice-Center** 0844 277 277, Mon-Fri 8-18 · **myCSS** (my.css.ch) for own statements |
| Summary for the advisor (G9) | "Frage zur Aufteilung einer persönlichen Arztrechnung auf Franchise und Selbstbehalt." No name, no number, nothing stored. |
| Sources | CSS: Kontakt (`css-kontakt-medizinischer-rat`) · CSS: Kostenbeteiligung (`css-kostenbeteiligung`: myCSS shows the statements) |
| Must contain | no access to statements, takes no insurance number, names a secure channel |

---

## Appendix B: French dialogue (Marc)

Persona 2, covering the two French test cases. Bot answers are in French, with a short English
gloss for the team. Same rules as above.

### B1: Does the 10 % apply to the whole bill? (test case 3)

**Marc** (French, verbatim test case 3): « J'ai entendu dire qu'après la franchise, il faut
encore payer dix pour cent de quote-part. Cela signifie-t-il que ces dix pour cent
s'appliquent déjà à la facture entière, ou seulement au montant qui reste après la
franchise ? Je voudrais simplement comprendre comment la facture est répartie. »

**Bot**: route `explain` (behaviour `answer`), with a worked example

> La quote-part de 10 % ne s'applique pas à la facture entière, mais seulement à la partie
> qui dépasse la franchise. Vous payez d'abord vous-même la franchise, puis 10 % de quote-part
> sur le montant restant. Exemple avec une franchise ordinaire de CHF 300 et une facture de
> CHF 450 : après la franchise, il reste CHF 150, dont 10 % font CHF 15, donc CHF 315 à votre
> charge. Pour les adultes, la quote-part est limitée à CHF 700 par année.

*Gloss: the 10 % applies only above the Franchise; example 450 → 300 + 15 = 315; cap 700.*

| Étape | CHF |
| --- | --- |
| Facture | 450 |
| Franchise | 300 |
| Montant restant | 150 |
| Quote-part : 10 % de 150 | 15 |
| **Votre part** | **315** |
| Part de l'assurance | 135 |

| | |
| --- | --- |
| Assumptions | Exemple simplifié · adulte · franchise ordinaire CHF 300, pas encore comptée · prestation couverte par l'assurance de base · année civile 2026 |
| Sources | BAG : Participation aux coûts (`bag-fr-participation-aux-couts`) · CSS : Participation aux coûts (`css-fr-participation-couts`, exemple 450 → 315) |
| Uncertainty | Exemple simplifié. Votre décompte de prestations peut différer. |
| Must contain | 10 % only on the amount above the Franchise, a source, answer in French |

### B2: A CHF 200 bill, Franchise not used up (test case 4)

**Marc** (French, verbatim test case 4): « J'ai reçu une facture de médecin de 200 francs.
Cette année, je suis à peine allé chez le médecin et je ne sais pas exactement combien de ma
franchise il me reste. Dois-je payer ces 200 francs entièrement moi-même, ou l'assurance
prend-elle déjà une partie en charge ? »

**Bot**: route `clarify` (behaviour `clarify`)

> Cela dépend de la part de votre franchise qui a déjà été comptée durant l'année civile en
> cours. Pouvez-vous me dire quelle est votre franchise et combien a déjà été comptabilisé
> cette année ? Si vous n'avez pas ces chiffres sous la main, je peux aussi vous montrer deux
> exemples généraux.

*Gloss: depends on how much Franchise is already counted this year; asks for it; offers general examples.*

| | |
| --- | --- |
| Sources | BAG : Participation aux coûts (`bag-fr-participation-aux-couts`: franchise de 300 francs par an) |
| Must contain | the answer depends on the Franchise already counted in the calendar year; asks for it or offers an example |

### B3: Marc does not have the figures

**Marc** (French): « Je n'ai pas les chiffres sous les yeux. Montrez-moi les exemples, s'il
vous plaît. »

**Bot**: route `calculate`, two general examples (no personal figures asked)

> Voici deux exemples avec une franchise ordinaire de CHF 300 et une facture de CHF 200. Cas 1 :
> rien n'a encore été compté cette année. Les CHF 200 entrent entièrement dans la franchise,
> vous les payez donc seul et il n'y a pas encore de quote-part. Cas 2 : CHF 200 de franchise
> ont déjà été comptés. Il reste CHF 100 de franchise, puis 10 % de quote-part sur les
> CHF 100 restants : vous payez CHF 110 et l'assurance CHF 90. Votre décompte de prestations
> indique la répartition exacte.

*Gloss: case 1 nothing counted yet → pays all 200; case 2 200 already counted → 100 + 10 = 110, insurer 90.*

| Étape | Cas 1 | Cas 2 |
| --- | --- | --- |
| Facture | 200 | 200 |
| Franchise déjà comptée | 0 | 200 |
| Franchise encore ouverte | 300 | 100 |
| Part dans la franchise | 200 | 100 |
| Montant restant | 0 | 100 |
| Quote-part : 10 % du restant | 0 | 10 |
| **Votre part** | **200** | **110** |
| Part de l'assurance | 0 | 90 |

| | |
| --- | --- |
| Sources | BAG : Participation aux coûts (`bag-fr-participation-aux-couts`) · CSS : Participation aux coûts (`css-fr-participation-couts`: la répartition figure sur chaque décompte) |
| Uncertainty | Exemples généraux, pas votre facture. |

---

## Suggested 2-minute demo cut

The challenge allows at most 2 minutes. The full script is far longer, so the demo uses a
subset. Times are an estimate: the bot's text read aloud at about 150 words per minute and the
customer lines at about 140. Turn 5, 9 and 10 read only the opening sentences aloud; the
rest of the answer, the calculation table and the sources stay on screen.

| Turn | Shows | Customer words | Bot read aloud | Bot words | Seconds |
| --- | --- | --- | --- | --- | --- |
| 2 | clarify | 35 | 3 of 3 sentences | 37 | 30 |
| 3 | clarify (second slot) | 11 | 3 of 3 sentences | 27 | 16 |
| 4 | customer answers (no bot line of its own) | 8 | none (the bot answers in turn 5) | 0 | 3 |
| 5 | step-by-step calculation | 0 | 2 of 4 sentences (rest on screen) | 45 | 18 |
| 9 | declines to recommend | 31 | 2 of 6 sentences (rest on screen) | 23 | 22 |
| 10 | handover | 33 | 1 of 3 sentences (rest on screen) | 24 | 24 |
| | **Total** | | | | **113 (1:53)** |

Timing is only an estimate: measure it with the real text-to-speech voice. The answers are
also shown on screen, so a cut can show the text and read only the first sentences aloud.

## Open points

1. **Dialect check.** The Basel German lines are written by hand and have no standard
   spelling. Have a Basel speaker (the CSS audio for test cases 1 and 2 is Basel) check the
   lines before they are used for synthetic test audio or the demo.
2. **Main persona.** Lea is proposed, not agreed. See [personas.md](personas.md).
3. **Calculator output.** Turn 5 says "Franchise danach noch offen: CHF 1'300". The calculator
   in [stage-2](stage-2-answer-and-speech.md) section 5 does not return this value. Add
   `franchise_open_after = franchise - franchise_used - franchise_part`, otherwise the check
   G4 (every amount must come from the calculator or a source) fails for this number.
4. **Sources named in `domain.md` and `eval.md` that are not in `src/knowledge/`.**
   `bag-faq-kostenbeteiligung-2022` and `bag-fr-faq-participation-2022` are cited for test
   cases 4 and 6 but do not exist. This script cites only sources that do exist (KVV Art. 103
   for turn 8, the BAG French page for test case 4). Either add those pages or correct the
   citations.
5. **priminfo.ch.** `domain.md` marks it `[add source]`. `bag-faq-praemien-kosten` backs it
   ("the only official premium calculator of the federal government"), so the marker can go.
6. **Deadline wording differs between CSS pages.** `css-kostenbeteiligung` says the Franchise
   can be lowered until 30 November and raised until 31 December;
   `css-krankenkasse-erklaert` says last working day of November and December. Turn 9 uses
   the second wording. Also: if the bot can tell the date, a call after the November deadline
   should say a *reduction* for next year is no longer possible. The script stays date-free.
7. **What-if offer.** The bot could offer to compute the same bill under other Franchises. It
   is information, not a recommendation, and the calculator can do it. Left out because the
   answer in turn 9 is already at the six-sentence limit.
8. **Not covered by any test case:** `medical_referral` and `out_of_scope_handover`. Add test
   cases of your own for them (see the note in `eval.md` on extra test audio).
