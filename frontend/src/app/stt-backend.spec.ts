import { SttResult } from './chat-backend';
import { SttChatBackend, toReply } from './stt-backend';

const result = (over: Partial<SttResult> = {}): SttResult => ({
  request_id: 'r1',
  language: 'de',
  transcript_raw: 'Meine Franchise ist 300 Franken und die Rechnung 1000',
  transcript_de: 'Meine Franchise ist 300 Franken und die Rechnung 1000',
  amounts_chf: [300, 1000],
  personal_data_detected: false,
  confidence: 0.9,
  needs_repeat: false,
  model: 'whisper-test',
  duration_s: 3,
  latency_ms: 1800,
  ...over,
});

const ctx = { lang: 'de' as const, apiBase: 'http://api' };
const audio = { kind: 'audio' as const, audio: new Blob(['x']), filename: 'q.webm' };

describe('SttChatBackend', () => {
  it('posts the audio as multipart field "audio" to /api/stt', async () => {
    const fetchFn = vi.fn(async (..._args: unknown[]) => new Response(JSON.stringify(result())));
    await new SttChatBackend(fetchFn as unknown as typeof fetch).send(audio, ctx);
    const [url, init] = fetchFn.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('http://api/api/stt');
    expect((init.body as FormData).get('audio')).toBeInstanceOf(Blob);
  });

  it('replies with the transcription and amounts', async () => {
    const fetchFn = async () => new Response(JSON.stringify(result()));
    const reply = await new SttChatBackend(fetchFn as typeof fetch).send(audio, ctx);
    expect(reply.transcript).toBe('Meine Franchise ist 300 Franken und die Rechnung 1000');
    expect(reply.text).toContain('Antwort kommt bald');
    expect(reply.amountsChf).toEqual([300, 1000]);
    expect(reply.meta).toBe('whisper-test · de · 1.8 s');
  });

  it('uses the server message in the chosen language on errors', async () => {
    const body = { detail: { code: 'too_short', message: { de: 'Bitte wiederholen.', fr: 'Répétez.' } } };
    const fetchFn = async () => new Response(JSON.stringify(body), { status: 422 });
    const reply = await new SttChatBackend(fetchFn as typeof fetch).send(audio, { ...ctx, lang: 'fr' });
    expect(reply).toEqual({ text: 'Répétez.', error: true });
  });

  it('says the server is offline when fetch fails', async () => {
    const fetchFn = async () => { throw new TypeError('network'); };
    const reply = await new SttChatBackend(fetchFn as typeof fetch).send(audio, ctx);
    expect(reply.error).toBe(true);
    expect(reply.text).toContain('nicht erreichbar');
  });

  it('does not call the server for text yet', async () => {
    const fetchFn = vi.fn();
    const reply = await new SttChatBackend(fetchFn as unknown as typeof fetch).send({ kind: 'text', text: 'Hallo' }, ctx);
    expect(fetchFn).not.toHaveBeenCalled();
    expect(reply.text).toContain('getippte Fragen');
  });
});

describe('toReply', () => {
  it('asks to repeat when the model is unsure', () => {
    expect(toReply(result({ needs_repeat: true }), ctx).text).toContain('wiederholen');
  });

  it('warns about personal data', () => {
    const reply = toReply(result({ personal_data_detected: true }), ctx);
    expect(reply.personalDataDetected).toBe(true);
    expect(reply.text).not.toContain('persönlichen Daten'); // shown once, as the note in the UI
  });
});
