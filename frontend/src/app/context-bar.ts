/**
 * Context bar at the top of the chat (CSS-71): the caller picks adult or child, their Franchise
 * and how much they already paid this year. Sent with every question as `profile`, kept in this
 * window only (no cookie, no localStorage, CSS-30).
 *
 * The Selbstbehalt is not selectable: it is fixed by law (10 %, cap CHF 700, children CHF 350;
 * KVG Art. 64, KVV Art. 103). Paid amounts count to the Franchise first, then to the Selbstbehalt.
 */

/** Selectable Franchises (KVV Art. 93, 103), same as src/calculator.py. */
export const FRANCHISES_ADULT = [300, 500, 1000, 1500, 2000, 2500] as const;
export const FRANCHISES_CHILD = [0, 100, 200, 300, 400, 500, 600] as const;
export const CAP_ADULT = 700;
export const CAP_CHILD = 350;
/** Slider step for the amount already paid. */
export const PAID_STEP = 50;

export interface Profile {
  child: boolean;
  franchise: number | null;
  /** Paid this calendar year: Franchise first, then Selbstbehalt. */
  paid: number;
  /** Where the values come from: picked in the bar, or heard in the chat. */
  origin: 'picked' | 'chat';
}

export const EMPTY_PROFILE: Profile = { child: false, franchise: null, paid: 0, origin: 'picked' };

export function franchises(child: boolean): readonly number[] {
  return child ? FRANCHISES_CHILD : FRANCHISES_ADULT;
}

export function cap(child: boolean): number {
  return child ? CAP_CHILD : CAP_ADULT;
}

/** Highest amount that can have been paid: the whole Franchise plus the whole Selbstbehalt cap. */
export function maxPaid(p: Profile): number {
  return p.franchise === null ? 0 : p.franchise + cap(p.child);
}

/** How the paid amount splits into Franchise and Selbstbehalt. */
export function split(p: Profile): { franchisePaid: number; copayPaid: number } {
  const franchise = p.franchise ?? 0;
  const paid = Math.min(Math.max(p.paid, 0), maxPaid(p));
  return { franchisePaid: Math.min(paid, franchise), copayPaid: Math.max(0, paid - franchise) };
}

/** A new Franchise or age group keeps the paid amount where it still fits. */
export function withFranchise(p: Profile, franchise: number | null, child = p.child): Profile {
  const next = { ...p, child, franchise, origin: 'picked' as const };
  return { ...next, paid: Math.min(p.paid, maxPaid(next)) };
}

/** The request field for /api/answer, or undefined when nothing is picked. */
export function toRequest(p: Profile): { deductible: number | null; paid: number; is_child: boolean } | undefined {
  if (p.franchise === null && !p.child) return undefined;
  return { deductible: p.franchise, paid: p.franchise === null ? 0 : split(p).franchisePaid + split(p).copayPaid, is_child: p.child };
}

const NUM = String.raw`(\d{1,3}(?:['’ ]\d{3})+|\d+)`;
const FRANCHISE_AMOUNT = new RegExp(String.raw`\b(?:franchi\w*|franschi\w*)\D{0,25}?` + NUM, 'i');
const PAID_AMOUNT = new RegExp(
  String.raw`\b(?:schon|bereits|scho|déjà|già)\s+(?:[^\d\s.,;?!]+\s+){0,3}?` + NUM +
    String.raw`(?=[^.?!]*\b(?:bezahlt|zahlt|zalt|angerechnet|payé\w*|pagat\w*)\b)`,
  'i',
);
const OTHER_SHARE = /selbstbehalt|säubstbehaut|quote-part|aliquota/i;
/** CSS-135: words that say the Franchise is a child's. Without them a children-only value is ignored. */
const NAMES_CHILD = /\b(?:kind\w*|chind\w*|sohn|söhn\w*|tochter|töchter|bueb|meitli|baby|enfant\w*|fils|fille|bambin\w*|figli\w*|child\w*|kid\w*|son|daughter)\b/i;
/**
 * CSS-112: a question about a choice or a what-if is not the caller's own Franchise
 * ("Soll ich die Franchise 2500 nehmen?", "was wäre wenn ich Franchise 500 hätte").
 */
const NOT_OWN = new RegExp(
  [
    String.raw`\bsoll(?:te)?\s+(?:ich|i)\b`, String.raw`\bsöll\w*\s+i\b`, String.raw`\bwür(?:de|d)\b`, String.raw`\bwär(?:e)?\b`,
    String.raw`\bhätt\w*\s+gern`, String.raw`\b(?:wenn|falls)\b[^.?!]{0,60}\bhätt`, String.raw`\blohnt`, String.raw`\bbesser\b`, String.raw`\bempf(?:ehl|iehl)`,
    String.raw`\b(?:nehmen|wählen|wechseln|umsteigen)\b`, String.raw`\bdevrais`, String.raw`\bvaut[- ]il mieux|\bmieux\b`,
    String.raw`\bsi j'avais\b`, String.raw`\bchoisir\b`, String.raw`\bdovrei\b`, String.raw`\bconviene\b`, String.raw`\bse avessi\b`,
    String.raw`\bscegliere\b`, String.raw`\bshould\b`, String.raw`\bwould\b`, String.raw`\bbetter\b`, String.raw`\bwhat if\b`,
  ].join('|'),
  'i',
);
/** CSS-136: "Ich habe eigentlich 1500": an own amount without the word Franchise (not a bill, not paid). */
const BARE_OWN = new RegExp(String.raw`\b(?:ich\s+hab(?:e)?|i\s+ha|j'ai|ho|i\s+have)\b\D{0,25}?` + NUM + String.raw`(?!\s*%)`, 'i');
const BILL_OR_PAID = /rechn|facture|fattura|bill|arzt|spital|kost|zahl|zalt|payé|pagat|paid|selbstbehalt|quote-part|aliquota|tag|jahr|prämie|prime|premio/i;
/** A bare amount after the bot asked for the Franchise ("CHF 500", "1'500 Franken"). */
const BARE_AMOUNT = new RegExp(String.raw`^\D{0,12}` + NUM + String.raw`\D{0,20}$`, 'i');

/**
 * Spoken Franchises as words (STT may write them out), DE / Swiss German / FR / IT / EN, mapped to
 * digits before reading: only the values that exist (adults; 0 to 600 for children).
 */
const NUMBER_WORDS: [RegExp, string][] = ([
  [String.raw`zwei\s*tausend\s*fünf\s*hundert|zwöi?\s*tuusig\s*füf\s*hundert|deux mille cinq cents?|duemila\s*cinquecento|two thousand five hundred`, '2500'],
  [String.raw`zwei\s*tausend|zwöi?\s*tuusig|deux mille|duemila|two thousand`, '2000'],
  [String.raw`(?:ein)?\s*tausend\s*fünf\s*hundert|fünfzehn\s*hundert|(?:ei)?\s*tuusig\s*füf\s*hundert|füfzähhundert|mille cinq cents?|quinze cents|mille\s*cinquecento|one thousand five hundred|fifteen hundred`, '1500'],
  [String.raw`(?:ein)?\s*tausend|(?:ei)?\s*tuusig|\bmille\b|one thousand|a thousand`, '1000'],
  [String.raw`sechs\s*hundert|sächs\s*hundert|six cents|seicento|six hundred`, '600'],
  [String.raw`fünf\s*hundert|füf\s*hundert|cinq cents|cinquecento|five hundred`, '500'],
  [String.raw`vier\s*hundert|vierhundert|quatre cents|quattrocento|four hundred`, '400'],
  [String.raw`drei\s*hundert|drü\s*hundert|trois cents|trecento|three hundred`, '300'],
  [String.raw`zwei\s*hundert|zwöi?\s*hundert|deux cents|duecento|two hundred`, '200'],
  [String.raw`(?:ein)?\s*hundert|(?:eis)?\s*hundert|one hundred|a hundred`, '100'],
] as [string, string][]).map(([words, digits]) => [new RegExp(String.raw`\b(?:` + words + String.raw`)\b`, 'gi'), digits]);

function digitsForWords(text: string): string {
  return NUMBER_WORDS.reduce((t, [re, digits]) => t.replace(re, digits), text);
}

const amount = (raw: string) => Number(raw.replace(/['’ ]/g, ''));

/** Which age group a Franchise value means (CSS-135), or null when it does not fit. */
function childFor(value: number, current: Profile, namesChild: boolean): boolean | null {
  const adultOk = FRANCHISES_ADULT.includes(value as never);
  const childOk = FRANCHISES_CHILD.includes(value as never);
  if (namesChild) return childOk ? true : null;
  if (current.child && childOk) return true;
  return adultOk ? false : null;
}

export interface DetectOptions {
  /** The bot's last message asked for the Franchise: a bare amount answers it (CSS-136). */
  askedForFranchise?: boolean;
}

/**
 * Values the caller said in the chat ("Franchise 2'500, davon schon 500 bezahlt"), to fill the bar.
 * Digits, or the Franchise values as spoken words. Unknown Franchises are ignored: the bot asks back
 * about them (G10-R1). A children-only value changes an adult bar only when the text names a child
 * (CSS-135). Questions about a choice and what-ifs are not the caller's own Franchise (CSS-112).
 */
export function detect(text: string, current: Profile, options: DetectOptions = {}): Profile | null {
  const said = digitsForWords(text);
  let next: Profile | null = null;
  const own = !NOT_OWN.test(said);
  const f = FRANCHISE_AMOUNT.exec(said) ??
    (options.askedForFranchise ? BARE_AMOUNT.exec(said) : null) ??
    (current.franchise !== null && !BILL_OR_PAID.test(said) ? BARE_OWN.exec(said) : null);
  if (f && own) {
    const value = amount(f[1]);
    const child = childFor(value, current, NAMES_CHILD.test(said));
    if (child !== null) {
      next = { ...withFranchise(current, value, child), origin: 'chat' };
      if (value !== current.franchise) next.paid = 0;
    }
  }
  const p = PAID_AMOUNT.exec(said);
  const base = next ?? current;
  if (p && base.franchise !== null) {
    const rest = said.slice(p.index + p[0].length).split(/[.?!,]/)[0];
    const value = amount(p[1]);
    const paid = OTHER_SHARE.test(rest) ? base.franchise + value : value;
    if (paid <= maxPaid(base)) next = { ...base, paid, origin: 'chat' };
  }
  return next;
}
