import { TestBed } from '@angular/core/testing';

import { BotReply, CHAT_BACKEND, ChatBackend, ChatContext } from './chat-backend';
import { CHAT_STORE, LocalChatStore, STORE_KEY } from './chat-store';
import { MemoryStorage } from './memory-storage.testing';
import { ChatMessage, Voicebot, dayPart, recentHistory } from './voicebot';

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

async function setup(lang = 'de', accept = true, inputs: Record<string, string> = {}, storage = new MemoryStorage()) {
  const backend = new FakeBackend();
  TestBed.configureTestingModule({
    imports: [Voicebot],
    providers: [
      { provide: CHAT_BACKEND, useValue: backend },
      // Each test gets its own browser storage, so saved chats never leak between tests (CSS-66).
      { provide: CHAT_STORE, useValue: new LocalChatStore(storage) },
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
  return { fixture, backend, root, storage };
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

  it('takes the language from the lang attribute', async () => {
    const { root } = await setup('it');
    expect(root().querySelector('h1')?.textContent).toContain('Assistente');
  });

  it('sends an uploaded audio file, shows the transcription as the user message, then the answer', async () => {
    const { fixture, backend, root } = await setup();
    const input = root().querySelector<HTMLInputElement>('input[type=file]')!;
    const file = new File(['abc'], 'frage.wav', { type: 'audio/wav' });
    Object.defineProperty(input, 'files', { value: [file] });
    input.dispatchEvent(new Event('change'));
    await fixture.whenStable();

    expect(backend.calls).toEqual([{ kind: 'audio', audio: file, filename: 'frage.wav' }]);
    expect(root().querySelector('.user .bubble')?.textContent).toContain('Hallo');
    expect(root().querySelector('.user .via')?.textContent).toContain('Audiodatei');
    expect(root().querySelector('.bot-col .bubble')?.textContent).toContain('Ich habe verstanden');
    expect(root().querySelector('.chip')?.textContent).toBe('CHF 1’200');
    expect(root().querySelectorAll('.suggestion').length).toBe(0);
  });

  it('sends a suggestion as text', async () => {
    const { fixture, backend, root } = await setup();
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(backend.calls[0]).toEqual({ kind: 'text', text: 'Was ist der Unterschied zwischen Franchise und Selbstbehalt?' });
  });

  it('marks backend errors', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'Server down', error: true };
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.bubble.error')?.textContent).toContain('Server down');
  });

  it('shows the personal data warning', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = { text: 'x', personalDataDetected: true };
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.flag')?.textContent).toContain('keine persönlichen Daten');
  });

  it('shows the sources small under the answer, with a link only for http(s) URLs', async () => {
    const { fixture, backend, root } = await setup();
    backend.reply = {
      text: 'Die Franchise ist der feste Betrag pro Jahr …',
      sources: [
        { title: 'BAG: Kostenbeteiligung', url: 'https://www.bag.admin.ch/de/kostenbeteiligung' },
        { title: 'Musterrechnung', url: null },
        { title: 'Böse', url: 'javascript:alert(1)' },
      ],
    };
    const input = root().querySelector<HTMLInputElement>('.input-row input[type=text]')!;
    input.value = 'Was ist die Franchise?';
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    root().querySelector<HTMLFormElement>('.input-row')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();

    const box = root().querySelector('.sources')!;
    expect(box.textContent).toContain('Quellen');
    const links = [...box.querySelectorAll('a')];
    expect(links.map((a) => a.textContent?.trim())).toEqual(['BAG: Kostenbeteiligung']);
    expect(links[0].getAttribute('href')).toBe('https://www.bag.admin.ch/de/kostenbeteiligung');
    expect(links[0].getAttribute('target')).toBe('_blank');
    expect(box.querySelectorAll('li').length).toBe(3);
  });

  async function ask(fixture: { whenStable(): Promise<unknown> }, root: () => ShadowRoot) {
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
  }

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
    expect(root().querySelector<HTMLInputElement>('input[type=text]')!.value).toBe('Schon an die Franchise angerechnet: CHF ');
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

  it('shows no source box when the reply has no sources', async () => {
    const { fixture, root } = await setup();
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.sources')).toBeNull();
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

describe('Voicebot transparency screen (CSS-59, Figma screen 9)', () => {
  it('opens from the chat footer and goes back to the conversation', async () => {
    const { fixture, root } = await setup();
    root().querySelector<HTMLButtonElement>('.footer .about-link')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.about-title')?.textContent).toContain('So arbeitet der Assistent');
    expect(root().querySelectorAll('.about .factor').length).toBe(4);
    expect(root().textContent).toContain('Apertus');
    expect(root().textContent).toContain('nur auf diesem Gerät gespeichert');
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

describe('Voicebot saved chats (CSS-66)', () => {
  async function ask(fixture: { whenStable(): Promise<unknown> }, root: () => ShadowRoot, text: string) {
    const input = root().querySelector<HTMLInputElement>('.input-row input[type=text]')!;
    input.value = text;
    input.dispatchEvent(new Event('input'));
    root().querySelector<HTMLFormElement>('.input-row')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
  }

  async function openList(fixture: { whenStable(): Promise<unknown> }, root: () => ShadowRoot) {
    root().querySelector<HTMLButtonElement>('.chats-btn')!.click();
    await fixture.whenStable();
  }

  it('saves nothing before consent and none after decline', async () => {
    const { fixture, root, storage } = await setup('de', false);
    expect(root().querySelector('.chats-btn')).toBeNull();
    root().querySelector<HTMLButtonElement>('.decline-btn')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.chats-btn')).toBeNull();
    expect(storage.getItem(STORE_KEY)).toBeNull();
  });

  it('says in the consent banner that chats are saved on this device', async () => {
    const { root } = await setup('de', false);
    expect(root().querySelector('#consent-text')?.textContent).toContain('nur auf diesem Gerät gespeichert');
  });

  it('saves a chat after the answer and lists it with its first question as title', async () => {
    const { fixture, backend, root, storage } = await setup();
    backend.reply = { text: 'Die Franchise ist …', sources: [{ title: 'BAG', url: 'https://www.bag.admin.ch' }] };
    await ask(fixture, root, 'Was ist die Franchise?');
    const saved = JSON.parse(storage.getItem(STORE_KEY)!);
    expect(saved.length).toBe(1);
    expect(saved[0].title).toBe('Was ist die Franchise?');
    expect(saved[0].messages.map((m: { text: string }) => m.text)).toEqual(['Was ist die Franchise?', 'Die Franchise ist …']);
    expect(saved[0].messages[1].reply.sources[0].title).toBe('BAG');

    await openList(fixture, root);
    expect(root().querySelectorAll('.chats li').length).toBe(1);
    expect(root().querySelector('.chat-title')?.textContent).toContain('Was ist die Franchise?');
    expect(root().querySelector('.chats-note')?.textContent).toContain('nur auf diesem Gerät');
  });

  it('reopens a saved chat after a reload and continues it with its history', async () => {
    const first = await setup();
    first.backend.reply = { text: 'Antwort 1', calculation: [{ step: 'Franchise', chf: 300 }] };
    await ask(first.fixture, first.root, 'Frage 1');
    TestBed.resetTestingModule();

    // "Reload": a new widget on the same browser storage.
    const { fixture, backend, root } = await setup('de', true, {}, first.storage);
    expect(root().querySelectorAll('.user .bubble').length).toBe(0);
    await openList(fixture, root);
    root().querySelector<HTMLButtonElement>('.chat-open')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.user .bubble')?.textContent).toContain('Frage 1');
    expect(root().querySelector('.calc-row')?.textContent).toContain('Franchise');

    backend.reply = { text: 'Antwort 2' };
    await ask(fixture, root, 'Frage 2');
    expect(backend.contexts[0].history).toEqual([
      { role: 'user', content: 'Frage 1' },
      { role: 'assistant', content: 'Antwort 1' },
    ]);
    const saved = JSON.parse(first.storage.getItem(STORE_KEY)!);
    expect(saved.length).toBe(1);
    expect(saved[0].messages.length).toBe(4);
  });

  it('starts a new chat as a second entry, newest first', async () => {
    const { fixture, backend, root, storage } = await setup();
    backend.reply = { text: 'Antwort' };
    await ask(fixture, root, 'Alte Frage');
    root().querySelector<HTMLButtonElement>('.new-chat-link')!.click(); // "Neues Gespräch"
    await fixture.whenStable();
    await ask(fixture, root, 'Neue Frage');
    const saved = JSON.parse(storage.getItem(STORE_KEY)!);
    expect(saved.map((c: { title: string }) => c.title)).toEqual(['Neue Frage', 'Alte Frage']);
  });

  it('deletes one chat, and all chats after a confirming second click', async () => {
    const { fixture, backend, root, storage } = await setup();
    backend.reply = { text: 'Antwort' };
    await ask(fixture, root, 'Eins');
    root().querySelector<HTMLButtonElement>('.new-chat-link')!.click();
    await fixture.whenStable();
    await ask(fixture, root, 'Zwei');
    await openList(fixture, root);
    expect(root().querySelectorAll('.chats li').length).toBe(2);

    root().querySelector<HTMLButtonElement>('.chat-delete')!.click();
    await fixture.whenStable();
    expect(root().querySelectorAll('.chats li').length).toBe(1);
    expect(root().querySelector('.chat-title')?.textContent).toContain('Eins');

    const all = root().querySelector<HTMLButtonElement>('.delete-all')!;
    all.click();
    await fixture.whenStable();
    expect(all.textContent).toContain('Wirklich');
    expect(JSON.parse(storage.getItem(STORE_KEY)!).length).toBe(1);
    all.click();
    await fixture.whenStable();
    expect(storage.getItem(STORE_KEY)).toBeNull();
    expect(root().querySelector('.chats-empty')).not.toBeNull();
  });

  it('saves a question with personal data only as a placeholder (G6)', async () => {
    const { fixture, backend, root, storage } = await setup();
    backend.reply = { text: 'Bitte keine persönlichen Daten.', handover: { summary: 's', contact: 'c', reason: 'personal_data' } };
    await ask(fixture, root, 'Meine Versichertennummer ist 123.456.789');
    const raw = storage.getItem(STORE_KEY)!;
    expect(raw).not.toContain('123.456.789');
    expect(JSON.parse(raw)[0].title).toBe('[entfernt: persönliche Daten]');
  });

  it('saves nothing with save-chats="off"', async () => {
    const { fixture, root, storage } = await setup('de', true, { saveChats: 'off' });
    await ask(fixture, root, 'Frage');
    expect(root().querySelector('.chats-btn')).toBeNull();
    expect(storage.getItem(STORE_KEY)).toBeNull();
  });
});
