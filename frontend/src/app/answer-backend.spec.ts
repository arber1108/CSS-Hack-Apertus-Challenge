import { AnswerChatBackend, splitFactors, toAnswerReply } from './answer-backend';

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

describe('toAnswerReply: cards of the Figma mockup', () => {
  it('passes calculation, uncertainty, handover and not-sure reasons on', () => {
    const reply = toAnswerReply({
      route: 'handover',
      answer_text: 'Das kann ich nicht beantworten.',
      calculation: [{ step: 'Franchise', chf: 300 }, { step: 'Ihr Anteil', chf: 370 }],
      uncertainty: 'Vereinfachtes Beispiel.',
      handover: { summary_for_caller: 'Frage zur Rechnung.', contact: 'Kundenservice 0844 277 277', reason: 'no_source' },
      not_sure_reasons: ['no_source'],
    });
    expect(reply.route).toBe('handover');
    expect(reply.calculation).toEqual([{ step: 'Franchise', chf: 300 }, { step: 'Ihr Anteil', chf: 370 }]);
    expect(reply.uncertainty).toBe('Vereinfachtes Beispiel.');
    expect(reply.handover).toEqual({ summary: 'Frage zur Rechnung.', contact: 'Kundenservice 0844 277 277', reason: 'no_source' });
    expect(reply.notSure).toEqual(['no_source']);
  });

  it('passes the clarify kind on for the quick replies (CSS-58)', () => {
    expect(toAnswerReply({ route: 'clarify', answer_text: 'Wie hoch?', clarify_kind: 'amounts' }).clarifyKind).toBe('amounts');
    expect(toAnswerReply({ route: 'explain', answer_text: 'x' }).clarifyKind).toBeNull();
  });

  it('leaves handover empty when the answer has none', () => {
    expect(toAnswerReply({ route: 'explain', answer_text: 'x', handover: null }).handover).toBeNull();
  });
});

describe('splitFactors', () => {
  it('takes list points out of the text and splits "title: text"', () => {
    const r = splitFactors('Ich kann nichts empfehlen. Wichtig sind:\n- **Prämie**: tiefer mit hoher Franchise\n- Gesundheit: wie oft zum Arzt\n\nVergleichen Sie auf priminfo.ch.');
    expect(r.text).toBe('Ich kann nichts empfehlen. Wichtig sind:\n\nVergleichen Sie auf priminfo.ch.');
    expect(r.factors).toEqual([
      { title: 'Prämie', text: 'tiefer mit hoher Franchise' },
      { title: 'Gesundheit', text: 'wie oft zum Arzt' },
    ]);
  });

  it('keeps the text as it is with fewer than two points', () => {
    expect(splitFactors('Nur ein Satz.\n- ein Punkt')).toEqual({ text: 'Nur ein Satz.\n- ein Punkt', factors: [] });
  });
});

describe('AnswerChatBackend', () => {
  it('sends a sample PDF and question to the bill endpoint', async () => {
    let url = '';
    let payload: Record<string, string> = {};
    const fetchFn = (async (target: string, init: RequestInit) => {
      url = target;
      payload = JSON.parse(init.body as string);
      return new Response(JSON.stringify({ route: 'calculate', answer_text: 'Muster geprüft.', sources: [] }));
    }) as unknown as typeof fetch;
    const pdf = new File(['%PDF-demo'], 'muster.pdf', { type: 'application/pdf' });
    const reply = await new AnswerChatBackend(fetchFn).send(
      { kind: 'bill', pdf, text: 'Bitte erklären' }, { lang: 'de', apiBase: '' },
    );
    expect(url).toBe('/api/bill/answer');
    expect(payload['text']).toBe('Bitte erklären');
    expect(payload['lang']).toBe('de');
    expect(atob(payload['pdf_base64'])).toBe('%PDF-demo');
    expect(reply.text).toBe('Muster geprüft.');
  });

  it('shows a model outage instead of blaming the selected PDF', async () => {
    const fetchFn = (async () => new Response(JSON.stringify({ detail: { code: 'llm_unavailable' } }),
      { status: 502, headers: { 'Content-Type': 'application/json' } })) as unknown as typeof fetch;
    const pdf = new File(['%PDF-demo'], 'muster.pdf', { type: 'application/pdf' });
    const reply = await new AnswerChatBackend(fetchFn).send(
      { kind: 'bill', pdf, text: '' }, { lang: 'de', apiBase: '' },
    );
    expect(reply.error).toBe(true);
    expect(reply.text).toContain('Apertus ist gerade nicht erreichbar');
  });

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

describe('AnswerChatBackend: style (CSS-81)', () => {
  it('sends style "simple" only when asked, and nothing otherwise', async () => {
    const bodies: Record<string, unknown>[] = [];
    const fetchFn = (async (_url: string, init: RequestInit) => {
      bodies.push(JSON.parse(String(init.body)));
      return new Response(JSON.stringify({ route: 'explain', answer_text: 'ok' }), { status: 200 });
    }) as unknown as typeof fetch;
    const backend = new AnswerChatBackend(fetchFn);
    await backend.send({ kind: 'text', text: 'Was ist die Franchise?' }, { lang: 'de', apiBase: '' });
    await backend.send({ kind: 'text', text: 'Was ist die Franchise?' }, { lang: 'de', apiBase: '', style: 'simple' });
    expect('style' in bodies[0]).toBe(false);
    expect(bodies[1]['style']).toBe('simple');
    expect(bodies[1]['text']).toBe('Was ist die Franchise?');
  });
});
