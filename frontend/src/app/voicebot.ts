import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  OnDestroy,
  ViewEncapsulation,
  afterNextRender,
  afterRenderEffect,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';

import { SplitBar } from './chart-split';
import { AmountRole, BotReply, CHAT_BACKEND, ChatInput, HISTORY_EXCHANGES, HistoryTurn } from './chat-backend';
import { CHAT_STORE, ChatStore, NO_CHAT_STORE, chatTitle, newChatId, toSaved } from './chat-store';
import { CONSENT_STORE } from './consent-store';
import { LANGS, Lang, chf, safeLink, texts, toLang } from './i18n';
import { EMPTY_PROFILE, Profile, cap, detect, franchises, maxPaid, PAID_STEP, split, toRequest, withFranchise } from './context-bar';
import { CostCurve } from './chart-curve';
import { YearBar, yearViewOf } from './chart-year';
import { AgeCurves } from './chart-age';
import { MaternityTimeline } from './chart-maternity';
import { Contact, contacts, infoCards } from './offline-info';
import { QuickReply, quickReplies, quickReplyCaption } from './quick-replies';
import { Recorder } from './recorder';
import { EndOfSpeech } from './end-of-speech';
import { fetchPartial, PARTIAL_EVERY_MS, PARTIAL_MIN_MS } from './live-transcript';
import { ScrollAction, scrollAfterChange } from './scroll-rules';
import { TtsPlayer } from './tts-player';
import { HANDOVER_CLOCK, copyText, printSummary, serviceOpen, summaryText } from './handover-card';

export interface ChatMessage {
  id: number;
  from: 'user' | 'bot';
  text: string;
  /** How the user sent it; shown as a small label on the bubble. */
  /** 'file' only in chats saved before the audio upload was removed (CSS-113); shown like voice. */
  via?: 'voice' | 'file' | 'bill' | 'text';
  attachment?: { name: string; kind: 'audio' | 'pdf'; size: number };
  pending?: boolean;
  /** CSS-96: the answer so far while it is streamed; the checked answer replaces it at the end. */
  partial?: string;
  /** CSS-98: a draft failed a check and is written again; the status line says so until the answer. */
  checking?: boolean;
  reply?: BotReply;
  /** Thumbs up/down under an answer (CSS-69). Kept in this window only, never sent or stored. */
  feedback?: 'up' | 'down';
  /** CSS-81: this bot message re-explains the answer before it in simpler words (badge, no own button). */
  simpler?: boolean;
  /** CSS-81: state of "Einfacher erklären" on this answer: loading, or used once (button off). */
  simplify?: 'loading' | 'done';
  /**
   * CSS-162: this bot message is the "Stimmt das?" card for the voice question before it. Set when speech
   * to text was unsure or heard an amount (needs_confirmation, CSS-161); nothing was sent to /api/answer
   * yet. Lives in this window only: never saved, never sent.
   */
  confirm?: ConfirmCard;
}

/** CSS-162: what the "Stimmt das?" card shows, and its correcting state. */
export interface ConfirmCard {
  transcript: string;
  amounts: number[];
  /** CSS-186: the role word on each amount chip, same order as amounts (null: "Betrag"). */
  roles: (AmountRole | null)[];
  reason: 'low_confidence' | 'amounts' | null;
  /** "Korrigieren" was tapped: the transcript is an editable text field. */
  editing?: boolean;
  draft?: string;
}

type Mode = 'idle' | 'listening' | 'busy';

/** `?no-stream` turns streaming off (CSS-96): the widget then waits for the whole answer as before. */
const NO_STREAM = typeof location !== 'undefined' && new URLSearchParams(location.search).has('no-stream');

/**
 * The chat widget. Exported as the custom element `<css-voicebot>` (see main.ts).
 * Shadow DOM keeps host-page styles (myCSS / Ionic) out and ours in.
 */
@Component({
  selector: 'css-voicebot-chat',
  imports: [SplitBar, CostCurve, YearBar, AgeCurves, MaternityTimeline],
  templateUrl: './voicebot.html',
  styleUrls: ['./tokens.css', './voicebot.css'],
  encapsulation: ViewEncapsulation.ShadowDom,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Voicebot implements OnDestroy {
  private readonly backend = inject(CHAT_BACKEND);
  private readonly chatStore = inject(CHAT_STORE);
  private readonly recorder = new Recorder();
  private readonly player = new TtsPlayer();
  private nextId = 1;

  /** Attribute `lang`: de | fr | it. */
  readonly lang = input('de');
  /** Attribute `api-base`: URL of the FastAPI backend, empty = same origin. */
  readonly apiBase = input('');
  /** Attribute `terms-url`: link to the terms of use. Empty = placeholder text in the banner (CSS-38). */
  readonly termsUrl = input('');
  /** Attribute `privacy-url`: link to the privacy policy. Empty = placeholder text in the banner (CSS-38). */
  readonly privacyUrl = input('');
  /** Attribute `save-chats`: `off` keeps the chat in memory only (CSS-66, arc42 AD16). */
  readonly saveChats = input('on');
  /** Attribute `chat-id`: id of a saved chat to open and continue (CSS-66). Empty = a new chat. */
  readonly chatId = input('');
  /** Event `dismiss`: the back arrow was pressed (the host app decides what to do). */
  readonly dismiss = output<void>();

  protected readonly LANGS = LANGS;
  protected readonly activeLang = signal<Lang>('de');
  protected readonly t = computed(() => texts(this.activeLang()));
  protected readonly messages = signal<ChatMessage[]>([]);
  protected readonly mode = signal<Mode>('idle');
  protected readonly draft = signal('');
  protected readonly selectedBill = signal<File | null>(null);
  protected readonly canRecord = Recorder.supported();
  private readonly consentStore = inject(CONSENT_STORE);
  /**
   * Consent banner (CSS-38): nothing can be sent before "Accept". "Decline" keeps the chat locked and
   * shows contacts and static facts instead (nothing is sent). CSS-165 (G6): "Accept" is remembered
   * in this browser only (`localStorage` key `css-voicebot:consent:v1`: consent text version and time,
   * nothing else, never sent to the server) for at most 12 months, so the banner does not ask again.
   * "Decline" is not remembered: the next chat asks again. Blocked storage: in memory for this visit.
   * "Zustimmung widerrufen" on the transparency screen deletes the record and the saved chats.
   */
  protected readonly consent = signal<'open' | 'accepted' | 'declined'>(
    this.consentStore.accepted() ? 'accepted' : 'open',
  );
  protected readonly consented = computed(() => this.consent() === 'accepted');
  protected readonly cards = computed(() => infoCards(this.activeLang()));
  protected readonly contacts = computed(() => contacts(this.activeLang()));
  /** Past chats (CSS-66): saved in this browser only, after consent. */
  protected readonly store = computed(() => (this.saveChats() === 'off' ? NO_CHAT_STORE : this.chatStore));
  protected readonly saving = computed(() => this.store().enabled);
  /**
   * CSS-133 (experiment): the "Mundart (experimentell)" switch on the about page, shown only when the
   * page is opened with `?dialect=1`. Off by default and kept in this window only (not stored). When on,
   * every question is sent with `dialect: "gsw"`; the server then answers German turns in Swiss German.
   */
  protected readonly dialectAvailable =
    typeof location !== 'undefined' && new URLSearchParams(location.search).get('dialect') === '1';
  protected readonly dialectOn = signal(false);
  /** The saved chat this window continues; null until the first answer of a new chat is saved. */
  private current: { id: string; createdAt: number } | null = null;
  /** Which placeholder text is open in the banner when no URL is configured. */
  protected readonly legalOpen = signal<'terms' | 'privacy' | null>(null);
  /** Transparency screen (Figma screen 9, CSS-59): replaces the chat until "Back to the conversation". */
  protected readonly view = signal<'chat' | 'about'>('chat');
  protected readonly aboutSteps = computed(() =>
    this.t().aboutStepTitles.map((title, i) => ({ title, text: this.t().aboutStepTexts[i] })),
  );
  /** "Good morning / day / evening" by the local time when the widget opens (CSS-69). */
  protected readonly hello = computed(() => this.t().hello[dayPart(new Date().getHours())]);
  /** Voice output (CSS-70): the answer whose "Listen" button is playing, null if none. In memory only. */
  protected readonly playingId = signal<number | null>(null);
  protected readonly chf = chf;
  /** CSS-87: the standalone year bar reads the `jahr` chart JSON as is. */
  protected readonly yearViewOf = yearViewOf;
  protected readonly link = safeLink;
  /** The answer whose sources are open in the pop-up (CSS-78), null when it is closed. In memory only. */
  protected readonly sourcesFor = signal<ChatMessage | null>(null);
  private readonly shell = viewChild<ElementRef<HTMLElement>>('shell');
  private readonly injector = inject(Injector);
  /** The "Quellen" button that opened the pop-up; gets the focus back on close. */
  private sourcesOpener: HTMLElement | null = null;

  /**
   * Context bar (CSS-71): Franchise and amount already paid, sent with every question as `profile`.
   * Filled by hand or from what the caller says; kept in memory only (CSS-30).
   */
  protected readonly profile = signal<Profile>(EMPTY_PROFILE);
  protected readonly barOpen = signal(false);
  /** Short highlight when the chat filled the bar. */
  protected readonly barFlash = signal(false);
  protected readonly franchiseOptions = computed(() => franchises(this.profile().child));
  protected readonly paidMax = computed(() => maxPaid(this.profile()));
  protected readonly paidSplit = computed(() => split(this.profile()));
  protected readonly copayCap = computed(() => cap(this.profile().child));
  protected readonly PAID_STEP = PAID_STEP;
  private flashTimer?: ReturnType<typeof setTimeout>;

  /** Seconds the current answer has been loading; drives the changing status line (CSS-69). */
  protected readonly waited = signal(0);
  /** Level bars and timer while recording (CSS-69). */
  protected readonly levels = signal<number[]>(BAR_SHAPE.map(() => 0.15));
  protected readonly recordTime = signal('0:00');
  /** CSS-171: provisional transcript while recording. Shown only, never sent. */
  protected readonly liveText = signal('');
  /** The latest words only, so the panel stays three lines at most on a phone. */
  protected readonly liveTail = computed(() => tail(this.liveText(), LIVE_MAX_CHARS));
  private endOfSpeech?: EndOfSpeech;
  private partialAbort?: AbortController;
  private partialAt = 0;
  private partialOff = false;
  private stopping = false;
  private waitTimer?: ReturnType<typeof setInterval>;
  private meterTimer?: ReturnType<typeof setInterval>;

  private readonly scroller = viewChild<ElementRef<HTMLElement>>('scroller');
  private readonly textInput = viewChild<ElementRef<HTMLTextAreaElement>>('textInput');
  /** The text field holds more than one line: rounder corners instead of a pill (CSS-107). */
  protected readonly multiline = signal(false);

  constructor() {
    this.player.onSpeaking = (on) => {
      if (!on) this.playingId.set(null);
    };
    effect(() => this.activeLang.set(toLang(this.lang())));
    effect(() => this.open(this.chatId(), this.store()));
    // CSS-114: a new answer opens at its first line, a new question goes to the bottom (scroll-rules.ts).
    effect(() => {
      const next = this.messages();
      const el = this.scroller()?.nativeElement;
      if (!el) return;
      // A scroller that was just created (an opened saved chat, back from "about") has shown nothing yet:
      // compare with an empty list, so the reader lands at the latest message.
      const prev = el === this.shownIn ? this.shownMessages : [];
      this.shownIn = el;
      this.shownMessages = next;
      const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
      afterNextRender(() => {
        const last = next.at(-1);
        const row = last ? this.messageRow(el, last.id) : null;
        const lastTallerThanView = !!row && row.getBoundingClientRect().height > el.clientHeight - 32;
        this.applyScroll(el, scrollAfterChange(prev, next, { atBottom, lastTallerThanView }));
      }, { injector: this.injector });
    });
    // Grow the text field with its text after every draft change, typed or set in code (CSS-107).
    afterRenderEffect(() => {
      this.draft();
      this.fitTextField();
    });
  }

  ngOnDestroy(): void {
    this.recorder.cancel();
    this.stopAudio();
    this.stopMeter();
    clearInterval(this.waitTimer);
    clearTimeout(this.flashTimer);
  }

  /** Stops the answer that is being read aloud, at once. For barge-in (CSS-64). */
  stopAudio(): void {
    this.player.stop();
    this.playingId.set(null);
  }

  /**
   * CSS-180: the answer is in Mundart (the server says `dialect: "gsw"`). There is no Swiss German voice,
   * so its "Anhören" is greyed out and it is not read aloud. Every other answer keeps its voice.
   */
  protected noVoice(m: ChatMessage): boolean {
    return m.reply?.dialect === 'gsw';
  }

  /** "Listen" / "Stop" under an answer: reads that answer aloud, or stops it (CSS-70). */
  protected toggleListen(m: ChatMessage): void {
    if (this.playingId() === m.id) {
      this.stopAudio();
      return;
    }
    const speech = m.reply?.speech;
    if (!speech || this.noVoice(m)) return;
    this.stopAudio();
    this.playingId.set(m.id);
    void this.player.play(speech, m.reply?.lang ?? this.activeLang(), this.apiBase()).then(() => {
      // Nothing came back (no voice on the server): show the button as idle again.
      if (this.playingId() === m.id && !this.player.active) this.playingId.set(null);
    });
  }

  /**
   * "Quellen (n)" under an answer: opens its sources in a pop-up (CSS-78). The pop-up is drawn inside
   * the widget (not in the browser's top layer), so it fits the widget's frame on any page. While it is
   * open, the rest of the widget is inert (no focus, no clicks) and the chat does not scroll.
   * No request: the sources are already in the reply.
   */
  protected openSources(m: ChatMessage, opener: HTMLElement): void {
    if (!m.reply?.sources?.length) return;
    this.sourcesOpener = opener;
    this.sourcesFor.set(m);
    this.setBackgroundInert(true);
    afterNextRender(() => this.shell()?.nativeElement.querySelector<HTMLElement>('.modal-close')?.focus(), {
      injector: this.injector,
    });
  }

  /** Closes the pop-up (X, tap outside the card, Escape); the focus goes back to the button. */
  protected closeSources(): void {
    if (!this.sourcesFor()) return;
    this.sourcesFor.set(null);
    this.setBackgroundInert(false);
    const opener = this.sourcesOpener;
    this.sourcesOpener = null;
    opener?.focus();
  }

  /** A click on the dark layer itself (not on the card) is a tap outside. */
  protected onLayerClick(e: MouseEvent): void {
    if (e.target === e.currentTarget) this.closeSources();
  }

  /** Keeps Tab inside the pop-up: from the last element back to the first and the other way round. */
  protected trapTab(e: Event): void {
    const ev = e as KeyboardEvent;
    const box = (ev.currentTarget as HTMLElement | null)?.querySelector('.modal');
    if (!box) return;
    const items = [...box.querySelectorAll<HTMLElement>('button, a[href]')];
    if (!items.length) return;
    const root = box.getRootNode() as ShadowRoot | Document;
    const active = root.activeElement;
    const first = items[0];
    const last = items[items.length - 1];
    if (ev.shiftKey && active === first) {
      ev.preventDefault();
      last.focus();
    } else if (!ev.shiftKey && active === last) {
      ev.preventDefault();
      first.focus();
    }
  }

  /** Messages as last shown, to compare with the next list (CSS-114). */
  private shownMessages: ChatMessage[] = [];
  /** The scroller those messages were shown in. */
  private shownIn: HTMLElement | null = null;

  private messageRow(el: HTMLElement, id: number): HTMLElement | null {
    return el.querySelector<HTMLElement>(`[data-message-id="${id}"]`);
  }

  /** Bottom: instant, as before. Top of an answer: smooth, unless the reader asked for reduced motion. */
  private applyScroll(el: HTMLElement, action: ScrollAction): void {
    if (action.kind === 'bottom') {
      el.scrollTop = el.scrollHeight;
    } else if (action.kind === 'top-of') {
      const row = this.messageRow(el, action.id);
      if (!row) return;
      const padding = parseFloat(getComputedStyle(el).paddingTop) || 0;
      const top = Math.max(0, el.scrollTop + row.getBoundingClientRect().top - el.getBoundingClientRect().top - padding);
      const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (typeof el.scrollTo === 'function') el.scrollTo({ top, behavior: reduced ? 'auto' : 'smooth' });
      else el.scrollTop = top;
    }
  }

  private setBackgroundInert(on: boolean): void {
    const shell = this.shell()?.nativeElement;
    if (!shell) return;
    for (const child of Array.from(shell.children)) {
      if (child.classList.contains('modal-layer')) continue;
      (child as HTMLElement).inert = on;
    }
    const el = this.scroller()?.nativeElement;
    if (el) el.style.overflowY = on ? 'hidden' : '';
  }

  /** Domain of a source link for the sub-line, e.g. "bag.admin.ch". */
  protected host(url: string): string {
    try {
      return new URL(url).hostname.replace(/^www\./, '');
    } catch {
      return '';
    }
  }

  /**
   * Status line in the loading bubble. Voice turns start with "writing down what you said",
   * then the steps move on every few seconds. Time-based, not real backend progress.
   */
  protected pendingText(m: ChatMessage): string {
    const t = this.t();
    if (m.checking) return t.checkingAgain;
    if (m.simpler) return t.simplifying;
    const steps = m.via === 'voice' || m.via === 'file' ? [t.transcribing, ...t.thinking] : t.thinking;
    return steps[Math.min(Math.floor(this.waited() / STEP_SECONDS), steps.length - 1)];
  }

  private startMeter(): void {
    this.stopMeter();
    // After stopMeter, which clears both (CSS-171).
    this.endOfSpeech = new EndOfSpeech();
    this.partialAt = performance.now();
    let phase = 0;
    this.meterTimer = setInterval(() => {
      const level = this.recorder.level();
      phase += 0.35;
      // Each bar follows the level with its own shape and a small wobble, so it looks like a voice.
      this.levels.set(BAR_SHAPE.map((k, i) => Math.max(0.12, Math.min(1, level * k * (0.8 + 0.2 * Math.sin(phase + i))))));
      this.recordTime.set(formatSeconds(this.recorder.elapsed(), 0));
      // CSS-171: a clear pause after the question ends the recording by itself (Fertig still works).
      if (this.endOfSpeech?.update(level, performance.now())) {
        void this.stopRecording();
        return;
      }
      this.askPartial();
    }, 80);
  }

  /** CSS-171: at most one provisional request in flight, every PARTIAL_EVERY_MS. Results after Stop are dropped. */
  private askPartial(): void {
    const now = performance.now();
    if (this.partialOff || this.partialAbort || this.recorder.elapsed() * 1000 < PARTIAL_MIN_MS) return;
    if (now - this.partialAt < PARTIAL_EVERY_MS) return;
    const snap = this.recorder.snapshot();
    if (!snap) return;
    this.partialAt = now;
    const ctrl = (this.partialAbort = new AbortController());
    void fetchPartial(this.apiBase(), snap.audio, snap.filename, this.activeLang(), ctrl.signal).then((r) => {
      if (ctrl.signal.aborted || this.mode() !== 'listening') return;
      this.partialAbort = undefined;
      if (r === 'off') this.partialOff = true;
      else if (r !== 'skip' && r.text) this.liveText.set(r.text);
    });
  }

  private stopMeter(): void {
    clearInterval(this.meterTimer);
    this.meterTimer = undefined;
    this.endOfSpeech = undefined;
    this.partialAbort?.abort();
    this.partialAbort = undefined;
    this.liveText.set('');
    this.levels.set(BAR_SHAPE.map(() => 0.15));
    this.recordTime.set('0:00');
  }

  // CSS-163: summary card actions (copy, print) and the contact line by customer service hours.
  private readonly clock = inject(HANDOVER_CLOCK);
  protected readonly copiedId = signal<number | null>(null);
  private copiedTimer?: ReturnType<typeof setTimeout>;

  /** Mon–Fri 8–18 (Europe/Zurich): phone first; otherwise myCSS first, the phone as second line. */
  protected phoneFirst(): boolean {
    return serviceOpen(this.clock());
  }

  protected async copySummary(m: ChatMessage): Promise<void> {
    const h = m.reply?.handover;
    if (!h || !(await copyText(summaryText(h)))) return;
    this.copiedId.set(m.id);
    clearTimeout(this.copiedTimer);
    this.copiedTimer = setTimeout(() => this.copiedId.set(null), 2000);
  }

  protected printSummary(m: ChatMessage): void {
    const h = m.reply?.handover;
    if (!h) return;
    const t = this.t();
    const contact = this.phoneFirst() ? t.summaryContactPhone : `${t.summaryContactWrite} ${t.summaryContactLater}`;
    printSummary(t.summaryTitle, summaryText(h), `${t.summaryPrivacy}\n${contact}`);
  }

  protected setLang(lang: Lang): void {
    this.activeLang.set(lang);
  }

  protected formatBytes(size: number): string {
    return size < 1_000_000 ? `${Math.max(1, Math.round(size / 1_000))} KB` : `${(size / 1_000_000).toFixed(1)} MB`;
  }

  protected showAbout(): void {
    if (this.mode() === 'listening') return;
    this.view.set('about');
  }

  protected toggleDialect(): void {
    if (this.dialectAvailable) this.dialectOn.update((on) => !on);
  }

  /** The `dialect` request field: only while the switch is on (CSS-133). */
  private dialect(): 'gsw' | undefined {
    return this.dialectAvailable && this.dialectOn() ? 'gsw' : undefined;
  }

  protected closeAbout(): void {
    this.view.set('chat');
  }

  /** Height follows the text up to the CSS max-height (5 lines); beyond that the field scrolls. */
  private fitTextField(): void {
    const el = this.textInput()?.nativeElement;
    if (!el) return;
    el.style.height = 'auto';
    const max = parseFloat(getComputedStyle(el).maxHeight) || Infinity;
    const full = el.scrollHeight + (el.offsetHeight - el.clientHeight);
    el.style.height = `${Math.max(48, Math.min(full, max))}px`;
    el.classList.toggle('scroll', full > max);
    this.multiline.set(full > 48);
  }

  /** Enter sends, Shift+Enter adds a new line; never send mid IME composition. */
  protected onEnter(event: Event): void {
    const e = event as KeyboardEvent;
    if (e.shiftKey || e.isComposing) return;
    e.preventDefault();
    void this.submitText();
  }

  /** Header back arrow: leaves the transparency screen first, otherwise tells the host app. */
  protected back(): void {
    if (this.view() === 'about') this.closeAbout();
    else this.dismiss.emit();
  }

  protected acceptConsent(): void {
    this.consentStore.accept();
    this.consent.set('accepted');
    this.legalOpen.set(null);
    queueMicrotask(() => this.textInput()?.nativeElement.focus());
  }

  /** "Decline" stores nothing (CSS-165): the next chat asks again. */
  protected declineConsent(): void {
    this.consent.set('declined');
    this.legalOpen.set(null);
  }

  /**
   * "Zustimmung widerrufen" (CSS-165): deletes the stored consent and every saved chat in this browser,
   * starts a new chat and shows the banner again. Only while nothing is running (like "New chat").
   */
  protected withdrawConsent(): void {
    if (this.mode() !== 'idle') return;
    this.consentStore.withdraw();
    this.chatStore.clear();
    this.reset();
    this.consent.set('open');
    this.legalOpen.set(null);
    this.closeAbout();
  }

  protected toggleLegal(which: 'terms' | 'privacy'): void {
    this.legalOpen.update((open) => (open === which ? null : which));
  }

  protected async startRecording(): Promise<void> {
    if (this.mode() !== 'idle' || !this.consented()) return;
    this.stopAudio(); // the user talks: the bot stops talking
    this.player.unlock(); // inside the click, so the answer may play by itself later (autoplay rules)
    try {
      await this.recorder.start();
      this.mode.set('listening');
      this.startMeter();
    } catch {
      this.push({ from: 'bot', text: this.t().micDenied, reply: { text: this.t().micDenied, error: true } });
    }
  }

  protected async stopRecording(): Promise<void> {
    // `stopping`: an auto-stop (CSS-171) and a tap on «Fertig» at the same moment must not stop twice.
    if (this.mode() !== 'listening' || this.stopping) return;
    this.stopping = true;
    this.stopMeter();
    const rec = await this.recorder.stop().finally(() => (this.stopping = false));
    this.mode.set('idle');
    if (!rec) return;
    const label = formatSeconds(rec.seconds);
    await this.send({ kind: 'audio', audio: rec.audio, filename: rec.filename }, label, 'voice');
  }

  protected cancelRecording(): void {
    // A stop is already finishing (auto-stop or «Fertig»): cancelling now would cut its last slice off.
    if (this.stopping) return;
    this.recorder.cancel();
    this.stopMeter();
    this.mode.set('idle');
    queueMicrotask(() => this.textInput()?.nativeElement.focus());
  }

  protected onBillFile(event: Event): void {
    const el = event.target as HTMLInputElement;
    const file = el.files?.[0];
    el.value = '';
    if (!file || this.mode() !== 'idle' || !this.consented()) return;
    if (!file.name.toLowerCase().endsWith('.pdf') || file.size > 100_000) {
      const message = file.size > 100_000 ? this.t().sampleTooLarge : this.t().sampleOnly;
      this.push({ from: 'bot', text: message, reply: { text: message, error: true } });
      return;
    }
    this.selectedBill.set(file);
    queueMicrotask(() => this.textInput()?.nativeElement.focus());
  }

  protected async submitText(text = this.draft()): Promise<void> {
    const bill = this.selectedBill();
    const q = text.trim() || (bill ? this.t().sampleDefaultQuestion : '');
    if (!q || this.mode() !== 'idle' || !this.consented()) return;
    this.draft.set('');
    // Typed and sent within one frame, the binding never saw the typed text: '' to '' is no change, so
    // [value] would leave the sent text in the field. Empty it here.
    const field = this.textInput()?.nativeElement;
    if (field) field.value = '';
    this.selectedBill.set(null);
    if (bill) await this.send({ kind: 'bill', pdf: bill, text: q }, q, 'bill', { name: bill.name, kind: 'pdf', size: bill.size });
    else await this.send({ kind: 'text', text: q }, q, 'text');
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

  /** The one chip (CSS-110) and "Fertig" open and close the card. */
  protected toggleBar(): void {
    this.barOpen.update((open) => !open);
  }

  /** Escape in the bar closes the card; the focus goes back to the chip (CSS-110). */
  protected closeBar(chip: HTMLElement): void {
    if (!this.barOpen()) return;
    this.barOpen.set(false);
    chip.focus();
  }

  /** CSS-186: the highlighted word on an amount chip of the "Stimmt das?" card. */
  roleLabel(role: AmountRole | null | undefined): string {
    const t = this.t();
    return role === 'franchise' ? t.amountRoleFranchise : role === 'bill' ? t.amountRoleBill : t.amountRoleOther;
  }

  /** Swiss number without "CHF", e.g. 2'500. */
  protected amount(value: number): string {
    return chf(value).replace('CHF ', '');
  }

  /**
   * Ring of the card: the circle is Franchise + Selbstbehalt cap. Two light tracks (Franchise,
   * Selbstbehalt), the paid part drawn over them. Values are stroke-dasharray strings (r = 40).
   */
  protected readonly donut = computed(() => {
    const p = this.profile();
    const c = 2 * Math.PI * 40;
    const total = Math.max(1, maxPaid(p));
    const gap = 2;
    const fLen = (c * (p.franchise ?? 0)) / total;
    const cLen = c - fLen;
    const { franchisePaid, copayPaid } = this.paidSplit();
    const dash = (len: number) => `${Math.max(0, len)} ${c}`;
    return {
      offset: c / 4,
      copayOffset: c / 4 - fLen,
      franchise: dash(fLen - gap),
      copay: dash(cLen - gap),
      paidF: dash(Math.min(fLen - gap, (c * franchisePaid) / total)),
      paidC: dash(Math.min(cLen - gap, (c * copayPaid) / total)),
    };
  });

  protected pickChild(child: boolean): void {
    const p = this.profile();
    if (p.child === child) return;
    const keep = p.franchise !== null && franchises(child).includes(p.franchise) ? p.franchise : null;
    this.profile.set(withFranchise(p, keep, child));
  }

  protected pickFranchise(value: number): void {
    const p = this.profile();
    this.profile.set(withFranchise(p, p.franchise === value ? null : value));
  }

  protected setPaid(event: Event): void {
    const paid = Number((event.target as HTMLInputElement).value);
    this.profile.update((p) => ({ ...p, paid: Math.min(Math.max(0, paid), maxPaid(p)), origin: 'picked' }));
  }

  protected clearProfile(): void {
    this.profile.set(EMPTY_PROFILE);
  }

  /** Share of the bar segment that is filled, 0 to 100. */
  protected percent(part: number, whole: number): number {
    return whole > 0 ? Math.round((100 * Math.min(part, whole)) / whole) : 0;
  }

  /** What the caller said can fill the bar ("Franchise 2'500, schon 500 bezahlt"). */
  private learnFrom(text: string, askedForFranchise = false): void {
    const next = detect(text, this.profile(), { askedForFranchise });
    if (!next) return;
    this.profile.set(next);
    this.barFlash.set(true);
    clearTimeout(this.flashTimer);
    this.flashTimer = setTimeout(() => this.barFlash.set(false), 1600);
  }

  protected reset(): void {
    this.stopAudio();
    this.messages.set([]);
    this.selectedBill.set(null);
    this.current = null;
  }

  /** Shows a saved chat so the user can read it and continue it (CSS-66). Unknown id: a new chat. */
  private open(id: string, store: ChatStore): void {
    const chat = id ? store.get(id) : null;
    if (!chat) return;
    this.current = { id: chat.id, createdAt: chat.createdAt };
    this.nextId = Math.max(0, ...chat.messages.map((m) => m.id)) + 1;
    this.messages.set(chat.messages.map((m) => ({ ...m })));
  }

  /** Saves the finished exchanges of this chat in the browser. Nothing is saved before "Accept". */
  private persist(): void {
    const store = this.store();
    if (!store.enabled || !this.consented()) return;
    const messages = toSaved(this.messages().filter((m) => !m.confirm), this.t().removedPersonalData);
    if (!messages.length) return;
    const now = Date.now();
    this.current ??= { id: newChatId(), createdAt: now };
    store.save({
      id: this.current.id,
      title: chatTitle(messages, this.t().title),
      lang: this.activeLang(),
      createdAt: this.current.createdAt,
      updatedAt: now,
      messages,
    });
  }

  /**
   * "Einfacher erklären" only under real answers (CSS-81): an explanation or calculation with sources.
   * Not under fixed replies (clarify, no recommendation, handover, medical), errors, "not sure" or a
   * simpler answer itself (no chain).
   */
  protected canSimplify(m: ChatMessage): boolean {
    const r = m.reply;
    return m.from === 'bot' && !m.pending && !m.simpler && !!r && !r.error && !r.handover
      && (r.route === 'explain' || r.route === 'calculate') && !!r.sources?.length && !this.uncertain(r);
  }

  /**
   * Sends the same question again with `style: "simple"` (CSS-81) and shows the reply as a new bot
   * message right below the answer, marked "Einfacher erklärt". The question is not repeated in the
   * chat and nothing is added to it. History: as it was before the question, so the model does not
   * just rephrase its own answer (AD8). One use per answer; after an error the button can be tried again.
   */
  async simplify(m: ChatMessage): Promise<void> {
    if (!this.canSimplify(m) || m.simplify || this.mode() !== 'idle' || !this.consented()) return;
    const list = this.messages();
    const at = list.findIndex((x) => x.id === m.id);
    let q = at - 1;
    while (q >= 0 && list[q].from !== 'user') q--;
    if (at < 0 || q < 0) return;
    const question = list[q].text;
    const history = recentHistory(list.slice(0, q));
    this.stopAudio();
    this.player.unlock(); // still inside the click
    this.mode.set('busy');
    const pending: ChatMessage = { id: this.nextId++, from: 'bot', text: this.t().simplifying, pending: true, simpler: true };
    this.messages.update((all) => {
      const next = all.map((x) => (x.id === m.id ? { ...x, simplify: 'loading' as const } : x));
      next.splice(next.findIndex((x) => x.id === m.id) + 1, 0, pending);
      return next;
    });
    let reply: BotReply;
    try {
      reply = await this.backend.send({ kind: 'text', text: question }, {
        lang: this.activeLang(),
        apiBase: this.apiBase(),
        history,
        profile: toRequest(this.profile()),
        dialect: this.dialect(),
        style: 'simple',
        onPartial: this.partialFor(pending.id),
        onReset: this.resetFor(pending.id),
      });
    } catch {
      reply = { text: this.t().offline, error: true };
    }
    this.messages.update((all) =>
      all.map((x) => {
        if (x.id === pending.id) return { ...x, text: reply.text, pending: false, partial: undefined, checking: undefined, reply };
        if (x.id === m.id) return { ...x, simplify: reply.error ? undefined : ('done' as const) };
        return x;
      }),
    );
    this.mode.set('idle');
    this.persist();
    const answered = this.messages().find((x) => x.id === pending.id);
    if (answered && reply.speech && !reply.error) this.toggleListen(answered);
  }

  /** Sends one turn: user bubble, pending bot bubble, then the reply from the backend. */
  async send(input: ChatInput, userText: string, via: ChatMessage['via'], attachment?: ChatMessage['attachment']): Promise<void> {
    // CSS-162: a new question replaces an open "Stimmt das?" card; its voice bubble stays without answer.
    this.messages.update((list) => list.filter((m) => !m.confirm));
    this.stopAudio();
    this.player.unlock(); // still inside the user's click or key press
    this.mode.set('busy');
    const history = recentHistory(this.messages());
    // CSS-112: a Franchise typed in the question fills the bar before sending, so this answer uses it too.
    const asked = askedForFranchise(this.messages());
    if (input.kind === 'text') this.learnFrom(input.text, asked);
    const user = this.push({ from: 'user', text: userText, via, attachment });
    const bot = this.push({ from: 'bot', text: this.t().transcribing, via, pending: true });
    await this.answerInto(input, user, bot, via, history, asked);
  }

  /**
   * CSS-162 "Ja" (the transcript as heard) or "Senden" after "Korrigieren" (the corrected text): the
   * question goes to /api/answer like a typed one. The voice bubble keeps its place and shows the text
   * that was sent; the card turns into the answer.
   */
  protected async confirmTranscript(card: ChatMessage, corrected?: string): Promise<void> {
    const c = card.confirm;
    if (!c || this.mode() !== 'idle' || !this.consented()) return;
    const text = (corrected ?? c.transcript).trim();
    if (!text) return;
    const list = this.messages();
    const at = list.findIndex((m) => m.id === card.id);
    const user = at > 0 && list[at - 1].from === 'user' ? list[at - 1] : null;
    if (!user) return;
    this.stopAudio();
    this.player.unlock(); // still inside the click
    this.mode.set('busy');
    const before = list.slice(0, at - 1);
    const history = recentHistory(before);
    const asked = askedForFranchise(before);
    this.learnFrom(text, asked);
    const edited = corrected !== undefined && text !== c.transcript;
    const pending: ChatMessage = { id: card.id, from: 'bot', text: this.t().transcribing, via: 'text', pending: true };
    this.messages.update((all) =>
      all.map((m) => {
        if (m.id === card.id) return pending;
        if (m.id === user.id && edited) return { ...m, text, via: 'text' as const };
        return m;
      }),
    );
    await this.answerInto({ kind: 'text', text }, user, pending, 'text', history, asked);
  }

  /** CSS-162 "Korrigieren": the transcript becomes an editable field (focus on it). */
  protected editTranscript(card: ChatMessage): void {
    this.setConfirm(card.id, (c) => ({ ...c, editing: true, draft: c.draft ?? c.transcript }));
    queueMicrotask(() => this.shell()?.nativeElement.querySelector<HTMLTextAreaElement>(`[data-confirm-id="${card.id}"]`)?.focus());
  }

  /** CSS-162 "Abbrechen": back to the "Stimmt das?" question, the transcript unchanged. */
  protected cancelEdit(card: ChatMessage): void {
    this.setConfirm(card.id, (c) => ({ ...c, editing: false, draft: undefined }));
  }

  protected onConfirmDraft(card: ChatMessage, event: Event): void {
    const value = (event.target as HTMLTextAreaElement).value;
    this.setConfirm(card.id, (c) => ({ ...c, draft: value }));
  }

  /** Enter sends the correction, Shift+Enter adds a line (as in the composer, CSS-107). */
  protected onConfirmKey(card: ChatMessage, event: KeyboardEvent): void {
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    void this.confirmTranscript(card, card.confirm?.draft ?? card.confirm?.transcript ?? '');
  }

  private setConfirm(id: number, change: (c: ConfirmCard) => ConfirmCard): void {
    this.messages.update((list) => list.map((m) => (m.id === id && m.confirm ? { ...m, confirm: change(m.confirm) } : m)));
  }

  /** The reply to one question, shown in the pending bot bubble `bot` (shared by send and CSS-162). */
  private async answerInto(
    input: ChatInput, user: ChatMessage, bot: ChatMessage, via: ChatMessage['via'], history: HistoryTurn[], asked: boolean,
  ): Promise<void> {
    this.waited.set(0);
    clearInterval(this.waitTimer);
    this.waitTimer = setInterval(() => this.waited.update((s) => s + 1), 1000);
    let reply: BotReply;
    try {
      reply = await this.backend.send(input, {
        lang: this.activeLang(),
        apiBase: this.apiBase(),
        history,
        profile: toRequest(this.profile()),
        dialect: this.dialect(),
        onPartial: this.partialFor(bot.id),
        onReset: this.resetFor(bot.id),
      });
    } catch {
      reply = { text: this.t().offline, error: true };
    } finally {
      clearInterval(this.waitTimer);
    }
    // CSS-162: unsure or with an amount: show what was understood and ask before answering. The bar
    // learns from the text only once it is confirmed, and nothing is saved until then.
    if (via === 'voice' && reply.needsConfirmation && reply.transcript && !reply.error) {
      const chips = confirmChips(reply.amountsChf ?? [], reply.amountRoles ?? []);
      const confirm: ConfirmCard = { transcript: reply.transcript, ...chips, reason: reply.confirmReason ?? null };
      this.messages.update((list) =>
        list.map((m) => {
          if (m.id === bot.id) return { ...m, text: '', pending: false, partial: undefined, checking: undefined, reply, confirm };
          if (m.id === user.id) return { ...m, text: reply.transcript! };
          return m;
        }),
      );
      this.mode.set('idle');
      return;
    }
    this.messages.update((list) =>
      list.map((m) => {
        if (m.id === bot.id) return { ...m, text: reply.text, pending: false, partial: undefined, checking: undefined, reply };
        // Voice turns show what we understood in the user's own bubble, as in the mockup.
        if (m.id === user.id && via === 'voice' && reply.transcript) {
          return { ...m, text: reply.transcript };
        }
        return m;
      }),
    );
    // Voice: the bar learns from the transcript once it is back (typed text was read before sending).
    if (!reply.error && input.kind !== 'text' && reply.transcript) this.learnFrom(reply.transcript, asked);
    // CSS-77: an English caller gets an English answer; the labels around it follow.
    if (!reply.error && toLang(reply.lang) === 'en') this.activeLang.set('en');
    this.mode.set('idle');
    this.persist();
    // Read the answer aloud as soon as it is on screen (Samuel, 4 Dec); "Stopp" under it ends it.
    const answered = this.messages().find((m) => m.id === bot.id);
    if (answered && reply.speech && !reply.error) this.toggleListen(answered);
  }

  /**
   * CSS-96: shows the streamed text in the pending bubble `id`. Off with `?no-stream` (plain /api/answer).
   * The final reply always replaces this text, so nothing that failed a check stays on screen.
   */
  private partialFor(id: number): ((text: string) => void) | undefined {
    if (NO_STREAM) return undefined;
    return (partial) => this.messages.update((list) => list.map((m) => (m.id === id && m.pending ? { ...m, partial } : m)));
  }

  /** CSS-98: clears the streamed text of bubble `id` and shows "Ich prüfe die Antwort nochmals …". */
  private resetFor(id: number): (() => void) | undefined {
    if (NO_STREAM) return undefined;
    return () =>
      this.messages.update((list) => list.map((m) => (m.id === id && m.pending ? { ...m, partial: undefined, checking: true } : m)));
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
/** CSS-136: the bot's last answer asked for the Franchise, so a bare amount ("CHF 500") answers it. */
/**
 * CSS-186: the chips of the "Stimmt das?" card, each amount with its role. Each amount and role once:
 * Whisper can repeat a number it heard (04_french: [200, 200]); an amount that also has a role drops its
 * unlabelled copy. The roles list may be missing or shorter (older backend): those amounts get null.
 */
export function confirmChips(amounts: number[], roles: (AmountRole | null)[]): Pick<ConfirmCard, 'amounts' | 'roles'> {
  const pairs = amounts.map((amount, i) => ({ amount, role: roles[i] ?? null }));
  const kept = pairs.filter((p, i) =>
    pairs.findIndex((q) => q.amount === p.amount && q.role === p.role) === i &&
    !(p.role === null && pairs.some((q) => q.amount === p.amount && q.role !== null)));
  return { amounts: kept.map((p) => p.amount), roles: kept.map((p) => p.role) };
}

export function askedForFranchise(messages: ChatMessage[]): boolean {
  const last = [...messages].reverse().find((m) => m.from === 'bot' && !m.pending);
  return !!last && last.reply?.route === 'clarify' && /franchi|franschi/i.test(last.text);
}

export function recentHistory(messages: ChatMessage[], exchanges = HISTORY_EXCHANGES): HistoryTurn[] {
  const turns: HistoryTurn[] = [];
  for (let i = 0; i + 1 < messages.length; i++) {
    const [user, bot] = [messages[i], messages[i + 1]];
    if (user.from !== 'user' || bot.from !== 'bot' || bot.pending || bot.reply?.error || bot.confirm) continue;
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
const LIVE_MAX_CHARS = 140;

/** CSS-171: the end of `text`, cut at a word, with "…" in front when it was longer. */
export function tail(text: string, max: number): string {
  const t = text.trim();
  if (t.length <= max) return t;
  const cut = t.slice(t.length - max);
  const space = cut.indexOf(' ');
  return '… ' + (space > 0 ? cut.slice(space + 1) : cut);
}

/** Relative height of each level bar while recording: high in the middle, low at the edges. */
const BAR_SHAPE = [0.45, 0.7, 0.95, 1.15, 0.95, 0.7, 0.45];

function formatSeconds(s: number, min = 1): string {
  const total = Math.max(min, Math.round(s));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}
