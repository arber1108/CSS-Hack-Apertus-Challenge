import { LocalChatStore, MAX_AGE_MS, MAX_CHATS, NO_CHAT_STORE, STORE_KEY, SavedChat, chatTitle, toSaved, LiveMessage } from './chat-store';
import { MemoryStorage } from './memory-storage.testing';

const DAY = 24 * 60 * 60 * 1000;

function chat(id: string, updatedAt: number, text = 'Frage'): SavedChat {
  return {
    id,
    title: text,
    lang: 'de',
    createdAt: updatedAt,
    updatedAt,
    messages: [
      { id: 1, from: 'user', text },
      { id: 2, from: 'bot', text: 'Antwort' },
    ],
  };
}

describe('LocalChatStore (CSS-66)', () => {
  it('saves, lists newest first, replaces by id and removes', () => {
    const storage = new MemoryStorage();
    const store = new LocalChatStore(storage, () => 10 * DAY);
    store.save(chat('a', 1 * DAY));
    store.save(chat('b', 2 * DAY));
    expect(store.list().map((c) => c.id)).toEqual(['b', 'a']);
    store.save(chat('a', 3 * DAY, 'neu'));
    expect(store.list().map((c) => c.id)).toEqual(['a', 'b']);
    expect(store.get('a')?.title).toBe('neu');
    store.remove('a');
    expect(store.list().map((c) => c.id)).toEqual(['b']);
    store.clear();
    expect(storage.getItem(STORE_KEY)).toBeNull();
  });

  it('keeps at most 20 chats and none older than 30 days', () => {
    const now = 100 * DAY;
    const store = new LocalChatStore(new MemoryStorage(), () => now);
    for (let i = 0; i < MAX_CHATS + 3; i++) store.save(chat(`c${i}`, now - i * 1000));
    expect(store.list().length).toBe(MAX_CHATS);
    expect(store.get('c0')).not.toBeNull();
    expect(store.get(`c${MAX_CHATS}`)).toBeNull();

    const old = new LocalChatStore(new MemoryStorage(), () => now);
    old.save(chat('old', now - MAX_AGE_MS - 1));
    old.save(chat('new', now - DAY));
    expect(old.list().map((c) => c.id)).toEqual(['new']);
  });

  it('drops the oldest chats when the storage is full', () => {
    const storage = new MemoryStorage();
    const store = new LocalChatStore(storage, () => 10 * DAY);
    store.save(chat('a', 1 * DAY, 'x'.repeat(200)));
    storage.quota = 800;
    store.save(chat('b', 2 * DAY, 'y'.repeat(200)));
    expect(store.list().map((c) => c.id)).toEqual(['b']);
  });

  it('ignores broken data and works without storage', () => {
    const storage = new MemoryStorage();
    storage.setItem(STORE_KEY, '{not json');
    expect(new LocalChatStore(storage).list()).toEqual([]);
    const none = new LocalChatStore(null);
    expect(none.enabled).toBe(false);
    none.save(chat('a', Date.now()));
    expect(none.list()).toEqual([]);
    expect(NO_CHAT_STORE.enabled).toBe(false);
  });
});

describe('toSaved and chatTitle (CSS-66, G6)', () => {
  it('keeps finished exchanges only and replaces questions with personal data', () => {
    const saved = toSaved(
      [
        { id: 1, from: 'bot', text: 'Kein Mikrofon', reply: { text: 'Kein Mikrofon', error: true } },
        { id: 2, from: 'user', text: 'AHV 756.1234.5678.97' },
        { id: 3, from: 'bot', text: 'Bitte keine Daten', reply: { text: '', personalDataDetected: true } },
        { id: 4, from: 'user', text: 'Server weg?' },
        { id: 5, from: 'bot', text: 'offline', reply: { text: 'offline', error: true } },
        { id: 6, from: 'user', text: 'Was ist die Franchise?' },
        { id: 7, from: 'bot', text: '…', pending: true },
      ],
      '[entfernt]',
    );
    expect(saved.map((m) => m.text)).toEqual(['[entfernt]', 'Bitte keine Daten']);
    expect(JSON.stringify(saved)).not.toContain('756');
  });

  it('never saves a PDF or its name, only the question (CSS-120)', () => {
    const user = { id: 1, from: 'user' as const, text: 'Wie ist die Musterabrechnung aufgeteilt?', via: 'bill' as const,
      attachment: { name: 'Anna-Beispiel-Rechnung.pdf', kind: 'pdf' as const, size: 43_720 }, pdf: 'JVBERi0xLjcK' };
    const saved = toSaved(
      [user as unknown as LiveMessage, { id: 2, from: 'bot', text: 'Sie zahlen CHF 570.', reply: { text: 'Sie zahlen CHF 570.' } }],
      '[entfernt]',
    );
    const json = JSON.stringify(saved);
    expect(saved[0]).toEqual({ id: 1, from: 'user', text: 'Wie ist die Musterabrechnung aufgeteilt?', via: 'bill' });
    expect(json).not.toContain('Anna-Beispiel');
    expect(json).not.toContain('JVBERi0');
    expect(json).not.toContain('attachment');
  });

  it('takes the first question, shortened, as the title', () => {
    expect(chatTitle([{ id: 1, from: 'user', text: '  Was   ist\\n die Franchise? ' }], 'Neu')).toBe('Was ist\\n die Franchise?');
    expect(chatTitle([{ id: 1, from: 'user', text: 'x'.repeat(100) }], 'Neu').length).toBe(60);
    expect(chatTitle([], 'Neu')).toBe('Neu');
  });
});
