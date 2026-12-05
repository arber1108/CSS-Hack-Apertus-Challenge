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
  handover?: { summary_for_caller?: string; contact?: string; reason?: string; facts?: string[] } | null;
  not_sure_reasons?: string[];
  clarify_kind?: string | null;
  chart?: ChartData | null;
  /** CSS-180: "gsw" when the answer text is Swiss German (no voice for it), else null. */
  dialect?: string | null;
}

/**
 * Questions go to `POST {apiBase}/api/answer` as `{text, lang, history, profile}` (history only when
 * there is one, CSS-27; profile only when the context bar is set, CSS-71; style "simple" only for
 * "Einfacher erklären", CSS-81; dialect "gsw" only when the Mundart switch is on, CSS-133). Voice and audio files go to speech to text first (`POST /api/stt`);
 * the transcript is then sent to /api/answer like a typed question. With `ctx.onPartial` (CSS-96) the
 * question goes to `/api/answer/stream` instead and the text so far is passed on while it is written. Behind the `?answer-api`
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
    // CSS-162: unsure transcript or a spoken amount: the widget shows it and asks "Stimmt das?" first.
    // Nothing goes to /api/answer until the caller taps "Ja" or sends a corrected text.
    if (heard.needsConfirmation) return { ...heard, text: '' };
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
    const onPartial = ctx.onPartial;
    const body = JSON.stringify({
      text,
      lang: ctx.lang,
      ...(ctx.history?.length ? { history: ctx.history } : {}),
      ...(ctx.profile ? { profile: ctx.profile } : {}),
      ...(ctx.style ? { style: ctx.style } : {}),
      ...(ctx.dialect ? { dialect: ctx.dialect } : {}),
    });
    const post = (path: string) =>
      this.fetchFn(`${ctx.apiBase}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body });
    try {
      // CSS-96: with onPartial the answer is streamed (server-sent events, arc42 AD20). A backend
      // without the stream endpoint (404) gets the plain request instead.
      let res = await post(onPartial ? '/api/answer/stream' : '/api/answer');
      const streamed = onPartial && res.status !== 404;
      if (onPartial && !streamed) res = await post('/api/answer');
      if (!res.ok) return { text: t.offline, error: true };
      if (!streamed) return toAnswerReply((await res.json()) as AnswerResult);
      const final = await readAnswerStream(res, onPartial!, ctx.onReset);
      return final ? toAnswerReply(final) : { text: t.offline, error: true };
    } catch {
      return { text: t.offline, error: true };
    }
  }
}

/**
 * Reads the server-sent events of `POST /api/answer/stream` (CSS-62, arc42 AD20): each `text` event
 * holds the whole answer so far and goes to `onPartial`; the one `final` event is the fully checked
 * answer. A `reset` event (CSS-98: a draft failed a check and is written again) goes to `onReset`.
 * Returns null when the stream ends without it (`error` event, or the connection was cut).
 */
export async function readAnswerStream(
  res: Response,
  onPartial: (text: string) => void,
  onReset?: () => void,
): Promise<AnswerResult | null> {
  const reader = res.body?.getReader();
  if (!reader) return null;
  const decoder = new TextDecoder();
  let buffer = '';
  let final: AnswerResult | null = null;
  const handle = (block: string) => {
    const event = /^event: ?(.+)$/m.exec(block)?.[1]?.trim();
    const data = /^data: ?(.+)$/m.exec(block)?.[1];
    if (!event || !data) return;
    let payload: { text?: unknown; answer?: AnswerResult };
    try {
      payload = JSON.parse(data);
    } catch {
      return;
    }
    if (event === 'text' && typeof payload.text === 'string') onPartial(payload.text);
    else if (event === 'reset') onReset?.();
    else if (event === 'final' && payload.answer) final = payload.answer;
  };
  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, '\n');
    let end: number;
    while ((end = buffer.indexOf('\n\n')) >= 0) {
      handle(buffer.slice(0, end));
      buffer = buffer.slice(end + 2);
    }
    if (done) break;
  }
  if (buffer.trim()) handle(buffer);
  return final;
}

/** CSS-163: the case facts of the handover card, only when the server sent some. */
function facts(list: unknown): { facts?: string[] } {
  const kept = Array.isArray(list) ? list.filter((f): f is string => typeof f === 'string' && !!f.trim()) : [];
  return kept.length ? { facts: kept } : {};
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
      ? { summary: h.summary_for_caller ?? '', contact: h.contact ?? '', reason: h.reason, ...facts(h.facts) }
      : null,
    notSure: r.not_sure_reasons ?? [],
    clarifyKind: r.clarify_kind ?? null,
    chart: r.chart ?? null,
    speech: r.answer_text?.trim() || undefined,
    lang: r.language,
    ...(r.dialect === 'gsw' ? { dialect: 'gsw' as const } : {}),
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
