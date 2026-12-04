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

import { BotReply, CHAT_BACKEND, ChatInput } from './chat-backend';
import { LANGS, Lang, chf, safeLink, texts, toLang } from './i18n';
import { Recorder } from './recorder';

export interface ChatMessage {
  id: number;
  from: 'user' | 'bot';
  text: string;
  /** How the user sent it; shown as a small label on the bubble. */
  via?: 'voice' | 'file' | 'text';
  pending?: boolean;
  reply?: BotReply;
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
  private readonly recorder = new Recorder();
  private nextId = 1;

  /** Attribute `lang`: de | fr | it. */
  readonly lang = input('de');
  /** Attribute `api-base`: URL of the FastAPI backend, empty = same origin. */
  readonly apiBase = input('');
  /** Event `dismiss`: the back arrow was pressed (the host app decides what to do). */
  readonly dismiss = output<void>();

  protected readonly LANGS = LANGS;
  protected readonly activeLang = signal<Lang>('de');
  protected readonly t = computed(() => texts(this.activeLang()));
  protected readonly messages = signal<ChatMessage[]>([]);
  protected readonly mode = signal<Mode>('idle');
  protected readonly draft = signal('');
  protected readonly canRecord = Recorder.supported();
  protected readonly chf = chf;
  protected readonly link = safeLink;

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
  }

  protected setLang(lang: Lang): void {
    this.activeLang.set(lang);
  }

  protected async startRecording(): Promise<void> {
    if (this.mode() !== 'idle') return;
    try {
      await this.recorder.start();
      this.mode.set('listening');
    } catch {
      this.push({ from: 'bot', text: this.t().micDenied, reply: { text: this.t().micDenied, error: true } });
    }
  }

  protected async stopRecording(): Promise<void> {
    if (this.mode() !== 'listening') return;
    const rec = await this.recorder.stop();
    this.mode.set('idle');
    if (!rec) return;
    const label = formatSeconds(rec.seconds);
    await this.send({ kind: 'audio', audio: rec.audio, filename: rec.filename }, label, 'voice');
  }

  protected cancelRecording(): void {
    this.recorder.cancel();
    this.mode.set('idle');
    queueMicrotask(() => this.textInput()?.nativeElement.focus());
  }

  protected async onFile(event: Event): Promise<void> {
    const el = event.target as HTMLInputElement;
    const file = el.files?.[0];
    el.value = '';
    if (!file || this.mode() !== 'idle') return;
    await this.send({ kind: 'audio', audio: file, filename: file.name }, file.name, 'file');
  }

  protected async submitText(text = this.draft()): Promise<void> {
    const q = text.trim();
    if (!q || this.mode() !== 'idle') return;
    this.draft.set('');
    await this.send({ kind: 'text', text: q }, q, 'text');
  }

  protected reset(): void {
    this.messages.set([]);
  }

  /** Sends one turn: user bubble, pending bot bubble, then the reply from the backend. */
  async send(input: ChatInput, userText: string, via: ChatMessage['via']): Promise<void> {
    this.mode.set('busy');
    const user = this.push({ from: 'user', text: userText, via });
    const bot = this.push({ from: 'bot', text: this.t().transcribing, pending: true });
    let reply: BotReply;
    try {
      reply = await this.backend.send(input, { lang: this.activeLang(), apiBase: this.apiBase() });
    } catch {
      reply = { text: this.t().offline, error: true };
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
  }

  private push(m: Omit<ChatMessage, 'id'>): ChatMessage {
    const msg = { ...m, id: this.nextId++ };
    this.messages.update((list) => [...list, msg]);
    return msg;
  }
}

function formatSeconds(s: number): string {
  const total = Math.max(1, Math.round(s));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}
