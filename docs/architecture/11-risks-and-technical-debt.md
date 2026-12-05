# 11. Risks and Technical Debt

> Be honest here — the challenge grades robustness and the visible handling of
> limits, and a known risk named is worth more than a surprise found by a judge.
> Separate the two: risks are what might go wrong, debt is what you already know
> is wrong.

## 11.1 Risks

| # | Risk | Impact | Likelihood | Mitigation |
| --- | --- | --- | --- | --- |
| R1 | The Keera Gateway is slow or down during the live demo or judging. It is shared by about 150 participants and is our only path to the model | High: without Apertus the bot cannot answer, and no other LLM may step in (TC1) | Medium | One client with timeout, retry and on-disk cache, so the demo questions are answered from disk ([§8.8](08-crosscutting-concepts.md#88-error-handling-and-degradation)). Switch to 8B through `LLM_NAME` if 70B is the slow one. The recorded demo video as the last resort. The cache is not built yet |
| R2 | The shared team key leaks through the public repo | Medium: the whole team loses access until the organisers replace the key | Low | `.env` is git-ignored, `.env.example` holds a placeholder, and the setup guide checks `git status` before the first commit ([setup-inference.md](../setup-inference.md)) |
| R3 | The knowledge base contains a passage that recommends a deductible (CSS "Franchise richtig wählen"); the bot could quote it and break rule R5 | High: breaks test case 7 and the "no recommendation" rule | Low | Passages left out when the pages were curated; `tests/test_knowledge_base.py` fails if known recommendation phrases reappear in `src/knowledge/`; `scripts/build_knowledge.py` refuses to write a scraped page that contains one (CSS-49) |
| R4 | A source page changes or moves (e.g. the BAG PDFs returned 404 on 4 Dec 2026) and the stored text no longer matches the live page | Medium: a cited source may no longer say what the answer says | Medium | Every file carries URL and retrieval date; answers name the source; dead URLs were replaced by the official Priminfo FAQ (`priminfo.admin.ch`) |
| R5 | The router sends a `decline` or `emergency` turn to `answer` (the 8B routed "Welche Franchise söll ich näh?" to `clarify` zero-shot), so the bot answers where it must not | High: breaks test case 7, the "no recommendation" rule or the medical pointer | Medium | Few-shots including dialect phrasings, confidence fallback to `clarify`, deterministic medical rule before the router, held-out measurement of exactly this mistake ([router-evaluation.md](../router-evaluation.md)); run 1 (4 Dec) found 2 of 24 such mistakes, both implicit recommendation questions ("Lohnt sich eine hohe Franchise, wenn ich selten zum Arzt gehe?"); the abstain threshold does not help: the sweep on the tuning split (run 3) shows no `min_confidence` or `min_margin` that catches the confident mistakes, so safety rests on the rules before the model ([router-evaluation.md](../router-evaluation.md)) |
| R6 | The medical keyword rule misses a phrasing (typos, dialect, new words) or fires on a cost question | High: missed medical case gets a normal answer; false hit blocks a cost question | Medium | Rule runs before the model and the model has the same rule in its prompt as safety net; cost questions with a cost word and no "what should I do" phrase pass through; tests over all labelled examples (rule must fire on every `emergency` example and on no other); lists are first guesses, to extend with native speakers |
| R7 | Several people use the demo at once (judges, other teams) and STT queues: one instance transcribes one request at a time | Medium: callers wait up to 2 min at 10 at once; the answer step itself keeps up | Medium during judging | Measured in [§7.5](07-deployment-view.md#75-scaling-plan-css-39); for the demo the text input needs no STT; in production run several STT containers behind a load balancer |
| R9 | A PDF has a different layout or is a real personal bill | High: wrong field interpretation or prohibited personal data processing | High outside the two samples | UI warns against real bills; API requires the synthetic header and expected layout, and checks labelled totals against the Python calculator. Real uploads need a separate privacy decision and layout tests (CSS-57, AD18) |
| R8 | Text to speech reads an amount wrongly ("2'500" as single digits) or the voice is too slow on a CPU host (CSS-70) | Medium: a spoken amount that differs from the text confuses the caller; a late voice is ignored | Low on the Mac, high on CPU-only hosts | Numbers to words before TTS, round-trip test TTS -> STT on all test answers (`tests/test_tts_roundtrip.py`, §10); text answer always on screen; "Stopp" button under each answer; `TTS_ENABLED=0` on slow hosts |
| R9 | The STT model is a Swiss German fine-tune of Whisper large-v3: English speech may be transcribed worse or detected as German (CSS-77) | Medium: an English caller gets a garbled question or a German answer | Medium | Language detection now allows `en`; typed English always works; checked on 6 synthetic English clips: all words and amounts kept (§10 Q8); real speakers still open; switching models needs Samuel's OK |
| R10 | The 70B states a plausible but wrong fact that no source says, e.g. "Beide Beteiligungen reduzieren Ihre Prämie" (real Apertus test, 5 Dec, CSS-134); C-SRC only checks that the cited IDs exist | High: breaks the "100 % correct or no answer" rule (CSS-33) | Medium | Prompt states the rule (only the Franchise changes the premium); a premium question gets a topic brief; the deterministic check C-PREM (G3) fails such a sentence: one regeneration, then the safe template. Other wrong facts of this kind still need the L5 judge (eval only) |
| R11 | A successful prompt injection or a poisoned source makes the 70B print a wrong contact (a `0900` number, a look-alike link, an e-mail address) or HTML | High: the caller is sent to an attacker | Low | Output allowlist C-ALLOW (CSS-119, `src/allowlist.py`): only contact numbers of the contact sources, hosts of the knowledge index, no HTML or `javascript:`; regenerate once, then the fixed template; the widget opens only `https://` links. Residual: a number or e-mail written in a cited official source is allowed |
| R12 | A caller talks the bot out of its rules (prompt injection, jailbreak, forged earlier turns, a closing `</caller>` tag) | High: a recommendation or a wrong contact | Medium | L0 phrase list on normalised text (`src/injection.py`, CSS-117: look-alikes, zero-width, spaced letters, leetspeak, base64, ROT13); caller `<` `>` quoted in the prompt; forged bot turns dropped; every post-check (C-REC, C-ALLOW …) runs on every answer; tests `tests/test_security_injection.py`, eval cases A40–A51. Residual: new wording reaches the model; an attack split over turns is not joined |
| R13 | A scraped source page is changed to carry an order for the model or a wrong contact (indirect prompt injection) | High: the 70B reads it as part of the prompt | Low | Sources are data, not instructions (answer prompt); `src/knowledge_scan.py` scans every source in CI and in `build_knowledge.py --strict` (CSS-118, no findings on 5 Dec); C-REC and C-ALLOW stop an obeying answer. Residual: a page that only changes a phone number passes the scan and C-ALLOW (numbers in a cited source are allowed): review the diff of every rebuild |
| R14 | A crafted PDF upload attacks the parser (bomb, encryption, JavaScript, deep JSON) or smuggles text into the prompt | Medium: crash or wrong answer | Low | `/api/bill/answer` accepts only the two synthetic samples (size, one page, header, layout, totals reconcile), extracts numbers only; tested in `tests/test_bill_security.py` (CSS-120, every case < 2 s and < 100 MB; two 500s found and fixed). Residual: a forged layout with consistent numbers is accepted; pypdf must stay updated |
| **TODO** | | | | |

> Candidates worth considering: dialect recognition degrading for speakers
> outside the sample voices; retrieval returning a plausible but wrong passage;
> the model stating amounts with unwarranted confidence; a scope boundary
> (R6, R8) holding in testing but not under paraphrase; the inference endpoint
> being unavailable during judging.

## 11.2 Technical debt

| # | Debt | Why it was accepted | What it would take to fix |
| --- | --- | --- | --- |
| D1 | Italian coverage is partial: Priminfo FAQ, franchise factors and CSS contact exist in IT, but the BAG and CSS cost-sharing pages do not | Italian is optional for the minimum; the three sources cover cases 6, 7 and 10 | Add `bag-it-...` and `css-it-...` cost-sharing pages |
| **TODO** | | | |

---

[← 10. Quality Requirements](10-quality-requirements.md) · [Overview](README.md) · [12. Glossary →](12-glossary.md)
