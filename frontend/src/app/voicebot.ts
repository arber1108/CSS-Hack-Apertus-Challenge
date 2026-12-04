import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  OnDestroy,
  ViewEncapsulation,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';

import { BotReply, CHAT_BACKEND, ChatInput, HISTORY_EXCHANGES, HistoryTurn } from './chat-backend';
import { CHAT_STORE, NO_CHAT_STORE, SavedChat, chatTitle, newChatId, toSaved } from './chat-store';
import { LANGS, Lang, chf, safeLink, texts, toLang } from './i18n';
import { Contact, contacts, infoCards } from './offline-info';
import { QuickReply, quickReplies, quickReplyCaption } from './quick-replies';
import { Recorder } from './recorder';

export interface ChatMessage {
  id: number;
  from: 'user' | 'bot';
  text: string;
  /** How the user sent it; shown as a small label on the bubble. */
  via?: 'voice' | 'file' | 'text';
  pending?: boolean;
  reply?: BotReply;
  /** Thumbs up/down under an answer (CSS-69). Kept in this window only, never sent or stored. */
  feedback?: 'up' | 'down';
}

type Mode = 'idle' | 'listening' | 'busy';

/**
 * The chat widget. Exported as the custom element `<css-voicebot>` (see main.ts).
 * Shadow DOM keeps host-page styles (myCSS / Ionic) out and ours in.
 */
@Component({
  selector: 'css-voicebot-chat',
  templateUrl: './voicebot.html',
  styleUrl: './voicebot.css',
  encapsulation: ViewEncapsulation.ShadowDom,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Voicebot implements OnDestroy {
  private readonly backend = inject(CHAT_BACKEND);
  private readonly browserStore = inject(CHAT_STORE);
  private readonly recorder = new Recorder();
  private nextId = 1;

  /** Attribute `lang`: de | fr | it. */
  readonly lang = input('de');
  /** Attribute `api-base`: URL of the FastAPI backend, empty = same origin. */
  readonly apiBase = input('');
  /** Attribute `terms-url`: link to the terms of use. Empty = placeholder text in the banner (CSS-38). */
  readonly termsUrl = input('');
  /** Attribute `privacy-url`: link to the privacy policy. Empty = placeholder text in the banner (CSS-38). */
  readonly privacyUrl = input('');
  /**
   * Attribute `save-chats`: `off` keeps chats in memory only, as before CSS-66. Default: past chats
   * are saved in this browser (localStorage) after consent, never on the server (arc42 AD12).
   */
  readonly saveChats = input('on');
  /** Event `dismiss`: the back arrow was pressed (the host app decides what to do). */
  readonly dismiss = output<void>();

  protected readonly LANGS = LANGS;
  protected readonly activeLang = signal<Lang>('de');
  protected readonly t = computed(() => texts(this.activeLang()));
  protected readonly messages = signal<ChatMessage[]>([]);
  protected readonly mode = signal<Mode>('idle');
  protected readonly draft = signal('');
  protected readonly canRecord = Recorder.supported();
  /**
   * Consent banner (CSS-38): shown every time the widget opens, nothing can be sent before
   * "Accept". "Decline" keeps the chat locked and shows contacts and static facts instead
   * (nothing is sent). The choice itself is kept in memory only. Chats are saved in the browser
   * only after "Accept" (CSS-66, AD12); with "Decline" nothing is saved or shown from storage.
   */
  protected readonly consent = signal<'open' | 'accepted' | 'declined'>('open');
  protected readonly consented = computed(() => this.consent() === 'accepted');
  protected readonly cards = computed(() => infoCards(this.activeLang()));
  protected readonly contacts = computed(() => contacts(this.activeLang()));
  /** Which placeholder text is open in the banner when no URL is configured. */
  protected readonly legalOpen = signal<'terms' | 'privacy' | null>(null);
  /** Transparency screen (Figma screen 9, CSS-59): replaces the chat until "Back to the conversation". */
  protected readonly view = signal<'chat' | 'about' | 'list'>('chat');
  protected readonly aboutSteps = computed(() =>
    this.t().aboutStepTitles.map((title, i) => ({ title, text: this.t().aboutStepTexts[i] })),
  );
  /** Past chats (CSS-66): the store in use, or none when turned off by `save-chats="off"`. */
  private readonly store = computed(() => (this.saveChats() === 'off' ? NO_CHAT_STORE : this.browserStore));
  /** The chat list is offered only after consent and when the browser can save. */
  protected readonly savingOn = computed(() => this.store().enabled);
  protected readonly canSave = computed(() => this.consented() && this.savingOn());
  protected readonly chats = signal<SavedChat[]>([]);
  /** Id of the chat on screen in the store; null until its first answer is saved. */
  protected readonly chatId = signal<string | null>(null);
  protected readonly confirmDeleteAll = signal(false);
  private chatCreatedAt = 0;
  /** "Good morning / day / evening" by the local time when the widget opens (CSS-69). */
  protected readonly hello = computed(() => this.t().hello[dayPart(new Date().getHours())]);
  protected readonly chf = chf;
  protected readonly link = safeLink;

  /** Seconds the current answer has been loading; drives the changing status line (CSS-69). */
  protected readonly waited = signal(0);
  /** Level bars and timer while recording (CSS-69). */
  protected readonly levels = signal<number[]>(BAR_SHAPE.map(() => 0.15));
  protected readonly recordTime = signal('0:00');
  private waitTimer?: ReturnType<typeof setInterval>;
  private meterTimer?: ReturnType<typeof setInterval>;

  private readonly scroller = viewChild<ElementRef<HTMLElement>>('scroller');
  private readonly textInput = viewChild<ElementRef<HTMLInputElement>>('textInput');

  constructor() {
    effect(() => this.activeLang.set(toLang(this.lang())));
    effect(() => {
      this.messages();
      const el = this.scroller()?.nativeElement;
      if (el) queueMicrotask(() => (el.scrollTop = el.scrollHeight));
    });
  }

  ngOnDestroy(): void {
    this.recorder.cancel();
    this.stopMeter();
    clearInterval(this.waitTimer);
  }

  /**
   * Status line in the loading bubble. Voice turns start with "writing down what you said",
   * then the steps move on every few seconds. Time-based, not real backend progress.
   */
  protected pendingText(m: ChatMessage): string {
    const t = this.t();
    const steps = m.via === 'voice' || m.via === 'file' ? [t.transcribing, ...t.thinking] : t.thinking;
    return steps[Math.min(Math.floor(this.waited() / STEP_SECONDS), steps.length - 1)];
  }

  private startMeter(): void {
    this.stopMeter();
    let phase = 0;
    this.meterTimer = setInterval(() => {
      const level = this.recorder.level();
      phase += 0.35;
      // Each bar follows the level with its own shape and a small wobble, so it looks like a voice.
      this.levels.set(BAR_SHAPE.map((k, i) => Math.max(0.12, Math.min(1, level * k * (0.8 + 0.2 * Math.sin(phase + i))))));
      this.recordTime.set(formatSeconds(this.recorder.elapsed(), 0));
    }, 80);
  }

  private stopMeter(): void {
    clearInterval(this.meterTimer);
    this.meterTimer = undefined;
    this.levels.set(BAR_SHAPE.map(() => 0.15));
    this.recordTime.set('0:00');
  }

  protected setLang(lang: Lang): void {
    this.activeLang.set(lang);
  }

  protected showAbout(): void {
    if (this.mode() === 'listening') return;
    this.view.set('about');
  }

  protected closeAbout(): void {
    this.view.set('chat');
  }

  /** Header back arrow: leaves the transparency screen first, otherwise tells the host app. */
  protected back(): void {
    if (this.view() !== 'chat') this.view.set('chat');
    else this.dismiss.emit();
  }

  protected acceptConsent(): void {
    this.consent.set('accepted');
    this.refreshChats();
    this.legalOpen.set(null);
    queueMicrotask(() => this.textInput()?.nativeElement.focus());
  }

  protected declineConsent(): void {
    this.consent.set('declined');
    this.legalOpen.set(null);
  }

  protected toggleLegal(which: 'terms' | 'privacy'): void {
    this.legalOpen.update((open) => (open === which ? null : which));
  }

  protected async startRecording(): Promise<void> {
    if (this.mode() !== 'idle' || !this.consented()) return;
    try {
      await this.recorder.start();
      this.mode.set('listening');
      this.startMeter();
    } catch {
      this.push({ from: 'bot', text: this.t().micDenied, reply: { text: this.t().micDenied, error: true } });
    }
  }

  protected async stopRecording(): Promise<void> {
    if (this.mode() !== 'listening') return;
    this.stopMeter();
    const rec = await this.recorder.stop();
    this.mode.set('idle');
    if (!rec) return;
    const label = formatSeconds(rec.seconds);
    await this.send({ kind: 'audio', audio: rec.audio, filename: rec.filename }, label, 'voice');
  }

  protected cancelRecording(): void {
    this.recorder.cancel();
    this.stopMeter();
    this.mode.set('idle');
    queueMicrotask(() => this.textInput()?.nativeElement.focus());
  }

  protected async onFile(event: Event): Promise<void> {
    const el = event.target as HTMLInputElement;
    const file = el.files?.[0];
    el.value = '';
    if (!file || this.mode() !== 'idle' || !this.consented()) return;
    await this.send({ kind: 'audio', audio: file, filename: file.name }, file.name, 'file');
  }

  protected async submitText(text = this.draft()): Promise<void> {
    const q = text.trim();
    if (!q || this.mode() !== 'idle' || !this.consented()) return;
    this.draft.set('');
    await this.send({ kind: 'text', text: q }, q, 'text');
  }

  /** Option rows under a handover or medical answer (Figma screen 7): contacts only, no live handover. */
  protected nextOptions(reply: BotReply): Contact[] {
    const all = this.contacts();
    if (reply.route === 'medical_referral') return [all[1], all[2]];
    if (reply.route === 'handover') return reply.handover?.reason === 'personal_data' ? [all[0], all[3]] : [all[0]];
    return [];
  }

  /** No source or failed checks: the dashed "not sure" card with quick replies (Figma screen 8). */
  protected uncertain(reply: BotReply): boolean {
    return (reply.notSure ?? []).some((r) => r === 'no_source' || r === 'post_check_failed' || r === 'fact_check_disagrees');
  }

  /** Chips under a clarifying question (CSS-58, Figma screen 4), matching what the bot asked for. */
  protected clarifyReplies(reply: BotReply): QuickReply[] {
    return reply.route === 'clarify' ? quickReplies(reply.clarifyKind, this.activeLang()) : [];
  }

  protected clarifyCaption(): string {
    return quickReplyCaption(this.activeLang());
  }

  /** A chip either answers at once or puts the start of an answer into the field (amount still to type). */
  protected pickQuickReply(q: QuickReply): void {
    if (q.send) {
      void this.submitText(q.send);
      return;
    }
    this.draft.set(q.fill ?? q.label);
    queueMicrotask(() => {
      const el = this.textInput()?.nativeElement;
      if (!el) return;
      el.value = this.draft();
      el.focus();
      el.setSelectionRange(el.value.length, el.value.length);
    });
  }

  /** Thumbs under an answer: only changes what this window shows (no logging, CSS-30). */
  protected rate(m: ChatMessage, value: 'up' | 'down'): void {
    this.messages.update((list) => list.map((x) => (x.id === m.id ? { ...x, feedback: value } : x)));
  }

  /** Thumbs only under real answers, not under errors or while loading. */
  protected canRate(m: ChatMessage): boolean {
    return m.from === 'bot' && !m.pending && !!m.reply && !m.reply.error;
  }

  protected rephrase(): void {
    queueMicrotask(() => this.textInput()?.nativeElement.focus());
  }

  protected reset(): void {
    this.messages.set([]);
    this.chatId.set(null);
    this.view.set('chat');
  }

  protected toggleList(): void {
    if (this.view() === 'list') {
      this.view.set('chat');
      return;
    }
    this.refreshChats();
    this.confirmDeleteAll.set(false);
    this.view.set('list');
  }

  /** Opens a saved chat with all its messages; the next question continues it (last 5 exchanges, AD8). */
  protected openChat(id: string): void {
    if (this.mode() !== 'idle') return;
    const chat = this.store().get(id);
    if (!chat) {
      this.refreshChats();
      return;
    }
    this.messages.set(chat.messages.map((m) => ({ ...m })));
    this.nextId = Math.max(0, ...chat.messages.map((m) => m.id)) + 1;
    this.chatId.set(chat.id);
    this.chatCreatedAt = chat.createdAt;
    this.view.set('chat');
  }

  protected deleteChat(id: string): void {
    this.store().remove(id);
    if (this.chatId() === id) {
      this.messages.set([]);
      this.chatId.set(null);
    }
    this.refreshChats();
  }

  protected deleteAllChats(): void {
    if (!this.confirmDeleteAll()) {
      this.confirmDeleteAll.set(true);
      return;
    }
    this.store().clear();
    this.messages.set([]);
    this.chatId.set(null);
    this.confirmDeleteAll.set(false);
    this.refreshChats();
  }

  protected chatDate(chat: SavedChat): string {
    const locale = { de: 'de-CH', fr: 'fr-CH', it: 'it-CH' }[this.activeLang()];
    return new Date(chat.updatedAt).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' });
  }

  private refreshChats(): void {
    this.chats.set(this.canSave() ? this.store().list() : []);
  }

  /** Saves the chat on screen after an answer, only with consent (G6: personal data replaced). */
  private persist(): void {
    if (!this.canSave()) return;
    const messages = toSaved(this.messages(), this.t().removedPersonalData);
    if (!messages.length) return;
    let id = this.chatId();
    const now = Date.now();
    if (!id) {
      id = newChatId();
      this.chatId.set(id);
      this.chatCreatedAt = now;
    }
    this.store().save({
      id,
      title: chatTitle(messages, this.t().newChat),
      lang: this.activeLang(),
      createdAt: this.chatCreatedAt || now,
      updatedAt: now,
      messages,
    });
  }

  /** Sends one turn: user bubble, pending bot bubble, then the reply from the backend. */
  async send(input: ChatInput, userText: string, via: ChatMessage['via']): Promise<void> {
    this.mode.set('busy');
    this.view.set('chat');
    const history = recentHistory(this.messages());
    const user = this.push({ from: 'user', text: userText, via });
    const bot = this.push({ from: 'bot', text: this.t().transcribing, via, pending: true });
    this.waited.set(0);
    clearInterval(this.waitTimer);
    this.waitTimer = setInterval(() => this.waited.update((s) => s + 1), 1000);
    let reply: BotReply;
    try {
      reply = await this.backend.send(input, { lang: this.activeLang(), apiBase: this.apiBase(), history });
    } catch {
      reply = { text: this.t().offline, error: true };
    } finally {
      clearInterval(this.waitTimer);
    }
    this.messages.update((list) =>
      list.map((m) => {
        if (m.id === bot.id) return { ...m, text: reply.text, pending: false, reply };
        // Voice turns show what we understood in the user's own bubble, as in the mockup.
        if (m.id === user.id && reply.transcript) return { ...m, text: reply.transcript };
        return m;
      }),
    );
    this.mode.set('idle');
    this.persist();
  }

  private push(m: Omit<ChatMessage, 'id'>): ChatMessage {
    const msg = { ...m, id: this.nextId++ };
    this.messages.update((list) => [...list, msg]);
    return msg;
  }
}

/**
 * The last finished exchanges of the chat as `{role, content}`, oldest first (CSS-27).
 * Pending and failed bot bubbles are left out, and so is the user turn they belong to.
 */
export function recentHistory(messages: ChatMessage[], exchanges = HISTORY_EXCHANGES): HistoryTurn[] {
  const turns: HistoryTurn[] = [];
  for (let i = 0; i + 1 < messages.length; i++) {
    const [user, bot] = [messages[i], messages[i + 1]];
    if (user.from !== 'user' || bot.from !== 'bot' || bot.pending || bot.reply?.error) continue;
    if (!user.text.trim() || !bot.text.trim()) continue;
    turns.push({ role: 'user', content: user.text }, { role: 'assistant', content: bot.text });
    i++;
  }
  return exchanges > 0 ? turns.slice(-2 * exchanges) : [];
}

/** 0 morning (before 11), 1 day, 2 evening (from 18). */
export function dayPart(hour: number): 0 | 1 | 2 {
  return hour < 11 ? 0 : hour < 18 ? 1 : 2;
}

/** Seconds per status line while an answer loads. */
const STEP_SECONDS = 3;
/** Relative height of each level bar while recording: high in the middle, low at the edges. */
const BAR_SHAPE = [0.45, 0.7, 0.95, 1.15, 0.95, 0.7, 0.45];

function formatSeconds(s: number, min = 1): string {
  const total = Math.max(min, Math.round(s));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}
