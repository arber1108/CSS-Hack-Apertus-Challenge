import { InjectionToken } from '@angular/core';

import { Lang } from './i18n';

/** What the user sent in one turn. */
export type ChatInput =
  | { kind: 'audio'; audio: Blob; filename: string }
  | { kind: 'bill'; pdf: File; text: string }
  | { kind: 'text'; text: string };

/** Stage-1 contract (docs/stage-1-speech-to-text.md section 3). */
/** CSS-186: what a spoken amount is, as /api/stt pairs it. */
export type AmountRole = 'franchise' | 'bill';

export interface SttResult {
  request_id: string;
  language: 'gsw' | 'de' | 'fr' | 'it' | 'en' | 'other';
  transcript_raw: string;
  transcript_de: string;
  amounts_chf: number[];
  /** CSS-186: the role of each amount, paired like the calculator does; null when unknown. */
  amount_roles?: (AmountRole | null)[];
  personal_data_detected: boolean;
  confidence: number;
  needs_repeat: boolean;
  /** CSS-161: ask the caller "Stimmt das?" before answering (low confidence or a spoken amount). */
  needs_confirmation?: boolean;
  confirm_reason?: 'low_confidence' | 'amounts' | null;
  model: string;
  duration_s: number;
  latency_ms: number;
}

/** One source under an answer (CSS-37, guardrails G3). `url` is null for repo-file sources. */
export interface SourceRef {
  id?: string;
  title: string;
  url: string | null;
}

/** One row of the calculator table (stage-2 §6). Amounts come from src/calculator.py, never the LLM. */
export interface CalcStep {
  step: string;
  chf: number;
}

/** Handover block of the answer JSON: what the caller takes along, and where to go (G9, G13). */
export interface Handover {
  summary: string;
  contact: string;
  reason?: string;
  /** Case facts for staff (CSS-163): topic, Franchise, bill, split; built in Python, Standard German. */
  facts?: string[];
}

/** One numbered point of a list in the answer (Figma "Factor Row"), e.g. the factors of G1. */
export interface Factor {
  title: string;
  text: string;
}

/** Chart data of an answer (stage-2 §6.1, CSS-82). Numbers come from src/chart.py, never the LLM. */
export interface SplitChart {
  type: 'split';
  rechnung: number;
  franchise: number;
  selbstbehalt: number;
  versicherung: number;
  selbst_bezahlt: number;
  franchise_gewaehlt: number;
  franchise_offen: number;
  selbstbehalt_offen: number;
  max_selbstbehalt: number;
  kind: boolean;
  /** Inputs of the bill slider (CSS-87): Selbstbehalt rate and what was still open before this bill. */
  satz?: number;
  franchise_offen_vorher?: number;
  selbstbehalt_offen_vorher?: number;
  /** Hospital stay only (CSS-87): CHF 15 per chargeable day, as its own block. */
  spitalbeitrag?: number;
  spital_tage?: number;
  spital_tagesbeitrag?: number;
  /** Why no contribution is due, or null. */
  spital_befreit?: 'kind' | 'ausbildung' | 'mutterschaft' | null;
  /**
   * Year bar inside the split card (CSS-87 «several bills in a year»): only when the caller said what earlier
   * bills already cost them this year. Paid before this bill, the annual maximum (Franchise + cap) and what can
   * still come up to it after this bill.
   */
  franchise_bisher?: number;
  selbstbehalt_bisher?: number;
  /** franchise_bisher + selbstbehalt_bisher. */
  jahr_bisher?: number;
  /** What this bill adds towards the maximum: franchise + selbstbehalt (no Spitalbeitrag). */
  jahr_rechnung?: number;
  max_selbst_bezahlt?: number;
  jahr_offen?: number;
}

export interface CurveChart {
  type: 'curve';
  franchise: number;
  satz: number;
  max_selbstbehalt: number;
  kosten_bis_max: number;
  max_selbst_bezahlt: number;
  beispiel: boolean;
  kind: boolean;
}

/**
 * «How much can I pay at most?» (CSS-87): a bar up to the annual maximum (Franchise + Selbstbehalt cap) with a
 * marker where the caller stands. The `*_bisher` values are null when the caller did not say what they paid.
 */
export interface YearChart {
  type: 'jahr';
  franchise: number;
  max_selbstbehalt: number;
  max_selbst_bezahlt: number;
  franchise_bisher: number | null;
  selbstbehalt_bisher: number | null;
  bisher_bezahlt: number | null;
  noch_offen: number | null;
  beispiel: boolean;
  kind: boolean;
}

/**
 * Children vs. adults (CSS-87): two explainer curves for the age groups, each with its ordinary Franchise
 * (fixed by law, never one to choose between, G1). Same formula as the curve card.
 */
export interface AgeChart {
  type: 'alter';
  satz: number;
  erwachsene_franchise: number;
  erwachsene_max_selbstbehalt: number;
  erwachsene_kosten_bis_max: number;
  erwachsene_max: number;
  kinder_franchise: number;
  kinder_max_selbstbehalt: number;
  kinder_kosten_bis_max: number;
  kinder_max: number;
  beispiel: boolean;
}

/**
 * Pregnancy and maternity (CSS-87): when cost sharing stops for general treatments. Treatments until
 * 31.12.2026 from week `befreit_ab_woche_bisher` (13), from `neue_regel_ab_jahr` (2027) from the first day,
 * both until `wochen_nach_geburt` (8) weeks after birth; maternity services are always free.
 */
export interface MaternityChart {
  type: 'mutterschaft';
  befreit_ab_woche_bisher: number;
  befreit_ab_woche_neu: number;
  neue_regel_ab_jahr: number;
  wochen_nach_geburt: number;
  /** A typical birth week, only to draw the timeline; labelled «Geburt», never a week number. */
  geburt_woche: number;
}

export type ChartData = SplitChart | CurveChart | YearChart | AgeChart | MaternityChart;

/** What the bot shows for one turn. */
export interface BotReply {
  /** Text of the bot bubble. */
  text: string;
  /** What the bot understood the user said (shown in the user's bubble for voice input). */
  transcript?: string;
  amountsChf?: number[];
  /** CSS-186: Franchise or bill for each entry of amountsChf (null: unknown). */
  amountRoles?: (AmountRole | null)[];
  /** Sources of the answer, shown small under the bubble (CSS-37). */
  sources?: SourceRef[];
  personalDataDetected?: boolean;
  needsRepeat?: boolean;
  /** CSS-161/162: speech to text was unsure or heard an amount; the widget asks "Stimmt das?" first. */
  needsConfirmation?: boolean;
  confirmReason?: 'low_confidence' | 'amounts' | null;
  /** Behaviour of the answer: calculate, explain, recommendation_redirect, clarify, handover, medical_referral. */
  route?: string;
  /** Calculator table (Figma screen 5). */
  calculation?: CalcStep[];
  /** Chart under the answer (CSS-83 split bar, CSS-84 curve, CSS-87 year bar, age curves, maternity); null = no chart. */
  chart?: ChartData | null;
  /** Note under the table, e.g. "Vereinfachtes Beispiel …". */
  uncertainty?: string | null;
  /** List points taken out of the answer text (Figma screen 6). */
  factors?: Factor[];
  handover?: Handover | null;
  /** Why the bot is not sure (src/certainty.py), e.g. no_source (Figma screen 8). */
  notSure?: string[];
  /** What a clarifying question asks for (CSS-58): picks the quick-reply chips, see quick-replies.ts. */
  clarifyKind?: string | null;
  /** Whole checked answer text to read aloud (CSS-70); absent = nothing is spoken. */
  speech?: string;
  /** Language the answer is written in (answer JSON `language`), picks the voice. */
  lang?: string;
  /**
   * CSS-180: the answer text is Swiss German (answer JSON `dialect: "gsw"`). There is no Swiss German
   * voice, so "Anhören" is greyed out for this answer and it is not read aloud.
   */
  dialect?: 'gsw';
  /** Small technical line under the bubble, e.g. model and latency. */
  meta?: string;
  error?: boolean;
}

/**
 * The one seam between the UI and the server. Today: speech to text only.
 * Later: an implementation that calls the Apertus answer endpoint; swap it in `main.ts`.
 */
export interface ChatBackend {
  send(input: ChatInput, ctx: ChatContext): Promise<BotReply>;
}

export interface ChatContext {
  lang: Lang;
  /** Base URL of the FastAPI backend, '' = same origin. Set via the `api-base` attribute. */
  apiBase: string;
  /**
   * Earlier turns of this chat, oldest first (CSS-27: the last 5 exchanges). Kept only in the
   * browser; the server stores nothing (CSS-30).
   */
  history?: HistoryTurn[];
  /** Context bar (CSS-71): Franchise and amount already paid, kept in this window only (CSS-30). */
  profile?: { deductible: number | null; paid: number; is_child: boolean };
  /** "Einfacher erklären" (CSS-81): the same question again, answered in plain words. Fixed value only. */
  style?: 'simple';
  /** CSS-133 (experiment, Mundart switch on the about page): German answers in Swiss German. Only sent when switched on. */
  dialect?: 'gsw';
  /**
   * Set: the answer is streamed (`POST /api/answer/stream`, CSS-96, arc42 AD20) and this gets the text
   * so far each time it grows by a sentence that passed the server's sentence checks. The returned
   * reply is the fully checked answer and always replaces that text. Not set: plain `POST /api/answer`.
   */
  onPartial?: (text: string) => void;
  /** CSS-98: the streamed text is withdrawn because the answer is written again; the final reply follows. */
  onReset?: () => void;
}

export interface HistoryTurn {
  role: 'user' | 'assistant';
  content: string;
}

/** Exchanges (user + bot) sent with each question (CSS-27, decided 4 Dec). */
export const HISTORY_EXCHANGES = 5;

export const CHAT_BACKEND = new InjectionToken<ChatBackend>('CHAT_BACKEND');

