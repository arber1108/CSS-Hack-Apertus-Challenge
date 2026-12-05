import { Lang } from './i18n';

/**
 * One chip under a clarifying question (CSS-58, Figma screen 4 "Rückfrage – Schnellantworten").
 * `send`: sent at once as the caller's next turn (shown in their bubble, so nothing is hidden).
 * `fill`: put into the text field instead, for an amount the caller still has to type.
 */
export interface QuickReply {
  label: string;
  send?: string;
  fill?: string;
}

/**
 * What the clarifying question asks for: `clarify_kind` of the answer JSON (src/answer.py).
 * amounts: Franchise and what is already counted (template clarify_amounts, calculator input missing)
 * invalid_franchise / contradiction / bill_missing / franchise_missing: router input rules G10-R1..R4
 * unclear: the router was not sure (clarify_unclear) · off_topic: G14
 */
export type ClarifyKind =
  | 'amounts'
  | 'invalid_franchise'
  | 'contradiction'
  | 'bill_missing'
  | 'franchise_missing'
  | 'unclear'
  | 'off_topic';

type ReplySet = Partial<Record<ClarifyKind, QuickReply[]>> & { caption: string };

// Franchise amounts that exist for adults (KVV Art. 93, 103; same list as src/router/inputs.py).
const FRANCHISES = ["300", "500", "1'000", "1'500", "2'000", "2'500"];

const de = (() => {
  const first: QuickReply = {
    label: 'Nein, erster Arztbesuch dieses Jahr',
    send: 'Nein, dieses Jahr wurde noch nichts an meine Franchise angerechnet.',
  };
  const counted: QuickReply = { label: 'Ja, es wurde schon etwas angerechnet', fill: 'Schon an die Franchise angerechnet: CHF ' };
  const unknown: QuickReply = {
    label: 'Das weiss ich nicht',
    send: 'Das weiss ich nicht. Zeigen Sie mir bitte ein allgemeines Beispiel.',
  };
  const franchise: QuickReply[] = FRANCHISES.map((f) => ({ label: `CHF ${f}`, send: `Meine Franchise ist CHF ${f}.` }));
  return {
    caption: 'Rückfrage · bitte auswählen',
    amounts: [first, counted, unknown],
    franchise_missing: [first, counted, unknown],
    contradiction: [first, counted, unknown],
    bill_missing: [{ label: 'Rechnungsbetrag eingeben', fill: 'Die Rechnung beträgt CHF ' }, unknown],
    invalid_franchise: [...franchise, unknown],
  } satisfies ReplySet;
})();

const fr = (() => {
  const first: QuickReply = {
    label: 'Non, première consultation cette année',
    send: 'Non, rien n’a encore été imputé sur ma franchise cette année.',
  };
  const counted: QuickReply = { label: 'Oui, une partie a déjà été imputée', fill: 'Déjà imputé sur la franchise : CHF ' };
  const unknown: QuickReply = {
    label: 'Je ne sais pas',
    send: 'Je ne sais pas. Montrez-moi s’il vous plaît un exemple général.',
  };
  const franchise: QuickReply[] = FRANCHISES.map((f) => ({ label: `CHF ${f}`, send: `Ma franchise est de CHF ${f}.` }));
  return {
    caption: 'Question · veuillez choisir',
    amounts: [first, counted, unknown],
    franchise_missing: [first, counted, unknown],
    contradiction: [first, counted, unknown],
    bill_missing: [{ label: 'Saisir le montant de la facture', fill: 'La facture s’élève à CHF ' }, unknown],
    invalid_franchise: [...franchise, unknown],
  } satisfies ReplySet;
})();

const it = (() => {
  const first: QuickReply = {
    label: 'No, prima visita quest’anno',
    send: 'No, quest’anno non è ancora stato computato nulla sulla mia franchigia.',
  };
  const counted: QuickReply = { label: 'Sì, qualcosa è già stato computato', fill: 'Già computato sulla franchigia: CHF ' };
  const unknown: QuickReply = {
    label: 'Non lo so',
    send: 'Non lo so. Mi mostri per favore un esempio generale.',
  };
  const franchise: QuickReply[] = FRANCHISES.map((f) => ({ label: `CHF ${f}`, send: `La mia franchigia è di CHF ${f}.` }));
  return {
    caption: 'Domanda · scelga per favore',
    amounts: [first, counted, unknown],
    franchise_missing: [first, counted, unknown],
    contradiction: [first, counted, unknown],
    bill_missing: [{ label: 'Inserire l’importo della fattura', fill: 'La fattura ammonta a CHF ' }, unknown],
    invalid_franchise: [...franchise, unknown],
  } satisfies ReplySet;
})();

const en = (() => {
  const first: QuickReply = {
    label: 'No, first doctor’s visit this year',
    send: 'No, nothing has been counted towards my deductible this year yet.',
  };
  const counted: QuickReply = { label: 'Yes, some has already been counted', fill: 'Already counted towards the deductible: CHF ' };
  const unknown: QuickReply = {
    label: 'I don’t know',
    send: 'I don’t know. Please show me a general example.',
  };
  const franchise: QuickReply[] = FRANCHISES.map((f) => ({ label: `CHF ${f}`, send: `My deductible is CHF ${f}.` }));
  return {
    caption: 'Question · please choose',
    amounts: [first, counted, unknown],
    franchise_missing: [first, counted, unknown],
    contradiction: [first, counted, unknown],
    bill_missing: [{ label: 'Enter the bill amount', fill: 'The bill is CHF ' }, unknown],
    invalid_franchise: [...franchise, unknown],
  } satisfies ReplySet;
})();

const SETS: Record<Lang, ReplySet> = { de, fr, it, en };

/** Chips for a clarifying question, or [] when the kind has none (unclear / off_topic keep the generic ones). */
export function quickReplies(kind: string | null | undefined, lang: Lang): QuickReply[] {
  if (!kind) return [];
  return (SETS[lang] ?? SETS.de)[kind as ClarifyKind] ?? [];
}

export function quickReplyCaption(lang: Lang): string {
  return (SETS[lang] ?? SETS.de).caption;
}
