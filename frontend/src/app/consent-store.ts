import { InjectionToken } from '@angular/core';

import { CONSENT_VERSION } from './i18n';

/**
 * Remembered consent (CSS-165, G6). Only "Accept" is remembered, only in the user's browser
 * (`localStorage`, never a cookie, never sent to the server). One record under one key:
 * `{"version": CONSENT_VERSION, "acceptedAt": "<ISO time>"}`, nothing else (no user id).
 * "Decline" writes nothing, so the banner asks again at the next chat.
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
  ) {}

  accepted(): boolean {
    try {
      const raw = this.storage?.getItem(CONSENT_KEY);
      if (!raw) return false;
      const rec = JSON.parse(raw) as Partial<ConsentRecord> | null;
      if (!rec || rec.version !== this.version || typeof rec.acceptedAt !== 'string') return false;
      const at = Date.parse(rec.acceptedAt);
      const age = this.now() - at;
      return Number.isFinite(at) && age >= 0 && age < CONSENT_MAX_AGE_MS;
    } catch {
      // Corrupt value or blocked storage: no consent, the banner shows.
      return false;
    }
  }

  accept(): void {
    const rec: ConsentRecord = { version: this.version, acceptedAt: new Date(this.now()).toISOString() };
    try {
      this.storage?.setItem(CONSENT_KEY, JSON.stringify(rec));
    } catch {
      /* storage blocked or full: consent stays in memory for this visit only */
    }
  }

  withdraw(): void {
    try {
      this.storage?.removeItem(CONSENT_KEY);
    } catch {
      /* storage blocked: nothing was stored */
    }
  }
}

export function browserConsentStore(): ConsentStore {
  try {
    return new LocalConsentStore(globalThis.localStorage ?? null);
  } catch {
    // Some browsers throw on access to localStorage when storage is blocked.
    return new LocalConsentStore(null);
  }
}
