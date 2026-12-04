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
 * Questions go to `POST {apiBase}/api/answer` as `{text, lang, history}` (history only when
 * there is one, CSS-27). Voice and audio files go to speech to text first (`POST /api/stt`);
 * the transcript is then sent to /api/answer like a typed question. Behind the `?answer-api`
 * flag in main.ts.
 */
export class AnswerChatBackend implements ChatBackend {
  private readonly stt: SttChatBackend;

  constructor(private readonly fetchFn: typeof fetch = (...a) => fetch(...a)) {
    this.stt = new SttChatBackend(fetchFn);
  }

  async send(input: ChatInput, ctx: ChatContext): Promise<BotReply> {
    if (input.kind === 'text') return this.answer(input.text, ctx);
    const heard = await this.stt.send(input, ctx);
    // Not understood, server error or nothing said: show the STT reply (repeat / error) as before.
    if (heard.error || heard.needsRepeat || !heard.transcript) return heard;
    const reply = await this.answer(heard.transcript, ctx);
    // Keep what STT found (transcript for the user bubble, amounts, personal-data note, model info).
    return { ...heard, ...reply };
  }

  private async answer(text: string, ctx: ChatContext): Promise<BotReply> {
    const t = texts(ctx.lang);
    try {
      const res = await this.fetchFn(`${ctx.apiBase}/api/answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, lang: ctx.lang, ...(ctx.history?.length ? { history: ctx.history } : {}) }),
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
