import { PcmStream, TtsPlayer } from './tts-player';

function wav(samples: number[], rate = 24000): Uint8Array {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  [..."RIFF"].forEach((c, i) => v.setUint8(i, c.charCodeAt(0)));
  v.setUint32(24, rate, true);
  samples.forEach((s, i) => v.setInt16(44 + i * 2, s, true));
  return new Uint8Array(buf);
}

class FakeSource {
  buffer: { duration: number } | null = null;
  onended: (() => void) | null = null;
  started: number | null = null;
  stopped = false;
  connect() {}
  start(at: number) { this.started = at; }
  stop() { this.stopped = true; }
}

class FakeContext {
  state = 'running';
  currentTime = 0;
  destination = {};
  sources: FakeSource[] = [];
  resume = vi.fn(async () => {});
  createBuffer(_ch: number, length: number, rate: number) {
    const data = new Float32Array(length);
    return { duration: length / rate, getChannelData: () => data };
  }
  createBufferSource() {
    const s = new FakeSource();
    this.sources.push(s);
    return s;
  }
}

function streamResponse(chunks: Uint8Array[]): Response {
  return new Response(new ReadableStream({
    start(c) { chunks.forEach((x) => c.enqueue(x)); c.close(); },
  }));
}

describe('PcmStream', () => {
  it('reads the sample rate and splits samples across chunks, also on odd byte boundaries', () => {
    const bytes = wav([16384, -16384, 0], 16000);
    const pcm = new PcmStream();
    const a = pcm.push(bytes.subarray(0, 20));   // header not complete yet
    const b = pcm.push(bytes.subarray(20, 47));  // header + 1.5 samples
    const c = pcm.push(bytes.subarray(47));
    expect(a.length).toBe(0);
    expect(pcm.sampleRate).toBe(16000);
    expect([...b, ...c]).toEqual([0.5, -0.5, 0]);
  });
});

describe('TtsPlayer', () => {
  it('posts the answer text and language and plays the chunks one after the other', async () => {
    const ctx = new FakeContext();
    const fetchFn = vi.fn(async (..._a: unknown[]) => streamResponse([wav([1, 2, 3, 4]).subarray(0, 48), wav([1, 2, 3, 4]).subarray(48)]));
    const player = new TtsPlayer(fetchFn as unknown as typeof fetch, () => ctx as unknown as AudioContext);
    const speaking: boolean[] = [];
    player.onSpeaking = (on) => speaking.push(on);
    await player.play('Sie zahlen CHF 370.', 'de', 'http://api');

    const [url, init] = fetchFn.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('http://api/api/tts');
    expect(JSON.parse(init.body as string)).toEqual({ text: 'Sie zahlen CHF 370.', lang: 'de' });
    expect(ctx.sources.length).toBe(2);
    expect(ctx.sources[1].started!).toBeGreaterThan(ctx.sources[0].started!);
    expect(speaking).toEqual([true]);
  });

  it('stop() silences at once and aborts the request', async () => {
    const ctx = new FakeContext();
    let signal: AbortSignal | undefined;
    const fetchFn = vi.fn(async (_u: unknown, init: RequestInit) => {
      signal = init.signal!;
      // The server is still generating: one chunk, then the stream stays open.
      return new Response(new ReadableStream({ start: (c) => c.enqueue(wav([1, 2])) }));
    });
    const player = new TtsPlayer(fetchFn as unknown as typeof fetch, () => ctx as unknown as AudioContext);
    const speaking: boolean[] = [];
    player.onSpeaking = (on) => speaking.push(on);
    const done = player.play('Hallo', 'de');
    await vi.waitFor(() => expect(ctx.sources.length).toBe(1));
    player.stop();
    await done;
    expect(ctx.sources.every((s) => s.stopped)).toBe(true);
    expect(signal?.aborted).toBe(true);
    expect(speaking).toEqual([true, false]);
  });

  it('stays silent when the server has no voice', async () => {
    const ctx = new FakeContext();
    const fetchFn = vi.fn(async () => new Response('{}', { status: 503 }));
    const player = new TtsPlayer(fetchFn as unknown as typeof fetch, () => ctx as unknown as AudioContext);
    await player.play('Hallo', 'de');
    expect(ctx.sources.length).toBe(0);
  });

  it('does nothing without Web Audio', async () => {
    const fetchFn = vi.fn();
    await new TtsPlayer(fetchFn as unknown as typeof fetch, () => null).play('Hallo', 'de');
    expect(fetchFn).not.toHaveBeenCalled();
  });
});
