import { ScrollMessage, scrollAfterChange } from './scroll-rules';

const user = (id: number, text = 'Frage'): ScrollMessage => ({ id, from: 'user', text });
const bot = (id: number, extra: Partial<ScrollMessage> = {}): ScrollMessage => ({ id, from: 'bot', text: 'Antwort', ...extra });
const view = (atBottom = true, lastTallerThanView = false) => ({ atBottom, lastTallerThanView });

describe('scrollAfterChange (CSS-114)', () => {
  it('goes to the bottom for a new user message with the loading bubble', () => {
    const prev = [user(1), bot(2)];
    expect(scrollAfterChange(prev, [...prev, user(3), bot(4, { pending: true })], view(false))).toEqual({ kind: 'bottom' });
  });

  it('goes to the bottom when a chat is opened or the first question is asked', () => {
    expect(scrollAfterChange([], [user(1), bot(2), user(3), bot(4)], view())).toEqual({ kind: 'bottom' });
    expect(scrollAfterChange([user(9), bot(10)], [user(1), bot(2)], view(false))).toEqual({ kind: 'bottom' });
    expect(scrollAfterChange([], [user(1), bot(2, { pending: true })], view())).toEqual({ kind: 'bottom' });
  });

  it('goes to the start of a finished answer, long or short', () => {
    const prev = [user(1), bot(2, { pending: true })];
    expect(scrollAfterChange(prev, [user(1), bot(2)], view(true, true))).toEqual({ kind: 'top-of', id: 2 });
    expect(scrollAfterChange(prev, [user(1), bot(2)], view(false, false))).toEqual({ kind: 'top-of', id: 2 });
  });

  it('goes to the start of a bot message that is added finished (an error, a fixed text)', () => {
    const prev = [user(1), bot(2)];
    expect(scrollAfterChange(prev, [...prev, bot(3)], view())).toEqual({ kind: 'top-of', id: 3 });
    // Question and answer in one update (a fast fixed reply).
    expect(scrollAfterChange(prev, [...prev, user(3), bot(4)], view())).toEqual({ kind: 'top-of', id: 4 });
  });

  it('follows a streamed answer at the bottom while it fits, then pins its start once and stops', () => {
    const a = [user(1), bot(2, { pending: true, partial: 'Ein Satz.' })];
    const b = [user(1), bot(2, { pending: true, partial: 'Ein Satz. Noch einer.' })];
    expect(scrollAfterChange(a, b, view(true, false))).toEqual({ kind: 'bottom' });
    expect(scrollAfterChange(a, b, view(true, true))).toEqual({ kind: 'top-of', id: 2 });
    // After that the reader is no longer at the bottom: the view stays.
    expect(scrollAfterChange(a, b, view(false, true))).toEqual({ kind: 'none' });
  });

  it('leaves a streamed answer where the reader is when it finishes away from the bottom', () => {
    const a = [user(1), bot(2, { pending: true, partial: 'Lang …' })];
    expect(scrollAfterChange(a, [user(1), bot(2)], view(false, true))).toEqual({ kind: 'none' });
    expect(scrollAfterChange(a, [user(1), bot(2)], view(true, false))).toEqual({ kind: 'top-of', id: 2 });
  });

  it('does not move for other changes (feedback, read aloud) or an empty chat', () => {
    const prev = [user(1), bot(2)];
    expect(scrollAfterChange(prev, [user(1), { ...bot(2), text: 'Antwort' }], view())).toEqual({ kind: 'none' });
    expect(scrollAfterChange(prev, [], view())).toEqual({ kind: 'none' });
  });
});
