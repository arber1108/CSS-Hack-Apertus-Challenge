import { fetchPartial } from './live-transcript';

const ok = (body: unknown, status = 200) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }));

describe('fetchPartial (CSS-171)', () => {
  const audio = new Blob(['x'], { type: 'audio/webm' });
  const signal = new AbortController().signal;

  it('returns the provisional text', async () => {
    const r = await fetchPartial('', audio, 'q.webm', 'de', signal, () => ok({ text: ' Ich ha e Franchise ' }));
    expect(r).toEqual({ text: 'Ich ha e Franchise' });
  });

  it('skips when the model is busy and stops on an old backend', async () => {
    expect(await fetchPartial('', audio, 'q.webm', 'de', signal, () => ok({ detail: 'busy' }, 409))).toBe('skip');
    expect(await fetchPartial('', audio, 'q.webm', 'de', signal, () => ok({}, 404))).toBe('off');
  });

  it('skips on a network error', async () => {
    expect(await fetchPartial('', audio, 'q.webm', 'de', signal, () => Promise.reject(new TypeError('offline')))).toBe('skip');
  });
});
