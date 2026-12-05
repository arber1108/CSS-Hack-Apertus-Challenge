import { CONSENT_COOKIE, CONSENT_KEY, CONSENT_MAX_AGE_MS, CookieJar, LocalConsentStore, browserConsentStore } from './consent-store';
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

  it('the browser store does not crash when localStorage throws on access; the cookie still remembers Accept (CSS-188)', () => {
    const desc = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
    Object.defineProperty(globalThis, 'localStorage', { configurable: true, get: () => { throw new DOMException('blocked', 'SecurityError'); } });
    try {
      const s = browserConsentStore();
      expect(s.accepted()).toBe(false);
      expect(() => s.accept()).not.toThrow();
      expect(s.accepted()).toBe(true);
      expect(document.cookie).toContain(`${CONSENT_COOKIE}=`);
      s.withdraw();
      expect(s.accepted()).toBe(false);
      expect(document.cookie).not.toContain(`${CONSENT_COOKIE}=`);
    } finally {
      document.cookie = `${CONSENT_COOKIE}=; Max-Age=0; Path=/`;
      if (desc) Object.defineProperty(globalThis, 'localStorage', desc);
      else delete (globalThis as { localStorage?: Storage }).localStorage;
    }
  });
});

/** A cookie jar like document.cookie: one value per name, Max-Age=0 deletes. */
class FakeJar implements CookieJar {
  readonly set: string[] = [];
  private readonly values = new Map<string, string>();
  read(): string {
    return [...this.values].map(([k, v]) => `${k}=${v}`).join('; ');
  }
  write(cookie: string): void {
    this.set.push(cookie);
    const [pair, ...attrs] = cookie.split(';').map((c) => c.trim());
    const [name, value] = [pair.slice(0, pair.indexOf('=')), pair.slice(pair.indexOf('=') + 1)];
    if (attrs.includes('Max-Age=0')) this.values.delete(name);
    else this.values.set(name, value);
  }
}

describe('Consent cookie (CSS-188)', () => {
  const t0 = Date.parse('2026-12-05T09:00:00Z');
  let now: number;
  let jar: FakeJar;
  /** Each "port" has its own localStorage, like the browser; the cookie jar is shared by the host. */
  const onPort = (storage: MemoryStorage, version = CONSENT_VERSION, secure = false) =>
    new LocalConsentStore(storage, () => now, version, jar, secure);

  beforeEach(() => {
    now = t0;
    jar = new FakeJar();
  });

  it('Accept writes one first-party cookie with only the version and the time, for 12 months', () => {
    onPort(new MemoryStorage()).accept();
    expect(jar.set).toHaveLength(1);
    expect(jar.set[0]).toBe(`${CONSENT_COOKIE}=${encodeURIComponent(`${CONSENT_VERSION}|2026-12-05T09:00:00.000Z`)}; Max-Age=31536000; Path=/; SameSite=Lax`);
    onPort(new MemoryStorage(), CONSENT_VERSION, true).accept();
    expect(jar.set[1]).toContain('; Secure');
  });

  it('remembers Accept on another port of the same host (own localStorage, shared cookie)', () => {
    onPort(new MemoryStorage()).accept();
    expect(onPort(new MemoryStorage()).accepted()).toBe(true);
  });

  it('Decline writes nothing, so the banner asks again', () => {
    expect(onPort(new MemoryStorage()).accepted()).toBe(false);
    expect(jar.set).toEqual([]);
  });

  it('the cookie follows the same rules: version and 12 months', () => {
    onPort(new MemoryStorage()).accept();
    expect(onPort(new MemoryStorage(), '2027-01-10').accepted()).toBe(false);
    now = t0 + CONSENT_MAX_AGE_MS;
    expect(onPort(new MemoryStorage()).accepted()).toBe(false);
  });

  it('withdraw deletes the cookie and the localStorage record', () => {
    const storage = new MemoryStorage();
    onPort(storage).accept();
    onPort(storage).withdraw();
    expect(jar.read()).toBe('');
    expect(storage.getItem(CONSENT_KEY)).toBeNull();
    expect(onPort(new MemoryStorage()).accepted()).toBe(false);
  });

  it('a corrupt cookie is no consent, without throwing', () => {
    for (const v of ['%E0%A4%A', 'nonsense', `${CONSENT_VERSION}|soon`, '|']) {
      jar = new FakeJar();
      jar.write(`${CONSENT_COOKIE}=${v}; Path=/`);
      expect(onPort(new MemoryStorage()).accepted()).toBe(false);
    }
  });
});
