import { TestBed } from '@angular/core/testing';

import { toAnswerReply } from './answer-backend';
import { BotReply, CHAT_BACKEND, ChatBackend } from './chat-backend';
import { CHAT_STORE, LocalChatStore } from './chat-store';
import { CONSENT_STORE, LocalConsentStore } from './consent-store';
import { HANDOVER_CLOCK, copyText, printSummary, serviceOpen, summaryText } from './handover-card';
import { MemoryStorage } from './memory-storage.testing';
import { Voicebot } from './voicebot';

// Fixed clocks in UTC; Zurich is UTC+1 in December.
const SATURDAY_21 = new Date('2026-12-05T20:00:00Z');
const TUESDAY_10 = new Date('2026-12-08T09:00:00Z');

const FACTS = ['Thema: Eigene Rechnung oder Leistungsentscheid', 'Franchise: CHF 2\'500, erwachsen',
  'Rechnung: CHF 1\'200', 'Aufteilung: selbst CHF 1\'200, Versicherung CHF 0'];
const REPLY: BotReply = {
  text: 'Das kann nur der Kundenservice prüfen.', route: 'handover',
  handover: { summary: 'Ich habe eine Frage zu meiner Rechnung.', contact: 'Kundenservice 0844 277 277', reason: 'own_bill', facts: FACTS },
};

class FakeBackend implements ChatBackend {
  reply: BotReply = REPLY;
  async send() {
    return this.reply;
  }
}

async function setup(now: Date, reply: BotReply = REPLY) {
  const backend = new FakeBackend();
  backend.reply = reply;
  TestBed.configureTestingModule({
    imports: [Voicebot],
    providers: [
      { provide: CHAT_BACKEND, useValue: backend },
      { provide: CHAT_STORE, useValue: new LocalChatStore(new MemoryStorage()) },
      // CSS-165: consent is remembered in localStorage; each test starts without it.
      { provide: CONSENT_STORE, useValue: new LocalConsentStore(new MemoryStorage()) },
      { provide: HANDOVER_CLOCK, useValue: () => now },
    ],
  });
  const fixture = TestBed.createComponent(Voicebot);
  fixture.componentRef.setInput('lang', 'de');
  await fixture.whenStable();
  const root = () => (fixture.nativeElement as HTMLElement).shadowRoot!;
  root().querySelector<HTMLButtonElement>('.accept-btn')!.click();
  await fixture.whenStable();
  root().querySelector<HTMLButtonElement>('.suggestion')!.click();
  await fixture.whenStable();
  return { fixture, root };
}

describe('handover summary card (CSS-163)', () => {
  afterEach(() => vi.restoreAllMocks());

  it('knows the customer service hours in Zurich time', () => {
    expect(serviceOpen(TUESDAY_10)).toBe(true);
    expect(serviceOpen(SATURDAY_21)).toBe(false);
    expect(serviceOpen(new Date('2026-12-08T17:00:00Z'))).toBe(false); // Tuesday 18:00 in Zurich
    expect(serviceOpen(new Date('2026-12-08T06:59:00Z'))).toBe(false); // Tuesday 07:59
    expect(serviceOpen(new Date('2026-07-07T06:00:00Z'))).toBe(true); // summer time: Tuesday 08:00
  });

  it('copies the summary and one line per fact', () => {
    expect(summaryText(REPLY.handover!)).toBe(
      'Ich habe eine Frage zu meiner Rechnung.\n- Thema: Eigene Rechnung oder Leistungsentscheid\n'
      + '- Franchise: CHF 2\'500, erwachsen\n- Rechnung: CHF 1\'200\n- Aufteilung: selbst CHF 1\'200, Versicherung CHF 0');
    expect(summaryText({ summary: 'Nur der Satz.', contact: 'c' })).toBe('Nur der Satz.');
  });

  it('maps the facts from the answer JSON and drops empty ones', () => {
    const reply = toAnswerReply({
      route: 'handover', answer_text: 'x',
      handover: { summary_for_caller: 's', contact: 'c', reason: 'own_bill', facts: ['Rechnung: CHF 1\'200', ' '] },
    });
    expect(reply.handover?.facts).toEqual(['Rechnung: CHF 1\'200']);
  });

  it('shows the facts and puts the text on the clipboard with a short confirmation', async () => {
    const write = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: write }, configurable: true });
    const { fixture, root } = await setup(TUESDAY_10);
    const card = root().querySelector('.summary')!;
    expect([...card.querySelectorAll('.summary-facts li')].map((li) => li.textContent?.trim())).toEqual(FACTS);
    card.querySelector<HTMLButtonElement>('.summary-copy')!.click();
    await fixture.whenStable();
    expect(write).toHaveBeenCalledWith(summaryText(REPLY.handover!));
    expect(card.querySelector('.summary-copy')!.textContent).toContain('Kopiert');
    // No personal data in what is copied: only the summary and the facts the server built.
    expect(write.mock.calls[0][0]).not.toMatch(/756\.|Muster/);
  });

  it('falls back to a hidden text field when the Clipboard API is missing', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
    const exec = vi.fn().mockReturnValue(true);
    Object.defineProperty(document, 'execCommand', { value: exec, configurable: true });
    expect(await copyText('Hallo')).toBe(true);
    expect(exec).toHaveBeenCalledWith('copy');
    expect(document.querySelector('textarea')).toBeNull();
  });

  it('prints only the summary', () => {
    const print = vi.spyOn(window, 'print').mockImplementation(() => {
      expect(document.querySelector('[data-css-voicebot-print].sheet')?.textContent).toContain('Rechnung: CHF 1\'200');
    });
    printSummary('Zusammenfassung', summaryText(REPLY.handover!), 'Ohne Namen.');
    expect(print).toHaveBeenCalledTimes(1);
    window.dispatchEvent(new Event('afterprint'));
    expect(document.querySelector('[data-css-voicebot-print]')).toBeNull();
  });

  it('Saturday 21:00: myCSS first, the phone number second', async () => {
    const { root } = await setup(SATURDAY_21);
    const contact = root().querySelector('.summary-contact')!.textContent!;
    expect(contact).toContain('Schreiben Sie es in myCSS');
    expect(root().querySelector('.summary-later')!.textContent).toContain('erreichbar Mo–Fr 8–18');
  });

  it('Tuesday 10:00: the phone number first', async () => {
    const { root } = await setup(TUESDAY_10);
    expect(root().querySelector('.summary-contact')!.textContent).toContain('Nennen Sie dies dem Kundenservice (0844 277 277');
    expect(root().querySelector('.summary-later')).toBeNull();
  });

  it('shows the card on a contact offer that is not a handover route (G15 upset)', async () => {
    const { root } = await setup(TUESDAY_10, {
      text: 'Das tut mir leid. …', route: 'explain',
      handover: { summary: 'Ich habe eine Frage zur Kostenbeteiligung.', contact: 'Kundenservice 0844 277 277', reason: 'upset' },
    });
    expect(root().querySelector('.summary .summary-copy')).not.toBeNull();
    expect(root().querySelector('.summary-facts')).toBeNull();
  });

  it('a medical referral keeps the 24/7 line and gets no summary card', async () => {
    const { root } = await setup(SATURDAY_21, { text: 'Rufen Sie an.', route: 'medical_referral' });
    expect(root().querySelector('.summary')).toBeNull();
    expect([...root().querySelectorAll('.option')].map((o) => o.getAttribute('href'))).toContain('tel:+41582777777');
  });
});
