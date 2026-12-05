/**
 * Where the chat scrolls after the message list changed (CSS-114). Pure: the component measures the
 * view and applies the result.
 *
 * - A new user message, the loading bubble, or a chat that was opened: to the bottom.
 * - A finished bot answer: to the top of that answer, so a long one is read from its first line
 *   (a short one ends up fully visible anyway, the scroll position cannot pass the bottom). A streamed
 *   answer the reader has moved away from the bottom of is left alone.
 * - An answer that is still streamed (CSS-96): follow the bottom while the reader is at the bottom and
 *   the answer still fits; once it is taller than the view, put its top at the top once and stop.
 * - Anything else (feedback, read-aloud state, ...): stay where the reader is.
 */
export interface ScrollMessage {
  id: number;
  from: 'user' | 'bot';
  pending?: boolean;
  partial?: string;
  text: string;
}

export type ScrollAction = { kind: 'bottom' } | { kind: 'top-of'; id: number } | { kind: 'none' };

export interface ScrollView {
  /** The reader was at (or near) the bottom before this change. */
  atBottom: boolean;
  /** The last message is taller than the visible part of the chat. */
  lastTallerThanView: boolean;
}

const NONE: ScrollAction = { kind: 'none' };
const BOTTOM: ScrollAction = { kind: 'bottom' };

export function scrollAfterChange(prev: readonly ScrollMessage[], next: readonly ScrollMessage[], view: ScrollView): ScrollAction {
  if (!next.length) return NONE;
  const last = next[next.length - 1];
  // Another chat (opened from the list, or a new one): the reader comes back to the latest message.
  if (!prev.length || prev[0].id !== next[0].id) return BOTTOM;
  if (next.length > prev.length) {
    const added = next.slice(prev.length);
    // A question answered within the same update (a fast fixed reply): the start of that answer.
    if (last.from === 'bot' && !last.pending) return { kind: 'top-of', id: last.id };
    if (added.some((m) => m.from === 'user' || m.pending)) return BOTTOM;
    return { kind: 'top-of', id: added[0].id };
  }
  const before = prev.find((m) => m.id === last.id);
  if (!before || last.from !== 'bot') return NONE;
  if (before.pending && !last.pending) {
    // A streamed answer the reader already scrolled in stays where it is; otherwise show its start.
    return before.partial && !view.atBottom ? NONE : { kind: 'top-of', id: last.id };
  }
  if (last.pending && (before.partial !== last.partial || before.text !== last.text)) {
    if (!view.atBottom) return NONE;
    return view.lastTallerThanView ? { kind: 'top-of', id: last.id } : BOTTOM;
  }
  return NONE;
}
