# Legal check of the repository (CSS-74)

Status 5 Dec 2026, 09:30. This is a risk assessment by the team, not legal advice.
Rating: **ok** (no action), **note** (minor, documented), **decide** (the team decides).

| Area | Finding | Rating |
| --- | --- | --- |
| Repo licence | `LICENSE` is Apache-2.0, unmodified text; `pyproject.toml` says the same. Matches the template (README: Hack Apertus projects are open source, T&C section 6). Apertus is Apache-2.0 too. | ok |
| Code dependencies | npm (437 packages, `package-lock.json`): MIT, ISC, BSD, Apache-2.0, 0BSD, BlueOak; MPL-2.0 (lightningcss, build tool only); CC-BY-4.0 (caniuse-lite data). Python (installed environment): MIT, BSD, Apache-2.0, PSF, ISC. No GPL or AGPL found. | ok |
| `num2words` | LGPL-2.1. Imported unmodified, not copied or bundled into our code. Allowed with Apache-2.0 code; listed in `NOTICE`. | note |
| `sox` (Python wrapper, via `qwen-tts`) | Wrapper only; the GPL SoX program is not installed in the Docker image. Not shipped by us. | ok |
| `ffmpeg` | Installed from Debian in the image, called as a separate process. No linking. | ok |
| Apertus | Apache-2.0 plus Acceptable Use Policy (no misuse; we give no medical or legal advice). Used only through the challenge gateway. | ok |
| Whisper fine-tune `gcoli/...-mit` | MIT, base Apache-2.0, trained on MIT corpora (FHNW/i4ds); the card asks to credit FHNW/i4ds (done in `NOTICE`). | ok |
| Qwen3-TTS, bge-m3 | Apache-2.0 and MIT. Weights are downloaded at build time, not stored in the repo. | ok |
| ElevenLabs (test audio only) | Used for invented sentences, never at runtime. The terms of the plan used (free plans require attribution and exclude commercial use) are not checked; the MP3 files in `data/synthetic_audio/` are in the public repo. See question 2. | decide |
| Claude / other dev assistants | Tools, not shipped code; listed in arc42 8.6 (some versions still TODO). 33 early commits carry the author "Claude"; rule in `AGENTS.md` came later. History is not rewritten. | note |
| Font Nunito Sans | SIL OFL 1.1, text included, no CDN. | ok |
| Swiss laws (fedlex) | Not protected by copyright (Art. 5 URG). | ok |
| BAG / ch.ch / priminfo texts | `admin.ch/rechtliches` says the rights stay with the federal authorities and that reproduction needs prior written consent. The knowledge base copies page text. Mitigation: only for a non-commercial prototype, each file has URL and date, answers show the source; quoting for explanation is common practice (Art. 25 URG). Residual risk: low to medium, higher for a later product. | decide |
| CSS pages | 8 curated files from css.ch (marketing removed). CSS is the challenge partner and the topic is its own information; no explicit written licence for the website text found. | decide |
| Scraper behaviour | `build_knowledge.py` reads `robots.txt` first and skips disallowed pages. | ok |
| Logos, images | The repo has no CSS logo, no image or icon files, only text links to `my.css.ch` and CSS phone numbers. Figma frames are not in the repo. | ok |
| Trademarks | "CSS" and "myCSS" appear only as names of the partner and its app; `NOTICE` says it is no official CSS product. | ok |
| Challenge data | Audio, bills, video come from the template provided by CSS for the hackathon; they are used for the demo. Voices are real speakers, shown only by initials. The 50 MB `explanation_video.mp4` is a template file. | note |
| Personal data | Synthetic data only. The AHV numbers in test cases are invented (`756.1234.5678.97` is the well-known example). Server stores no conversation (AD10). | ok |
| Secrets | `.env` is git-ignored and not tracked. Scan of all commits for key patterns and `.env`, `.pem`, `.key` files: only the placeholder `replace-with-team-key`. | ok |
| Commit e-mails | Two members' commits show student or private e-mail addresses (not secrets). | note |

## Open questions for the team

1. **BAG and CSS texts:** keep as is (recommended for the hackathon; source and date are in every file), or ask CSS (Rea Wenk, Lisa Weinzierl) for a short written OK before the jury?
2. **ElevenLabs:** which plan generated the test audio? If free: either mention "Audio: ElevenLabs" in the report, or remove `data/synthetic_audio/*.mp3` from the repo.
3. **Dev assistants:** each member adds the exact tool and version to arc42 8.6.
4. **Licence after the hackathon:** Apache-2.0 stays (matches Apertus and the template). If CSS wants a different one, decide with CSS.
