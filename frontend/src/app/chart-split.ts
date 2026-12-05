import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { SplitChart } from './chat-backend';
import { Lang, chf } from './i18n';

/** Texts of the split bar. Kept here (not in i18n.ts) so the chart stays one self-contained file. */
const SPLIT_TEXTS: Record<Lang, { title: string; franchise: string; copay: string; insurer: string; self: string }> = {
  de: { title: 'So teilt sich die Rechnung auf', franchise: 'Franchise', copay: 'Selbstbehalt 10 %', insurer: 'Versicherung zahlt', self: 'Sie zahlen selbst' },
  fr: { title: 'Répartition de la facture', franchise: 'Franchise', copay: 'Quote-part 10 %', insurer: 'L’assurance paie', self: 'Vous payez' },
  it: { title: 'Ripartizione della fattura', franchise: 'Franchigia', copay: 'Aliquota 10 %', insurer: 'L’assicurazione paga', self: 'Lei paga' },
  en: { title: 'How the bill is split', franchise: 'Deductible (Franchise)', copay: 'Co-payment 10 %', insurer: 'Insurance pays', self: 'You pay' },
};

/** A segment narrower than this share of the bar shows its amount only in the legend. */
export const MIN_LABEL_SHARE = 0.2;

export interface SplitSegment {
  key: 'franchise' | 'copay' | 'insurer';
  label: string;
  chf: number;
  /** Share of the bill, 0..1. */
  share: number;
  /** Amount shown inside the bar segment. */
  inside: boolean;
}

/**
 * Segments of the bar, in the order Franchise, Selbstbehalt, insurance. All amounts are copied from
 * the chart JSON (stage-2 §6.1, built by src/chart.py from the calculator); nothing is computed here
 * except each segment's width.
 */
export function splitSegments(c: SplitChart, lang: Lang): SplitSegment[] {
  const t = SPLIT_TEXTS[lang] ?? SPLIT_TEXTS.de;
  const total = c.rechnung > 0 ? c.rechnung : c.franchise + c.selbstbehalt + c.versicherung;
  const parts: [SplitSegment['key'], string, number][] = [
    ['franchise', t.franchise, c.franchise],
    ['copay', t.copay, c.selbstbehalt],
    ['insurer', t.insurer, c.versicherung],
  ];
  return parts.map(([key, label, amount]) => {
    const share = total > 0 ? Math.max(0, amount) / total : 0;
    return { key, label, chf: amount, share, inside: share >= MIN_LABEL_SHARE };
  });
}

/**
 * Stacked bar for a calculated bill (CSS-83): Franchise / Selbstbehalt / what the insurance pays.
 * Shown under the calculation card when the answer's `chart.type` is `split`. Plain HTML/CSS, no
 * chart library; colours are the design tokens (`--vb-*`) inherited from the widget.
 * Colour is not the only cue: amounts sit in the segments (when wide enough) and in the legend rows.
 */
@Component({
  selector: 'css-vb-split-bar',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="card split">
      <p class="label">{{ t().title }} · {{ chf(chart().rechnung) }}</p>
      <div class="bar" aria-hidden="true">
        @for (s of segments(); track s.key) {
          @if (s.share > 0) {
            <span class="seg" [class]="'seg ' + s.key" [style.flex-grow]="s.share">
              @if (s.inside) { {{ num(s.chf) }} }
            </span>
          }
        }
      </div>
      <ul class="legend">
        @for (s of segments(); track s.key) {
          <li>
            <span class="swatch" [class]="'swatch ' + s.key" aria-hidden="true"></span>
            <span class="name">{{ s.label }}</span>
            <span class="num">{{ chf(s.chf) }}</span>
          </li>
        }
        <li class="total">
          <span class="swatch none" aria-hidden="true"></span>
          <span class="name">{{ t().self }}</span>
          <span class="num">{{ chf(chart().selbst_bezahlt) }}</span>
        </li>
      </ul>
    </div>
  `,
  styles: `
    :host { display: block; }
    .card { background: var(--vb-surface); border: 1px solid var(--vb-border); border-radius: var(--vb-radius-lg); box-shadow: var(--vb-shadow-card); padding: var(--vb-space-12) var(--vb-space-16); display: flex; flex-direction: column; gap: var(--vb-space-8); }
    .label { margin: 0; font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text-muted); }
    .bar { display: flex; gap: 2px; min-height: 28px; border-radius: var(--vb-radius-sm); overflow: hidden; }
    .seg { flex: 0 1 0; min-width: 4px; display: flex; align-items: center; justify-content: center; padding: 0 var(--vb-space-4); font-size: 12px; line-height: 16px; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; }
    .franchise { background: var(--vb-primary); color: var(--vb-on-primary); }
    .copay { background: var(--vb-accent); color: var(--vb-on-primary); }
    .insurer { background: var(--vb-primary-tint); color: var(--vb-primary); box-shadow: inset 0 0 0 1px var(--vb-border-strong); }
    .legend { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--vb-space-4); }
    .legend li { display: flex; align-items: center; gap: var(--vb-space-8); }
    .swatch { width: 12px; height: 12px; border-radius: 3px; flex: none; }
    .swatch.none { background: none; }
    .name { flex: 1; }
    .num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
    .total { border-top: 1px solid var(--vb-border); padding-top: var(--vb-space-4); font-weight: 700; }
    .total .num { color: var(--vb-primary); }
  `,
})
export class SplitBar {
  readonly chart = input.required<SplitChart>();
  readonly lang = input<Lang>('de');

  protected readonly t = computed(() => SPLIT_TEXTS[this.lang()] ?? SPLIT_TEXTS.de);
  protected readonly segments = computed(() => splitSegments(this.chart(), this.lang()));
  protected readonly chf = chf;
  protected num(v: number): string {
    return chf(v).replace('CHF ', '');
  }
}
