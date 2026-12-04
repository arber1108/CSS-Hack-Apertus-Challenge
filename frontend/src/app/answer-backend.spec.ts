import { AnswerChatBackend, toAnswerReply } from './answer-backend';

describe('toAnswerReply', () => {
  it('passes the answer text and the source list to the widget', () => {
    const reply = toAnswerReply({
      route: 'answer',
      answer_text: 'Die Franchise ist …',
      sources: [
        { id: 'bag-kostenbeteiligung', title: 'BAG: Kostenbeteiligung', url: 'https://www.bag.admin.ch/x' },
        { id: 'challenge-sample-bills', title: 'Musterrechnung', url: null },
        { id: 'broken', title: '', url: 'https://x' },
      ],
    });
    expect(reply.text).toBe('Die Franchise ist …');
    expect(reply.sources).toEqual([
      { id: 'bag-kostenbeteiligung', title: 'BAG: Kostenbeteiligung', url: 'https://www.bag.admin.ch/x' },
      { id: 'challenge-sample-bills', title: 'Musterrechnung', url: null },
    ]);
  });
});

describe('AnswerChatBackend', () => {
  it('posts text questions to /api/answer', async () => {
    const calls: [string, RequestInit][] = [];
    const fetchFn = (async (url: string, init: RequestInit) => {
      calls.push([url, init]);
      return new Response(JSON.stringify({ route: 'answer', answer_text: 'ok', sources: [] }));
    }) as unknown as typeof fetch;
    const reply = await new AnswerChatBackend(fetchFn).send({ kind: 'text', text: 'Was ist die Franchise?' }, { lang: 'de', apiBase: '' });
    expect(calls[0][0]).toBe('/api/answer');
    expect(JSON.parse(calls[0][1].body as string)).toEqual({ text: 'Was ist die Franchise?', lang: 'de' });
    expect(reply.text).toBe('ok');
  });

  it('sends the history when there is one (CSS-27)', async () => {
    let body: unknown;
    const fetchFn = (async (_url: string, init: RequestInit) => {
      body = JSON.parse(init.body as string);
      return new Response(JSON.stringify({ route: 'answer', answer_text: 'ok', sources: [] }));
    }) as unknown as typeof fetch;
    const history = [
      { role: 'user' as const, content: 'Was ist die Franchise?' },
      { role: 'assistant' as const, content: 'Ein fester Betrag pro Jahr.' },
    ];
    await new AnswerChatBackend(fetchFn).send({ kind: 'text', text: 'Und mindestens?' }, { lang: 'de', apiBase: '', history });
    expect(body).toEqual({ text: 'Und mindestens?', lang: 'de', history });
  });

  it('sends voice to speech to text first, then the transcript to /api/answer', async () => {
    const urls: string[] = [];
    let body: unknown;
    const fetchFn = (async (url: string, init: RequestInit) => {
      urls.push(url);
      if (url.endsWith('/api/stt')) {
        return new Response(JSON.stringify({
          transcript_raw: 'Mini Franchise isch 300', transcript_de: 'Meine Franchise ist 300', language: 'de',
          model: 'whisper', latency_ms: 1200, amounts_chf: [300], personal_data_detected: false, needs_repeat: false,
        }));
      }
      body = JSON.parse(init.body as string);
      return new Response(JSON.stringify({ route: 'answer', answer_text: 'Sie zahlen …', sources: [] }));
    }) as unknown as typeof fetch;
    const audio = new Blob(['x']);
    const reply = await new AnswerChatBackend(fetchFn).send({ kind: 'audio', audio, filename: 'a.webm' }, { lang: 'de', apiBase: '' });
    expect(urls).toEqual(['/api/stt', '/api/answer']);
    expect(body).toEqual({ text: 'Mini Franchise isch 300', lang: 'de' });
    expect(reply.text).toBe('Sie zahlen …');
    expect(reply.transcript).toBe('Mini Franchise isch 300');
    expect(reply.amountsChf).toEqual([300]);
  });

  it('does not call /api/answer when speech to text asks to repeat', async () => {
    const urls: string[] = [];
    const fetchFn = (async (url: string) => {
      urls.push(url);
      return new Response(JSON.stringify({
        transcript_raw: '', transcript_de: '', language: 'de', model: 'whisper', latency_ms: 900,
        amounts_chf: [], personal_data_detected: false, needs_repeat: true,
      }));
    }) as unknown as typeof fetch;
    const reply = await new AnswerChatBackend(fetchFn).send({ kind: 'audio', audio: new Blob(['x']), filename: 'a.webm' }, { lang: 'de', apiBase: '' });
    expect(urls).toEqual(['/api/stt']);
    expect(reply.needsRepeat).toBe(true);
  });
});
