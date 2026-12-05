# Design standards (CSS-72)

One look for the widget `<css-voicebot>`, the chat history `<css-voicebot-history>` and the demo page. **Every UI change follows this file.**
It is the written summary of the Figma board, so nobody has to open Figma to follow it.

- Figma, standards board: <https://www.figma.com/design/jb4s369vYfRzSKUw7T4pWd> (variables, text styles, components; the small button, source row and pop-up were added for CSS-78, the "Einfacher erklären" states and badge for CSS-81, the switch and switch row for CSS-133)
- Figma, screens: <https://www.figma.com/design/UENbv5HfrsezBQmFrNfgmh> ("myCSS Voicebot – Mobile Board")
- Code: tokens are CSS custom properties in the `:host` block of `frontend/src/app/tokens.css` (shared by both elements)

The style leans on the public look of css.ch (navy text, warm white surfaces, pill buttons, light
headings). It is a concept in that style, not a copy of CSS screens, and uses public material only.

## Rules for people and agents

1. Use only the tokens below. No raw colours, no sizes outside the scales, no other font.
2. Build new UI from the existing components. If one is missing, add it to the Figma board and this
   file first, then build it.
3. Keep the screen skeleton and the answer order (section "UX rules").
4. Check the accessibility rules before you call a UI change done.
5. No CDN and no external font at runtime (hard rule 1): the font is bundled.

## Colours

Light mode only. Token name in Figma is `color/<name>`, in CSS `--vb-<name>`.

| Token | Value | Use | Contrast |
|---|---|---|---|
| `--vb-primary` | `#00327D` | Buttons, user bubble, active states | 12.0:1 on white |
| `--vb-primary-hover` | `#002660` | Hover and pressed of primary | |
| `--vb-primary-tint` | `#E6ECF4` | Selected chip, badges, bot avatar, result row | navy on it 10.1:1 |
| `--vb-on-primary` | `#FFFFFF` | Text and icons on primary | |
| `--vb-accent` | `#006BA8` | Links, source chips | 5.7:1 on white, 5.3:1 on background |
| `--vb-text` | `#00327D` | All body text and headings | 12.0:1 |
| `--vb-text-muted` | `#4D70A4` | Secondary text. Not on `surface-alt` | 5.0:1 on white, 4.7:1 on background |
| `--vb-background` | `#F7F7F4` | Page and chat background | |
| `--vb-surface` | `#FFFFFF` | Cards, bubbles, header, input | |
| `--vb-surface-alt` | `#F2F2ED` | Quiet areas, pressed list row | |
| `--vb-border` | `#E0E0D8` | Dividers, card outlines (decorative) | |
| `--vb-border-strong` | `#7D8FAD` | Input outline | 3.3:1 |
| `--vb-focus` | `#006BA8` | Focus ring | |
| `--vb-error` / `--vb-error-tint` | `#B3261E` / `#FBEAE8` | Errors, recording | 6.5:1 |
| `--vb-warning` / `--vb-warning-tint` | `#8A5A00` / `#FFF4E0` | "Not sure" card (no personal-data note under answers since CSS-187: the answer says it) | 5.9:1 |
| `--vb-success` / `--vb-success-tint` | `#1E7A3D` / `#E7F4EC` | Positive feedback | 5.4:1 |

Navy, the muted blue and the warm whites are read from the public css.ch pages. CSS shows no state
colours publicly, so error, warning and success are our own. The accent is a slightly darker version
of the css.ch link blue (`#0078BB`), because that one only reaches 4.4:1 on the background.

## Typography

**Nunito Sans** (SIL Open Font License 1.1), bundled as one variable woff2
(`frontend/src/assets/fonts/`, licence text next to it) and inlined into `main.js` by the build.
`frontend/src/app/font.ts` registers it once in the page. Fallback: `system-ui, sans-serif`.

css.ch uses Museo Sans (exljbris). Its licence forbids giving the files to third parties and embedding
them in software, so it cannot be in a public repo or in the widget bundle. Nunito Sans is the closest
free font (arc42 AD15).

Weights: 300 (headings), 400 (body), 600 (emphasis, buttons), 700 (result numbers). Nothing else.

| Style | Weight | Size / line height | Use |
|---|---|---|---|
| Display/28 | 300 | 28 / 36 | Large page titles (boards, landing) |
| Title/22 | 300 | 22 / 28 | Screen titles |
| Heading/17 | 600 | 17 / 24 | Header title, card titles |
| Body/15 | 400 | 15 / 22 | Default text, bubbles |
| Body Strong/15 | 600 | 15 / 22 | Emphasis, chips, list row titles |
| Body Small/13 | 400 | 13 / 18 | Hints, sub-lines |
| Caption/12 | 400 | 12 / 16 | Notes, meta. Smallest size allowed |
| Caption Strong/12 | 600 | 12 / 16 | Card labels, "Quellen" |
| Button/15 | 600 | 15 / 20 | Buttons |
| Number/15 | 700 | 15 / 22 | Result amounts, with `font-variant-numeric: tabular-nums` |

## Spacing, radii, shadows

| Scale | Tokens |
|---|---|
| Spacing (4 px base) | `--vb-space-4`, `-8`, `-12`, `-16`, `-24`, `-32` |
| Radius | `--vb-radius-sm` 8 (table rows, tags) · `-md` 12 (list rows, panels) · `-lg` 16 (cards, bubbles) · `-pill` 999 (buttons, chips, input) |
| Tap size | `--vb-size-tap` 44 px |
| Shadow | `--vb-shadow-card` `0 1px 4px` navy 8 % · `--vb-shadow-floating` `0 8px 24px` navy 16 % (mic, sheets) |

Screen padding 16, gap between chat rows 12, padding inside cards 16.

## Components

| Component | Spec | States |
|---|---|---|
| Button | Pill, 48 px high, Button/15. Primary filled (one per view), secondary outlined 1.5 px, link in accent with 44 px tap height | default, hover/pressed, disabled (50 % opacity) |
| Icon button | 44 × 44, 24 px icon (20 px in the composer), no background | default, pressed (primary-tint), disabled |
| Mic | 64 px round, primary, floating shadow. Small version 44 px in the composer | idle, recording (error red, stop action, label "Ich höre zu"), disabled |
| Quick reply | Pill, 44 px, 1.5 px primary outline, Body Strong | default, hover/selected (primary-tint), disabled |
| Source chip | 32 px high, border, accent text with external-link icon, 44 px tap area | link, plain (no URL, muted) |
| Language switch | Segmented pill, 36 × 32 segments | active segment filled primary |
| Input / composer | White bar. Text field: pill, 48 px, border-strong; it wraps long text and grows line by line (Body/15, 22 px lines) up to 5 lines (about 136 px), then scrolls inside; while it holds more than one line its radius drops to `--vb-radius-lg` and the buttons stay aligned to the bottom row (CSS-107). Enter sends, Shift+Enter adds a new line; then 44 px audio-file and PDF buttons; then mic (field empty without a selected PDF) or send (text typed or PDF selected). The PDF button uses the document outline. | empty, focus (focus colour, 2 px), filled, multi-line (grown), at max height (scrolls), PDF selected, disabled |
| Bubble | Radius 16, one 4 px corner towards the speaker. User: primary, right. Bot: white with border, left, 32 px avatar on primary-tint | user, bot, pending (dots + step text), streaming (CSS-96: bot look, the checked sentences so far in text colour, three primary dots after the last one; no action row or cards until the final answer replaces the text), checking again (CSS-98: pending with the step "Ich prüfe die Antwort nochmals …"), error (error-tint, error border and text), live transcript |
| Card | White, radius 16, border, padding 16, card shadow, Caption Strong label | calculation (result row on primary-tint, tabular numbers), factors (numbered), summary (primary-tint, primary border; CSS-163: fact list in Body Small, the small buttons «Kopieren» / «Drucken», «Kopiert» on primary-tint for 2 s, then the contact line in Body Strong with a muted Caption second line outside the opening hours; Figma «CSS-163 Handover-Zusammenfassung»), not sure (warning-tint, warning border, icon) |
| Split bar card (CSS-83) | Card under the calculation card when the answer has `chart.type = split`. Caption Strong label "So teilt sich die Rechnung auf · CHF n"; a 28 px stacked bar (radius 8, 2 px gaps): Franchise `primary`, Selbstbehalt `accent`, insurance `primary-tint` with a `border-strong` outline. Amounts (Number/12, 700) inside a segment only when it is at least 20 % wide; a legend row per part (12 px swatch, name, CHF amount) plus "Sie zahlen selbst" in bold under a divider, so colour is never the only cue. Bar is `aria-hidden`, the legend carries the text. Amounts only from the chart JSON, never computed in the widget | one to three segments (parts of CHF 0 have no segment but keep their legend row) |
| Split bar: Spitalbeitrag and sliders (CSS-87) | Figma 6a–6c (section «CSS-87 Spitalbeitrag + interaktiver Balken»). A hospital stay adds a fourth segment between Selbstbehalt and insurance: `warning-tint` with a 1 px `warning` outline, amount in `warning`; legend row «Spitalbeitrag n × CHF 15». Under the legend a note (Caption, `warning` on `warning-tint`, radius sm) with CHF 15 per day and the exceptions, or the reason when none is due (then the row shows CHF 0 «entfällt», no segment, no days slider). Below: the slider of the cost slider (CSS-85) for the bill amount («Rechnungsbetrag», step CHF 10) and, with a hospital stay, one for the chargeable days; hint Caption muted. «Sie zahlen selbst» is `aria-live`; each slider has an `aria-valuetext`. Only the bill and the days move, never the Franchise (G1) | no hospital stay, hospital stay, exempt; slider moved |
| List row | White, radius 12, border, min 56 px, title + optional sub-line, chevron | default, hover, pressed. Used for suggestions, handover options, later the chat list (CSS-66) |
| Attachment card | White, radius 12, border, padding 8, gap 8. A 44 px primary-tint icon tile holds a 20 px outline document or audio icon. Filename: Body Strong/15, single line with ellipsis; full name stays in the DOM. Type and size: Caption/12. The remove control has a 44 px tap area and a visible focus ring. | PDF selected above the composer (remove enabled), PDF sent and audio sent inside the user bubble (no remove). The sent card precedes the separate question or transcription. |
| Chat row (CSS-66) | A list row for one past chat: white, radius 12, border, min 64 px. Title Body Strong/15 on at most 2 lines, sub-line Caption/12 muted (date, or date · snippet on one line with the search word in Caption Strong). Trailing: chevron (opens the chat) or a 44 px delete button in error red | Trailing = Chevron, Trailing = Delete; hover (background), pressed (surface-alt) |
| Curve card (CSS-84) | Card under an explain answer about Franchise / Selbstbehalt (Figma 5h–5j). Caption Strong label «So viel zahlen Sie selbst im Jahr», then a tag (primary-tint, radius sm, Caption Strong primary): «Ihre Franchise: CHF …» or «Beispiel: Franchise CHF …». Inline SVG line chart, x = costs in the year, y = paid yourself: line 2.5 px primary, area primary-tint, axes border-strong, dashed cap line text-muted with «Maximum CHF … pro Jahr», white dots with primary ring at the two break points, 18 px primary badges 1–3 on the phases. Below: numbered phase rows (24 px primary-tint badge, Body Strong title, Caption muted text) and a Caption muted note. One Franchise only, never two curves (G1). The SVG has `role="img"` and an `aria-label` with the same facts | own Franchise, example (`beispiel`), child without Franchise (phase 1 left out) |
| Cost slider (CSS-85) | Inside the curve card, under the chart: result row (primary-tint, radius sm: «Sie zahlen selbst» Body Strong + amount Number/15 primary, sub-line Caption muted with Franchise + Selbstbehalt · Versicherung, `aria-live="polite"`), then label row (Caption Strong muted, value in text colour) and a native range input: 44 px tap height, 4 px track in border-strong, filled part primary, 24 px primary thumb with white ring, focus ring on the thumb, `aria-valuetext` with costs and amount. Hint Caption muted. Tap or drag on the chart sets the costs too; a 7 px primary marker with a line to the x axis shows the point, and the matching phase row gets primary-tint. Moves only the costs: never a Franchise control (G1) | default, dragging, focus |
| Year bar (CSS-87) | «How much can I pay at most?» (`chart.type = jahr`) and, without card chrome under a 1 px divider, inside the split card when the caller named earlier bills («Ihr Jahr bis zum Maximum»). Card like the curve card: Caption Strong label «So viel zahlen Sie höchstens im Jahr» and the curve tag («Ihre Franchise: CHF …» / «Beispiel: …»). A 28 px bar from 0 to the annual maximum in two zones with a 2 px gap: Franchise zone, then Selbstbehalt zone (none for a Franchise of 0). Paid before = `primary` (Franchise) / `accent` (Selbstbehalt), this bill = stripes of the same colour on `primary-tint`, still open = `primary-tint` with a `border-strong` outline. Marker «Sie stehen hier» (2 px `text` line, Caption Strong label) when the context bar says what was paid. Ticks (Caption muted): 0, the Franchise at the zone border, «Max. CHF …». Legend rows like the split bar (paid before, this bill, still open) and a bold total «Maximum im Jahr» with the sum as a sub-line; Caption muted note (calendar year, premium and Spitalbeitrag not included). Bar `aria-hidden`, the legend carries the text; in the split card the open row is `aria-live` (slider). Figma frames to follow (CSS-87 follow-up) | example, own Franchise, with marker, child (one zone), inside the split card |
| Age curves (CSS-87) | `chart.type = alter`, children vs. adults. The curve card with two lines on the same axes: adults solid 2.5 px `primary`, children up to 18 dashed (6 4) 2.5 px `accent`, each with a direct label at its flat part («Erwachsene · max. CHF 1’000», «Kinder · max. CHF 350») so colour is not the only cue. Tag «Beispiel: ordentliche Franchise». The cost slider of the curve card moves one marker on each line; the result box shows both amounts. Two legend rows with a line sample (solid / dashed). Only the ordinary Franchise of each age group, never the caller's own or a selectable one (G1). Figma frames to follow | default, slider moved |
| Maternity timeline (CSS-87) | `chart.type = mutterschaft`. Card with Caption Strong label «Schwangerschaft: wann Sie nichts selber zahlen» and three rows, each a Body Strong title, a Caption muted sub-line and a 20 px bar (radius sm, 2 px gaps): free = `success-tint` with a 1 px `success` outline and the label «frei», usual cost sharing = `surface-alt` with a `border-strong` outline and «Franchise + Selbstbehalt». Rows: check-ups and birth (always free), other treatments until 31.12.2026 (free from week 13), from 1.1.2027 (free from the first day), both until 8 weeks after birth. Tick row (Caption muted): Woche 1, Woche 13, Geburt, +8 Wochen, with dashed `border-strong` guides drawn through the bars and down to the labels only, never through the row texts. Legend with both swatches; Caption muted note on the treatment date and the Spitalbeitrag. Bars `aria-hidden`, the row texts carry the facts. Figma frames to follow | DE, FR/IT/EN |
| Search field (CSS-66) | Pill, 48 px, border-strong, 20 px search icon, Body/15, placeholder muted; a clear button (×) when filled | empty, focus / filled (focus colour, 2 px) |
| Small button (CSS-78, CSS-81) | Pill, 32 px visual with an invisible 44 px tap area, 1 px border, Caption Strong/12, 16 px icon, primary text. Sits in one row under a bot answer: "Anhören", "Quellen (n)" and, on real answers only, "Einfacher erklären" (light-bulb icon, CSS-81). The row wraps when it is too narrow | default, pressed (primary border), active: Listen = playing (primary fill, "Stopp"), Sources = pop-up open (primary-tint); Simpler: loading (spinner icon, `aria-busy`, not tappable), disabled (50 %, after one use); Listen: no voice (50 %, `aria-disabled`, still focusable, reason as tooltip and in the label: "Vorlesen auf Mundart noch nicht verfügbar") for an answer in Swiss German (CSS-180) |
| Badge "Einfacher erklärt" (CSS-81) | Pill on primary-tint, padding 4 / 8, 16 px light-bulb icon, Caption Strong/12 in primary. Sits above the bot bubble of a simpler re-explanation | |
| Source row (CSS-78) | One source in the sources pop-up. The whole row is the link: min 56 px, radius 12, 24 px number badge (primary-tint), title Body Strong/15 in accent, sub-line Caption/12 muted with the domain, 20 px external-link icon. Opens in a new tab | link, pressed (surface-alt), plain (no valid URL: text colour, no icon, not clickable) |
| Pop-up / modal (CSS-78) | Centered white card, 358 px wide (screen minus 16 px each side), max height screen minus 32 px, radius 16, border, `--vb-shadow-floating`, over a scrim of `--vb-text` at 40 %, drawn inside the widget (never the browser window), so it fits the widget frame. Header: title Heading/17 + 44 px close button (X), fixed. Body: only the list scrolls; the chat behind does not. `role="dialog"`, `aria-modal`, labelled by the title; the rest of the widget is `inert` while open | open; closes by X, a tap on the scrim and Escape; focus returns to the button that opened it |
| Switch and switch row (CSS-133) | Switch: 52 × 32 track (pill) with a 24 px knob, 44 px tap height. Off: track `surface-alt` with a 1.5 px `border-strong` outline, knob `border-strong` on the left. On: track `primary`, knob `on-primary` on the right (position, not only colour). Switch row: title Body Strong/15, sub-line Caption/12 muted, switch trailing; the whole row is one `role="switch"` button with `aria-checked`. Used small (34 × 22, 15 px knob) inside the "Mundart (experimentell)" chip in the chat view, next to the Franchise chip: chip like the Franchise chip on `surface-alt`, `primary-tint` when on; the whole chip is the `role="switch"` button, the on/off sub-line is its description (title and screen reader) | off, on, focus |
| Live transcript (CSS-171) | In the listening panel under «Ich höre zu» while recording (Figma «CSS-171 Live transcript while recording»): box with surface fill, 1 px dashed border, radius md, padding 12/16; Caption Strong/12 muted label «Vorläufig», then the latest words in Body/15 muted (at most about 140 characters, «…» in front when cut). Below the hint a Caption muted line «Stoppt nach einer Pause von selbst». Not announced by screen readers on every update (aria-live off); never sent | hidden (no text yet), showing |
| Confirm card (CSS-162) | Card in the bot column after a spoken question that speech to text flags with `needs_confirmation` (Figma 162a–c): Caption Strong label «Ich habe verstanden» (or «Habe ich Sie richtig verstanden?» when unsure), the transcript in Body/15 in «», the amounts as tags (primary-tint, radius sm, Caption Strong primary, each once), each led by its role word highlighted in primary with on-primary text (Franchise, Rechnung, or Betrag when unknown; CSS-186, Figma frame to follow), the question «Stimmt das?» in Body Strong/15, then two equal buttons: Korrigieren (secondary) and Ja (primary). Correcting: label «Frage korrigieren», a text field (Body/15, radius lg, border-strong, focus 2 px), a Caption muted hint and Abbrechen (secondary) + Senden (primary). Nothing is sent before a tap; the card turns into the answer | ask (amounts), ask (unsure), correcting |
| Consent banner | White sheet at the bottom, Heading/17, secondary + primary button | |
| Header | White, 56 px: back (44 px), title + subtitle, info button, language switch | |

## Icons

One own outline set: 24 px grid, stroke 1.75, round caps and joins, no fill, inline SVG with
`stroke="currentColor"`. 24 px in the header, 20 px in buttons and rows. Decorative icons get
`aria-hidden="true"`, icon-only buttons get an `aria-label`. No icon font, no icon CDN.
The PDF attachment uses the document outline with a folded corner and two short content lines;
the audio attachment uses the existing mic outline. Use the same document icon before and after
sending. Do not use a text glyph or a PDF-page preview as the icon.

## Accessibility rules

1. Text contrast at least 4.5:1 (WCAG AA); large text and UI outlines at least 3:1. Use the pairs from the colour table.
2. Every tap target at least 44 × 44 px. Small visuals get an invisible 44 px hit area.
3. Visible focus everywhere: 2 px `--vb-focus` ring, 2 px offset, via `:focus-visible`.
4. Colour is never the only signal: errors and warnings also have an icon and text.
5. Respect `prefers-reduced-motion`: no animation.
6. Text can grow to 200 %; no fixed heights on text containers.
7. `lang` set on the root; new answers announced with `aria-live="polite"`.

## UX rules

1. **Screen skeleton**, top to bottom: header, optional context bar (CSS-71), conversation (the only part
   that scrolls), composer (pinned). A new feature goes into one of these slots.
2. **Header:** back, title, info button (opens "So arbeitet der Assistent"), language switch. At most one more icon button.
3. **Answer order:** text bubble, then the action row (small buttons "Anhören" and "Quellen (n)"; the sources
   open in a pop-up, CSS-78), then cards (calculation, factors, summary, not sure), then
   next steps: one kind per answer, either list rows, at most 2 buttons (one primary) or at most 3 quick
   replies. A new answer type is a new card.
4. **Composer** always visible in the chat. Only the listening panel replaces it while recording.
5. **Voice first:** the start screen shows the large mic. After the first message the mic sits in the composer.
6. **Past chats (CSS-66)** live on the page that opens the assistant, not in the assistant: a card "Letzte Gespräche" with the
   3 newest chat rows and "Alle anzeigen". Unfolded, the card fills the screen under the start button: search field, rows grouped
   by Heute / Diese Woche / Älter (only this part scrolls), and a foot line with the device note and "Alle löschen" (second tap confirms).
7. **Einfacher erklären (CSS-81):** the simpler answer is a new bot message below the first one, marked with the badge
   "Einfacher erklärt"; the first answer stays. It has its own "Anhören" and "Quellen", never another "Einfacher erklären".
   The question is not repeated in the chat.
8. **Honest states:** pending, error and not sure each have their own component; facts never appear without sources: an answer with sources always shows the "Quellen" button.
9. **Pop-ups (CSS-78)** only for secondary content that belongs to one element (for example the sources of one answer).
   At most one at a time, always with a visible close button, scrim tap and Escape.
