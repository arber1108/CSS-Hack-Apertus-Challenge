import { SavedChat } from './chat-store';

/** One piece of a snippet; `hit` marks a search word (shown bold). */
export interface SnippetPart {
  text: string;
  hit: boolean;
}

export interface SearchHit {
  chat: SavedChat;
  score: number;
  /** A line from the chat around the first match in a message; empty when only the title matched. */
  snippet: SnippetPart[];
}

/** At most this many words of a query are used. */
const MAX_WORDS = 8;
/** Characters of a snippet before the first match and in total. */
const SNIPPET_BEFORE = 24;
const SNIPPET_LENGTH = 120;

/**
 * Search in the saved chats (CSS-66). Runs in the browser only, nothing is sent anywhere.
 *
 * - The query is split into words. A chat is a hit only if **every** word is found in it,
 *   in the title or in any question or answer.
 * - Upper/lower case and accents do not matter ("pramie" finds "Prämie"), and a word may be the
 *   beginning or a part of a longer word ("franch" finds "Franchise", "behalt" finds "Selbstbehalt").
 *   Numbers match with or without the thousands mark ("2500" finds "2'500").
 * - Order: a word found in the title counts more than one found in the text, the beginning of a
 *   word more than the middle, the whole query in one piece gives a bonus. Equal score: newest first.
 */
export function searchChats(chats: SavedChat[], query: string): SearchHit[] {
  const words = queryWords(query);
  if (!words.length) return [];
  const phrase = fold(query).trim().replace(/\s+/g, ' ');
  const hits: SearchHit[] = [];
  for (const chat of chats) {
    const title = fold(chat.title);
    const texts = chat.messages.map((m) => fold(m.text));
    let score = 0;
    let all = true;
    for (const word of words) {
      const re = wordPattern(word);
      const best = Math.max(rate(title, re, 8, 5), ...texts.map((t) => rate(t, re, 3, 1)));
      if (!best) {
        all = false;
        break;
      }
      score += best;
    }
    if (!all) continue;
    if (words.length > 1) {
      if (title.includes(phrase)) score += 4;
      else if (texts.some((t) => t.includes(phrase))) score += 2;
    }
    hits.push({ chat, score, snippet: snippet(chat, words) });
  }
  return hits.sort((a, b) => b.score - a.score || b.chat.updatedAt - a.chat.updatedAt);
}

/**
 * Lower case without accents, one character out for each character in (after NFC), so a
 * position in the folded text is the same position in the original text.
 */
export function fold(text: string): string {
  let out = '';
  for (const ch of text.normalize('NFC')) {
    const base = ch.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
    out += base.length === ch.length ? base : base.slice(0, ch.length).padEnd(ch.length, ' ');
  }
  return out;
}

/** The words of a query: folded, without punctuation at the edges, each once. */
export function queryWords(query: string): string[] {
  const words = fold(query)
    .split(/\s+/)
    .map((w) => w.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, ''))
    .filter(Boolean);
  return [...new Set(words)].slice(0, MAX_WORDS);
}

/** Matches the word anywhere in a folded text. Digits also match with a thousands mark (2'500). */
function wordPattern(word: string): RegExp {
  const chars = [...word].map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const body = /^\d+$/.test(word) ? chars.join("['’]?") : chars.join('');
  return new RegExp(body, 'gu');
}

/** `atStart` points if the word starts a word in `text`, `inside` if it is only part of one, else 0. */
function rate(text: string, re: RegExp, atStart: number, inside: number): number {
  let best = 0;
  for (const m of text.matchAll(re)) {
    if (startsWord(text, m.index)) return atStart;
    best = inside;
  }
  return best;
}

function startsWord(text: string, index: number): boolean {
  return index === 0 || !/[\p{L}\p{N}]/u.test(text[index - 1]);
}

/** The message with the most search words, cut around its first match, matches marked. */
function snippet(chat: SavedChat, words: string[]): SnippetPart[] {
  const patterns = words.map(wordPattern);
  let bestText = '';
  let bestCount = 0;
  // The first question is already shown as the title, so it is only used if nothing else matches.
  const first = chat.messages.find((m) => m.from === 'user');
  for (const m of [...chat.messages.filter((x) => x !== first), ...(first ? [first] : [])]) {
    const folded = fold(m.text);
    const count = patterns.filter((re) => folded.search(re) >= 0).length;
    if (count > bestCount && !(m === first && bestCount)) [bestText, bestCount] = [m.text.normalize('NFC'), count];
  }
  if (!bestCount) return [];

  const folded = fold(bestText);
  const ranges: [number, number][] = [];
  for (const re of patterns) for (const m of folded.matchAll(re)) ranges.push([m.index, m.index + m[0].length]);
  ranges.sort((a, b) => a[0] - b[0]);

  let from = Math.max(0, ranges[0][0] - SNIPPET_BEFORE);
  if (from > 0) {
    const space = bestText.indexOf(' ', from);
    if (space >= 0 && space < ranges[0][0]) from = space + 1;
  }
  const to = Math.min(bestText.length, from + SNIPPET_LENGTH);
  const parts: SnippetPart[] = [];
  const add = (text: string, hit: boolean) => {
    const clean = text.replace(/\s+/g, ' ');
    if (clean) parts.push({ text: clean, hit });
  };
  if (from > 0) add('… ', false);
  let pos = from;
  for (const [a, b] of ranges) {
    if (b <= pos || a >= to) continue;
    add(bestText.slice(pos, Math.max(a, pos)), false);
    add(bestText.slice(Math.max(a, pos), Math.min(b, to)), true);
    pos = Math.min(b, to);
  }
  add(bestText.slice(pos, to), false);
  if (to < bestText.length) add('…', false);
  return parts;
}
