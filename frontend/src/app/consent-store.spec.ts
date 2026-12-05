import { CONSENT_KEY, CONSENT_MAX_AGE_MS, LocalConsentStore, browserConsentStore } from './consent-store';
import { CONSENT_VERSION } from './i18n';
import { MemoryStorage } from './memory-storage.testing';

/** A storage that throws on every access, like localStorage in a blocked or private window. */
class BlockedStorage extends MemoryStorage {
  override getItem(): string | null {
    throw new DOMException('blocked', 'SecurityError');
  }
  override setItem(): void {
    throw new DOMException('blocked', 'SecurityError');
  }
  override removeItem(): void {
    throw new DOMException('blocked', 'SecurityError');
  }
}

describe('LocalConsentStore (CSS-165)', () => {
  const t0 = Date.parse('2026-12-05T09:00:00Z');
  let storage: MemoryStorage;
  let now: number;
  const store = (version = CONSENT_VERSION) => new LocalConsentStore(storage, () => now, version);

  beforeEach(() => {
    storage = new MemoryStorage();
    now = t0;
  });

  it('has no consent until Accept', () => {
    expect(store().accepted()).toBe(false);
    expect(storage.length).toBe(0);
  });

  it('stores only the version and the time of Accept, under one key', () => {
    store().accept();
    expect(storage.length).toBe(1);
    expect(JSON.parse(storage.getItem(CONSENT_KEY)!)).toEqual({ version: CONSENT_VERSION, acceptedAt: '2026-12-05T09:00:00.000Z' });
    expect(store().accepted()).toBe(true);
  });

  it('is valid for less than 12 months, then asks again', () => {
    store().accept();
    now = t0 + CONSENT_MAX_AGE_MS - 1;
    expect(store().accepted()).toBe(true);
    now = t0 + CONSENT_MAX_AGE_MS;
    expect(store().accepted()).toBe(false);
  });

  it('asks again when the consent texts have a new version', () => {
    store('2026-12-05').accept();
    expect(store('2027-01-10').accepted()).toBe(false);
  });

  it('treats a time in the future as no consent', () => {
    now = t0 + 60_000;
    store().accept();
    now = t0;
    expect(store().accepted()).toBe(false);
  });

  it('treats a corrupt or incomplete value as no consent, without throwing', () => {
    for (const raw of ['{not json', 'null', '"yes"', '{}', `{"version":"${CONSENT_VERSION}"}`, `{"version":"${CONSENT_VERSION}","acceptedAt":"soon"}`]) {
      storage.setItem(CONSENT_KEY, raw);
      expect(store().accepted()).toBe(false);
    }
  });

  it('does not crash when storage is blocked or missing; nothing is remembered', () => {
    for (const s of [new BlockedStorage(), null]) {
      const blocked = new LocalConsentStore(s, () => now);
      expect(() => blocked.accept()).not.toThrow();
      expect(blocked.accepted()).toBe(false);
      expect(() => blocked.withdraw()).not.toThrow();
    }
  });

  it('withdraw deletes the record', () => {
    store().accept();
    store().withdraw();
    expect(storage.getItem(CONSENT_KEY)).toBeNull();
    expect(store().accepted()).toBe(false);
  });

  it('the browser store falls back to "no consent" when localStorage throws on access', () => {
    const desc = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
    Object.defineProperty(globalThis, 'localStorage', { configurable: true, get: () => { throw new DOMException('blocked', 'SecurityError'); } });
    try {
      const s = browserConsentStore();
      expect(s.accepted()).toBe(false);
      expect(() => s.accept()).not.toThrow();
      expect(s.accepted()).toBe(false);
    } finally {
      if (desc) Object.defineProperty(globalThis, 'localStorage', desc);
      else delete (globalThis as { localStorage?: Storage }).localStorage;
    }
  });
});
