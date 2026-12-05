import { NgTemplateOutlet } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  OnDestroy,
  ViewEncapsulation,
  computed,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';

import { SearchHit, SnippetPart, searchChats } from './chat-search';
import { CHATS_CHANGED, CHAT_STORE, SavedChat, STORE_KEY } from './chat-store';
import { Lang, texts, toLang } from './i18n';

/** Chats shown before "Alle anzeigen". */
export const RECENT_CHATS = 3;

interface Row {
  chat: SavedChat;
  /** Line under the title: date, or date and time. */
  meta: string;
  snippet: SnippetPart[];
}

interface Group {
  label: string;
  rows: Row[];
}

/**
 * Past chats on the host page (CSS-66, Figma screens 1 to 1d): the newest few, unfolded a list of
 * all with search and delete. Exported as the custom element `<css-voicebot-history>` (main.ts).
 * It only reads the browser storage (`ChatStore`); nothing is sent to the server.
 */
@Component({
  selector: 'css-voicebot-history-view',
  imports: [NgTemplateOutlet],
  templateUrl: './chat-history.html',
  styleUrls: ['./tokens.css', './chat-history.css'],
  encapsulation: ViewEncapsulation.ShadowDom,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatHistory implements OnDestroy {
  private readonly store = inject(CHAT_STORE);

  /** Attribute `lang`: de | fr | it. */
  readonly lang = input('de');
  /** Event `open-chat`: a chat was picked; `detail` is its id (pass it to `<css-voicebot chat-id>`). */
  readonly openChat = output<string>({ alias: 'open-chat' });
  /** Event `expanded-change`: the list was unfolded (`detail` true) or folded, so the page can make room. */
  readonly expandedChange = output<boolean>({ alias: 'expanded-change' });

  protected readonly enabled = this.store.enabled;
  protected readonly activeLang = computed<Lang>(() => toLang(this.lang()));
  protected readonly t = computed(() => texts(this.activeLang()));
  protected readonly chats = signal<SavedChat[]>(this.store.list());
  protected readonly expanded = signal(false);
  protected readonly query = signal('');
  /** "Alle löschen" asks once more before it deletes. */
  protected readonly confirmAll = signal(false);

  protected readonly searching = computed(() => this.expanded() && !!this.query().trim());
  protected readonly recent = computed(() => this.chats().slice(0, RECENT_CHATS).map((c) => this.row(c, 'full')));
  protected readonly hits = computed(() =>
    this.searching() ? searchChats(this.chats(), this.query()).map((h) => this.hitRow(h)) : [],
  );
  protected readonly groups = computed(() => this.group(this.chats()));
  protected readonly hitsLine = computed(() => {
    const n = this.hits().length;
    const text = n === 0 ? this.t().noHits : n === 1 ? this.t().hitsOne : this.t().hitsMany;
    return text.replace('{n}', String(n)).replace('{q}', this.query().trim());
  });

  private readonly searchInput = viewChild<ElementRef<HTMLInputElement>>('search');
  private readonly refresh = () => this.reload();
  private readonly onStorage = (e: StorageEvent) => {
    if (e.key === null || e.key === STORE_KEY) this.reload();
  };

  constructor() {
    // Our own widget saved or deleted a chat (same page), or another tab did (storage event).
    globalThis.addEventListener?.(CHATS_CHANGED, this.refresh);
    globalThis.addEventListener?.('storage', this.onStorage as EventListener);
  }

  ngOnDestroy(): void {
    globalThis.removeEventListener?.(CHATS_CHANGED, this.refresh);
    globalThis.removeEventListener?.('storage', this.onStorage as EventListener);
  }

  protected toggle(): void {
    this.setExpanded(!this.expanded());
  }

  protected onQuery(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
  }

  protected clearQuery(): void {
    this.query.set('');
    this.searchInput()?.nativeElement.focus();
  }

  protected open(chat: SavedChat): void {
    this.openChat.emit(chat.id);
  }

  protected remove(chat: SavedChat): void {
    this.store.remove(chat.id);
    this.reload();
  }

  protected removeAll(): void {
    if (!this.confirmAll()) {
      this.confirmAll.set(true);
      return;
    }
    this.store.clear();
    this.reload();
  }

  private reload(): void {
    this.chats.set(this.store.list());
    this.confirmAll.set(false);
    if (!this.chats().length) this.setExpanded(false);
  }

  private setExpanded(on: boolean): void {
    if (this.expanded() === on) return;
    this.expanded.set(on);
    this.query.set('');
    this.confirmAll.set(false);
    this.expandedChange.emit(on);
  }

  private group(chats: SavedChat[]): Group[] {
    const t = this.t();
    const groups: Group[] = [
      { label: t.today, rows: [] },
      { label: t.thisWeek, rows: [] },
      { label: t.older, rows: [] },
    ];
    const now = new Date();
    for (const chat of chats) {
      const days = daysAgo(chat.updatedAt, now);
      if (days <= 0) groups[0].rows.push(this.row(chat, 'time'));
      else if (days < 7) groups[1].rows.push(this.row(chat, 'week'));
      else groups[2].rows.push(this.row(chat, 'full'));
    }
    return groups.filter((g) => g.rows.length);
  }

  private hitRow(hit: SearchHit): Row {
    return { chat: hit.chat, meta: this.when(hit.chat.updatedAt, 'day'), snippet: hit.snippet };
  }

  private row(chat: SavedChat, style: DateStyle): Row {
    return { chat, meta: this.when(chat.updatedAt, style), snippet: [] };
  }

  private when(time: number, style: DateStyle): string {
    return formatWhen(time, style, this.activeLang(), this.t().today, this.t().yesterday);
  }
}

/**
 * How a date is written: `time` 22:14 · `week` Gestern, 18:02 or Mittwoch, 02.12. ·
 * `full` Heute, 22:14 / Gestern, 18:02 / 02.12.2026 · `day` Heute / Gestern / 02.12.2026.
 */
export type DateStyle = 'time' | 'week' | 'full' | 'day';

/** Whole calendar days between `time` and `now` (0 = today, 1 = yesterday). */
export function daysAgo(time: number, now = new Date()): number {
  const day = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  return Math.round((day(now) - day(new Date(time))) / 86_400_000);
}

export function formatWhen(
  time: number,
  style: DateStyle,
  lang: Lang,
  today: string,
  yesterday: string,
  now = new Date(),
): string {
  const locale = `${lang}-CH`;
  const date = new Date(time);
  const clock = new Intl.DateTimeFormat(locale, { hour: '2-digit', minute: '2-digit' }).format(date);
  const full = new Intl.DateTimeFormat(locale, { day: '2-digit', month: '2-digit', year: 'numeric' }).format(date);
  const days = daysAgo(time, now);
  if (style === 'time') return clock;
  if (style === 'day') return days <= 0 ? today : days === 1 ? yesterday : full;
  if (days <= 0) return `${today}, ${clock}`;
  if (days === 1) return `${yesterday}, ${clock}`;
  if (style === 'week') {
    const weekday = new Intl.DateTimeFormat(locale, { weekday: 'long' }).format(date);
    const short = new Intl.DateTimeFormat(locale, { day: '2-digit', month: '2-digit' }).format(date);
    return `${weekday.charAt(0).toUpperCase()}${weekday.slice(1)}, ${short}`;
  }
  return full;
}
