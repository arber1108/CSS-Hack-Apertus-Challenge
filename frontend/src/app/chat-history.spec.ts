import { TestBed } from '@angular/core/testing';

import { ChatHistory, daysAgo, formatWhen } from './chat-history';
import { CHAT_STORE, ChatStore, LocalChatStore, NO_CHAT_STORE, SavedChat } from './chat-store';
import { MemoryStorage } from './memory-storage.testing';

const DAY = 24 * 60 * 60 * 1000;

function chat(id: string, title: string, answer: string, age: number): SavedChat {
  const at = Date.now() - age;
  return {
    id,
    title,
    lang: 'de',
    createdAt: at,
    updatedAt: at,
    messages: [
      { id: 1, from: 'user', text: title },
      { id: 2, from: 'bot', text: answer },
    ],
  };
}

function filled(): ChatStore {
  const store = new LocalChatStore(new MemoryStorage());
  store.save(chat('a', 'Wie viel muss ich zahlen?', 'Ihre Franchise ist noch nicht erreicht.', 1000));
  store.save(chat('b', 'Was ist die Franchise?', 'Der Betrag, den Sie zuerst selber zahlen.', 2 * DAY));
  store.save(chat('c', 'Wie hoch ist die Prämie?', 'Sie hängt vom Wohnort ab.', 3 * DAY));
  store.save(chat('d', 'Was kostet das Spital?', 'CHF 15 pro Tag kommen dazu.', 10 * DAY));
  return store;
}

async function setup(store: ChatStore = filled(), lang = 'de') {
  TestBed.configureTestingModule({ imports: [ChatHistory], providers: [{ provide: CHAT_STORE, useValue: store }] });
  const fixture = TestBed.createComponent(ChatHistory);
  fixture.componentRef.setInput('lang', lang);
  const opened: string[] = [];
  const expanded: boolean[] = [];
  fixture.componentInstance.openChat.subscribe((id) => opened.push(id));
  fixture.componentInstance.expandedChange.subscribe((on) => expanded.push(on));
  await fixture.whenStable();
  const root = () => (fixture.nativeElement as HTMLElement).shadowRoot!;
  const titles = () => [...root().querySelectorAll('.title')].map((e) => e.textContent?.trim());
  const click = async (selector: string) => {
    root().querySelector<HTMLButtonElement>(selector)!.click();
    await fixture.whenStable();
  };
  const search = async (q: string) => {
    const input = root().querySelector<HTMLInputElement>('.search input')!;
    input.value = q;
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
  };
  return { fixture, store, root, titles, click, search, opened, expanded };
}

describe('ChatHistory (CSS-66)', () => {
  it('shows the 3 newest chats, folded, with a note that they stay on this device', async () => {
    const { root, titles } = await setup();
    expect(titles()).toEqual(['Wie viel muss ich zahlen?', 'Was ist die Franchise?', 'Wie hoch ist die Prämie?']);
    expect(root().querySelector('.toggle')?.textContent).toContain('Alle anzeigen');
    expect(root().querySelector('.search')).toBeNull();
    expect(root().querySelector('.delete')).toBeNull();
    expect(root().querySelector('.note')?.textContent).toContain('Nur auf diesem Gerät gespeichert.');
  });

  it('shows the empty state without a toggle when there is no chat', async () => {
    const { root } = await setup(new LocalChatStore(new MemoryStorage()));
    expect(root().querySelector('.empty')?.textContent).toContain('Noch keine Gespräche');
    expect(root().querySelector('.toggle')).toBeNull();
  });

  it('renders nothing when chats cannot be saved', async () => {
    const { root } = await setup(NO_CHAT_STORE);
    expect(root().querySelector('.card')).toBeNull();
  });

  it('tells the page which chat was picked', async () => {
    const { click, opened } = await setup();
    await click('.open');
    expect(opened).toEqual(['a']);
  });

  it('unfolds to all chats in groups with search and delete, and tells the page', async () => {
    const { root, titles, click, expanded } = await setup();
    await click('.toggle');
    expect(expanded).toEqual([true]);
    expect(titles().length).toBe(4);
    expect([...root().querySelectorAll('.group')].map((e) => e.textContent?.trim())).toEqual(['Heute', 'Diese Woche', 'Älter']);
    expect(root().querySelector('.search input')).not.toBeNull();
    expect(root().querySelectorAll('.delete').length).toBe(4);
    await click('.toggle');
    expect(expanded).toEqual([true, false]);
    expect(titles().length).toBe(3);
  });

  it('searches in titles and messages and marks the match in a snippet', async () => {
    const { root, titles, click, search } = await setup();
    await click('.toggle');
    await search('franchise');
    expect(titles()).toEqual(['Was ist die Franchise?', 'Wie viel muss ich zahlen?']);
    expect(root().querySelector('[role=status]')?.textContent).toContain('2 Treffer für «franchise»');
    expect(root().querySelectorAll('.row')[1].querySelector('strong')?.textContent).toBe('Franchise');

    await search('wohnort');
    expect(titles()).toEqual(['Wie hoch ist die Prämie?']);
    expect(root().querySelector('[role=status]')?.textContent).toContain('1 Treffer');

    await search('xyz');
    expect(titles()).toEqual([]);
    expect(root().querySelector('[role=status]')?.textContent).toContain('Keine Treffer für «xyz»');

    await click('.clear');
    expect(titles().length).toBe(4);
  });

  it('deletes one chat', async () => {
    const { store, titles, click } = await setup();
    await click('.toggle');
    await click('.delete');
    expect(store.list().map((c) => c.id)).toEqual(['b', 'c', 'd']);
    expect(titles().length).toBe(3);
  });

  it('deletes all chats only after a second click, then folds to the empty state', async () => {
    const { store, root, click, expanded } = await setup();
    await click('.toggle');
    await click('.delete-all');
    expect(store.list().length).toBe(4);
    expect(root().querySelector('.delete-all')?.textContent).toContain('Wirklich alle löschen?');
    await click('.delete-all');
    expect(store.list()).toEqual([]);
    expect(root().querySelector('.empty')).not.toBeNull();
    expect(expanded).toEqual([true, false]);
  });

  it('shows a chat the assistant saved while the page is open', async () => {
    const { fixture, store, titles } = await setup();
    store.save(chat('new', 'Neue Frage', 'Antwort', 0));
    await fixture.whenStable();
    expect(titles()[0]).toBe('Neue Frage');
  });

  it('is translated', async () => {
    const { root } = await setup(filled(), 'fr');
    expect(root().querySelector('h2')?.textContent).toContain('Dernières conversations');
  });
});

describe('formatWhen', () => {
  const now = new Date(2026, 11, 4, 22, 30);
  const at = (d: number, h = 18, m = 2) => new Date(2026, 11, d, h, m).getTime();
  const f = (time: number, style: Parameters<typeof formatWhen>[1]) => formatWhen(time, style, 'de', 'Heute', 'Gestern', now);

  it('counts calendar days, not 24-hour blocks', () => {
    expect(daysAgo(at(3, 23, 59), now)).toBe(1);
    expect(daysAgo(at(4, 0, 1), now)).toBe(0);
  });

  it('writes today, yesterday, this week and older dates as in the design', () => {
    expect(f(at(4, 22, 14), 'full')).toBe('Heute, 22:14');
    expect(f(at(4, 22, 14), 'time')).toBe('22:14');
    expect(f(at(3), 'full')).toBe('Gestern, 18:02');
    expect(f(at(2), 'week')).toBe('Mittwoch, 02.12.');
    expect(f(at(2), 'full')).toBe('02.12.2026');
    expect(f(at(3), 'day')).toBe('Gestern');
    expect(f(at(4), 'day')).toBe('Heute');
  });
});
