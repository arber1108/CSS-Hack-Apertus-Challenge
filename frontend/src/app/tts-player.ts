/**
 * Reads the bot's answer aloud (CSS-70). `POST {apiBase}/api/tts {text, lang}` streams a WAV
 * (mono 16-bit PCM); the chunks are played with the Web Audio API as they arrive, so the first
 * sentence plays while the server still makes the rest.
 *
 * Started by the "Listen" button under an answer (a click, so the browser allows sound).
 * `stop()` silences at once and cancels the request, so the server stops generating. Barge-in
 * (CSS-64) calls it when the user starts talking. Nothing is stored: audio lives in memory only.
 */
export class TtsPlayer {
  private ctx: AudioContext | null = null;
  private abort: AbortController | null = null;
  private reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  private sources: AudioBufferSourceNode[] = [];
  private nextStart = 0;
  private turn = 0;

  /** True while audio is playing or still arriving. */
  get active(): boolean {
    return this.sources.length > 0 || this.abort !== null;
  }

  /** Called with true when audio starts and false when it ends or is stopped. */
  onSpeaking: (speaking: boolean) => void = () => {};

  constructor(
    private readonly fetchFn: typeof fetch = (...a) => fetch(...a),
    private readonly makeContext: () => AudioContext | null = defaultContext,
  ) {}

  /**
   * Browsers only allow sound after a user gesture: call this synchronously in the click or key
   * handler that sends the question, before the first `await`.
   */
  unlock(): void {
    this.ctx ??= this.makeContext();
    if (this.ctx?.state === 'suspended') void this.ctx.resume();
  }

  /** Speaks `text`; a running answer is stopped first. Resolves when all audio is scheduled. */
  async play(text: string, lang: string, apiBase = ''): Promise<void> {
    this.stop();
    this.unlock();
    const ctx = this.ctx;
    if (!ctx || !text.trim()) return;
    const turn = ++this.turn;
    const abort = (this.abort = new AbortController());
    try {
      const res = await this.fetchFn(`${apiBase}/api/tts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, lang }),
        signal: abort.signal,
      });
      if (!res.ok || !res.body) return; // no voice: the text answer is on screen anyway
      const reader = (this.reader = res.body.getReader());
      const pcm = new PcmStream();
      this.nextStart = ctx.currentTime + 0.05;
      for (;;) {
        const { done, value } = await reader.read();
        if (done || turn !== this.turn) break;
        const samples = pcm.push(value);
        if (samples.length) this.schedule(ctx, samples, pcm.sampleRate, turn);
      }
    } catch {
      // aborted or offline: stay silent
    } finally {
      if (this.abort === abort) {
        this.abort = null;
        this.reader = null;
      }
      if (turn === this.turn && !this.sources.length) this.onSpeaking(false);
    }
  }

  /** Stops the current answer at once (mute button, new question, barge-in). */
  stop(): void {
    this.turn++;
    this.abort?.abort();
    this.abort = null;
    void this.reader?.cancel().catch(() => {});
    this.reader = null;
    const playing = this.sources.length > 0;
    for (const s of this.sources) {
      s.onended = null;
      try {
        s.stop();
      } catch {
        // already ended
      }
    }
    this.sources = [];
    if (playing) this.onSpeaking(false);
  }

  private schedule(ctx: AudioContext, samples: Float32Array, rate: number, turn: number): void {
    const buffer = ctx.createBuffer(1, samples.length, rate);
    buffer.getChannelData(0).set(samples);
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);
    const at = Math.max(this.nextStart, ctx.currentTime + 0.02);
    source.start(at);
    this.nextStart = at + buffer.duration;
    if (!this.sources.length) this.onSpeaking(true);
    this.sources.push(source);
    source.onended = () => {
      this.sources = this.sources.filter((s) => s !== source);
      if (!this.sources.length && turn === this.turn && !this.abort) this.onSpeaking(false);
    };
  }
}

/** Turns the bytes of a streamed WAV into float samples: reads the header, keeps odd bytes for later. */
export class PcmStream {
  sampleRate = 24000;
  private header: Uint8Array = new Uint8Array(0);
  private headerDone = false;
  private carry: number | null = null;

  push(bytes: Uint8Array): Float32Array {
    let data: Uint8Array = bytes;
    if (!this.headerDone) {
      const joined = concat(this.header, bytes);
      if (joined.length < 44) {
        this.header = joined;
        return new Float32Array(0);
      }
      this.sampleRate = new DataView(joined.buffer, joined.byteOffset).getUint32(24, true) || 24000;
      this.headerDone = true;
      data = joined.subarray(44);
    }
    if (this.carry !== null) data = concat(Uint8Array.of(this.carry), data);
    this.carry = data.length % 2 ? data[data.length - 1] : null;
    const n = Math.floor(data.length / 2);
    const view = new DataView(data.buffer, data.byteOffset, n * 2);
    const out = new Float32Array(n);
    for (let i = 0; i < n; i++) out[i] = view.getInt16(i * 2, true) / 32768;
    return out;
  }
}

function concat(a: Uint8Array, b: Uint8Array): Uint8Array {
  const out: Uint8Array = new Uint8Array(a.length + b.length);
  out.set(a);
  out.set(b, a.length);
  return out;
}

function defaultContext(): AudioContext | null {
  const Ctx = globalThis.AudioContext ?? (globalThis as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  return Ctx ? new Ctx() : null;
}
