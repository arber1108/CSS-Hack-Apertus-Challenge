# Personas

Who calls the CSS voicebot. They keep the prompt, the dialogue
([ideal-dialogue.md](ideal-dialogue.md)), the tests ([eval.md](eval.md)) and the pitch
focused on real people. Both personas are fictional; no real person or customer data is used.

| | Lea (main, proposed) | Marc (second) |
| --- | --- | --- |
| Age, place | 22, Basel | 34, Lausanne |
| Language | Basel German | French (Romandie) |
| Situation | First own doctor's bill, CHF 1'200 | Small bill, CHF 200, after a year with hardly any treatment |
| Franchise | CHF 2'500 | CHF 300 (ordinary) |
| Covers test cases | 1, 2, 5, 6, 7, 8, 9, 10 | 3, 4 |
| Script | Main dialogue, turns 1-10 | French appendix B |

> **Open decision.** The issue's done-criterion says the team agrees which persona is the
> main one for the ideal dialogue and the demo video. Lea is *proposed*: she matches the
> synthetic sample bill v2, so the demo can show the bill and the dialogue with the same
> numbers. Confirm or change this before the dialogue is turned into the system prompt.

## Persona 1: Lea, 22, first doctor's bill (main)

**Background.** Student at the University of Basel. Moved from her parents' home into a shared
flat six months ago, and since then she has her own health insurance policy for the first
time. Until she moved out, her parents dealt with insurance. She is healthy and was last at
a doctor years ago. Her synthetic bill is `data/synthetic_leistungsabrechnung_v2.pdf`
(Lea Beispiel).

**Language and dialect.** Speaks Basel German, politely and in whole sentences (she says
"Sie" to the bot, like the speakers in the CSS test audios). Reads standard German without
trouble, so a written standard German answer is fine. Does not expect the bot to answer in
dialect.

**Situation.** Five days after a visit to a practice (treatment on 10 November, bill dated
15 November: consultation, lab, X-ray) she got a bill of CHF 1'200 and a benefit statement (*Leistungsabrechnung*). It says her share is the
full CHF 1'200 and the insurer pays CHF 0. She does not understand why the insurance pays
nothing. She is calling now because the payment deadline is coming and her budget is tight.

**Goal.** At the end of the call she knows:

* what she owes and why it is the whole amount (the Franchise is not used up yet);
* how the 10 % co-payment (Selbstbehalt) and the CHF 700 annual cap will work afterwards;
* what counts to which calendar year;
* that nobody will pick a Franchise for her, but which factors matter and where to look;
* who to ask about her own bill, since the bot cannot see it.

**Prior knowledge.**

| Term | What Lea knows |
| --- | --- |
| Franchise (deductible) | Knows the word. Chose CHF 2'500 when she signed up because it gave the lowest premium. Never thought about what it means when a bill arrives. |
| Selbstbehalt (co-payment) | Has seen the word on the policy. Does not know it is 10 % or that it applies only above the Franchise. |
| Annual cap | Does not know there is one. |
| Calendar year | Does not know the Franchise starts again every January, or that the treatment date decides. |

**Pain points.**

* Insurance jargon, and German terms she half-knows.
* Fear of a surprise cost she cannot pay on a student budget.
* Cannot tell which information is official and which is advertising.
* Customer service is open Mon-Fri 8-18, when she is at university.
* A bot that only says "ask an advisor" without telling her anything useful.

**Expectations towards the bot.**

* Short answers in plain words, step by step, with real CHF numbers.
* A source she can open and check (BAG, CSS, the law).
* Says clearly when it is not sure, and what to do next.
* No sales push and no pressure to change anything.
* Takes no personal data: she would read out her insurance number if asked, so the bot
  has to stop her.

**Quote.** "I got a bill for twelve hundred francs and I don't get why the insurance doesn't
pay anything."

## Persona 2: Marc, 34, long time without treatment

**Background.** Works in project management in Lausanne. Has had the standard CHF 300
Franchise for years. Hardly goes to the doctor, so he has never needed to understand the
system.

**Language.** French. Needs French answers with French sources (BAG and CSS pages exist in
French). Does not speak Swiss German.

**Situation.** Got a doctor's bill of CHF 200. Heard from a colleague that "after the
Franchise there are another ten percent to pay" and is unsure whether that applies to the
whole bill. Does not know how much of this year's Franchise has already been counted.

**Goal.** Knows whether he pays the CHF 200 himself, how to find out how much Franchise is
left, and that the 10 % applies only to the amount above the Franchise.

**Prior knowledge.**

| Term | What Marc knows |
| --- | --- |
| Franchise | Knows it is CHF 300 a year. Does not follow how much is used. |
| Quote-part (Selbstbehalt) | Heard about "ten percent". Unsure what it applies to. |
| Annual cap | Does not know. |

**Pain points.** Does not have the figures at hand when he calls. A bot that refuses to
answer without every number frustrates him, so it must offer a general example.

**Expectations towards the bot.** A direct answer in French, a worked example, and a clear
statement of what depends on his own statement.

**Quote.** "I've hardly been to the doctor this year. Do I have to pay the 200 myself?"

## What the two personas cover, and what they do not

| Dimension | Covered by | Note |
| --- | --- | --- |
| Basel German | Lea | Test cases 1, 2 are also Basel |
| French | Marc | Test cases 3, 4 |
| Bern, Valais, Central Swiss German | the test audios only | Test cases 5-10. These speakers stay unnamed on purpose: the script uses one dialect, and the *variety* of dialects is tested with the audio set |
| Italian | not covered | The challenge asks for at least one dialect or multilingual feature. Swiss German plus French meets that. Italian is a stretch |
| Children, parents of children | not covered | Different Franchise and cap (CHF 350). The calculator is adult-only |
| Hospital stays, maternity, medicines at 40 % | not covered | Named in the answers as limits, not calculated |
