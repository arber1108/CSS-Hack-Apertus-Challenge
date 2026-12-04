/** Thin wrapper around MediaRecorder. Audio stays in memory and is only sent to our own backend. */
export class Recorder {
  private recorder?: MediaRecorder;
  private stream?: MediaStream;
  private chunks: Blob[] = [];
  private startedAt = 0;

  static supported(): boolean {
    return typeof MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia;
  }

  async start(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    // Safari / iOS (Ionic) records mp4, Chrome and Firefox webm. The backend decodes both with ffmpeg.
    const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find((m) =>
      MediaRecorder.isTypeSupported(m),
    );
    this.recorder = new MediaRecorder(this.stream, mimeType ? { mimeType } : undefined);
    this.chunks = [];
    this.recorder.ondataavailable = (e) => e.data.size && this.chunks.push(e.data);
    this.recorder.start();
    this.startedAt = performance.now();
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

  private release(): void {
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = undefined;
    this.recorder = undefined;
    this.chunks = [];
  }
}
