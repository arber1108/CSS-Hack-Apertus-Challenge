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
});
