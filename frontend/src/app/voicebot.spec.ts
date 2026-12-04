import { TestBed } from '@angular/core/testing';

import { BotReply, CHAT_BACKEND, ChatBackend } from './chat-backend';
import { Voicebot } from './voicebot';

class FakeBackend implements ChatBackend {
  calls: unknown[] = [];
  reply: BotReply = { text: 'Ich habe verstanden: «Hallo»', transcript: 'Hallo', amountsChf: [1200], meta: 'm' };
  async send(input: unknown) {
    this.calls.push(input);
    return this.reply;
  }
}

async function setup(lang = 'de') {
  const backend = new FakeBackend();
  TestBed.configureTestingModule({
    imports: [Voicebot],
    providers: [{ provide: CHAT_BACKEND, useValue: backend }],
  });
  const fixture = TestBed.createComponent(Voicebot);
  fixture.componentRef.setInput('lang', lang);
  await fixture.whenStable();
  // Shadow DOM encapsulation: query inside the shadow root.
  const root = () => (fixture.nativeElement as HTMLElement).shadowRoot!;
  return { fixture, backend, root };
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

  it('shows no source box when the reply has no sources', async () => {
    const { fixture, root } = await setup();
    root().querySelector<HTMLButtonElement>('.suggestion')!.click();
    await fixture.whenStable();
    expect(root().querySelector('.sources')).toBeNull();
  });
});
