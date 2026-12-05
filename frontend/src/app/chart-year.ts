import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { SplitChart, YearChart } from './chat-backend';
import { Lang, chf } from './i18n';

/**
 * Year bar «How much can I pay at most?» (CSS-87, design-standards «Year bar»). A bar from 0 to the annual
 * maximum (Franchise + Selbstbehalt cap) in two zones: the Franchise filling up, then the Selbstbehalt up to
 * its cap. Shown on its own for `chart.type === 'jahr'` (route `explain`) and, without card chrome, inside
 * the split card when the caller named what earlier bills already cost them (`split` + year keys).
 *
 * Every amount comes from the chart JSON (src/chart.py, from the calculator's `year_status`); only the
 * split card's bill slider makes this file recompute «this bill» and «still open», with the calculator's
 * formula (`splitAt` in chart-split.ts). One Franchise only, never a Franchise picker (G1). Plain HTML/CSS,
 * no chart library; the bar is `aria-hidden`, the legend rows carry the facts, colour is never the only cue
 * (solid / striped / outlined fills and a text row for each).
 */

/** What the year bar draws, from a `jahr` chart or from a split chart with the year keys. */
export interface YearView {
  franchise: number;
  max_selbstbehalt: number;
  max_selbst_bezahlt: number;
  /** Paid this year before (this bill); null when the caller did not say. */
  franchise_bisher: number | null;
  selbstbehalt_bisher: number | null;
  bisher_bezahlt: number | null;
  /** This bill's parts towards the maximum (no Spitalbeitrag); 0 for the standalone bar. */
  franchise_rechnung: number;
  selbstbehalt_rechnung: number;
  rechnung_bezahlt: number;
  /** What can still come up to the maximum after this bill; null when not known. */
  noch_offen: number | null;
  beispiel: boolean;
  kind: boolean;
}

export interface YearSegment {
  zone: 'franchise' | 'copay';
  part: 'before' | 'bill' | 'open';
  chf: number;
  /** Width as a share of the annual maximum, 0..1. */
  share: number;
}

type Tone = 'franchise' | 'copay' | 'both';

interface YearTexts {
  title: string;
  titleEmbedded: string;
  own: (f: string) => string;
  example: (f: string) => string;
  exampleChild: string;
  here: string;
  max: (m: string) => string;
  before: string;
  bill: string;
  open: string;
  total: string;
  parts: (f: string, cap: string) => string;
  partsNoFranchise: (cap: string) => string;
  note: string;
  noteExample: string;
  noteSettings: string;
}

/** Texts of the year bar. Kept here (not in i18n.ts) so the chart stays one self-contained file. */
const YEAR_TEXTS: Record<Lang, YearTexts> = {
  de: {
    title: 'So viel zahlen Sie höchstens im Jahr',
    titleEmbedded: 'Ihr Jahr bis zum Maximum',
    own: (f) => `Ihre Franchise: ${f}`,
    example: (f) => `Beispiel: Franchise ${f}`,
    exampleChild: 'Beispiel: Kind, ohne Franchise',
    here: 'Sie stehen hier',
    max: (m) => `Max. ${m}`,
    before: 'Bisher dieses Jahr',
    bill: 'Diese Rechnung',
    open: 'Noch höchstens bis zum Maximum',
    total: 'Maximum im Jahr',
    parts: (f, cap) => `Franchise ${f} + Selbstbehalt höchstens ${cap}`,
    partsNoFranchise: (cap) => `Keine Franchise, Selbstbehalt höchstens ${cap}`,
    note: 'Gilt pro Kalenderjahr. Prämie und Spitalbeitrag nicht eingerechnet.',
    noteExample: ' Nur ein Beispiel, Ihre Franchise kann anders sein.',
    noteSettings: ' Wie viel Sie schon bezahlt haben, können Sie oben einstellen.',
  },
  fr: {
    title: 'Ce que vous payez au maximum par année',
    titleEmbedded: 'Votre année jusqu’au maximum',
    own: (f) => `Votre franchise: ${f}`,
    example: (f) => `Exemple: franchise ${f}`,
    exampleChild: 'Exemple: enfant, sans franchise',
    here: 'Vous êtes ici',
    max: (m) => `Max. ${m}`,
    before: 'Déjà payé cette année',
    bill: 'Cette facture',
    open: 'Encore au plus jusqu’au maximum',
    total: 'Maximum par année',
    parts: (f, cap) => `Franchise ${f} + quote-part au maximum ${cap}`,
    partsNoFranchise: (cap) => `Pas de franchise, quote-part au maximum ${cap}`,
    note: 'Valable par année civile. Prime et contribution hospitalière non comprises.',
    noteExample: ' Seulement un exemple, votre franchise peut être différente.',
    noteSettings: ' Vous pouvez indiquer en haut ce que vous avez déjà payé.',
  },
  it: {
    title: 'Quanto paga al massimo all’anno',
    titleEmbedded: 'Il suo anno fino al massimo',
    own: (f) => `La sua franchigia: ${f}`,
    example: (f) => `Esempio: franchigia ${f}`,
    exampleChild: 'Esempio: bambino, senza franchigia',
    here: 'Lei è qui',
    max: (m) => `Max. ${m}`,
    before: 'Già pagato quest’anno',
    bill: 'Questa fattura',
    open: 'Ancora al massimo fino al tetto annuo',
    total: 'Massimo all’anno',
    parts: (f, cap) => `Franchigia ${f} + aliquota al massimo ${cap}`,
    partsNoFranchise: (cap) => `Nessuna franchigia, aliquota al massimo ${cap}`,
    note: 'Vale per anno civile. Premio e contributo ospedaliero non inclusi.',
    noteExample: ' Solo un esempio, la sua franchigia può essere diversa.',
    noteSettings: ' Quanto ha già pagato può indicarlo in alto.',
  },
  en: {
    title: 'The most you pay in a year',
    titleEmbedded: 'Your year up to the maximum',
    own: (f) => `Your Franchise: ${f}`,
    example: (f) => `Example: Franchise ${f}`,
    exampleChild: 'Example: child, no Franchise',
    here: 'You are here',
    max: (m) => `Max. ${m}`,
    before: 'Paid so far this year',
    bill: 'This bill',
    open: 'Still at most up to the maximum',
    total: 'Maximum per year',
    parts: (f, cap) => `Franchise (deductible) ${f} + Selbstbehalt (co-payment) at most ${cap}`,
    partsNoFranchise: (cap) => `No Franchise (deductible), Selbstbehalt (co-payment) at most ${cap}`,
    note: 'Applies per calendar year. Premium and hospital contribution not included.',
    noteExample: ' Only an example, your Franchise may differ.',
    noteSettings: ' You can set what you have already paid at the top.',
  },
};

const cents = (n: number) => Math.round(n * 100) / 100;

/** Gap between the Franchise zone and the Selbstbehalt zone, px. */
const ZONE_GAP = 2;

/** The standalone year bar (`jahr`): every number copied from the JSON, no bill of its own. */
export function yearViewOf(c: YearChart): YearView {
  return {
    franchise: c.franchise, max_selbstbehalt: c.max_selbstbehalt, max_selbst_bezahlt: c.max_selbst_bezahlt,
    franchise_bisher: c.franchise_bisher, selbstbehalt_bisher: c.selbstbehalt_bisher, bisher_bezahlt: c.bisher_bezahlt,
    franchise_rechnung: 0, selbstbehalt_rechnung: 0, rechnung_bezahlt: 0,
    noch_offen: c.noch_offen, beispiel: c.beispiel, kind: c.kind,
  };
}

/**
 * The year bar inside the split card, or null when the split chart carries no year keys. Without `parts`
 * (or with the chart's own bill parts) every number is the JSON's; with other parts (the split card's bill
 * slider moved) «this bill» is `parts` and «still open» is the maximum minus what was paid before and with
 * this bill, rounded to cents like `splitAt`.
 */
export function yearViewOfSplit(c: SplitChart, parts?: { franchise: number; selbstbehalt: number }): YearView | null {
  if (c.franchise_bisher == null || c.selbstbehalt_bisher == null || c.jahr_bisher == null
    || c.max_selbst_bezahlt == null || c.jahr_offen == null) return null;
  const own = !parts || (parts.franchise === c.franchise && parts.selbstbehalt === c.selbstbehalt);
  const franchise = own ? c.franchise : parts.franchise;
  const selbstbehalt = own ? c.selbstbehalt : parts.selbstbehalt;
  const bill = own ? (c.jahr_rechnung ?? cents(c.franchise + c.selbstbehalt)) : cents(franchise + selbstbehalt);
  const open = own ? c.jahr_offen : Math.max(0, cents(c.max_selbst_bezahlt - c.jahr_bisher - bill));
  return {
    franchise: c.franchise_gewaehlt, max_selbstbehalt: c.max_selbstbehalt, max_selbst_bezahlt: c.max_selbst_bezahlt,
    franchise_bisher: c.franchise_bisher, selbstbehalt_bisher: c.selbstbehalt_bisher, bisher_bezahlt: c.jahr_bisher,
    franchise_rechnung: franchise, selbstbehalt_rechnung: selbstbehalt, rechnung_bezahlt: bill,
    noch_offen: open, beispiel: false, kind: c.kind,
  };
}

/** Divisor of every share: the annual maximum (Franchise + cap as a fallback). */
const maxOf = (v: YearView) => (v.max_selbst_bezahlt > 0 ? v.max_selbst_bezahlt : v.franchise + v.max_selbstbehalt);

/**
 * Segments of the bar, widths as shares of the annual maximum: Franchise zone [before, this bill, open], then
 * Selbstbehalt zone [before, this bill, open]. A Franchise of 0 (children) has no Franchise zone. An unknown
 * «before» (null) counts as 0. Parts are kept inside their zone, so the zones always have their full width.
 */
export function yearSegments(v: YearView): YearSegment[] {
  const max = maxOf(v);
  const zone = (key: YearSegment['zone'], size: number, before: number, bill: number): YearSegment[] => {
    const b = Math.min(Math.max(before, 0), size);
    const r = Math.min(Math.max(bill, 0), size - b);
    const open = cents(size - b - r);
    return ([['before', b], ['bill', r], ['open', open]] as const).map(([part, amount]) => ({
      zone: key, part, chf: amount, share: max > 0 ? amount / max : 0,
    }));
  };
  return [
    ...(v.franchise > 0 ? zone('franchise', v.franchise, v.franchise_bisher ?? 0, v.franchise_rechnung) : []),
    ...zone('copay', v.max_selbstbehalt, v.selbstbehalt_bisher ?? 0, v.selbstbehalt_rechnung),
  ];
}

/**
 * Where the caller stands after the filled parts, as a share of the maximum: inside the Selbstbehalt zone
 * once any Selbstbehalt was paid (the Franchise is then full), else inside the Franchise zone. null when
 * it is not known what was paid.
 */
export function markerShare(v: YearView): number | null {
  const max = maxOf(v);
  if (v.bisher_bezahlt == null || !(max > 0)) return null;
  const copay = (v.selbstbehalt_bisher ?? 0) + v.selbstbehalt_rechnung;
  const at = copay > 0 ? v.franchise + copay : (v.franchise_bisher ?? 0) + v.franchise_rechnung;
  return Math.min(1, Math.max(0, at / max));
}

/** How the «Sie stehen hier» label sits on the marker so it stays inside the bar. */
export function markerAlign(share: number): 'start' | 'center' | 'end' {
  return share < 0.2 ? 'start' : share > 0.8 ? 'end' : 'center';
}

/**
 * The Franchise tick at the zone border: only with a Franchise, a zone at least 15 % wide, and room left of
 * «Max. CHF …» (Selbstbehalt zone at least 35 %). The total's sub-line names the Franchise anyway.
 */
export function showFranchiseTick(v: YearView): boolean {
  const max = maxOf(v);
  if (!(v.franchise > 0) || !(max > 0)) return false;
  const share = v.franchise / max;
  return share >= 0.15 && 1 - share >= 0.35;
}

/** Swatch colours of a legend row: the zones its amount lies in. */
function tone(v: YearView, franchise: number, copay: number): Tone {
  if (!(v.franchise > 0)) return 'copay';
  if (copay > 0) return franchise > 0 ? 'both' : 'copay';
  return 'franchise';
}

@Component({
  selector: 'css-vb-year-bar',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @let v = chart();
    @let tx = t();
    @let pin = marker();
    <div [class]="embedded() ? 'year embedded' : 'year card'">
      <div class="head">
        <p class="label">{{ embedded() ? tx.titleEmbedded : tx.title }}</p>
        @if (!embedded()) { <span class="tag">{{ tag() }}</span> }
      </div>
      <div class="plot" aria-hidden="true">
        @if (pin) {
          <div class="here-row"><span [class]="'here ' + pin.align" [style.left]="pin.left">{{ tx.here }}</span></div>
        }
        <div class="bar-wrap">
          <div class="bar">
            @for (z of zones(); track z.key) {
              <div [class]="'zone ' + z.key" [style.flex-grow]="z.share">
                @for (s of z.parts; track s.part) {
                  <span [class]="'seg ' + s.part" [style.flex-grow]="s.rel"></span>
                }
              </div>
            }
          </div>
          @if (pin) { <span class="pin" [style.left]="pin.left"></span> }
        </div>
        <div class="ticks">
          <span class="tick start">0</span>
          @if (franchiseTick()) { <span class="tick franchise" [style.left]="pos(v.franchise / max())">{{ num(v.franchise) }}</span> }
          <span class="tick end">{{ tx.max(chf(v.max_selbst_bezahlt)) }}</span>
        </div>
      </div>
      <ul class="legend">
        @if (v.bisher_bezahlt != null) {
          <li class="row-before">
            <span [class]="'swatch solid ' + beforeTone()" aria-hidden="true"></span>
            <span class="name">{{ tx.before }}</span>
            <span class="num">{{ chf(v.bisher_bezahlt ?? 0) }}</span>
          </li>
        }
        @if (embedded()) {
          <li class="row-bill">
            <span [class]="'swatch striped ' + billTone()" aria-hidden="true"></span>
            <span class="name">{{ tx.bill }}</span>
            <span class="num">{{ chf(v.rechnung_bezahlt) }}</span>
          </li>
        }
        @if (v.noch_offen != null) {
          <li class="row-open" [attr.aria-live]="embedded() ? 'polite' : null">
            <span class="swatch open" aria-hidden="true"></span>
            <span class="name">{{ tx.open }}</span>
            <span class="num">{{ chf(v.noch_offen ?? 0) }}</span>
          </li>
        }
        <li class="total">
          <div class="total-line">
            <span class="swatch none" aria-hidden="true"></span>
            <span class="name">{{ tx.total }}</span>
            <span class="num">{{ chf(v.max_selbst_bezahlt) }}</span>
          </div>
          <p class="sub">{{ partsText() }}</p>
        </li>
      </ul>
      <p class="note">{{ note() }}</p>
    </div>
  `,
  styles: `
    :host { display: block; }
    .year { display: flex; flex-direction: column; gap: var(--vb-space-8); text-align: left; }
    .card { background: var(--vb-surface); border: 1px solid var(--vb-border); border-radius: var(--vb-radius-lg); box-shadow: var(--vb-shadow-card); padding: var(--vb-space-16); }
    .embedded { border-top: 1px solid var(--vb-border); padding-top: var(--vb-space-8); }
    p { margin: 0; }
    .head { display: flex; flex-direction: column; align-items: flex-start; gap: var(--vb-space-4); }
    .label { font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text-muted); }
    .tag { font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-primary); background: var(--vb-primary-tint); border-radius: var(--vb-radius-sm); padding: 2px var(--vb-space-8); }
    .plot { display: flex; flex-direction: column; gap: var(--vb-space-4); }
    .here-row { position: relative; height: 16px; }
    .here { position: absolute; top: 0; white-space: nowrap; font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text); }
    .here.start { transform: translateX(-1px); }
    .here.center { transform: translateX(-50%); }
    .here.end { transform: translateX(calc(-100% + 1px)); }
    .bar-wrap { position: relative; }
    .bar { display: flex; gap: 2px; height: 28px; border-radius: var(--vb-radius-sm); overflow: hidden; }
    .zone { display: flex; flex: 1 1 0; min-width: 0; }
    .seg { flex: 1 1 0; min-width: 2px; }
    .franchise .before { background: var(--vb-primary); }
    .copay .before { background: var(--vb-accent); }
    .franchise .bill { background: repeating-linear-gradient(45deg, var(--vb-primary) 0 4px, var(--vb-primary-tint) 4px 8px); }
    .copay .bill { background: repeating-linear-gradient(45deg, var(--vb-accent) 0 4px, var(--vb-primary-tint) 4px 8px); }
    .seg.open { background: var(--vb-primary-tint); box-shadow: inset 0 0 0 1px var(--vb-border-strong); }
    .pin { position: absolute; top: calc(-1 * var(--vb-space-4)); bottom: calc(-1 * var(--vb-space-4)); width: 2px; margin-left: -1px; border-radius: 1px; background: var(--vb-text); box-shadow: 0 0 0 1px var(--vb-surface); }
    .ticks { position: relative; height: 16px; font-size: 12px; line-height: 16px; color: var(--vb-text-muted); font-variant-numeric: tabular-nums; }
    .tick { position: absolute; top: 0; white-space: nowrap; }
    .tick.start { left: 0; }
    .tick.franchise { transform: translateX(-50%); }
    .tick.end { right: 0; }
    .legend { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--vb-space-4); }
    .legend li, .total-line { display: flex; align-items: center; gap: var(--vb-space-8); }
    .legend li.total { display: block; border-top: 1px solid var(--vb-border); padding-top: var(--vb-space-4); }
    .swatch { width: 12px; height: 12px; border-radius: 3px; flex: none; }
    .swatch.solid.franchise { background: var(--vb-primary); }
    .swatch.solid.copay { background: var(--vb-accent); }
    .swatch.solid.both { background: linear-gradient(135deg, var(--vb-primary) 50%, var(--vb-accent) 50%); }
    .swatch.striped.franchise { background: repeating-linear-gradient(45deg, var(--vb-primary) 0 3px, var(--vb-primary-tint) 3px 6px); }
    .swatch.striped.copay { background: repeating-linear-gradient(45deg, var(--vb-accent) 0 3px, var(--vb-primary-tint) 3px 6px); }
    .swatch.striped.both { background: repeating-linear-gradient(45deg, var(--vb-primary) 0 3px, var(--vb-primary-tint) 3px 6px, var(--vb-accent) 6px 9px, var(--vb-primary-tint) 9px 12px); }
    .swatch.open { background: var(--vb-primary-tint); box-shadow: inset 0 0 0 1px var(--vb-border-strong); }
    .swatch.none { background: none; box-shadow: none; }
    .name { flex: 1; }
    .num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
    .total .name { font-weight: 600; }
    .total .num { font-weight: 700; color: var(--vb-primary); }
    .sub { margin-left: calc(12px + var(--vb-space-8)); font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
    .note { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
  `,
})
export class YearBar {
  readonly chart = input.required<YearView>();
  readonly lang = input<Lang>('de');
  /** Inside the split card: no card chrome, a «this bill» row, no marker. */
  readonly embedded = input(false);

  protected readonly chf = chf;
  protected readonly t = computed(() => YEAR_TEXTS[this.lang()] ?? YEAR_TEXTS.de);
  protected readonly max = computed(() => maxOf(this.chart()));

  /** The two zones of the bar, each with its non-empty parts; `rel` is the part's share of its zone. */
  protected readonly zones = computed(() => {
    const segments = yearSegments(this.chart());
    return (['franchise', 'copay'] as const)
      .map((key) => {
        const parts = segments.filter((s) => s.zone === key);
        const share = parts.reduce((sum, s) => sum + s.share, 0);
        return { key, share, parts: parts.filter((s) => s.share > 0).map((s) => ({ ...s, rel: s.share / share })) };
      })
      .filter((z) => z.share > 0);
  });

  /** «Sie stehen hier»: only standalone and only when it is known what was paid. */
  protected readonly marker = computed(() => {
    const share = markerShare(this.chart());
    if (this.embedded() || share === null) return null;
    return { left: this.pos(share), align: markerAlign(share) };
  });

  protected readonly franchiseTick = computed(() => showFranchiseTick(this.chart()));

  protected readonly tag = computed(() => {
    const v = this.chart();
    const t = this.t();
    if (!v.beispiel) return t.own(chf(v.franchise));
    return v.kind && v.franchise === 0 ? t.exampleChild : t.example(chf(v.franchise));
  });

  protected readonly partsText = computed(() => {
    const v = this.chart();
    const t = this.t();
    return v.franchise > 0 ? t.parts(chf(v.franchise), chf(v.max_selbstbehalt)) : t.partsNoFranchise(chf(v.max_selbstbehalt));
  });

  protected readonly note = computed(() => {
    const v = this.chart();
    const t = this.t();
    return t.note + (v.beispiel ? t.noteExample : '') + (v.bisher_bezahlt == null && !this.embedded() ? t.noteSettings : '');
  });

  protected readonly beforeTone = computed(() => {
    const v = this.chart();
    return tone(v, v.franchise_bisher ?? 0, v.selbstbehalt_bisher ?? 0);
  });
  protected readonly billTone = computed(() => {
    const v = this.chart();
    return tone(v, v.franchise_rechnung, v.selbstbehalt_rechnung);
  });

  /**
   * CSS `left` for a share of the maximum. The zones share the bar width minus the 2 px gap, so a point in
   * the Selbstbehalt zone moves right by the gap.
   */
  protected pos(share: number): string {
    const v = this.chart();
    const gap = v.franchise > 0 ? ZONE_GAP : 0;
    const past = gap && share > v.franchise / this.max() + 1e-9 ? gap : 0;
    return `calc((100% - ${gap}px) * ${share} + ${past}px)`;
  }

  protected num(v: number): string {
    return chf(v).replace('CHF ', '');
  }
}
