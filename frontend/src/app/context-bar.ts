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

const amount = (raw: string) => Number(raw.replace(/['’ ]/g, ''));

/**
 * Values the caller said in the chat ("Franchise 2'500, davon schon 500 bezahlt"), to fill the bar.
 * Only digits; spoken number words stay with the server (src/stt/amounts.py). Unknown Franchises
 * are ignored: the bot asks back about them (G10-R1).
 */
export function detect(text: string, current: Profile): Profile | null {
  let next: Profile | null = null;
  const f = FRANCHISE_AMOUNT.exec(text);
  if (f) {
    const value = amount(f[1]);
    const child = FRANCHISES_ADULT.includes(value as never) ? current.child && FRANCHISES_CHILD.includes(value as never) : true;
    if (franchises(child).includes(value)) {
      next = { ...withFranchise(current, value, child), origin: 'chat' };
      if (value !== current.franchise) next.paid = 0;
    }
  }
  const p = PAID_AMOUNT.exec(text);
  const base = next ?? current;
  if (p && base.franchise !== null) {
    const rest = text.slice(p.index + p[0].length).split(/[.?!,]/)[0];
    const value = amount(p[1]);
    const paid = OTHER_SHARE.test(rest) ? base.franchise + value : value;
    if (paid <= maxPaid(base)) next = { ...base, paid, origin: 'chat' };
  }
  return next;
}
