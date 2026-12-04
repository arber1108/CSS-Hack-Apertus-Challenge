# 8. Cross-cutting Concepts

> The concerns that cut across the building blocks. Each subsection should say
> what the rule is and where it is enforced — a concept with no enforcement
> point is a wish.

## 8.1 Source grounding and citation

> How a passage becomes a citation the user can open, and what happens when
> retrieval returns nothing good enough. Tied to R4.

**TODO**

## 8.2 Uncertainty and scope boundaries

> How the system makes its own limits visible, and where R5–R8 are actually
> enforced — prompt, code, or both. "Answers must not imply unwarranted
> certainty" is an explicit challenge requirement, so note how that is checked.

**TODO**

## 8.3 Safety measures

> Refusal and redirection behaviour, what stops the prototype from presenting
> itself as an advisor, and how that was tested. Summarised in the technical
> report's safety description.

**TODO**

## 8.4 Data protection and privacy

> What happens to the audio and the transcript, how long anything is kept, and
> what is logged. OC1 and OC2 make this load-bearing: no real customer data, no
> personal health data. If anything leaves the machine, say what and to where.

**TODO**

## 8.5 Multilingualism and dialect

> Which languages and dialects are handled, at which stage (ASR, retrieval,
> generation), and where quality drops. The challenge asks for recognition
> quality across dialects to be considered and disclosed.

**TODO**

## 8.6 Models, datasets and licences

> The complete inventory, with version and role — this is rule 6 of the
> challenge and is graded. Keep it here and summarise in the report.

| Asset | Version | Role (dev / runtime) | Licence | Where it runs |
| --- | --- | --- | --- | --- |
| Apertus | v1.5 `8B` / `70B` | runtime, answer generation | **TODO** | CSCS / Keera endpoint |
| `gcoli/whisper-large-v3-swiss-german-mit` (fine-tune of `openai/whisper-large-v3`) | HF rev `c27284d` | runtime, speech to text (AD1) | MIT | `ct2/` copy via faster-whisper in the container (CPU int8 or CUDA float16) |
| `gcoli/whisper-large-v3-swiss-german-mit-mlx-q8` (8-bit MLX build of the same weights) | HF repo as of 2026-12-04 | dev and Mac demo runtime, speech to text; CSS-9 test | MIT | local, Apple Silicon via mlx-whisper |
| **TODO** | | | | |

## 8.7 Configuration

> The environment variables and config files, and what the system does when one
> is missing. `LLM_NAME`, `LLM_BASE_URL` and `LLM_API_KEY` are mandated by the
> template; list anything you add.

**TODO**

## 8.8 Error handling and degradation

> What the user sees when ASR fails, retrieval is empty, or the endpoint is
> unreachable. Degrading into a confident wrong answer is the failure mode to
> design against.

**TODO**

## 8.9 Testing and evaluation

> How the 10 provided test questions are run, and what is asserted for each —
> the expected behaviour is one of answer / clarify / refuse / refer. Record the
> numbers in the technical report and the method here.

**TODO**

---

[← 7. Deployment View](07-deployment-view.md) · [Overview](README.md) · [9. Architecture Decisions →](09-architecture-decisions.md)
