/** Thin wrapper around MediaRecorder. Audio stays in memory and is only sent to our own backend. */
export class Recorder {
  private recorder?: MediaRecorder;
  private stream?: MediaStream;
  private chunks: Blob[] = [];
  private sliced = false;
  private startedAt = 0;
  private audioCtx?: AudioContext;
  private analyser?: AnalyserNode;
  private samples?: Uint8Array<ArrayBuffer>;

  static supported(): boolean {
    return typeof MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia;
  }

  async start(): Promise<void> {
    // Create the meter's AudioContext while still inside the tap: Safari and Chrome keep it
    // suspended if it is created after the await below.
    this.openMeter();
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      this.release();
      throw e;
    }
    // Safari / iOS (Ionic) records mp4, Chrome and Firefox webm. The backend decodes both with ffmpeg.
    const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find((m) =>
      MediaRecorder.isTypeSupported(m),
    );
    this.recorder = new MediaRecorder(this.stream, mimeType ? { mimeType } : undefined);
    this.chunks = [];
    this.recorder.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    // CSS-171: webm in 1 s slices, so the audio so far can be sent for a provisional transcript.
    // Safari's mp4 keeps one piece (no provisional text there), so its final file does not change.
    this.sliced = this.recorder.mimeType.includes('webm');
    if (this.sliced) this.recorder.start(1000);
    else this.recorder.start();
    this.startedAt = performance.now();
    this.connectMeter(this.stream);
  }

  /** Stops and returns the recording, or null if nothing was recorded. */
  stop(): Promise<{ audio: Blob; filename: string; seconds: number } | null> {
    const rec = this.recorder;
    if (!rec || rec.state === 'inactive') {
      this.release();
      return Promise.resolve(null);
    }
    return new Promise((resolve) => {
      rec.onstop = () => {
        const type = rec.mimeType || 'audio/webm';
        const audio = new Blob(this.chunks, { type });
        const ext = type.includes('mp4') ? 'mp4' : 'webm';
        const seconds = (performance.now() - this.startedAt) / 1000;
        this.release();
        resolve(audio.size ? { audio, filename: `question.${ext}`, seconds } : null);
      };
      rec.stop();
    });
  }

  cancel(): void {
    if (this.recorder && this.recorder.state !== 'inactive') {
      this.recorder.onstop = null;
      this.recorder.stop();
    }
    this.release();
  }

  /** CSS-171: the audio recorded so far (webm only), for a provisional transcript. Stays in memory. */
  snapshot(): { audio: Blob; filename: string } | null {
    const rec = this.recorder;
    if (!this.sliced || !rec || rec.state !== 'recording' || !this.chunks.length) return null;
    return { audio: new Blob(this.chunks, { type: rec.mimeType || 'audio/webm' }), filename: 'partial.webm' };
  }

  /** Seconds since the recording started. */
  elapsed(): number {
    return this.recorder ? (performance.now() - this.startedAt) / 1000 : 0;
  }

  /** Current loudness 0..1 for the level bars (CSS-69). 0 if the browser has no Web Audio. */
  level(): number {
    if (!this.analyser || !this.samples) return 0;
    this.analyser.getByteTimeDomainData(this.samples);
    let sum = 0;
    for (const v of this.samples) sum += ((v - 128) / 128) ** 2;
    // RMS of normal speech is about 0.01-0.2; the square root lifts quiet voices, silence stays low.
    return Math.min(1, Math.sqrt(Math.sqrt(sum / this.samples.length)) * 2);
  }

  private openMeter(): void {
    try {
      const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!Ctx) return;
      this.audioCtx = new Ctx();
      void this.audioCtx.resume().catch(() => undefined);
    } catch {
      this.audioCtx = undefined;
    }
  }

  /** Taps the microphone stream for the level bars only; nothing is stored or sent. */
  private connectMeter(stream: MediaStream): void {
    if (!this.audioCtx) return;
    try {
      this.analyser = this.audioCtx.createAnalyser();
      this.analyser.fftSize = 512;
      this.samples = new Uint8Array(this.analyser.fftSize);
      this.audioCtx.createMediaStreamSource(stream).connect(this.analyser);
    } catch {
      this.analyser = this.samples = undefined;
    }
  }

  private release(): void {
    void this.audioCtx?.close().catch(() => undefined);
    this.audioCtx = this.analyser = this.samples = undefined;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = undefined;
    this.recorder = undefined;
    this.chunks = [];
    this.sliced = false;
  }
}
