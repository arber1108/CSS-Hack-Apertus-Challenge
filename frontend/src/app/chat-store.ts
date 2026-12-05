import { InjectionToken } from '@angular/core';

import { BotReply } from './chat-backend';
import { Lang } from './i18n';

/** One message as it is saved (CSS-66). Same shape as the widget's ChatMessage. */
export interface SavedMessage {
  id: number;
  from: 'user' | 'bot';
  text: string;
  /** A PDF demo question may be saved, but the attachment itself is never persisted. */
  via?: 'voice' | 'file' | 'text' | 'bill';
  reply?: BotReply;
  /** CSS-81: this bot message re-explains the answer before it in simpler words. */
  simpler?: boolean;
  /** CSS-81: "Einfacher erklären" was used on this answer (the button stays off). */
  simplify?: 'done';
}

/** One saved chat: shown as one row in the chat list. */
export interface SavedChat {
  id: string;
  /** First question, shortened (personal data already replaced). */
  title: string;
  lang: Lang;
  createdAt: number;
  updatedAt: number;
  messages: SavedMessage[];
}

/**
 * Where past chats are kept (CSS-66, arc42 AD16). Only in the user's browser, never on the server.
 * Behind one interface so the storage can be swapped or turned off (`save-chats="off"`).
 */
export interface ChatStore {
  /** False when nothing can be saved (storage blocked, or turned off): the widget hides the list. */
  readonly enabled: boolean;
  /** All chats, newest first. Old and surplus chats are removed on the way. */
  list(): SavedChat[];
  get(id: string): SavedChat | null;
  /** Insert or replace one chat by id. */
  save(chat: SavedChat): void;
  remove(id: string): void;
  clear(): void;
}

export const CHAT_STORE = new InjectionToken<ChatStore>('CHAT_STORE', {
  providedIn: 'root',
  factory: () => browserChatStore(),
});

/** Storage key; the prefix keeps it apart from the host app (myCSS) on the same origin. */
export const STORE_KEY = 'css-voicebot:chats:v1';
/** At most this many chats are kept; the oldest go first. */
export const MAX_CHATS = 20;
/** Chats not touched for this long are removed. */
export const MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
/** Fired on `window` after every change, so the chat history on the page can refresh. */
export const CHATS_CHANGED = 'css-voicebot:chats-changed';
/** Length of a chat title in the list. */
export const TITLE_LENGTH = 60;

/**
 * localStorage implementation: stays in this browser, is never sent to the server (unlike a cookie),
 * and holds a few MB (a cookie holds ~4 KB). One JSON array under one key.
 */
export class LocalChatStore implements ChatStore {
  readonly enabled: boolean;

  constructor(
    private readonly storage: Storage | null,
    private readonly now: () => number = Date.now,
  ) {
    this.enabled = !!storage && canWrite(storage);
  }

  list(): SavedChat[] {
    if (!this.enabled) return [];
    const all = this.read();
    const kept = prune(all, this.now());
    if (kept.length !== all.length) this.write(kept);
    return kept;
  }

  get(id: string): SavedChat | null {
    return this.list().find((c) => c.id === id) ?? null;
  }

  save(chat: SavedChat): void {
    if (!this.enabled) return;
    const others = this.read().filter((c) => c.id !== chat.id);
    this.write(prune([chat, ...others], this.now()));
  }

  remove(id: string): void {
    if (!this.enabled) return;
    this.write(this.read().filter((c) => c.id !== id));
  }

  clear(): void {
    if (!this.enabled) return;
    try {
      this.storage!.removeItem(STORE_KEY);
    } catch {
      /* storage blocked: nothing to delete */
    }
    changed();
  }

  private read(): SavedChat[] {
    try {
      const raw = this.storage!.getItem(STORE_KEY);
      const data: unknown = raw ? JSON.parse(raw) : [];
      return Array.isArray(data) ? data.filter(isChat) : [];
    } catch {
      return [];
    }
  }

  private write(chats: SavedChat[]): void {
    // Full storage: drop the oldest chats until it fits; give up on the last one.
    for (let list = chats; list.length; list = list.slice(0, -1)) {
      try {
        this.storage!.setItem(STORE_KEY, JSON.stringify(list));
        changed();
        return;
      } catch {
        /* quota: try with one chat fewer */
      }
    }
    this.clear();
  }
}

/** A store that saves nothing (turned off, or no storage in this browser). */
export const NO_CHAT_STORE: ChatStore = {
  enabled: false,
  list: () => [],
  get: () => null,
  save: () => undefined,
  remove: () => undefined,
  clear: () => undefined,
};

export function browserChatStore(): ChatStore {
  try {
    return new LocalChatStore(globalThis.localStorage ?? null);
  } catch {
    // Some browsers throw on access to localStorage when storage is blocked.
    return NO_CHAT_STORE;
  }
}

/** Newest first, at most MAX_CHATS, none older than MAX_AGE_MS, none without messages. */
export function prune(chats: SavedChat[], now: number): SavedChat[] {
  return chats
    .filter((c) => c.messages.length && now - c.updatedAt <= MAX_AGE_MS)
    .sort((a, b) => b.updatedAt - a.updatedAt)
    .slice(0, MAX_CHATS);
}

/** First user question, on one line and shortened, as the chat's title. */
export function chatTitle(messages: SavedMessage[], fallback: string): string {
  const first = messages.find((m) => m.from === 'user' && m.text.trim());
  const text = (first?.text ?? fallback).replace(/\s+/g, ' ').trim();
  return text.length > TITLE_LENGTH ? text.slice(0, TITLE_LENGTH - 1).trimEnd() + '…' : text;
}

/** A message as the widget holds it: may still be waiting for its answer. */
export type LiveMessage = Omit<SavedMessage, 'simplify'> & { pending?: boolean; simplify?: 'loading' | 'done' };

/**
 * What is saved of a chat (G6). Only finished exchanges (question + answer) are kept: pending and
 * failed answers and their question are left out. A question the bot flagged as personal data is
 * saved as `placeholder`, never in its original wording.
 */
export function toSaved(messages: LiveMessage[], placeholder: string): SavedMessage[] {
  const out: SavedMessage[] = [];
  for (let i = 0; i + 1 < messages.length; i++) {
    const [user, bot] = [messages[i], messages[i + 1]];
    if (user.from !== 'user' || bot.from !== 'bot') continue;
    i++;
    if (bot.pending || bot.reply?.error) continue;
    const flagged = !!bot.reply?.personalDataDetected || bot.reply?.handover?.reason === 'personal_data';
    out.push(
      { id: user.id, from: 'user', text: flagged ? placeholder : user.text, ...(user.via ? { via: user.via } : {}) },
      {
        id: bot.id, from: 'bot', text: bot.text, ...(bot.reply ? { reply: bot.reply } : {}),
        ...(bot.simplify === 'done' ? { simplify: 'done' as const } : {}),
      },
    );
    // CSS-81: the simpler re-explanation sits right after its answer, without a user turn of its own.
    for (let next = messages[i + 1]; next?.from === 'bot' && next.simpler; next = messages[i + 1]) {
      i++;
      if (next.pending || next.reply?.error) continue;
      out.push({ id: next.id, from: 'bot', text: next.text, simpler: true, ...(next.reply ? { reply: next.reply } : {}) });
    }
  }
  return out;
}

export function newChatId(): string {
  const c = globalThis.crypto;
  return c?.randomUUID ? c.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

function changed(): void {
  try {
    globalThis.dispatchEvent?.(new Event(CHATS_CHANGED));
  } catch {
    /* no window (tests on the server): nobody to tell */
  }
}

function canWrite(storage: Storage): boolean {
  try {
    const probe = `${STORE_KEY}:probe`;
    storage.setItem(probe, '1');
    storage.removeItem(probe);
    return true;
  } catch {
    return false;
  }
}

function isChat(c: unknown): c is SavedChat {
  const x = c as SavedChat;
  return !!x && typeof x.id === 'string' && typeof x.updatedAt === 'number' && Array.isArray(x.messages);
}
