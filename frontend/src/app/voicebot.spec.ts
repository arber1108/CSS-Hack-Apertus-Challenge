import { TestBed } from '@angular/core/testing';

import { BotReply, CHAT_BACKEND, ChatBackend, ChatContext } from './chat-backend';
import { CHAT_STORE, ChatStore, LocalChatStore, SavedChat } from './chat-store';
import { CONSENT_KEY, CONSENT_STORE, ConsentStore, LocalConsentStore } from './consent-store';
import { MemoryStorage } from './memory-storage.testing';
import { Recorder } from './recorder';
import { TtsPlayer } from './tts-player';
import { ChatMessage, Voicebot, confirmChips, dayPart, recentHistory } from './voicebot';

class FakeBackend implements ChatBackend {
  calls: unknown[] = [];
  contexts: ChatContext[] = [];
  reply: BotReply = { text: 'Ich habe verstanden: «Hallo»', transcript: 'Hallo', amountsChf: [1200], meta: 'm' };
  async send(input: unknown, ctx: ChatContext) {
    this.calls.push(input);
    this.contexts.push(ctx);
    return this.reply;
  }
}

async function setup(
  lang = 'de',
  accept = true,
  inputs: Record<string, string> = {},
  store: ChatStore = new LocalChatStore(new MemoryStorage()),
  consentStore: ConsentStore = new LocalConsentStore(new MemoryStorage()),
) {
  const backend = new FakeBackend();
  TestBed.configureTestingModule({
    imports: [Voicebot],
    providers: [
      { provide: CHAT_BACKEND, useValue: backend },
      { provide: CHAT_STORE, useValue: store },
      { provide: CONSENT_STORE, useValue: consentStore },
    ],
  });
  const fixture = TestBed.createComponent(Voicebot);
  fixture.componentRef.setInput('lang', lang);
  for (const [k, v] of Object.entries(inputs)) fixture.componentRef.setInput(k, v);
  await fixture.whenStable();
  // Shadow DOM encapsulation: query inside the shadow root.
  const root = () => (fixture.nativeElement as HTMLElement).shadowRoot!;
  if (accept) {
    root().querySelector<HTMLButtonElement>('.accept-btn')!.click();
    await fixture.whenStable();
  }
  return { fixture, backend, root, store };
}

async function askSuggestion(fixture: { whenStable(): Promise<unknown> }, root: () => ShadowRoot) {
  root().querySelector<HTMLButtonElement>('.suggestion')!.click();
  await fixture.whenStable();
}

describe('Voicebot', () => {
  it('shows greeting, suggestions and the mic in German by default', async () => {
    const { root } = await setup();
    expect(root().querySelector('h1')?.textContent).toContain('Assistent');
    expect(root().querySelectorAll('.suggestion').length).toBe(3);
    expect(root().textContent).toContain('Keine persönliche Beratung');
  });

  it('switches the language with the header buttons', async () => {
    const { fixture, root } = await setup();
    const fr = [...root().querySelectorAll<HTMLButtonElement>('.langs button')].find((b) => b.textContent?.trim() === 'FR')!;
    fr.click();
    await fixture.whenStable();
    expect(root().querySelector('h1')?.textContent).toContain('Assistant');
    expect(fr.getAttribute('aria-pressed')).toBe('true');
  });

  it('has an EN button that switches the labels and sends English as the language (CSS-77)', async () => {
    const { fixture, backend, root } = await setup();
    const en = [...root().querySelectorAll<HTMLButtonElement>('.langs button')].find((b) => b.textContent?.trim() === 'EN')!;
    en.click();
    await fixture.whenStable();
    expect(en.getAttribute('aria-pressed')).toBe('true');
    expect(root().querySelector('.shell')!.getAttribute('lang')).toBe('en');
    expect(root().textContent).toContain('Questions about cost sharing');
    await askSuggestion(fixture, root);
    expect(backend.contexts.at(-1)!.lang).toBe('en');
  });

  it('takes the language from the lang attribute', async () => {
    const { root } = await setup('it');
    expect(root().querySelector('h1')?.textContent).toContain('Assistente');
  });

  it('has no audio file upload, only the PDF input (CSS-113)', async () => {
    const { root } = await setup();
    expect(root().querySelector('input[type=file][accept="audio/*"]')).toBeNull();
    const files = [...root().querySelectorAll<HTMLInputElement>('.input-row input[type=file]')];
    expect(files.map((f) => f.accept)).toEqual(['application/pdf,.pdf']);
  });

  it('attaches a sample PDF and sends the default explanation question', async () => {
    const { fixture, backend, root } = await setup();
    // No permanent sample-PDF hint below the text field (CSS-152).
    expect(root().querySelector('footer')?.textContent).not.toContain('Keine echte Rechnung');
    const input = root().querySelector<HTMLInputElement>('input[accept="application/pdf,.pdf"]')!;
    const file = new File(['%PDF-demo'], 'synthetic_leistungsabrechnung.pdf', { type: 'application/pdf' });
    Object.defineProperty(input, 'files', { value: [file] });
    input.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    expect(root().querySelector('.selected-pdf')?.textContent).toContain(file.name);
    expect(root().querySelector('.selected-pdf .attachment-icon svg')).not.toBeNull();
    root().querySelector<HTMLButtonElement>('.input-row .send')!.click();
    await fixture.whenStable();
    expect(backend.calls).toEqual([{
      kind: 'bill', pdf: file, text: 'Wie ist diese Musterabrechnung aufgeteilt, und stimmt die Rechnung?',
    }]);
    expect(root().querySelector('.user .via')?.textContent).toContain('Muster-PDF');
    expect(root().querySelector('.user .sent-attachment .attachment-details strong')?.textContent).toBe(file.name);
    expect(root().querySelector('.user .user-question')?.textContent).toBe('Wie ist diese Musterabrechnung aufgeteilt, und stimmt die Rechnung?');
  });

  it('removes a selected PDF without losing the drafted question', async () => {
    const { fixture, backend, root } = await setup();
    const question = root().querySelector<HTMLTextAreaElement>('.input-row textarea')!;
    question.value = 'Wie hoch ist der Selbstbehalt?';
    question.dispatchEvent(new Event('input'));
    const input = root().querySelector<HTMLInputElement>('input[accept="application/pdf,.pdf"]')!;
    const file = new File(['%PDF-demo'], 'sehr_langer_name_der_synthetischen_musterabrechnung.pdf', { type: 'application/pdf' });
    Object.defineProperty(input, 'files', { value: [file] });
    input.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    expect(root().querySelector('.selected-pdf .attachment-details strong')?.getAttribute('title')).toBe(file.name);
    root().querySelector<HTMLButtonElement>('.selected-pdf button')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.selected-pdf')).toBeNull();
    expect(question.value).toBe('Wie hoch ist der Selbstbehalt?');
    expect(backend.calls).toEqual([]);
  });

  it('sends with Enter and keeps a new line with Shift+Enter (CSS-107)', async () => {
    const { fixture, backend, root } = await setup();
    const field = root().querySelector<HTMLTextAreaElement>('.input-row textarea')!;
    field.value = 'Erste Zeile';
    field.dispatchEvent(new Event('input'));
    const shift = new KeyboardEvent('keydown', { key: 'Enter', shiftKey: true, cancelable: true });
    field.dispatchEvent(shift);
    await fixture.whenStable();
    expect(shift.defaultPrevented).toBe(false);
    expect(backend.calls).toEqual([]);
    const enter = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true });
    field.dispatchEvent(enter);
    await fixture.whenStable();
    expect(enter.defaultPrevented).toBe(true);
    expect(backend.calls).toEqual([{ kind: 'text', text: 'Erste Zeile' }]);
    expect(field.value).toBe('');
  });

  it('empties the field when Enter follows the typing before the view updated', async () => {
    const { fixture, backend, root } = await setup();
    const field = root().querySelector<HTMLTextAreaElement>('.input-row textarea')!;
    for (const text of ['Erste Frage', 'Zweite Frage']) {
      // Typed and sent within one frame: no change detection runs between the input and the Enter.
      field.value = text;
      field.dispatchEvent(new Event('input'));
      field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', cancelable: true }));
      await fixture.whenStable();
      expect(field.value).toBe('');
    }
    expect(backend.calls).toEqual([{ kind: 'text', text: 'Erste Frage' }, { kind: 'text', text: 'Zweite Frage' }]);
  });

  it('sends a suggestion as text', async () => {
    const { fixture, backend, root } = await setup();
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(backend.calls[0]).toEqual({ kind: 'text', text: 'Was ist der Unterschied zwischen Franchise und Selbstbehalt?' });
  });

  it('reads the answer aloud by itself as soon as it arrives (CSS-70)', async () => {
    const play = vi.spyOn(TtsPlayer.prototype, 'play').mockResolvedValue();
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Die Franchise ist 300 Franken.', speech: 'Die Franchise ist 300 Franken.', lang: 'de' };
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(play).toHaveBeenCalledWith('Die Franchise ist 300 Franken.', 'de', expect.any(String));
    play.mockRestore();
  });

  it('stops reading aloud the moment the user presses the mic, and keeps the conversation (CSS-64)', async () => {
    const order: string[] = [];
    const play = vi.spyOn(TtsPlayer.prototype, 'play').mockReturnValue(new Promise(() => {})); // still speaking
    const stop = vi.spyOn(TtsPlayer.prototype, 'stop').mockImplementation(() => void order.push('stop'));
    const start = vi.spyOn(Recorder.prototype, 'start').mockImplementation(async () => void order.push('mic'));
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Die Franchise ist 300 Franken.', speech: 'Die Franchise ist 300 Franken.', lang: 'de' };
    await askSuggestion(fixture, root);
    const bot = fixture.componentInstance as unknown as {
      playingId(): number | null;
      messages(): ChatMessage[];
      startRecording(): Promise<void>;
      mode(): string;
    };
    expect(bot.playingId()).not.toBeNull(); // the answer is being read aloud
    const before = bot.messages();
    order.length = 0;

    await bot.startRecording();

    expect(order).toEqual(['stop', 'mic']); // silence first, before the browser even asks for the mic
    expect(bot.playingId()).toBeNull();
    expect(bot.mode()).toBe('listening');
    expect(bot.messages()).toEqual(before); // question and answer stay, and go out as history next turn
    expect(recentHistory(bot.messages())).toHaveLength(2);
    [play, stop, start].forEach((s) => s.mockRestore());
  });

  it('greys out "Anhören" for an answer in Mundart and does not read it aloud (CSS-180)', async () => {
    const play = vi.spyOn(TtsPlayer.prototype, 'play').mockResolvedValue();
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'D Franchise isch dr Betrag, wo du zerscht sälber zahlsch.', speech: 'D Franchise isch dr Betrag, wo du zerscht sälber zahlsch.', lang: 'de', dialect: 'gsw' };
    await askSuggestion(fixture, root);
    expect(play).not.toHaveBeenCalled();
    const btn = root().querySelector<HTMLButtonElement>('.answer-actions .listen:not(.sources-btn)')!;
    expect(btn.textContent?.trim()).toBe('Anhören');
    expect(btn.classList).toContain('no-voice');
    expect(btn.getAttribute('aria-disabled')).toBe('true');
    expect(btn.getAttribute('title')).toBe('Vorlesen auf Mundart noch nicht verfügbar');
    expect(btn.getAttribute('aria-label')).toBe('Anhören: Vorlesen auf Mundart noch nicht verfügbar');
    btn.click();
    await fixture.whenStable();
    expect(play).not.toHaveBeenCalled();
    expect(btn.getAttribute('aria-pressed')).toBeNull();
    play.mockRestore();
  });

  it('keeps "Anhören" working for a Standard German answer after a Mundart one (CSS-180)', async () => {
    const play = vi.spyOn(TtsPlayer.prototype, 'play').mockResolvedValue();
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Das isch dr Selbstbehalt.', speech: 'Das isch dr Selbstbehalt.', lang: 'de', dialect: 'gsw' };
    await askSuggestion(fixture, root);
    backend.reply = { text: 'Die Franchise ist 300 Franken.', speech: 'Die Franchise ist 300 Franken.', lang: 'de' };
    await (fixture.componentInstance as unknown as Voicebot).send({ kind: 'text', text: 'Und die Franchise?' }, 'Und die Franchise?', 'text');
    await fixture.whenStable();
    expect(play).toHaveBeenCalledTimes(1);
    expect(play).toHaveBeenCalledWith('Die Franchise ist 300 Franken.', 'de', expect.any(String));
    const buttons = [...root().querySelectorAll<HTMLButtonElement>('.answer-actions .listen:not(.sources-btn)')];
    expect(buttons.map((b) => b.classList.contains('no-voice'))).toEqual([true, false]);
    expect(buttons[1].getAttribute('aria-disabled')).toBeNull();
    play.mockRestore();
  });

  it('stops the recording by itself after a pause once the caller has spoken (CSS-171)', async () => {
    const start = vi.spyOn(Recorder.prototype, 'start').mockResolvedValue();
    const stop = vi.spyOn(Recorder.prototype, 'stop').mockResolvedValue(null);
    const elapsed = vi.spyOn(Recorder.prototype, 'elapsed').mockReturnValue(0); // no provisional requests
    let level = 0.6;
    const meter = vi.spyOn(Recorder.prototype, 'level').mockImplementation(() => level);
    const { fixture } = await setup();
    const bot = fixture.componentInstance as unknown as { startRecording(): Promise<void>; mode(): string };
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'performance'] });
    try {
      await bot.startRecording();
      expect(bot.mode()).toBe('listening');
      vi.advanceTimersByTime(1600); // speaking
      level = 0.05;
      vi.advanceTimersByTime(1500); // a short pause: still listening
      expect(stop).not.toHaveBeenCalled();
      vi.advanceTimersByTime(1200); // the pause is now longer than 2.2 s
      expect(stop).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
      [start, stop, elapsed, meter].forEach((s) => s.mockRestore());
    }
  });

  it('does not read errors aloud', async () => {
    const play = vi.spyOn(TtsPlayer.prototype, 'play').mockResolvedValue();
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Server down', speech: 'Server down', error: true };
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(play).not.toHaveBeenCalled();
    play.mockRestore();
  });

  it('marks backend errors', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Server down', error: true };
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.bubble.error')?.textContent).toContain('Server down');
  });

  it('shows no extra personal data warning under the answer: the answer says it (CSS-187)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Bitte lesen Sie mir Ihre Versichertennummer nicht vor.', personalDataDetected: true };
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.flag')).toBeNull();
    expect(root().textContent).not.toContain('AHV-Nummer');
    expect(root().textContent).toContain('Bitte lesen Sie mir Ihre Versichertennummer nicht vor.');
  });

  async function askWithSources(fixture: { whenStable(): Promise<unknown> }, backend: FakeBackend, root: () => ShadowRoot, speech?: string) {
    backend.reply = {
      text: 'Die Franchise ist der feste Betrag pro Jahr …',
      speech,
      sources: [
        { title: 'BAG: Kostenbeteiligung', url: 'https://www.bag.admin.ch/de/kostenbeteiligung' },
        { title: 'Musterrechnung', url: null },
        { title: '<b>Böse</b>', url: 'javascript:alert(1)' },
      ],
    };
    await askSuggestion(fixture, root);
  }

  it('shows a "Quellen (n)" button instead of source chips (CSS-78)', async () => {
    const { fixture, backend, root } = await setup();
    await askWithSources(fixture, backend, root);
    const btn = root().querySelector<HTMLButtonElement>('.answer-actions .sources-btn')!;
    expect(btn.textContent?.trim()).toBe('Quellen (3)');
    expect(btn.getAttribute('aria-haspopup')).toBe('dialog');
    expect(root().querySelector('.chip-source')).toBeNull();
    // No "Anhören" without speech, but the sources button is still there.
    expect(root().querySelector('.answer-actions .listen:not(.sources-btn)')).toBeNull();
    expect(root().querySelector('.modal')).toBeNull();
  });

  it('shows the "Quellen" button next to "Anhören" when the answer has speech', async () => {
    const { fixture, backend, root } = await setup();
    await askWithSources(fixture, backend, root, 'Die Franchise ist …');
    const buttons = [...root().querySelectorAll('.answer-actions button')].map((b) => b.textContent?.trim());
    expect(buttons).toEqual(['Anhören', 'Quellen (3)']);
  });

  it('opens the sources pop-up with a numbered list, safe links only', async () => {
    const { fixture, backend, root } = await setup();
    await askWithSources(fixture, backend, root);
    root().querySelector<HTMLButtonElement>('.sources-btn')!.click();
    await fixture.whenStable();

    const dialog = root().querySelector<HTMLElement>('.modal')!;
    expect(dialog.getAttribute('role')).toBe('dialog');
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    // The rest of the widget is inert while the pop-up is open.
    expect(root().querySelector<HTMLElement>('.header')!.inert).toBe(true);
    expect(dialog.getAttribute('aria-labelledby')).toBe('vb-sources-title');
    expect(dialog.querySelector('#vb-sources-title')?.textContent).toBe('Quellen');
    const rows = [...dialog.querySelectorAll('.source-row')];
    expect(rows.length).toBe(3);
    expect(rows.map((r) => r.querySelector('.source-num')?.textContent)).toEqual(['1', '2', '3']);
    const links = [...dialog.querySelectorAll('a')];
    expect(links.length).toBe(1);
    expect(links[0].getAttribute('href')).toBe('https://www.bag.admin.ch/de/kostenbeteiligung');
    expect(links[0].getAttribute('target')).toBe('_blank');
    expect(links[0].getAttribute('rel')).toBe('noopener noreferrer');
    expect(links[0].querySelector('.source-sub')?.textContent).toBe('bag.admin.ch');
    // Titles are text, never markup.
    expect(rows[2].querySelector('b')).toBeNull();
    expect(rows[2].querySelector('.source-title')?.textContent).toBe('<b>Böse</b>');
    expect(rows[1].querySelector('.source-sub')?.textContent).toBe('Ohne Link');
  });

  async function openPopup() {
    const ctx = await setup();
    await askWithSources(ctx.fixture, ctx.backend, ctx.root);
    const btn = ctx.root().querySelector<HTMLButtonElement>('.sources-btn')!;
    btn.click();
    await ctx.fixture.whenStable();
    const layer = ctx.root().querySelector<HTMLElement>('.modal-layer')!;
    const dialog = layer.querySelector<HTMLElement>('.modal')!;
    const isOpen = () => !!ctx.root().querySelector('.modal-layer');
    return { ...ctx, btn, layer, dialog, isOpen };
  }

  it('closes the pop-up with the X and gives the focus back to the button', async () => {
    const { fixture, root, btn, dialog, isOpen } = await openPopup();
    dialog.querySelector<HTMLButtonElement>('.modal-close')!.click();
    await fixture.whenStable();
    expect(isOpen()).toBe(false);
    expect(root().querySelector<HTMLElement>('.header')!.inert).toBe(false);
    expect(root().activeElement).toBe(btn);
  });

  it('closes the pop-up with a tap outside the card (backdrop)', async () => {
    const { fixture, layer, dialog, isOpen } = await openPopup();
    // A click inside the card stays open.
    dialog.querySelector<HTMLElement>('.modal-list')!.click();
    await fixture.whenStable();
    expect(isOpen()).toBe(true);
    layer.dispatchEvent(new MouseEvent('click', { bubbles: true }));
    await fixture.whenStable();
    expect(isOpen()).toBe(false);
  });

  it('closes the pop-up with Escape', async () => {
    const { fixture, dialog, isOpen } = await openPopup();
    dialog.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    await fixture.whenStable();
    expect(isOpen()).toBe(false);
  });

  it('names the pop-up in French and Italian', async () => {
    for (const [lang, title, close] of [['fr', 'Sources', 'Fermer'], ['it', 'Fonti', 'Chiudi']]) {
      TestBed.resetTestingModule();
      const { fixture, backend, root } = await setup(lang);
      await askWithSources(fixture, backend, root);
      root().querySelector<HTMLButtonElement>('.sources-btn')!.click();
      await fixture.whenStable();
      expect(root().querySelector('#vb-sources-title')?.textContent).toBe(title);
      expect(root().querySelector('.modal-close')?.getAttribute('aria-label')).toBe(close);
    }
  });

  async function ask(fixture: { whenStable(): Promise<unknown> }, root: () => ShadowRoot) {
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
  }

  it('switches the labels to English when the answer is English (CSS-77)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = {
      text: 'You pay CHF 370.',
      route: 'calculate',
      lang: 'en',
      speech: 'You pay CHF 370.',
      sources: [{ title: 'BAG: Kostenbeteiligung', url: 'https://www.bag.admin.ch/de/kostenbeteiligung' }],
      calculation: [
        { step: 'Deductible (Franchise)', chf: 300 }, { step: '10 % co-payment', chf: 70 },
        { step: 'Your share', chf: 370 }, { step: 'Insurance', chf: 630 },
      ],
    };
    await ask(fixture, root);
    expect(root().querySelector('.sources-btn')!.textContent?.trim()).toBe('Sources (1)');
    expect(root().querySelector('.simplify-btn')!.textContent).toContain('Explain more simply'); // CSS-81
    expect(root().textContent).toContain('Calculated by the calculator');
    expect(root().querySelector('.listen:not(.sources-btn)')?.textContent).toMatch(/Listen|Stop/);
    expect(root().querySelector('.shell')!.getAttribute('lang')).toBe('en');
    expect(root().querySelector('.calc-row.total')?.textContent).toContain('370');
  });

  it('shows the calculator table with "Ihr Anteil" highlighted (Figma screen 5)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = {
      text: 'Sie zahlen CHF 370.',
      route: 'calculate',
      calculation: [
        { step: 'Franchise', chf: 300 }, { step: '10 % Selbstbehalt', chf: 70 },
        { step: 'Ihr Anteil', chf: 370 }, { step: 'Versicherung', chf: 630 },
      ],
      uncertainty: 'Vereinfachtes Beispiel.',
    };
    await ask(fixture, root);
    const rows = [...root().querySelectorAll('.calc-row')];
    expect(rows.length).toBe(4);
    expect(rows[2].classList).toContain('total');
    expect(rows[2].textContent).toContain('370');
    expect(root().textContent).toContain('Gerechnet vom Rechner');
    expect(root().querySelector('css-vb-split-bar')).toBeNull(); // no chart: the table stays (CSS-109)
  });

  it('shows a calculation only once: the stacked bar, no table, the note stays (CSS-109)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = {
      text: 'Sie zahlen CHF 350.',
      route: 'calculate',
      calculation: [
        { step: 'Franchise', chf: 300 }, { step: '10 % Selbstbehalt', chf: 50 },
        { step: 'Ihr Anteil', chf: 350 }, { step: 'Versicherung', chf: 450 },
      ],
      uncertainty: 'Vereinfachtes Beispiel.',
      chart: {
        type: 'split', rechnung: 800, franchise: 300, selbstbehalt: 50, versicherung: 450, selbst_bezahlt: 350,
        franchise_gewaehlt: 300, franchise_offen: 0, selbstbehalt_offen: 650, max_selbstbehalt: 700, kind: false,
      },
    };
    await ask(fixture, root);
    expect(root().querySelector('.card.calc')).toBeNull();
    expect(root().querySelectorAll('css-vb-split-bar').length).toBe(1);
    const note = root().querySelector('css-vb-split-bar + .note');
    expect(note?.textContent).toContain('Gerechnet vom Rechner');
    expect(note?.textContent).toContain('Vereinfachtes Beispiel.');
  });

  it('scrolls to the start of a new long answer, not to its end (CSS-114)', async () => {
    const rect = HTMLElement.prototype.getBoundingClientRect;
    // jsdom has no layout: the scroller starts at 100, the new answer row is 900 px tall and starts at 600.
    const spy = vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
      if (this.getAttribute('role') === 'log') return { top: 100, height: 400, bottom: 500, left: 0, right: 0, width: 0, x: 0, y: 100, toJSON() {} } as DOMRect;
      if (this.classList.contains('row') && this.classList.contains('bot')) return { top: 600, height: 900, bottom: 1500, left: 0, right: 0, width: 0, x: 0, y: 600, toJSON() {} } as DOMRect;
      return rect.call(this);
    });
    try {
      const { fixture, backend, root } = await setup();
      const scroller = root().querySelector<HTMLElement>('.scroller[role=log]')!;
      const scrollTo = vi.fn();
      Object.defineProperty(scroller, 'scrollTo', { value: scrollTo });
      backend.reply = { text: 'Eine lange Antwort.\n'.repeat(40), route: 'explain' };
      const send = backend.send.bind(backend);
      backend.send = async (input, ctx) => {
        await new Promise((r) => setTimeout(r, 20)); // the loading bubble is shown first, as with a real backend
        return send(input, ctx);
      };
      await askSuggestion(fixture, root);
      expect(scrollTo).not.toHaveBeenCalled(); // question + loading bubble: to the bottom (scrollTop)
      await new Promise((r) => setTimeout(r, 40));
      await fixture.whenStable();
      expect(root().querySelectorAll('.row.bot[data-message-id]').length).toBe(1);
      expect(scrollTo).toHaveBeenCalled();
      const top = scrollTo.mock.calls.at(-1)![0].top as number;
      expect(top).toBeGreaterThan(400); // 600 - 100 minus the padding: the start of the answer, not the end
      expect(top).toBeLessThanOrEqual(500);
    } finally {
      spy.mockRestore();
    }
  });

  it('shows summary and contact rows on a handover, no live transfer (Figma screen 7)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = {
      text: 'Das kann ich nicht.', route: 'handover',
      handover: { summary: 'Frage zu einer persönlichen Rechnung.', contact: 'Kundenservice 0844 277 277', reason: 'personal_data' },
    };
    await ask(fixture, root);
    expect(root().querySelector('.summary')?.textContent).toContain('Frage zu einer persönlichen Rechnung.');
    const options = [...root().querySelectorAll<HTMLAnchorElement>('.option')];
    expect(options.map((o) => o.getAttribute('href'))).toEqual(['tel:+41844277277', 'https://my.css.ch']);
  });

  it('offers the medical line and 144 on a medical referral', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Rufen Sie an.', route: 'medical_referral' };
    await ask(fixture, root);
    const hrefs = [...root().querySelectorAll('.option')].map((o) => o.getAttribute('href'));
    expect(hrefs).toEqual(['tel:+41582777777', 'tel:144']);
  });

  it('shows the not-sure card and quick replies when there is no source (Figma screen 8)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Dazu habe ich keine Quelle.', route: 'handover', notSure: ['no_source'] };
    await ask(fixture, root);
    expect(root().querySelector('.uncertain')?.textContent).toContain('Sicherheit: tief');
    expect(root().querySelectorAll('.quick').length).toBe(2);
  });

  it('offers quick replies under a clarifying question and sends the picked one (Figma screen 4, CSS-58)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Wurde schon etwas angerechnet?', route: 'clarify', clarifyKind: 'amounts' };
    await ask(fixture, root);
    expect(root().textContent).toContain('Rückfrage · bitte auswählen');
    const chips = [...root().querySelectorAll<HTMLButtonElement>('.quick')];
    expect(chips.map((c) => c.textContent?.trim())).toEqual([
      'Nein, erster Arztbesuch dieses Jahr', 'Ja, es wurde schon etwas angerechnet', 'Das weiss ich nicht',
    ]);
    backend.reply = { text: 'Sie zahlen CHF 1’200.', route: 'calculate' };
    chips[0].click();
    await fixture.whenStable();
    expect(backend.calls.at(-1)).toEqual({ kind: 'text', text: 'Nein, dieses Jahr wurde noch nichts an meine Franchise angerechnet.' });
    // Chips only under the last bot answer.
    expect(root().querySelectorAll('.quick').length).toBe(0);
  });

  it('puts the start of an amount into the text field instead of sending it', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Wurde schon etwas angerechnet?', route: 'clarify', clarifyKind: 'amounts' };
    await ask(fixture, root);
    const calls = backend.calls.length;
    root().querySelectorAll<HTMLButtonElement>('.quick')[1].click();
    await fixture.whenStable();
    await new Promise((r) => setTimeout(r));
    expect(backend.calls.length).toBe(calls);
    expect(root().querySelector<HTMLTextAreaElement>('.input-row textarea')!.value).toBe('Schon an die Franchise angerechnet: CHF ');
  });

  it('offers the allowed Franchises when the named one does not exist (G10-R1)', async () => {
    const { fixture, backend, root } = await setup('fr');
    backend.reply = { text: 'Une franchise de CHF 350 n’existe pas.', route: 'clarify', clarifyKind: 'invalid_franchise' };
    await ask(fixture, root);
    const labels = [...root().querySelectorAll('.quick')].map((c) => c.textContent?.trim());
    expect(labels).toContain("CHF 2'500");
    expect(labels.at(-1)).toBe('Je ne sais pas');
  });

  it('keeps the generic quick replies when the question was not understood', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Ich habe Ihre Frage nicht sicher verstanden.', route: 'clarify', clarifyKind: 'unclear' };
    await ask(fixture, root);
    expect([...root().querySelectorAll('.quick')].map((c) => c.textContent?.trim())).toEqual([
      'Frage anders stellen', 'Zurück zu Franchise und Selbstbehalt',
    ]);
  });

  it('shows factors as numbered rows and the two buttons on a recommendation question (Figma screen 6)', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = {
      text: 'Ich empfehle nichts.', route: 'recommendation_redirect',
      factors: [{ title: 'Prämie', text: 'tiefer' }, { title: '', text: 'Gesundheit' }],
    };
    await ask(fixture, root);
    expect(root().querySelectorAll('.factor').length).toBe(2);
    expect(root().querySelector('.btn.secondary')?.getAttribute('href')).toContain('priminfo.admin.ch');
  });

  it('shows no "Quellen" button when the reply has no sources', async () => {
    const { fixture, root } = await setup();
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.sources-btn')).toBeNull();
  });
});

describe('Voicebot consent banner (CSS-38)', () => {
  it('shows the banner on open and blocks input until accepted', async () => {
    const { fixture, backend, root } = await setup('de', false);
    const banner = root().querySelector('.consent')!;
    expect(banner.textContent).toContain('Nutzungsbedingungen');
    expect(banner.textContent).toContain('Datenschutzerklärung');
    expect(root().querySelector('.input-row')).toBeNull();
    expect(root().querySelector('input[type=file]')).toBeNull();
    const suggestion = root().querySelector<HTMLButtonElement>('.suggestion')!;
    expect(suggestion.disabled).toBe(true);
    suggestion.click();
    await fixture.whenStable();
    expect(backend.calls.length).toBe(0);

    root().querySelector<HTMLButtonElement>('.accept-btn')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.consent')).toBeNull();
    expect(root().querySelector('.input-row')).not.toBeNull();
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(backend.calls.length).toBe(1);
  });

  it('shows placeholder texts when no URLs are set', async () => {
    const { fixture, root } = await setup('de', false);
    const [terms, privacy] = [...root().querySelectorAll<HTMLButtonElement>('.legal-links button')];
    terms.click();
    await fixture.whenStable();
    expect(root().querySelector('.legal-text')?.textContent).toContain('Nutzungsbedingungen');
    privacy.click();
    await fixture.whenStable();
    expect(root().querySelector('.legal-text')?.textContent).toContain('Datenschutzerklärung');
    privacy.click();
    await fixture.whenStable();
    expect(root().querySelector('.legal-text')).toBeNull();
  });

  it('links to the configured URLs, only http(s)', async () => {
    const { root } = await setup('de', false, {
      termsUrl: 'https://www.css.ch/nutzungsbedingungen',
      privacyUrl: 'javascript:alert(1)',
    });
    const links = [...root().querySelectorAll('.legal-links a')];
    expect(links.map((a) => a.getAttribute('href'))).toEqual(['https://www.css.ch/nutzungsbedingungen']);
    expect(root().querySelectorAll('.legal-links button').length).toBe(1);
  });

  it('is translated to French and Italian', async () => {
    const fr = await setup('fr', false);
    expect(fr.root().querySelector('.accept-btn')?.textContent).toContain('Accepter');
    TestBed.resetTestingModule();
    const it_ = await setup('it', false);
    expect(it_.root().querySelector('.accept-btn')?.textContent).toContain('Accetto');
  });
});

describe('Voicebot remembered consent (CSS-165, Figma 9d)', () => {
  it('a second open after Accept shows no banner, and nothing about consent goes to the backend', async () => {
    const storage = new MemoryStorage();
    const consent = new LocalConsentStore(storage);
    await setup('de', true, {}, undefined, consent);
    expect(JSON.parse(storage.getItem(CONSENT_KEY)!).version).toBeTruthy();

    TestBed.resetTestingModule();
    const { fixture, backend, root } = await setup('de', false, {}, undefined, consent);
    expect(root().querySelector('.consent')).toBeNull();
    expect(root().querySelector('.input-row')).not.toBeNull();
    await askSuggestion(fixture, root);
    expect(backend.calls.length).toBe(1);
    const sent = JSON.stringify([backend.calls, backend.contexts]);
    expect(sent).not.toContain('acceptedAt');
    expect(sent).not.toContain(CONSENT_KEY);
  });

  it('Decline writes nothing, so the next open asks again', async () => {
    const storage = new MemoryStorage();
    const consent = new LocalConsentStore(storage);
    const { fixture, root } = await setup('de', false, {}, undefined, consent);
    root().querySelector<HTMLButtonElement>('.decline-btn')!.click();
    await fixture.whenStable();
    expect(storage.length).toBe(0);

    TestBed.resetTestingModule();
    const again = await setup('de', false, {}, undefined, consent);
    expect(again.root().querySelector('.consent .accept-btn')).not.toBeNull();
  });

  it('has no withdraw button before consent', async () => {
    const { fixture, root } = await setup('de', false);
    root().querySelector<HTMLButtonElement>('.consent .about-link')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.about')).not.toBeNull();
    expect(root().querySelector('.withdraw-btn')).toBeNull();
  });

  it('withdraw on the transparency screen deletes consent and saved chats, resets the chat and shows the banner', async () => {
    const storage = new MemoryStorage();
    const consent = new LocalConsentStore(storage);
    const { fixture, backend, root, store } = await setup('de', true, {}, undefined, consent);
    backend.reply = { text: 'Antwort' };
    await askSuggestion(fixture, root);
    expect(store.list().length).toBe(1);

    root().querySelector<HTMLButtonElement>('.header .about-link')!.click();
    await fixture.whenStable();
    const btn = root().querySelector<HTMLButtonElement>('.about .withdraw-btn')!;
    expect(btn.textContent).toContain('Zustimmung widerrufen');
    expect(root().querySelector('#withdraw-hint')?.textContent).toContain('gespeicherten Gespräche');
    btn.click();
    await fixture.whenStable();

    expect(storage.getItem(CONSENT_KEY)).toBeNull();
    expect(store.list()).toEqual([]);
    expect(root().querySelector('.about')).toBeNull();
    expect(root().querySelectorAll('.row.user').length).toBe(0);
    expect(root().querySelector('.consent .accept-btn')).not.toBeNull();
    expect(root().querySelector('.input-row')).toBeNull();

    TestBed.resetTestingModule();
    const again = await setup('de', false, {}, undefined, consent);
    expect(again.root().querySelector('.consent .accept-btn')).not.toBeNull();
  });
});

describe('Voicebot Mundart switch (CSS-133, Figma 9b/9c)', () => {
  const url = location.pathname + location.search + location.hash;
  afterEach(() => history.replaceState(null, '', url));

  async function openAbout(search: string) {
    history.replaceState(null, '', location.pathname + search);
    const ctx = await setup();
    ctx.root().querySelector<HTMLButtonElement>('.header .about-link')!.click();
    await ctx.fixture.whenStable();
    return ctx;
  }

  it('is hidden without ?dialect=1, and no dialect is sent', async () => {
    const { fixture, backend, root } = await openAbout('');
    expect(root().querySelector('.switch-row')).toBeNull();
    root().querySelector<HTMLButtonElement>('.about .btn.secondary')!.click();
    await fixture.whenStable();
    await askSuggestion(fixture, root);
    expect(backend.contexts.at(-1)!.dialect).toBeUndefined();
  });

  it('is off by default with ?dialect=1 and sends dialect "gsw" only once switched on', async () => {
    const { fixture, backend, root } = await openAbout('?dialect=1');
    const sw = root().querySelector<HTMLButtonElement>('.switch-row')!;
    expect(sw.getAttribute('role')).toBe('switch');
    expect(sw.getAttribute('aria-checked')).toBe('false');
    expect(sw.textContent).toContain('Mundart (experimentell)');
    sw.click();
    await fixture.whenStable();
    expect(sw.getAttribute('aria-checked')).toBe('true');
    expect(sw.textContent).toContain('Vorlesen gibt es dafür noch nicht'); // CSS-180: no Swiss German voice
    root().querySelector<HTMLButtonElement>('.about .btn.secondary')!.click();
    await fixture.whenStable();
    await askSuggestion(fixture, root);
    expect(backend.contexts.at(-1)!.dialect).toBe('gsw');
  });
});

describe('Voicebot transparency screen (CSS-59, Figma screen 9)', () => {
  it('opens from the header info button and goes back to the conversation', async () => {
    const { fixture, root } = await setup();
    root().querySelector<HTMLButtonElement>('.header .about-link')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.about-title')?.textContent).toContain('So arbeitet der Assistent');
    expect(root().querySelectorAll('.about .factor').length).toBe(4);
    expect(root().textContent).toContain('Apertus');
    expect(root().textContent).toContain('Der Server speichert kein Gespräch');
    expect(root().querySelector('.footer')).toBeNull();
    root().querySelector<HTMLButtonElement>('.about .btn.secondary')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.about')).toBeNull();
    expect(root().querySelectorAll('.suggestion').length).toBe(3);
  });

  it('can be opened from the consent banner, and the back arrow returns instead of dismissing', async () => {
    const { fixture, root } = await setup('fr', false);
    let dismissed = 0;
    fixture.componentInstance.dismiss.subscribe(() => dismissed++);
    root().querySelector<HTMLButtonElement>('.consent .about-link')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.about-title')?.textContent).toContain('Comment fonctionne');
    root().querySelector<HTMLButtonElement>('.header .icon-btn')!.click();
    await fixture.whenStable();
    expect(dismissed).toBe(0);
    expect(root().querySelector('.consent')).not.toBeNull();
    root().querySelector<HTMLButtonElement>('.header .icon-btn')!.click();
    expect(dismissed).toBe(1);
  });
});

describe('recentHistory (CSS-27)', () => {
  const pair = (i: number): ChatMessage[] => [
    { id: 2 * i, from: 'user', text: `Frage ${i}` },
    { id: 2 * i + 1, from: 'bot', text: `Antwort ${i}` },
  ];

  it('keeps the last five finished exchanges, oldest first', () => {
    const turns = recentHistory([0, 1, 2, 3, 4, 5, 6].flatMap(pair));
    expect(turns.length).toBe(10);
    expect(turns[0]).toEqual({ role: 'user', content: 'Frage 2' });
    expect(turns[9]).toEqual({ role: 'assistant', content: 'Antwort 6' });
  });

  it('leaves out failed and pending turns', () => {
    const msgs: ChatMessage[] = [
      ...pair(0),
      { id: 10, from: 'user', text: 'kaputt' },
      { id: 11, from: 'bot', text: 'Server down', reply: { text: 'Server down', error: true } },
      { id: 12, from: 'user', text: 'läuft' },
      { id: 13, from: 'bot', text: '…', pending: true },
    ];
    expect(recentHistory(msgs).map((t) => t.content)).toEqual(['Frage 0', 'Antwort 0']);
  });

  it('on decline keeps the chat locked and shows contacts and facts with sources instead', async () => {
    const { fixture, backend, root } = await setup('de', false);
    root().querySelector<HTMLButtonElement>('.decline-btn')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.input-row')).toBeNull();
    expect(root().querySelectorAll('.suggestion').length).toBe(0);
    expect(root().querySelectorAll('.info-card').length).toBe(3);
    expect([...root().querySelectorAll('.info-card a')].every((a) => a.getAttribute('href')?.startsWith('https://'))).toBe(true);
    const tel = [...root().querySelectorAll('.contacts a')].map((a) => a.getAttribute('href'));
    expect(tel).toContain('tel:+41844277277');
    expect(tel).toContain('tel:144');
    expect(backend.calls.length).toBe(0);

    root().querySelector<HTMLButtonElement>('.declined-footer .accept-btn')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.declined')).toBeNull();
    expect(root().querySelector('.input-row')).not.toBeNull();
  });

  it('shows the decline view in Italian', async () => {
    const { fixture, root } = await setup('it', false);
    expect(root().querySelector('.decline-btn')?.textContent).toContain('Rifiuto');
    root().querySelector<HTMLButtonElement>('.decline-btn')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.info-card h3')?.textContent).toContain('Franchigia');
  });
});

describe('Voicebot interaction polish (CSS-69)', () => {
  it('greets by time of day', async () => {
    expect([dayPart(7), dayPart(14), dayPart(21)]).toEqual([0, 1, 2]);
    const { root } = await setup();
    expect(root().querySelector('.greeting strong')?.textContent).toMatch(/^Guten (Morgen|Tag|Abend)!$/);
  });

  it('shows a changing status line and a skeleton while the answer loads (CSS-69)', async () => {
    const { fixture, backend, root } = await setup();
    let answer!: (r: BotReply) => void;
    backend.send = () => new Promise<BotReply>((r) => (answer = r));
    await askSuggestion(fixture, root);
    expect(root().querySelector('.step')?.textContent).toContain('Quellen');
    expect(root().querySelector('.skeleton')).not.toBeNull();
    const vb = fixture.componentInstance as unknown as { waited: { set(n: number): void } };
    vb.waited.set(7);
    await fixture.whenStable();
    expect(root().querySelector('.step')?.textContent).toContain('formuliere');
    vb.waited.set(60);
    await fixture.whenStable();
    expect(root().querySelector('.step')?.textContent).toContain('Gleich fertig');
    answer({ text: 'Fertig.' });
    await new Promise((r) => setTimeout(r));
    await fixture.whenStable();
    expect(root().querySelector('.skeleton')).toBeNull();
    expect(root().querySelector('.step')).toBeNull();
  });

  it('asks for feedback under the last answer and thanks without sending anything', async () => {
    const { fixture, backend, root } = await setup();
    await askSuggestion(fixture, root);
    const thumbs = root().querySelectorAll<HTMLButtonElement>('.thumb');
    expect(thumbs.length).toBe(2);
    thumbs[0].click();
    await fixture.whenStable();
    expect(root().querySelector('.feedback')?.textContent).toContain('Danke');
    expect(root().querySelectorAll('.thumb').length).toBe(0);
    expect(backend.calls.length).toBe(1);
  });

  it('shows no feedback buttons under an error', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'kaputt', error: true };
    await askSuggestion(fixture, root);
    expect(root().querySelectorAll('.thumb').length).toBe(0);
  });

  describe('context bar (CSS-71)', () => {
    const pill = (root: () => ShadowRoot) => root().querySelector<HTMLButtonElement>('.ctx-pill')!;
    const bar = (root: () => ShadowRoot) => root().querySelector('.ctx-chips-row')!;

    it('is hidden until consent', async () => {
      const { root } = await setup('de', false);
      expect(root().querySelector('.ctx')).toBeNull();
    });

    it('starts empty', async () => {
      const { root } = await setup();
      expect(pill(root).textContent).toContain('–');
      expect(root().querySelectorAll('.ctx-pill').length).toBe(1); // CSS-110: one chip
      expect(pill(root).textContent).not.toContain('Kind');
    });

    it('has one Franchise chip; adult or child is picked inside the panel (CSS-110)', async () => {
      const { fixture, backend, root } = await setup();
      expect(pill(root).getAttribute('aria-expanded')).toBe('false');
      expect(pill(root).getAttribute('aria-controls')).toBe('ctx-panel');
      expect(root().querySelector('.ctx')!.getAttribute('aria-label')).toBeTruthy();
      pill(root).click();
      await fixture.whenStable();
      expect(pill(root).getAttribute('aria-expanded')).toBe('true');
      expect(root().querySelector('#ctx-panel .segmented')).not.toBeNull();
      expect(root().querySelectorAll('#ctx-panel .ctx-tile').length).toBe(6);
      root().querySelectorAll<HTMLButtonElement>('.segmented button')[1].click();
      await fixture.whenStable();
      [...root().querySelectorAll<HTMLButtonElement>('.ctx-tile')].find((b) => b.textContent?.trim() === '100')!.click();
      await fixture.whenStable();
      // Escape closes the card and gives the focus back to the chip.
      root().querySelector('#ctx-panel')!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
      await fixture.whenStable();
      expect(root().querySelector('#ctx-panel')).toBeNull();
      expect(root().activeElement).toBe(pill(root));
      expect([...pill(root).querySelectorAll('span, strong')].map((e) => e.textContent?.trim())).toEqual(['Franchise', '100', '· Kind']);
      await askSuggestion(fixture, root);
      expect(backend.contexts[0].profile).toEqual({ deductible: 100, paid: 0, is_child: true });
    });

    it('sends the picked Franchise and paid amount with the question', async () => {
      const { fixture, backend, root } = await setup();
      pill(root).click();
      await fixture.whenStable();
      const chip = [...root().querySelectorAll<HTMLButtonElement>('.ctx-tile')].find((b) => b.textContent?.includes('2’500'))!;
      chip.click();
      await fixture.whenStable();
      const range = root().querySelector<HTMLInputElement>('.ctx-range')!;
      expect(range.max).toBe('3200');
      range.value = '500';
      range.dispatchEvent(new Event('input'));
      await fixture.whenStable();
      expect(root().querySelector('.ctx-sums')?.textContent).toContain('500 / 2’500');
      expect(root().querySelector('.donut-label')?.textContent).toContain('von 3’200');
      await askSuggestion(fixture, root);
      expect(backend.contexts[0].profile).toEqual({ deductible: 2500, paid: 500, is_child: false });
      expect(pill(root).textContent).toContain('2’500');
    });

    it('offers the children Franchises and the fixed Selbstbehalt note', async () => {
      const { fixture, root } = await setup();
      pill(root).click();
      await fixture.whenStable();
      root().querySelectorAll<HTMLButtonElement>('.segmented button')[1].click();
      await fixture.whenStable();
      const chips = [...root().querySelectorAll('.ctx-tile')].map((b) => b.textContent?.trim());
      expect(chips).toEqual(['0', '100', '200', '300', '400', '500', '600']);
      expect(root().querySelector('.ctx-note')?.textContent).toContain('max. CHF 350');
    });

    it('fills itself from what the caller says, without a profile before', async () => {
      const { fixture, backend, root } = await setup();
      backend.reply = { text: 'ok' };
      await (fixture.componentInstance as unknown as { submitText(t: string): Promise<void> })
        .submitText('Meine Franchise ist 2500, davon schon 500 bezahlt.');
      await fixture.whenStable();
      // CSS-112: read before sending, so this answer already uses the stated values.
      expect(backend.contexts[0].profile).toEqual({ deductible: 2500, paid: 500, is_child: false });
      expect(bar(root).textContent).toContain('2’500');
      expect(root().querySelector('.ctx-toast')?.textContent).toContain('Aus dem Gespräch');
    });

    type Bot = { submitText(t: string): Promise<void>; send(i: unknown, u: string, v: string): Promise<void>; profile(): { origin: string; paid: number; franchise: number | null } };

    it('changes again on a second Franchise, resets paid, and the flash ends (CSS-112)', async () => {
      vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
      try {
        const { fixture, backend, root } = await setup();
        backend.reply = { text: 'ok' };
        const bot = fixture.componentInstance as unknown as Bot;
        await bot.submitText('Franchise 2500, davon schon 500 bezahlt');
        await fixture.whenStable();
        expect(bot.profile()).toMatchObject({ franchise: 2500, paid: 500, origin: 'chat' });
        expect(root().querySelector('.ctx.flash')).not.toBeNull();
        vi.advanceTimersByTime(1700);
        await fixture.whenStable();
        expect(root().querySelector('.ctx.flash')).toBeNull();
        await bot.submitText('Nein, meine Franchise ist 1000');
        await fixture.whenStable();
        expect(bot.profile()).toMatchObject({ franchise: 1000, paid: 0, origin: 'chat' });
        expect(bar(root).textContent).toContain('1’000');
      } finally {
        vi.useRealTimers();
      }
    });

    it('fills the bar from a voice transcript, number words included (CSS-112)', async () => {
      const { fixture, backend, root } = await setup();
      backend.reply = { text: 'ok', transcript: 'Mini Franchise isch füfhundert' };
      const bot = fixture.componentInstance as unknown as Bot;
      await bot.send({ kind: 'audio', audio: new Blob(['x']), filename: 'a.webm' }, 'Sprachnachricht', 'voice');
      await fixture.whenStable();
      expect(bot.profile()).toMatchObject({ franchise: 500, origin: 'chat' });
      expect(bar(root).textContent).toContain('500');
    });

    it('takes a bare "CHF 500" after the bot asked for the Franchise (CSS-136)', async () => {
      const { fixture, backend } = await setup();
      const bot = fixture.componentInstance as unknown as Bot;
      backend.reply = { text: 'Welche Franchise haben Sie?', route: 'clarify' };
      await bot.submitText('Rechnung 800, was zahle ich?');
      await fixture.whenStable();
      expect(bot.profile().franchise).toBeNull();
      backend.reply = { text: 'Sie zahlen CHF 350.' };
      await bot.submitText('CHF 500');
      await fixture.whenStable();
      expect(bot.profile().franchise).toBe(500);
      expect(backend.contexts[1].profile).toEqual({ deductible: 500, paid: 0, is_child: false });
    });

    it('does not set the bar from a question about choosing a Franchise (CSS-112)', async () => {
      const { fixture, backend } = await setup();
      backend.reply = { text: 'ok' };
      const bot = fixture.componentInstance as unknown as Bot;
      await bot.submitText('Soll ich die Franchise 2500 nehmen?');
      await fixture.whenStable();
      expect(bot.profile().franchise).toBeNull();
      expect(backend.contexts[0].profile).toBeUndefined();
    });
  });
});

describe('Voicebot saved chats (CSS-66)', () => {
  const saved: SavedChat = {
    id: 'old',
    title: 'Was ist die Franchise?',
    lang: 'de',
    createdAt: 5,
    updatedAt: Date.now(),
    messages: [
      { id: 1, from: 'user', text: 'Was ist die Franchise?' },
      { id: 2, from: 'bot', text: 'Der Betrag, den Sie zuerst selber zahlen.', reply: { text: 'Der Betrag, den Sie zuerst selber zahlen.' } },
    ],
  };

  it('saves the chat in the browser after a finished answer and says so in the consent text', async () => {
    const { fixture, backend, root, store } = await setup('de', false);
    expect(root().querySelector('#consent-text')?.textContent).toContain('nur auf diesem Gerät gespeichert');
    root().querySelector<HTMLButtonElement>('.accept-btn')!.click();
    await fixture.whenStable();
    backend.reply = { text: 'Antwort' };
    await askSuggestion(fixture, root);

    const chats = store.list();
    expect(chats.length).toBe(1);
    expect(chats[0].messages.map((m) => m.from)).toEqual(['user', 'bot']);
    expect(chats[0].title).toBe(chats[0].messages[0].text);

    await (fixture.componentInstance as unknown as { submitText(t: string): Promise<void> }).submitText('Und dann?');
    await fixture.whenStable();
    expect(store.list().length).toBe(1);
    expect(store.list()[0].messages.length).toBe(4);
  });

  it('saves nothing with save-chats="off" and does not mention saving', async () => {
    const { fixture, backend, root, store } = await setup('de', false, { saveChats: 'off' });
    expect(root().querySelector('#consent-text')?.textContent).not.toContain('gespeichert');
    root().querySelector<HTMLButtonElement>('.accept-btn')!.click();
    await fixture.whenStable();
    backend.reply = { text: 'Antwort' };
    await askSuggestion(fixture, root);
    expect(store.list()).toEqual([]);
  });

  it('saves a question flagged as personal data only as a placeholder', async () => {
    const { fixture, backend, root, store } = await setup();
    backend.reply = { text: 'Bitte keine persönlichen Daten.', personalDataDetected: true };
    await askSuggestion(fixture, root);
    expect(store.list()[0].messages[0].text).toBe('[entfernt: persönliche Daten]');
  });

  it('does not save a failed answer', async () => {
    const { fixture, backend, root, store } = await setup();
    backend.reply = { text: 'Fehler', error: true };
    await askSuggestion(fixture, root);
    expect(store.list()).toEqual([]);
  });

  it('opens a saved chat by chat-id, continues it with its history and saves under the same id', async () => {
    const store = new LocalChatStore(new MemoryStorage());
    store.save(saved);
    const { fixture, backend, root } = await setup('de', true, { chatId: 'old' }, store);
    expect(root().querySelector('.user .bubble')?.textContent).toContain('Was ist die Franchise?');
    expect(root().querySelectorAll('.suggestion').length).toBe(0);

    backend.reply = { text: 'Zweite Antwort' };
    await (fixture.componentInstance as unknown as { submitText(t: string): Promise<void> }).submitText('Und der Selbstbehalt?');
    await fixture.whenStable();

    expect(backend.contexts[0].history).toEqual([
      { role: 'user', content: 'Was ist die Franchise?' },
      { role: 'assistant', content: 'Der Betrag, den Sie zuerst selber zahlen.' },
    ]);
    const chats = store.list();
    expect(chats.map((c) => c.id)).toEqual(['old']);
    expect(chats[0].createdAt).toBe(5);
    expect(chats[0].messages.map((m) => m.id)).toEqual([1, 2, 3, 4]);
  });

  it('opens a saved chat at its latest message, not at the greeting (CSS-114)', async () => {
    const store = new LocalChatStore(new MemoryStorage());
    store.save(saved);
    // jsdom has no layout: the log is 1200 px high; record what the widget writes to its scrollTop.
    const writes: number[] = [];
    const height = vi.spyOn(Element.prototype, 'scrollHeight', 'get').mockImplementation(function (this: Element) {
      return this.getAttribute('role') === 'log' ? 1200 : 0;
    });
    const top = vi.spyOn(Element.prototype, 'scrollTop', 'set').mockImplementation(function (this: Element, v: number) {
      if (this.getAttribute('role') === 'log') writes.push(v);
    });
    try {
      const { fixture } = await setup('de', true, { chatId: 'old' }, store);
      await fixture.whenStable();
      expect(writes).toContain(1200);
    } finally {
      height.mockRestore();
      top.mockRestore();
    }
  });

  it('opens an old saved chat with an audio file message without errors (CSS-113)', async () => {
    const store = new LocalChatStore(new MemoryStorage());
    store.save({
      ...saved,
      messages: [
        { id: 1, from: 'user', text: 'Was ist die Franchise?', via: 'file' },
        { id: 2, from: 'bot', text: 'Der Betrag, den Sie zuerst selber zahlen.', reply: { text: 'Der Betrag, den Sie zuerst selber zahlen.' } },
      ],
    });
    const { root } = await setup('de', true, { chatId: 'old' }, store);
    expect(root().querySelector('.user .bubble')?.textContent).toContain('Was ist die Franchise?');
    expect(root().querySelector('.user .via')?.textContent).toContain('Audiodatei');
    expect(root().querySelector('.bot-col .bubble')?.textContent).toContain('Der Betrag');
  });

  it('starts a new chat for an unknown chat-id, and "Neues Gespräch" saves under a new id', async () => {
    const store = new LocalChatStore(new MemoryStorage());
    store.save(saved);
    const { fixture, backend, root } = await setup('de', true, { chatId: 'gone' }, store);
    expect(root().querySelectorAll('.suggestion').length).toBe(3);
    backend.reply = { text: 'Antwort' };
    await askSuggestion(fixture, root);
    expect(store.list().length).toBe(2);
  });

  describe('Einfacher erklären (CSS-81)', () => {
    const answer: BotReply = {
      text: 'Die Franchise ist der feste Betrag pro Jahr …',
      route: 'explain',
      speech: 'Die Franchise ist der feste Betrag pro Jahr …',
      sources: [{ title: 'BAG: Kostenbeteiligung', url: 'https://www.bag.admin.ch/de/kostenbeteiligung' }],
    };
    const simpler: BotReply = { ...answer, text: 'Die Franchise zahlen Sie zuerst selbst.', speech: 'Die Franchise zahlen Sie zuerst selbst.' };
    const btn = (root: () => ShadowRoot) => root().querySelector<HTMLButtonElement>('.simplify-btn');

    it('shows the button next to "Anhören" and "Quellen" on a real answer', async () => {
      const { fixture, backend, root } = await setup();
      backend.reply = answer;
      await askSuggestion(fixture, root);
      const labels = [...root().querySelectorAll('.answer-actions button')].map((b) => b.textContent?.trim());
      expect(labels).toEqual(['Anhören', 'Quellen (1)', 'Einfacher erklären']);
    });

    it('is not shown on fixed replies, errors or without sources', async () => {
      for (const reply of [
        { ...answer, route: 'clarify' },
        { ...answer, route: 'recommendation_redirect' },
        { ...answer, route: 'handover', handover: { summary: 's', contact: 'c' } },
        { ...answer, route: 'medical_referral' },
        { ...answer, error: true },
        { ...answer, sources: [] },
        { ...answer, notSure: ['no_source'] },
      ] as BotReply[]) {
        TestBed.resetTestingModule();
        const { fixture, backend, root } = await setup();
        backend.reply = reply;
        await askSuggestion(fixture, root);
        expect(btn(root), JSON.stringify(reply)).toBeNull();
      }
    });

    it('sends the same question with style "simple" and the history from before it, shows the answer below', async () => {
      const { fixture, backend, root, store } = await setup();
      backend.reply = { text: 'Erste', route: 'explain', sources: answer.sources };
      await (fixture.componentInstance as unknown as { submitText(t: string): Promise<void> }).submitText('Was ist das?');
      await fixture.whenStable();
      backend.reply = answer;
      await (fixture.componentInstance as unknown as { submitText(t: string): Promise<void> }).submitText('Was ist die Franchise?');
      await fixture.whenStable();

      let release!: () => void;
      const gate = new Promise<void>((r) => (release = r));
      const send = backend.send.bind(backend);
      backend.send = async (input, ctx) => {
        await gate;
        return send(input, ctx);
      };
      backend.reply = simpler;
      const buttons = root().querySelectorAll<HTMLButtonElement>('.simplify-btn');
      buttons[1].click();
      await fixture.whenStable();
      // Loading: spinner, busy, not tappable twice; pending bubble below; no new user bubble.
      expect(buttons[1].disabled).toBe(true);
      expect(buttons[1].getAttribute('aria-busy')).toBe('true');
      expect(root().querySelector('.bubble.pending')?.textContent).toContain('Ich erkläre es einfacher');
      buttons[1].click();
      release();
      await fixture.whenStable();
      await new Promise((r) => setTimeout(r));
      await fixture.whenStable();

      expect(backend.calls.length).toBe(3);
      expect(backend.calls[2]).toEqual({ kind: 'text', text: 'Was ist die Franchise?' });
      const ctx = backend.contexts[2];
      expect(ctx.style).toBe('simple');
      expect(ctx.history).toEqual([
        { role: 'user', content: 'Was ist das?' },
        { role: 'assistant', content: 'Erste' },
      ]);
      expect(root().querySelectorAll('.row.user').length).toBe(2);
      const bots = [...root().querySelectorAll('.row.bot:has(.bot-col)')];
      expect(bots.length).toBe(3);
      expect(bots[2].querySelector('.simpler-badge')?.textContent?.trim()).toBe('Einfacher erklärt');
      expect(bots[2].textContent).toContain('Die Franchise zahlen Sie zuerst selbst.');
      // The simpler answer has its own Quellen, but no "Einfacher erklären" (no chain).
      expect(bots[2].querySelector('.sources-btn')).not.toBeNull();
      expect(bots[2].querySelector('.simplify-btn')).toBeNull();
      // Used once: the button on the first answer stays off.
      const used = bots[1].querySelector<HTMLButtonElement>('.simplify-btn')!;
      expect(used.disabled).toBe(true);
      expect(used.getAttribute('aria-busy')).toBe('false');
      // Saved with the chat (CSS-66), and kept out of the history of the next question.
      const savedMsgs = store.list()[0].messages;
      expect(savedMsgs.map((m) => [m.from, !!m.simpler])).toEqual([
        ['user', false], ['bot', false], ['user', false], ['bot', false], ['bot', true],
      ]);
      expect(savedMsgs[3].simplify).toBe('done');
      backend.send = send;
      backend.reply = { text: 'Dritte' };
      await (fixture.componentInstance as unknown as { submitText(t: string): Promise<void> }).submitText('Und dann?');
      await fixture.whenStable();
      expect(backend.contexts[3].history!.map((h) => h.content)).toEqual(['Was ist das?', 'Erste', 'Was ist die Franchise?', answer.text]);
      expect(backend.contexts[3].style).toBeUndefined();
    });

    it('lets the user try again after an error', async () => {
      const { fixture, backend, root } = await setup();
      backend.reply = answer;
      await askSuggestion(fixture, root);
      backend.reply = { text: 'Offline', error: true };
      btn(root)!.click();
      await fixture.whenStable();
      await new Promise((r) => setTimeout(r));
      await fixture.whenStable();
      expect(root().querySelector('.simpler-badge')).toBeNull();
      expect(btn(root)!.disabled).toBe(false);
    });

    it('works on a restored chat and keeps the used state', async () => {
      const store = new LocalChatStore(new MemoryStorage());
      store.save({
        id: 'r', title: 'Was ist die Franchise?', lang: 'de', createdAt: 1, updatedAt: Date.now(),
        messages: [
          { id: 1, from: 'user', text: 'Was ist die Franchise?' },
          { id: 2, from: 'bot', text: answer.text, reply: answer },
          { id: 3, from: 'user', text: 'Und der Selbstbehalt?' },
          { id: 4, from: 'bot', text: answer.text, reply: answer, simplify: 'done' },
          { id: 5, from: 'bot', text: simpler.text, reply: simpler, simpler: true },
        ],
      });
      const { fixture, backend, root } = await setup('de', true, { chatId: 'r' }, store);
      const buttons = root().querySelectorAll<HTMLButtonElement>('.simplify-btn');
      expect(buttons.length).toBe(2);
      expect(buttons[1].disabled).toBe(true);
      expect(root().querySelectorAll('.simpler-badge').length).toBe(1);
      backend.reply = simpler;
      buttons[0].click();
      await fixture.whenStable();
      await new Promise((r) => setTimeout(r));
      await fixture.whenStable();
      expect(backend.calls[0]).toEqual({ kind: 'text', text: 'Was ist die Franchise?' });
      expect(backend.contexts[0].history).toEqual([]);
      const order = [...root().querySelectorAll('.row:not(:has(.greeting))')].map((r) => (r.querySelector('.simpler-badge') ? 'S' : r.classList.contains('user') ? 'U' : 'B'));
      expect(order).toEqual(['U', 'B', 'S', 'U', 'B', 'S']);
    });
  });

  describe('streamed answer (CSS-96)', () => {
    class StreamingBackend extends FakeBackend {
      release!: () => void;
      override async send(input: unknown, ctx: ChatContext) {
        this.calls.push(input);
        this.contexts.push(ctx);
        ctx.onPartial?.('Die Franchise ist ein fester Betrag.');
        await new Promise<void>((r) => (this.release = r));
        return this.reply;
      }
    }

    async function streamSetup() {
      const backend = new StreamingBackend();
      TestBed.configureTestingModule({
        imports: [Voicebot],
        providers: [
          { provide: CHAT_BACKEND, useValue: backend },
          { provide: CHAT_STORE, useValue: new LocalChatStore(new MemoryStorage()) },
          { provide: CONSENT_STORE, useValue: new LocalConsentStore(new MemoryStorage()) },
        ],
      });
      const fixture = TestBed.createComponent(Voicebot);
      await fixture.whenStable();
      const root = () => (fixture.nativeElement as HTMLElement).shadowRoot!;
      root().querySelector<HTMLButtonElement>('.accept-btn')!.click();
      await fixture.whenStable();
      root().querySelector<HTMLButtonElement>('.suggestion')!.click();
      await new Promise((r) => setTimeout(r));
      fixture.detectChanges();
      return { fixture, backend, root };
    }

    async function settle(fixture: { whenStable(): Promise<unknown>; detectChanges(): void }, backend: StreamingBackend) {
      backend.release();
      await new Promise((r) => setTimeout(r));
      fixture.detectChanges();
      await fixture.whenStable();
    }

    it('shows the streamed text in the bubble, without the status line or skeleton', async () => {
      const { fixture, backend, root } = await streamSetup();
      const bubble = root().querySelector('.bubble.streaming')!;
      expect(bubble.textContent).toContain('Die Franchise ist ein fester Betrag.');
      expect(bubble.getAttribute('aria-busy')).toBe('true');
      expect(root().querySelector('.skeleton')).toBeNull();
      expect(root().querySelector('.answer-actions')).toBeNull();
      backend.release();
      await fixture.whenStable();
    });

    it('replaces the streamed text with the final answer, also a different one', async () => {
      const { fixture, backend, root } = await streamSetup();
      backend.reply = { text: 'Dazu kann ich keine verlässliche Antwort geben.', route: 'handover' };
      await settle(fixture, backend);
      expect(root().querySelector('.bubble.streaming')).toBeNull();
      const bubbles = [...root().querySelectorAll('.row.bot .bubble')].map((b) => b.textContent?.trim());
      expect(bubbles.at(-1)).toBe('Dazu kann ich keine verlässliche Antwort geben.');
      expect(root().textContent).not.toContain('Die Franchise ist ein fester Betrag.');
    });

    it('clears the streamed text and says it checks again after a reset (CSS-98)', async () => {
      const { fixture, backend, root } = await streamSetup();
      backend.contexts.at(-1)!.onReset!();
      fixture.detectChanges();
      await fixture.whenStable();
      expect(root().querySelector('.bubble.streaming')).toBeNull();
      expect(root().querySelector('.bubble.pending')?.textContent).toContain('Ich prüfe die Antwort nochmals');
      expect(root().textContent).not.toContain('Die Franchise ist ein fester Betrag.');
      backend.reply = { text: 'Die Franchise ist ein fester Betrag pro Jahr.', route: 'explain' };
      await settle(fixture, backend);
      expect(root().querySelector('.bubble.pending')).toBeNull();
      expect([...root().querySelectorAll('.row.bot .bubble')].at(-1)?.textContent?.trim()).toBe('Die Franchise ist ein fester Betrag pro Jahr.');
    });

    it('shows the offline text when the stream fails', async () => {
      const { fixture, backend, root } = await streamSetup();
      backend.reply = { text: 'Server down', error: true };
      await settle(fixture, backend);
      expect(root().querySelector('.bubble.error')?.textContent).toContain('Server down');
      expect(root().textContent).not.toContain('Die Franchise ist ein fester Betrag.');
    });
  });
});

describe('Voicebot "Stimmt das?" card (CSS-162)', () => {
  type Bot = {
    send(input: unknown, label: string, via: string): Promise<void>;
    messages(): ChatMessage[];
    mode(): string;
    profile(): { franchise: number | null };
    submitText(text?: string): Promise<void>;
    startRecording(): Promise<void>;
  };
  const audio = { kind: 'audio', audio: new Blob(['x']), filename: 'a.webm' };
  const heard: BotReply = {
    text: '', transcript: 'Rechnung 1000 Franken, Franchise 300', amountsChf: [1000, 300], amountRoles: ['bill', 'franchise'],
    needsConfirmation: true, confirmReason: 'amounts',
  };

  async function speak(reply: BotReply = heard) {
    const ctx = await setup();
    ctx.backend.reply = reply;
    const bot = ctx.fixture.componentInstance as unknown as Bot;
    await bot.send(audio, '0:03', 'voice');
    await ctx.fixture.whenStable();
    return { ...ctx, bot };
  }
  const card = (root: () => ShadowRoot) => root().querySelector<HTMLElement>('.card.confirm');
  const button = (root: () => ShadowRoot, label: string) =>
    [...root().querySelectorAll<HTMLButtonElement>('.card.confirm button')].find((b) => b.textContent?.trim() === label)!;

  it('shows the transcript and the amounts and waits, nothing goes to the answer step yet', async () => {
    const { root, backend, bot } = await speak();
    expect(backend.calls).toHaveLength(1); // only speech to text
    expect(card(root)!.textContent).toContain('Ich habe verstanden');
    expect(card(root)!.querySelector('.confirm-text')!.textContent).toBe('«Rechnung 1000 Franken, Franchise 300»');
    // CSS-186: each chip says what the amount is, with the role word highlighted.
    expect([...card(root)!.querySelectorAll('.confirm-tag')].map((t) => t.textContent)).toEqual(['Rechnung CHF 1’000', 'Franchise CHF 300']);
    expect([...card(root)!.querySelectorAll('.confirm-tag .confirm-role')].map((t) => t.textContent)).toEqual(['Rechnung', 'Franchise']);
    expect(card(root)!.textContent).toContain('Stimmt das? Bitte prüfen Sie die Beträge.');
    expect(root().querySelector('.user .user-question')!.textContent).toBe('Rechnung 1000 Franken, Franchise 300');
    expect(bot.mode()).toBe('idle');
    expect(bot.profile().franchise).toBeNull(); // the bar learns only from a confirmed question
  });

  it('asks the same for a low confidence without amounts', async () => {
    const { root } = await speak({ text: '', transcript: 'Was ist der Selbstbehalt?', amountsChf: [], needsConfirmation: true, confirmReason: 'low_confidence' });
    expect(card(root)!.textContent).toContain('Habe ich Sie richtig verstanden?');
    expect(card(root)!.querySelector('.confirm-tag')).toBeNull();
    expect(card(root)!.textContent).toContain('Stimmt das?');
  });

  it('shows an amount heard twice only once', async () => {
    const { root } = await speak({ ...heard, transcript: 'Franchise 200, j’ai payé 200', amountsChf: [200, 200], amountRoles: [null, null] });
    expect([...card(root)!.querySelectorAll('.confirm-tag')].map((t) => t.textContent)).toEqual(['Betrag CHF 200']);
  });

  it('labels an amount without a known role "Betrag", also from an older backend without roles (CSS-186)', async () => {
    const { root } = await speak({ ...heard, transcript: 'Ich habe 500 Franken bezahlt', amountsChf: [500], amountRoles: undefined });
    expect([...card(root)!.querySelectorAll('.confirm-tag')].map((t) => t.textContent)).toEqual(['Betrag CHF 500']);
  });

  it('keeps one chip per role when the same amount is the Franchise and the bill (CSS-186)', () => {
    expect(confirmChips([1000, 1000], ['franchise', 'bill'])).toEqual({ amounts: [1000, 1000], roles: ['franchise', 'bill'] });
    expect(confirmChips([200, 200], ['bill', null])).toEqual({ amounts: [200], roles: ['bill'] });
    expect(confirmChips([300, 300], ['franchise', 'franchise'])).toEqual({ amounts: [300], roles: ['franchise'] });
  });

  it('skips the card when no check is needed (no extra tap)', async () => {
    const { root, backend } = await speak({ text: 'Die Franchise ist …', transcript: 'Was ist eine Franchise?', needsConfirmation: false });
    expect(card(root)).toBeNull();
    expect(backend.calls).toHaveLength(1);
    expect(root().textContent).toContain('Die Franchise ist …');
  });

  it('"Ja" sends the transcript as a question and the card becomes the answer', async () => {
    const { fixture, root, backend, bot } = await speak();
    backend.reply = { text: 'Sie zahlen CHF 370, die Versicherung CHF 630.', route: 'calculate' };
    button(root, 'Ja').click();
    await fixture.whenStable();
    expect(backend.calls.at(-1)).toEqual({ kind: 'text', text: 'Rechnung 1000 Franken, Franchise 300' });
    expect(card(root)).toBeNull();
    const list = bot.messages();
    expect(list.map((m) => [m.from, m.text])).toEqual([
      ['user', 'Rechnung 1000 Franken, Franchise 300'],
      ['bot', 'Sie zahlen CHF 370, die Versicherung CHF 630.'],
    ]);
    expect(list[0].via).toBe('voice');
    expect(bot.profile().franchise).toBe(300); // confirmed: the bar learns now
    expect(recentHistory(list)).toHaveLength(2);
  });

  it('"Korrigieren" makes the text editable and sends the corrected question', async () => {
    const { fixture, root, backend, bot } = await speak();
    button(root, 'Korrigieren').click();
    await fixture.whenStable();
    const field = card(root)!.querySelector<HTMLTextAreaElement>('textarea')!;
    expect(field.value).toBe('Rechnung 1000 Franken, Franchise 300');
    field.value = 'Rechnung 1500 Franken, Franchise 300';
    field.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    backend.reply = { text: 'Sie zahlen CHF 420.', route: 'calculate' };
    button(root, 'Senden').click();
    await fixture.whenStable();
    expect(backend.calls.at(-1)).toEqual({ kind: 'text', text: 'Rechnung 1500 Franken, Franchise 300' });
    const list = bot.messages();
    expect(list.map((m) => [m.from, m.text])).toEqual([
      ['user', 'Rechnung 1500 Franken, Franchise 300'],
      ['bot', 'Sie zahlen CHF 420.'],
    ]);
    expect(list[0].via).toBe('text');
  });

  it('"Abbrechen" goes back to the question without sending', async () => {
    const { fixture, root, backend } = await speak();
    button(root, 'Korrigieren').click();
    await fixture.whenStable();
    button(root, 'Abbrechen').click();
    await fixture.whenStable();
    expect(card(root)!.querySelector('textarea')).toBeNull();
    expect(card(root)!.textContent).toContain('Stimmt das?');
    expect(backend.calls).toHaveLength(1);
  });

  it('lets the user interrupt: a new question replaces the open card (CSS-64)', async () => {
    const start = vi.spyOn(Recorder.prototype, 'start').mockResolvedValue();
    const { fixture, root, backend, bot } = await speak();
    await bot.startRecording(); // the mic still works while the card is open
    expect(bot.mode()).toBe('listening');
    (fixture.componentInstance as unknown as { cancelRecording(): void }).cancelRecording();
    backend.reply = { text: 'Die Franchise ist …' };
    await bot.submitText('Was ist eine Franchise?');
    await fixture.whenStable();
    expect(card(root)).toBeNull();
    expect(backend.calls.at(-1)).toEqual({ kind: 'text', text: 'Was ist eine Franchise?' });
    expect(bot.messages().some((m) => m.confirm)).toBe(false);
    start.mockRestore();
  });

  it('never saves an open card in the chat history (CSS-66)', async () => {
    const { store } = await speak();
    expect(store.list()).toEqual([]);
  });
});

