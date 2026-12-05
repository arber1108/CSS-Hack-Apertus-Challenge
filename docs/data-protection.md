# Storing conversations under Swiss data protection law (CSS-18)

Status 5 Dec 2026. Research by the team, not legal advice. Before a product stores conversations,
CSS's own data protection officer must confirm it. Law texts: fedlex, as in force on this date
(sources at the end).

## Short answer

- **Today the prototype stores no conversation on the server** (arc42 AD10). Past chats and the
  "Accept" of the consent banner stay **only in the user's browser** (AD16, CSS-66, CSS-165). CSS
  never receives them, the user can delete them, and they expire. This fits the Data Protection Act
  (DSG) without further steps.
- **Server-side memory for a product is possible, but it is a bigger step.** Questions about costs
  can contain health data, which the DSG treats as sensitive. A health insurer that runs basic
  insurance (KVG) counts as a federal organ for that task, so it needs a legal basis or explicit
  consent, an impact assessment, Swiss hosting in practice, encryption, access logs, a short
  retention period and self-service access and deletion. The recommendation is below.

## What the law says

| Topic | Rule | Source |
| --- | --- | --- |
| Who the DSG treats CSS as | A person entrusted with a federal task is a federal organ. The EDÖB counts health insurers as federal organs for compulsory basic insurance, so the extra rules for federal organs apply. | DSG Art. 5 lit. i, Art. 33–42; EDÖB medical guide |
| Health data | Data on health are sensitive personal data. "What is my Franchise?" is not health data; "I had a knee MRI" is. | DSG Art. 5 lit. c Ziff. 2 |
| Legal basis | A federal organ needs a legal basis; for sensitive data, a law in the formal sense. KVG Art. 84 is the general basis for processing (health) data for KVG tasks. A general chat memory is not clearly one of them, so it would rest on the person's consent in the individual case, which the DSG allows as an exception. | DSG Art. 34 Abs. 2 lit. a, Abs. 4 lit. b; KVG Art. 84 |
| Principles | Lawful, proportionate, only for the stated purpose; delete or anonymise once the data are no longer needed. | DSG Art. 6 Abs. 1–4 |
| Consent | Only valid if informed and voluntary; for sensitive data it must be explicit. | DSG Art. 6 Abs. 6–7 |
| Privacy by default | The most privacy-friendly setting is the default: memory off until the user opts in. | DSG Art. 7 |
| Telling the user | Inform the user when data are collected (who, what, why, where). The FDPIC (EDÖB) adds for AI: users have a right to know that they talk to a machine and whether their input is used to improve it. | DSG Art. 19; EDÖB on AI |
| Storage on the user's device | Writing to a user's device (cookies and similar, which includes `localStorage`) needs information on purpose and a way to refuse. | FMG Art. 45c; EDÖB cookie guide |
| Security | Appropriate technical and organisational measures (access control, encryption, logs). A federal organ must log every automated processing of sensitive data (private companies only on a large scale); the logs are kept for at least one year, separate from the system. Insurers must take these measures under the KVG too. | DSG Art. 8; DSV Art. 1–4; KVG Art. 84b; EDÖB TOM guide |
| Impact assessment | Required when the processing is high risk, in particular extensive processing of sensitive data. | DSG Art. 22 |
| Records, regulations | A record of processing activities. Federal organs, and insurers explicitly, also write processing regulations, which go to the FDPIC and are public. | DSG Art. 12; DSV Art. 6; KVG Art. 84b |
| Breaches | Report a data security breach with high risk to the FDPIC as soon as possible. | DSG Art. 24 |
| Access and deletion | Anyone can ask what is stored about them; the answer comes within 30 days and is free (a share of at most CHF 300 only for disproportionate effort). They can ask for deletion. | DSG Art. 25 Abs. 6, Art. 41 Abs. 2 lit. a; DSV Art. 18–19 |
| Location | The DSG does not require storage in Switzerland: disclosure abroad is allowed to countries the Federal Council lists as adequate, otherwise with safeguards. The challenge rules (on-premise or sovereign Swiss cloud) and the social insurance duty of confidentiality make Swiss hosting the right choice anyway. | DSG Art. 16–17; ATSG Art. 33 |
| Supervision | The FOPH (BAG) supervises basic health insurers; FINMA supervises only supplementary insurance (supervision under the VAG, contracts under the VVG). FINMA rules do not apply to a basic-insurance assistant. | KVAG; BAG |

## What the prototype does today

| Data | Where | How long | Deleted by |
| --- | --- | --- | --- |
| Question, answer, history | Server memory for one request only (AD10) | The request | Nothing kept |
| Logs | `turn_log()` whitelist: route, checks, sources, latency; no text, no amounts (AD10) | Log rotation | Operator |
| Audio | Not stored; a file ffmpeg cannot read from a pipe is a temp file, deleted at once (AD10) | Seconds | Code |
| Past chats | Browser `localStorage`, `css-voicebot:chats:v1`, only after "Accept"; flagged personal data saved as a placeholder (AD16) | 20 chats, 30 days | User: delete one, delete all |
| Consent | Browser `localStorage`, `css-voicebot:consent:v1`: `{version, acceptedAt}`, nothing else (CSS-165) | 12 months, or new consent text | User: "Zustimmung widerrufen" (also deletes all chats) |
| Context bar | Browser memory only (AD14) | The page | Closing the page |
| Pipeline live view | In-memory, off unless `PIPELINE_TRACE=1` for a demo (AD25) | The demo | Restart |

Assessment: nothing personal reaches a CSS data store, so retention, location, encryption at rest
and access requests on the server do not arise. The banner informs, "Decline" writes nothing and
consent can be withdrawn, which matches FMG Art. 45c and privacy by default. Two gaps remain for a
product: the "Datenschutzerklärung" the banner names must exist, and on shared devices the chats lie
in plain text in the browser, so myCSS should set `save-chats="off"` there (AD16).

## What a product would need (recommendation)

1. **Keep the default:** no conversation on the server; memory in the browser as today.
2. **If CSS wants memory across devices** (logged-in myCSS users), build it like this:
   - **What:** a short summary of the topic and the non-personal context (Franchise, age group,
     amount paid this year). No raw transcript, no audio; personal data replaced by a placeholder
     before saving, as today.
   - **Basis:** explicit opt-in, separate from the terms of use, off by default, withdrawable at
     any time; CSS legal checks whether KVG Art. 84 also covers it.
   - **Voice channel:** the bot says at the start that it is a digital assistant and asks once
     ("Soll ich das Gespräch 30 Tage speichern? Ja oder Nein"). Only the consent event (text version,
     time) is stored, not the recording. Recording a call would need the consent of everyone in it
     and a notice beforehand (StGB Art. 179bis ff., EDÖB on telephone recording).
   - **Retention:** 30 days, then automatic deletion. A handover to a person moves the case into
     CSS's normal customer file, under its existing retention rules.
   - **Where:** CSS infrastructure in Switzerland (on-premise or sovereign Swiss cloud), the same
     place as Apertus.
   - **Security:** TLS in transit, encryption at rest, access only for the user and named roles,
     every access logged (DSV Art. 4 Abs. 2), keys managed by CSS.
   - **Rights:** view and delete in myCSS as self-service; other requests answered within 30 days.
   - **Logs:** keep the `turn_log()` whitelist; no transcript in app, proxy or gateway logs; the
     personal data check runs before any model call and before saving.
   - **Paperwork before launch:** impact assessment (Art. 22), record of processing (Art. 12),
     processing regulations (DSV Art. 6, KVG Art. 84b), breach process (Art. 24), privacy notice
     (Art. 19).

## Sources

- DSG, SR 235.1: <https://www.fedlex.admin.ch/eli/cc/2022/491/de>
- DSV, SR 235.11: <https://www.fedlex.admin.ch/eli/cc/2022/568/de>
- KVG, SR 832.10: <https://www.fedlex.admin.ch/eli/cc/1995/1328_1328_1328/de>
- ATSG, SR 830.1: <https://www.fedlex.admin.ch/eli/cc/2002/510/de>
- FMG, SR 784.10: <https://www.fedlex.admin.ch/eli/cc/1997/2187_2187_2187/de>
- KVAG, SR 832.12: <https://www.fedlex.admin.ch/eli/cc/2015/762/de>
- EDÖB, current data protection law applies directly to AI (9 Nov 2023, update 8 May 2025):
  <https://www.edoeb.admin.ch/de/09112023-geltendes-dsg-ist-auf-ki-anwendbar>
- EDÖB, guide on data processing in the medical field (insurers as federal organs):
  <https://www.edoeb.admin.ch/dam/de/sd-web/83-BtvM9d98r/leitfaden_fuer_diebearbeitungvonpersonendatenimmedizinischenbere_DE.pdf>
- EDÖB, guide on technical and organisational measures (TOM, Jan 2024):
  <https://www.edoeb.admin.ch/dam/de/sd-web/eVhrh8wY3QcR/leitfaden_tom.pdf>
- EDÖB, telephone monitoring and recording: <https://www.edoeb.admin.ch/de/uberwachung-am-arbeitsplatz-telefonueberwachung>
- BAG, circular 7.1 on data protection at health insurers (KVG Art. 84 to 84b):
  <https://www.bag.admin.ch/dam/de/sd-web/XAmW9rM3Smwp/ks-07-01-datenschutz-org-prozesse.pdf>
- EDÖB, guide on cookies and similar technologies, V1.1, 6 Oct 2025:
  <https://www.edoeb.admin.ch/dam/en/sd-web/brLL9rM3ny9d/Leitfaden%20des%20ED%C3%96B%20betreffend%20Datenbearbeitungen%20mittels%20Cookies%20und%20%C3%A4hnlichen%20Technologien%20V.%201.1%20vom%2006.10.2025_EN.pdf>
