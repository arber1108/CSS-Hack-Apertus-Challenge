import { InjectionToken } from '@angular/core';

import { CONSENT_VERSION } from './i18n';

/**
 * Remembered consent (CSS-165, CSS-188, G6). Only "Accept" is remembered, only in the user's browser:
 * one `localStorage` record under one key, `{"version": CONSENT_VERSION, "acceptedAt": "<ISO time>"}`,
 * and since CSS-188 (Alperen, 5 Dec) the same two values in a first-party cookie, so the consent also
 * holds when the page is opened on another port of the same host (localStorage is per port, a cookie
 * is not). Nothing else (no user id). The browser sends the cookie with requests to our host; the
 * server ignores it and logs nothing. "Decline" writes nothing, so the banner asks again at the next chat.
 */
export interface ConsentStore {
  /** True when an "Accept" for the current consent texts is stored and is younger than 12 months. */
  accepted(): boolean;
  /** Remembers "Accept". Blocked storage: nothing is saved, consent lives in memory for this visit. */
  accept(): void;
  /** Withdraws consent: deletes the record. */
  withdraw(): void;
}

export const CONSENT_STORE = new InjectionToken<ConsentStore>('CONSENT_STORE', {
  providedIn: 'root',
  factory: () => browserConsentStore(),
});

/** Storage key, same style as the saved chats (`css-voicebot:chats:v1`, CSS-66). */
export const CONSENT_KEY = 'css-voicebot:consent:v1';
/** CSS-188: cookie with the same record, `<version>|<acceptedAt>`, path `/`, SameSite=Lax, 12 months. */
export const CONSENT_COOKIE = 'css_voicebot_consent';

/** Where the cookie lives: `document.cookie` in the browser, a fake in tests. */
export interface CookieJar {
  /** All cookies, as `document.cookie` returns them (`a=1; b=2`). */
  read(): string;
  /** Sets one cookie, as `document.cookie = ...` does. */
  write(cookie: string): void;
}
/** An "Accept" counts for at most 12 months (365 days); then the banner asks again. */
export const CONSENT_MAX_AGE_MS = 365 * 24 * 60 * 60 * 1000;

export interface ConsentRecord {
  version: string;
  acceptedAt: string;
}

export class LocalConsentStore implements ConsentStore {
  constructor(
    private readonly storage: Storage | null,
    private readonly now: () => number = Date.now,
    private readonly version: string = CONSENT_VERSION,
    /** CSS-188: the cookie copy; null keeps only localStorage (tests, no document). */
    private readonly cookies: CookieJar | null = null,
    private readonly secure = false,
  ) {}

  accepted(): boolean {
    return this.valid(this.fromStorage()) || this.valid(this.fromCookie());
  }

  accept(): void {
    const rec: ConsentRecord = { version: this.version, acceptedAt: new Date(this.now()).toISOString() };
    try {
      this.storage?.setItem(CONSENT_KEY, JSON.stringify(rec));
    } catch {
      /* storage blocked or full: the cookie (if any) still remembers it */
    }
    this.setCookie(encodeURIComponent(`${rec.version}|${rec.acceptedAt}`), Math.floor(CONSENT_MAX_AGE_MS / 1000));
  }

  withdraw(): void {
    try {
      this.storage?.removeItem(CONSENT_KEY);
    } catch {
      /* storage blocked: nothing was stored */
    }
    this.setCookie('', 0);
  }

  /** True for a record of the current version that is younger than 12 months. */
  private valid(rec: Partial<ConsentRecord> | null): boolean {
    if (!rec || rec.version !== this.version || typeof rec.acceptedAt !== 'string') return false;
    const at = Date.parse(rec.acceptedAt);
    const age = this.now() - at;
    return Number.isFinite(at) && age >= 0 && age < CONSENT_MAX_AGE_MS;
  }

  private fromStorage(): Partial<ConsentRecord> | null {
    try {
      const raw = this.storage?.getItem(CONSENT_KEY);
      return raw ? (JSON.parse(raw) as Partial<ConsentRecord> | null) : null;
    } catch {
      // Corrupt value or blocked storage: no consent from here.
      return null;
    }
  }

  private fromCookie(): Partial<ConsentRecord> | null {
    try {
      const pair = (this.cookies?.read() ?? '').split(';').map((c) => c.trim()).find((c) => c.startsWith(`${CONSENT_COOKIE}=`));
      if (!pair) return null;
      const [version, acceptedAt] = decodeURIComponent(pair.slice(CONSENT_COOKIE.length + 1)).split('|');
      return version && acceptedAt ? { version, acceptedAt } : null;
    } catch {
      return null;
    }
  }

  private setCookie(value: string, maxAge: number): void {
    try {
      this.cookies?.write(`${CONSENT_COOKIE}=${value}; Max-Age=${maxAge}; Path=/; SameSite=Lax${this.secure ? '; Secure' : ''}`);
    } catch {
      /* cookies blocked: localStorage (if any) still remembers it */
    }
  }
}

/** `document.cookie` as a CookieJar, or null without a document. */
export function documentCookies(): CookieJar | null {
  const doc = globalThis.document;
  if (!doc) return null;
  return { read: () => doc.cookie, write: (cookie) => { doc.cookie = cookie; } };
}

export function browserConsentStore(): ConsentStore {
  const cookies = documentCookies();
  const secure = globalThis.location?.protocol === 'https:';
  let storage: Storage | null = null;
  try {
    storage = globalThis.localStorage ?? null;
  } catch {
    // Some browsers throw on access to localStorage when storage is blocked: the cookie still works.
  }
  return new LocalConsentStore(storage, Date.now, CONSENT_VERSION, cookies, secure);
}
