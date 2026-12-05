/**
 * CSS-171: local end-of-speech detection from the level meter (no speech service, nothing sent).
 * Recording stops by itself after a clear pause, but only once the caller has spoken for a while,
 * so a short thinking pause at the start or in the middle does not cut the question short.
 */
export interface EndOfSpeechConfig {
  /** Level 0..1 (Recorder.level) at or above which a frame counts as speech. */
  speechLevel: number;
  /** Silence after speech that ends the recording, in ms. */
  pauseMs: number;
  /** Speech heard in total before an auto-stop is allowed, in ms. */
  minSpeechMs: number;
}

export const END_OF_SPEECH: EndOfSpeechConfig = { speechLevel: 0.3, pauseMs: 2200, minSpeechMs: 1000 };

export class EndOfSpeech {
  private speechMs = 0;
  private silentSince: number | null = null;
  private last: number | null = null;

  constructor(private readonly cfg: EndOfSpeechConfig = END_OF_SPEECH) {}

  /** Feed one meter reading; true once the caller has finished speaking. */
  update(level: number, now: number): boolean {
    const dt = this.last === null ? 0 : Math.min(now - this.last, 250);
    this.last = now;
    if (level >= this.cfg.speechLevel) {
      this.speechMs += dt;
      this.silentSince = null;
      return false;
    }
    this.silentSince ??= now;
    return this.speechMs >= this.cfg.minSpeechMs && now - this.silentSince >= this.cfg.pauseMs;
  }
}
