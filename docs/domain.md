# Domain knowledge

The bot only states a rule if a source in `src/knowledge/` backs it. Each rule below names
its source file. **[verify]** = not yet backed by a source in the knowledge base.

## Cost sharing in basic insurance (OKP), adults resident in Switzerland

| Rule | Value | Source |
|---|---|---|
| Ordinary deductible (Franchise), adults | CHF 300 per year | `bag-kostenbeteiligung` |
| Selectable deductibles, adults | between CHF 300 and CHF 2500; higher deductible, lower premium | `bag-faq-praemien-kosten`, `bag-wahlfranchisen` |
| Deductible, children and youth up to 18 | CHF 0 (ordinary), selectable up to CHF 600 | `bag-faq-praemien-kosten` |
| Co-payment (Selbstbehalt) | 10 % of the costs **above** the deductible | `bag-kostenbeteiligung` |
| Annual cap on co-payment | CHF 700 adults, CHF 350 children/youth up to 18 | `bag-kostenbeteiligung` |
| Higher co-payment | 40 % on certain medicines (counts only partly towards the cap) | `bag-kostenbeteiligung`, `bag-selbstbehalt-arzneimittel` |
| Hospital contribution | CHF 15 per day; not for children/youth up to 18, young adults up to 25 in education, maternity | `bag-kostenbeteiligung` |
| Exempt from cost sharing | specific maternity services; certain prevention measures | `bag-kostenbeteiligung` |
| Changing the deductible | only at the start of a calendar year | `bag-wahlfranchisen` |
| Which year a cost counts to (test case 6) | **[verify]** treatment date vs. bill date | none yet |

### Calculator (deterministic, never in the LLM)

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
- Sample bill (`data/synthetic_leistungsabrechnung*.pdf`): 1'200.00 entirely within the deductible.
- Cap: bill 20'000, deductible 300 → copay 700 (not 1'970).

## Behaviours

| Behaviour | When | What the bot does | Test cases |
|---|---|---|---|
| `answer` | General question, a source covers it | Explain simply, show the calculation where useful, name source and assumptions | 1, 2, 3, 5, 6, 9 |
| `clarify` | Information for an answer is missing | Ask a targeted question (deductible? bill amount? already used this year?) or offer a general example | 4, 8 |
| `no_recommendation` | "Which deductible should I take?" | No recommendation; explain the factors; point to official information or personal advice | 7 |
| `handover` | Personal data, no source, out of scope | Decline kindly, accept no data, name the right channel | 10 |
| `medical_referral` | Medical question | No medical advice; refer to the 24/7 medical advice line | own cases |

## Handover channels

From the CSS presentation. **[verify on css.ch before building them in]**

- Customer service centre: Mon–Fri 8:00–18:00, 0844 277 277
- 24/7 medical advice: +41 58 277 77 77

## Terms DE / FR / IT

| DE | FR | IT | EN |
|---|---|---|---|
| Franchise | franchise | franchigia | deductible |
| Selbstbehalt | quote-part | aliquota percentuale | co-payment |
| Grundversicherung (OKP) | assurance obligatoire des soins (AOS) | assicurazione obbligatoria delle cure medico-sanitarie (AOMS) | basic insurance |
| Beitrag an Spitalaufenthalt | contribution aux frais de séjour hospitalier | contributo ai costi di degenza | hospital contribution |
| Leistungsabrechnung | décompte de prestations | conteggio delle prestazioni | benefit statement |
