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
| **TODO** | | | | |

> Candidates worth considering: dialect recognition degrading for speakers
> outside the sample voices; retrieval returning a plausible but wrong passage;
> the model stating amounts with unwarranted confidence; a scope boundary
> (R6, R8) holding in testing but not under paraphrase; the inference endpoint
> being unavailable during judging.

## 11.2 Technical debt

| # | Debt | Why it was accepted | What it would take to fix |
| --- | --- | --- | --- |
| **TODO** | | | |

---

[← 10. Quality Requirements](10-quality-requirements.md) · [Overview](README.md) · [12. Glossary →](12-glossary.md)
