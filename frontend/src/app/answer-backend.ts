import { BotReply, CalcStep, ChartData, ChatBackend, ChatContext, ChatInput, Factor, SourceRef } from './chat-backend';
import { SttChatBackend } from './stt-backend';
import { texts } from './i18n';

/** Stage-2 answer JSON (docs/stage-2-answer-and-speech.md §6), only the fields the UI uses. */
export interface AnswerResult {
  route: string;
  language?: string;
  answer_text: string;
  sources?: { id?: string; title?: string; url?: string | null }[];
  calculation?: CalcStep[];
  uncertainty?: string | null;
  handover?: { summary_for_caller?: string; contact?: string; reason?: string } | null;
  not_sure_reasons?: string[];
  clarify_kind?: string | null;
  chart?: ChartData | null;
}

/**
 * Questions go to `POST {apiBase}/api/answer` as `{text, lang, history, profile}` (history only when
 * there is one, CSS-27; profile only when the context bar is set, CSS-71; style "simple" only for
 * "Einfacher erklären", CSS-81). Voice and audio files go to speech to text first (`POST /api/stt`);
 * the transcript is then sent to /api/answer like a typed question. Behind the `?answer-api`
 * the default in main.ts (`?stt-only` switches back to transcripts only).
 */
export class AnswerChatBackend implements ChatBackend {
  private readonly stt: SttChatBackend;

  constructor(private readonly fetchFn: typeof fetch = (...a) => fetch(...a)) {
    this.stt = new SttChatBackend(fetchFn);
  }

  async send(input: ChatInput, ctx: ChatContext): Promise<BotReply> {
    if (input.kind === 'text') return this.answer(input.text, ctx);
    if (input.kind === 'bill') return this.answerBill(input, ctx);
    const heard = await this.stt.send(input, ctx);
    // Not understood, server error or nothing said: show the STT reply (repeat / error) as before.
    if (heard.error || heard.needsRepeat || !heard.transcript) return heard;
    const reply = await this.answer(heard.transcript, ctx);
    // Keep what STT found (transcript for the user bubble, amounts, personal-data note, model info).
    return { ...heard, ...reply };
  }

  private async answerBill(input: Extract<ChatInput, { kind: 'bill' }>, ctx: ChatContext): Promise<BotReply> {
    const t = texts(ctx.lang);
    if (input.pdf.size > 100_000) return { text: t.sampleTooLarge, error: true };
    try {
      const bytes = new Uint8Array(await input.pdf.arrayBuffer());
      let binary = '';
      for (const byte of bytes) binary += String.fromCharCode(byte);
      const res = await this.fetchFn(`${ctx.apiBase}/api/bill/answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pdf_base64: btoa(binary), text: input.text, lang: ctx.lang }),
      });
      if (!res.ok) {
        const detail = await res.json().catch(() => null);
        if (detail?.detail?.code === 'llm_unavailable') return { text: t.modelUnavailable, error: true };
        return { text: detail?.detail?.message?.[ctx.lang] ?? t.sampleOnly, error: true };
      }
      return toAnswerReply((await res.json()) as AnswerResult);
    } catch {
      return { text: t.offline, error: true };
    }
  }

  private async answer(text: string, ctx: ChatContext): Promise<BotReply> {
    const t = texts(ctx.lang);
    try {
      const res = await this.fetchFn(`${ctx.apiBase}/api/answer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text,
          lang: ctx.lang,
          ...(ctx.history?.length ? { history: ctx.history } : {}),
          ...(ctx.profile ? { profile: ctx.profile } : {}),
          ...(ctx.style ? { style: ctx.style } : {}),
        }),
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
  const { text, factors } = splitFactors(r.answer_text ?? '');
  const h = r.handover;
  return {
    text,
    sources,
    route: r.route,
    calculation: (r.calculation ?? []).filter((c) => c?.step && Number.isFinite(c.chf)),
    uncertainty: r.uncertainty ?? null,
    factors,
    handover: h?.summary_for_caller || h?.contact
      ? { summary: h.summary_for_caller ?? '', contact: h.contact ?? '', reason: h.reason }
      : null,
    notSure: r.not_sure_reasons ?? [],
    clarifyKind: r.clarify_kind ?? null,
    chart: r.chart ?? null,
    speech: r.answer_text?.trim() || undefined,
    lang: r.language,
  };
}

const LIST_ITEM = /^\s*(?:[-•*–]|\d+[.)])\s+(.+)$/;

/**
 * Takes the list points ("- …", "1. …") out of the answer text, so the widget can show them as
 * numbered rows (Figma "Factors card"). "Title: text" is split into a bold title and the text.
 * Fewer than two points: the text stays as it is.
 */
export function splitFactors(answer: string): { text: string; factors: Factor[] } {
  const lines = answer.split('\n');
  const items = lines.map((l) => LIST_ITEM.exec(l)?.[1]?.trim()).filter((x): x is string => !!x);
  if (items.length < 2) return { text: answer, factors: [] };
  const text = lines
    .filter((l) => !LIST_ITEM.test(l))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
  const factors = items.map((item) => {
    const clean = item.replace(/\*\*/g, '');
    const colon = clean.indexOf(':');
    return colon > 0 && colon <= 60
      ? { title: clean.slice(0, colon).trim(), text: clean.slice(colon + 1).trim() }
      : { title: '', text: clean };
  });
  return { text, factors };
}
