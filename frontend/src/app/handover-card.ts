import { InjectionToken } from '@angular/core';

import { Handover } from './chat-backend';

/**
 * Summary card under a handover or contact offer (CSS-163, G9): copy, print and the contact line.
 * The facts come from the server (src/handover_summary.py); the widget only shows, copies or
 * prints them. Nothing is sent anywhere and nothing is stored.
 */

/** The clock of the contact line. Tests provide a fixed time. */
export const HANDOVER_CLOCK = new InjectionToken<() => Date>('HANDOVER_CLOCK', {
  providedIn: 'root',
  factory: () => () => new Date(),
});

const ZURICH = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/Zurich', weekday: 'short', hour: 'numeric', hourCycle: 'h23',
});

/** True Mon–Fri 8:00–17:59 in Switzerland (customer service hours), whatever the browser's time zone. */
export function serviceOpen(now: Date): boolean {
  const parts = ZURICH.formatToParts(now);
  const day = parts.find((p) => p.type === 'weekday')?.value ?? '';
  const hour = Number(parts.find((p) => p.type === 'hour')?.value ?? -1);
  return ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'].includes(day) && hour >= 8 && hour < 18;
}

/** The text that "Kopieren" puts on the clipboard: the summary sentence, then one line per fact. */
export function summaryText(h: Handover): string {
  return [h.summary, ...(h.facts ?? []).map((f) => `- ${f}`)].filter((l) => l.trim()).join('\n');
}

/** Copy to the clipboard; falls back to a hidden text field where the Clipboard API is missing or refused. */
export async function copyText(text: string, doc: Document = document): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // refused (no permission, not a secure page): try the fallback below
  }
  const area = doc.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  doc.body.appendChild(area);
  area.select();
  let ok = false;
  try {
    ok = doc.execCommand('copy');
  } catch {
    ok = false;
  }
  area.remove();
  return ok;
}

const PRINT_ATTR = 'data-css-voicebot-print';

/**
 * Print only the summary: a hidden block with the text in the page, and a print rule that hides
 * everything else while it is there. Plain text (textContent), no external resource. The --vb-* tokens
 * live on the widget's :host and do not reach this block: it uses the bundled font (font.ts registers it
 * in the page) and the page's text colour, no raw colour (design-standards rule 1).
 */
export function printSummary(title: string, text: string, note: string, doc: Document = document,
                             win: Window = window): void {
  doc.querySelectorAll(`[${PRINT_ATTR}]`).forEach((n) => n.remove());
  const style = doc.createElement('style');
  style.setAttribute(PRINT_ATTR, '');
  style.textContent =
    `[${PRINT_ATTR}].sheet { display: none; }` +
    `@media print { body > *:not([${PRINT_ATTR}]) { display: none !important; }` +
    ` [${PRINT_ATTR}].sheet { display: block; font: 12pt/1.5 'Nunito Sans', system-ui, sans-serif; white-space: pre-wrap; } }`;
  const sheet = doc.createElement('div');
  sheet.setAttribute(PRINT_ATTR, '');
  sheet.className = 'sheet';
  const h = doc.createElement('h1');
  h.textContent = title;
  h.style.fontSize = '14pt';
  const body = doc.createElement('p');
  body.textContent = text;
  const foot = doc.createElement('p');
  foot.textContent = note;
  sheet.append(h, body, foot);
  doc.head.appendChild(style);
  doc.body.appendChild(sheet);
  const cleanUp = () => {
    style.remove();
    sheet.remove();
  };
  win.addEventListener('afterprint', cleanUp, { once: true });
  win.print();
}
