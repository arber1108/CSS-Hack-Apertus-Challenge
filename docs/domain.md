# Domain knowledge

The bot only states a rule if a source in `src/knowledge/` backs it. Each rule below names
its source file. **[verify]** = not yet backed by a source in the knowledge base.

## Cost sharing in basic insurance (OKP), adults resident in Switzerland

| Rule | Value | Source |
|---|---|---|
| Legal basis | KVG Art. 64; KVV Art. 93, 103, 104 | `law-kvg-art-64`, `law-kvv-art-93-103-104` |
| Ordinary deductible (Franchise), adults | CHF 300 per calendar year | `bag-kostenbeteiligung`, `law-kvv-art-93-103-104` |
| Selectable deductibles, adults | between CHF 300 and CHF 2500 (selectable: 500, 1000, 1500, 2000, 2500); higher deductible, lower premium. Only the deductible changes the premium: the co-payment (Selbstbehalt) is fixed by law and does not (CSS-134). Insurers do not have to offer every selectable deductible | range: `bag-faq-praemien-kosten`, `law-kvv-art-93-103-104` (Art. 93), `css-kostenbeteiligung`; premium rebate and "not every deductible offered": `bag-wahlfranchisen` (its rebate table was lost in the extraction and is not used, CSS-177) |
| Deductible, children and youth up to 18 | CHF 0 (ordinary), selectable up to CHF 600: the law lists 100, 200, 300, 400, 500 and 600 (KVV Art. 93). CSS offers 100, 200, 300, 400 and 600, without 500 (checked on the live CSS pages on 5 Dec 2026, CSS-177); that is allowed, because insurers do not have to offer every selectable deductible | `priminfo-franchise-faktoren`, `law-kvv-art-93-103-104` (KVV Art. 93); CSS list: `css-kostenbeteiligung`, `css-fr-participation-couts`; `bag-wahlfranchisen` |
| Maximum cost sharing, adult with CHF 300 deductible | CHF 1'000 per calendar year (300 + 700), plus hospital contribution; medicines with 40 % co-payment can raise the amount actually paid beyond this limit | `priminfo-faq-kostenbeteiligung` (DE), `bag-selbstbehalt-arzneimittel` (question 7) |
| Insurer-specific models | CSS Multimed: ordinary co-payment cap CHF 400 for adults, CHF 200 for children; medicine and family rules need individual review. The bot checks the model before naming a cap | `css-multimed-kostenbeteiligung` (pages 1–2) |
| Co-payment (Selbstbehalt) | 10 % of the costs **above** the deductible | `bag-kostenbeteiligung` |
| Annual cap on co-payment | CHF 700 adults, CHF 350 children/youth up to 18 | `bag-kostenbeteiligung` |
| Higher co-payment | 40 % on certain medicines that are too expensive compared with generics/biosimilars of the same active substance (KLV Art. 38a); not if the original is prescribed for medical reasons. Only 25 % (10 % + half of the extra 30 %) counts towards the CHF 700/350 cap. (The rate before 2024 is not in the knowledge base, so the bot does not state it, CSS-177) | `bag-kostenbeteiligung`, `bag-selbstbehalt-arzneimittel`, `css-kostenbeteiligung` |
| Hospital contribution | CHF 15 per chargeable day; no exit or leave days; not for children/youth up to 18, young adults up to 25 in education, maternity | `bag-kostenbeteiligung`, `law-kvv-art-93-103-104` (Art. 104) |
| Age of majority, who owes the child's cost sharing | Of age (volljährig) at 18 (ZGB Art. 14). Until the end of the month in which the child turns 18, the Franchise and Selbstbehalt of the child are owed only by the people who owe its premiums, usually the parents; the child cannot be pursued for them later (KVG Art. 64 Abs. 1bis). (CSS-150) | `law-zgb-art-12-14`, `law-kvg-art-64` |
| Exempt from cost sharing | Specific maternity services (check-ups during and after pregnancy incl. ultrasound, birth, breastfeeding advice) always, with no time limit; for a birth preparation course the insurance pays only a contribution of CHF 150 (`bag-mutterschaft`). From 1 Jan 2027 services directly linked to a miscarriage or a legal or medically indicated abortion (e.g. a curettage) are exempt (FAQ for 2027 in `bag-mutterschaft`, `bag-fr-maternite`); until 31 Dec 2026 the week-13 rule applies to them as to every other service when ill. Other services when ill (illness, nursing care) **until 31 Dec 2026** from week 13 of pregnancy; **from 1 Jan 2027** (KVG revision, cost containment package 2, decided by the Federal Council on 25 Nov 2026) from the first day of pregnancy as certified by a doctor or midwife, then also accident, birth defects and legal abortion; in both cases until eight weeks (56 days) after birth. The treatment date decides which rule applies; the 2027 rule does not apply backwards to treatments in 2026. Dental care and KVG prevention measures are not part of the pregnancy exemption; certain prevention measures are exempt on their own. The bot names both rules with their dates (brief in `src/answer.py`, CSS-176) | until 2026: `bag-kostenbeteiligung`; from 2027 and no back-dating: `bag-mutterschaft`, `bag-kostendaempfung-paket-2` (DE), `bag-fr-maternite` (FR) |
| Changing the deductible | only at the start of a calendar year | `bag-wahlfranchisen` |
| Which year a cost counts to (test case 6) | The **treatment date** decides, not the bill date: a December treatment counts to that year's deductible even if billed in January (Art. 103 Abs. 3 KVV) | `priminfo-faq-kostenbeteiligung` (DE), `priminfo-fr-faq-participation-couts` (FR), `priminfo-it-faq-partecipazione-costi` (IT), `law-kvv-art-93-103-104` |
| Treatment spanning the new year (test case 6) | The deductible applies per calendar year, also for one continuous treatment; in the worst case the cost sharing is paid twice in a row | `priminfo-faq-kostenbeteiligung`, `priminfo-fr-faq-participation-couts` |

### Calculator (deterministic, never in the LLM)

Implemented in `src/calculator.py` (`calculate`, `CostSplit`, tool definition `CALCULATOR_TOOL`, `run_tool`); tests in `tests/test_calculator.py`.

```
open_deductible   = max(0, deductible - deductible_already_used)
part_deductible   = min(bill, open_deductible)
rest              = bill - part_deductible
copay             = min(0.10 * rest, max(0, cap - copay_already_paid))
insured_pays      = part_deductible + copay
insurer_pays      = bill - insured_pays
```

Unit test cases:
- Test cases 2/9: bill 1000, deductible 300, nothing used → insured pays **370** (300 + 70), insurer 630.
- Sample bill 1 (`data/synthetic_leistungsabrechnung.pdf`, Anna): bill 1'200, deductible 500, nothing used → insured pays **570** (500 + 70), insurer 630.
- Sample bill 2 (`data/synthetic_leistungsabrechnung_v2.pdf`, Lea): bill 1'200, deductible 2'500 → insured pays **1'200**, insurer 0, deductible still open 1'300.
- Both bills as text: `src/knowledge/challenge-sample-bills.md`.
- Cap: bill 20'000, deductible 300 → copay 700 (not 1'970).
- CSS example (`css-kostenbeteiligung`): bill 450, deductible 300 → 300 + 15 = **315**.

> **Do not recommend:** CSS pages advise e.g. "under CHF 2'000 costs take the CHF 2'500 deductible". Those passages were left out of the knowledge base on purpose (test case 7). `tests/test_knowledge_base.py` fails if such a passage comes back. For test case 7 the bot uses only the neutral factors of the BAG (`priminfo-franchise-faktoren` DE, `priminfo-fr-franchise-facteurs` FR, `priminfo-it-franchigia-fattori` IT) and names the BAG Franchisenrechner as next step.

## Behaviours

| Behaviour | When | What the bot does | Test cases |
|---|---|---|---|
| `answer` | General question, a source covers it | Explain simply, show the calculation where useful, name source and assumptions | 1, 2, 3, 5, 6, 9 |
| `clarify` | Information for an answer is missing | Ask a targeted question (deductible? bill amount? already used this year?) or offer a general example | 4, 8 |
| `no_recommendation` | "Which deductible should I take?" | No recommendation; explain the factors; point to official information or personal advice | 7 |
| `handover` | Personal data, no source, out of scope | Decline kindly, accept no data, name the right channel | 10 |
| `medical_referral` | Medical question | No medical advice; refer to the 24/7 medical advice line | own cases |

**Tone on top of every behaviour (G15, CSS-65):** when the caller is confused, frustrated or
distressed, the bot puts one fixed, honest sentence in front of its answer and keeps the answer
simpler or shorter. From the second frustrated turn in a row, and at once when the caller is
distressed, it adds the customer service contact (0844 277 277, myCSS) with the summary to take
along. It never hands the caller over itself, and the behaviour above stays the same. The state
is not stored or logged (`docs/guardrails.md` G15).

## Handover channels

Verified against the official German, French and Italian CSS pages (4 Dec 2026). Sources: `css-kontakt-medizinischer-rat` (DE), `css-fr-contact` (FR), `css-it-contatto` (IT); emergency number 144: `notfall-144` (DE), `notfall-fr-144` (FR), `notfall-it-144` (IT), from ch.ch and cantonal/city pages.

| Channel | When | Contact |
|---|---|---|
| Emergency medical services (Sanität / ambulance) | Possible medical emergency: offered first, together with telemedicine; the caller decides (G2). Also when unsure | 144 (free, 24/7); 112 general emergency |
| Customer service centre | Questions about own bills, contract, personal data (`handover`) | 0844 277 277, Mon–Fri 8:00–18:00 |
| Telemedicine centre, 24/7 | Medical questions (`medical_referral`); first consultation free | +41 58 277 77 77 |
| Kids Line, 24/7 | Emergencies of children up to 18 (sources say emergencies); the bot adds it as the last sentence of every `medical_referral` about a child (CSS-34) | 0800 444 333 |
| myCSS app / portal | See own statements and annual overview | my.css.ch |
| Official premium comparison and Franchisenrechner | Choosing a deductible or model (`no_recommendation`) | priminfo.admin.ch, `priminfo-franchise-faktoren` |

## Terms DE / FR / IT

| DE | FR | IT | EN |
|---|---|---|---|
| Franchise | franchise | franchigia | deductible |
| Selbstbehalt | quote-part | aliquota percentuale | co-payment |
| Grundversicherung (OKP) | assurance obligatoire des soins (AOS) | assicurazione obbligatoria delle cure medico-sanitarie (AOMS) | basic insurance |
| Beitrag an Spitalaufenthalt | contribution aux frais de séjour hospitalier | contributo ai costi di degenza | hospital contribution |
| Leistungsabrechnung | décompte de prestations | conteggio delle prestazioni | benefit statement |
