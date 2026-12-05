import { BotReply, ChatBackend, ChatContext, ChatInput, SttResult } from './chat-backend';
import { texts } from './i18n';

/**
 * Stage 1 only: sends audio to `POST /api/stt`. The transcription becomes the user's message,
 * the bot replies with a placeholder (plus amounts and the personal-data note).
 * Replace with an answer-stage backend once Stage 2 has an endpoint.
 */
export class SttChatBackend implements ChatBackend {
  constructor(private readonly fetchFn: typeof fetch = (...a) => fetch(...a)) {}

  async send(input: ChatInput, ctx: ChatContext): Promise<BotReply> {
    const t = texts(ctx.lang);
    if (input.kind === 'text') {
      return { text: t.textNotYet };
    }
    if (input.kind === 'bill') {
      return { text: t.sampleOnly, error: true };
    }
    const form = new FormData();
    form.append('audio', input.audio, input.filename);
    let res: Response;
    try {
      res = await this.fetchFn(`${ctx.apiBase}/api/stt`, { method: 'POST', body: form });
    } catch {
      return { text: t.offline, error: true };
    }
    if (!res.ok) {
      return { text: await serverMessage(res, ctx.lang, t.offline), error: true };
    }
    return toReply((await res.json()) as SttResult, ctx);
  }
}

export function toReply(r: SttResult, ctx: ChatContext): BotReply {
  const t = texts(ctx.lang);
  const transcript = r.transcript_raw.trim();
  const understood = !r.needs_repeat && transcript;
  return {
    // personalDataDetected: no extra note since CSS-187 (the answer says it); the chat history saves a placeholder.
    // Placeholder until the answer stage (Apertus) is connected.
    text: understood ? t.answerPending : t.repeat,
    // Shown as the user's own message, replacing the "voice message" label.
    transcript: transcript || undefined,
    amountsChf: r.amounts_chf,
    amountRoles: r.amount_roles,
    personalDataDetected: r.personal_data_detected,
    needsRepeat: r.needs_repeat,
    needsConfirmation: !!understood && !!r.needs_confirmation,
    confirmReason: understood ? (r.confirm_reason ?? null) : null,
    meta: `${r.model} · ${r.language} · ${(r.latency_ms / 1000).toFixed(1)} s`,
  };
}

/** The backend sends `{detail: {code, message: {de, fr}}}` for expected failures. */
async function serverMessage(res: Response, lang: string, fallback: string): Promise<string> {
  try {
    const body = await res.json();
    const msg = body?.detail?.message;
    if (msg && typeof msg === 'object') return msg[lang] ?? msg.de ?? fallback;
  } catch {
    /* not JSON */
  }
  return fallback;
}
