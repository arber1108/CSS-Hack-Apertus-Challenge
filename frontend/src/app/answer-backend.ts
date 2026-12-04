import { BotReply, ChatBackend, ChatContext, ChatInput, SourceRef } from './chat-backend';
import { SttChatBackend } from './stt-backend';
import { texts } from './i18n';

/** Stage-2 answer JSON (docs/stage-2-answer-and-speech.md §6), only the fields the UI uses. */
export interface AnswerResult {
  route: string;
  language?: string;
  answer_text: string;
  sources?: { id?: string; title?: string; url?: string | null }[];
}

/**
 * Text questions go to `POST {apiBase}/api/answer` as `{text, lang, history}` (history only when
 * there is one, CSS-27); audio still goes to speech
 * to text only. Behind a flag in main.ts until Stage 2 has a real endpoint (CSS-37 manual test).
 */
export class AnswerChatBackend implements ChatBackend {
  private readonly stt: SttChatBackend;

  constructor(private readonly fetchFn: typeof fetch = (...a) => fetch(...a)) {
    this.stt = new SttChatBackend(fetchFn);
  }

  async send(input: ChatInput, ctx: ChatContext): Promise<BotReply> {
    if (input.kind === 'audio') return this.stt.send(input, ctx);
    const t = texts(ctx.lang);
    try {
      const res = await this.fetchFn(`${ctx.apiBase}/api/answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: input.text, lang: ctx.lang, ...(ctx.history?.length ? { history: ctx.history } : {}) }),
      });
      if (!res.ok) return { text: t.offline, error: true };
      return toAnswerReply((await res.json()) as AnswerResult);
    } catch {
      return { text: t.offline, error: true };
    }
  }
}

/** Answer JSON -> what the widget shows. Sources without a title are left out. */
export function toAnswerReply(r: AnswerResult): BotReply {
  const sources: SourceRef[] = (r.sources ?? [])
    .filter((s) => s.title?.trim())
    .map((s) => ({ id: s.id, title: s.title!.trim(), url: s.url ?? null }));
  return { text: r.answer_text, sources };
}
