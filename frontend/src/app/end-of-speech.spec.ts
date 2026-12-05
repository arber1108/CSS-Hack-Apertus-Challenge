import { EndOfSpeech } from './end-of-speech';

/** Feeds `ms` of a constant level in 80 ms steps (the meter's rate); returns the first stop time or null. */
function run(eos: EndOfSpeech, start: number, ms: number, level: number): number | null {
  for (let t = start; t < start + ms; t += 80) if (eos.update(level, t)) return t;
  return null;
}

describe('EndOfSpeech (CSS-171)', () => {
  it('stops after a clear pause once the caller has spoken', () => {
    const eos = new EndOfSpeech();
    expect(run(eos, 0, 3000, 0.6)).toBeNull();
    const stop = run(eos, 3000, 4000, 0.05);
    expect(stop).not.toBeNull();
    expect(stop! - 3000).toBeGreaterThanOrEqual(2200);
  });

  it('never stops on silence before any speech', () => {
    expect(run(new EndOfSpeech(), 0, 10000, 0.05)).toBeNull();
  });

  it('does not stop on a short thinking pause', () => {
    const eos = new EndOfSpeech();
    run(eos, 0, 2000, 0.6);
    expect(run(eos, 2000, 1500, 0.05)).toBeNull();
    expect(run(eos, 3500, 1000, 0.6)).toBeNull();
  });

  it('needs at least a second of speech before it may stop', () => {
    const eos = new EndOfSpeech();
    run(eos, 0, 400, 0.6); // a cough
    expect(run(eos, 400, 5000, 0.05)).toBeNull();
  });
});
