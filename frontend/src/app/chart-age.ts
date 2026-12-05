import { ChangeDetectionStrategy, Component, ViewEncapsulation, computed, input, linkedSignal } from '@angular/core';

import { fmt, paidYourself } from './chart-curve';
import { AgeChart, CurveChart } from './chat-backend';
import { Lang, chf, toLang } from './i18n';

/**
 * Children vs. adults (CSS-87): two explainer curves "costs in the year -> paid yourself", one per age group,
 * each with the group's ORDINARY Franchise from the chart JSON (adults CHF 300, children CHF 0, fixed by law).
 * Shown under an explain answer when `chart.type === 'alter'` (src/chart.py `age_chart`). These are age groups,
 * never Franchises the caller could choose between (G1): no Franchise picker, the tag says «ordentliche Franchise».
 * Same formula as the curve card (`paidYourself` from chart-curve.ts). Plain inline SVG, no chart library.
 *
 * Adults: solid primary line; children: dashed accent line. Direct labels on the flat parts, the legend rows and
 * the result box name the groups in text, so colour is never the only cue. A slider, or a tap / drag on the
 * chart, picks the yearly costs; a marker on each line and the result box show what each group pays there.
 */

/** Plot size in px (viewBox), the same as the curve card; the SVG scales to the card width. */
const W = 326;
const H = 176;
const L = 40;
const R = W - 8;
const T = 16;
const B = H - 28;
/**
 * An x-axis label closer than this to another one is left out. A label like «7’300» is about 32 px wide at
 * 12 px (Nunito Sans, tabular figures), so two centred labels need at least that much room plus a small gap.
 */
const MIN_TICK_GAP = 34;
/** Direct labels sit this far above the flat part of their line, clear of the 7 px marker and its ring. */
const LABEL_LIFT = 10;

export interface AgeLine {
  /** The four corners of the line: start, end of Franchise, cap reached, right edge. */
  points: [number, number][];
  /** Polyline `points` attribute. */
  line: string;
}

export interface AgeGeometry {
  adults: AgeLine;
  children: AgeLine;
  x: (cost: number) => number;
  y: (paid: number) => number;
  xMax: number;
  yMax: number;
}

export interface AgeTick {
  /** Yearly costs the label stands for. */
  cost: number;
  /** x position of the label (kept clear of the y axis). */
  x: number;
}

/** The two age groups as curve parameters [adults, children], each with its ordinary Franchise from the JSON. */
export function ageGroups(c: AgeChart): [CurveChart, CurveChart] {
  const group = (kind: boolean): CurveChart => ({
    type: 'curve',
    franchise: kind ? c.kinder_franchise : c.erwachsene_franchise,
    satz: c.satz,
    max_selbstbehalt: kind ? c.kinder_max_selbstbehalt : c.erwachsene_max_selbstbehalt,
    kosten_bis_max: kind ? c.kinder_kosten_bis_max : c.erwachsene_kosten_bis_max,
    max_selbst_bezahlt: kind ? c.kinder_max : c.erwachsene_max,
    beispiel: true,
    kind,
  });
  return [group(false), group(true)];
}

/** What each group pays itself for yearly costs `k` (same formula as src/calculator.py). */
export function agePaidAt(c: AgeChart, k: number): { adults: number; children: number } {
  const [adults, children] = ageGroups(c);
  return { adults: paidYourself(adults, k), children: paidYourself(children, k) };
}

/** Both lines on the same axes: x up to a bit past the adults' cap, y up to a bit above the adults' maximum. */
export function ageGeometry(c: AgeChart): AgeGeometry {
  const xMax = c.erwachsene_kosten_bis_max * 1.2;
  const yMax = c.erwachsene_max * 1.25;
  const x = (k: number) => L + ((R - L) * k) / xMax;
  const y = (v: number) => B - ((B - T) * v) / yMax;
  const lineOf = (g: CurveChart): AgeLine => {
    const ks = [0, g.franchise, g.kosten_bis_max, xMax].map((k) => Math.min(k, xMax));
    const points = ks.map((k) => [round(x(k)), round(y(paidYourself(g, k)))] as [number, number]);
    return { points, line: points.map((p) => p.join(',')).join(' ') };
  };
  const [adults, children] = ageGroups(c);
  return { adults: lineOf(adults), children: lineOf(children), x, y, xMax, yMax };
}

/**
 * x-axis labels: the adults' break points (Franchise, cap reached), then the children's (Franchise if any,
 * cap reached). A label closer than 34 px to one already kept is left out.
 */
export function ageTicks(c: AgeChart, g: AgeGeometry = ageGeometry(c)): AgeTick[] {
  const costs = [c.erwachsene_franchise, c.erwachsene_kosten_bis_max, c.kinder_franchise, c.kinder_kosten_bis_max];
  const out: AgeTick[] = [];
  for (const cost of costs) {
    if (cost <= 0 || cost > g.xMax || out.some((t) => t.cost === cost)) continue;
    const x = round(Math.max(g.x(cost), L + 14));
    if (out.every((t) => Math.abs(t.x - x) >= MIN_TICK_GAP)) out.push({ cost, x });
  }
  return out;
}

/** Slider end: the right edge of the chart, rounded down to CHF 100. */
export const ageSliderMax = (c: AgeChart) => Math.floor((c.erwachsene_kosten_bis_max * 1.2) / 100) * 100;

const round = (n: number) => Math.round(n * 10) / 10;
let uid = 0;

interface AgeTexts {
  title: string;
  tag: string;
  axis: string;
  /** Legend row titles. */
  adults: string;
  children: string;
  /** Short group names for the labels in the plot. */
  adultsShort: string;
  childrenShort: string;
  plotLabel: (who: string, m: string) => string;
  /** Legend text of a group with a Franchise, and of one without. */
  withFranchise: (f: string, pct: number, cap: string, m: string) => string;
  noFranchise: (pct: number, m: string) => string;
  /** Group names as the subject of the aria sentences. */
  ariaAdults: string;
  ariaChildren: string;
  ariaWith: (who: string, f: string, pct: number, k: string, m: string) => string;
  ariaNo: (who: string, pct: number, k: string, m: string) => string;
  adultsPay: string;
  childrenPay: string;
  slider: string;
  hint: string;
  valueText: (k: string, a: string, c: string) => string;
  note: string;
}

/** Texts of the age-group card. Kept here (not in i18n.ts) so the chart stays one self-contained file. */
const TEXTS: Record<Lang, AgeTexts> = {
  de: {
    title: 'Kinder und Erwachsene: so viel zahlen Sie selbst',
    tag: 'Beispiel: ordentliche Franchise',
    axis: 'Kosten im Jahr (CHF)',
    adults: 'Erwachsene',
    children: 'Kinder bis 18',
    adultsShort: 'Erwachsene',
    childrenShort: 'Kinder',
    plotLabel: (who, m) => `${who} · max. CHF ${m}`,
    withFranchise: (f, p, cap, m) =>
      `Franchise CHF ${f} zahlen Sie ganz selbst, danach ${p} % bis höchstens CHF ${cap} Selbstbehalt. Höchstens CHF ${m} im Jahr.`,
    noFranchise: (p, m) => `Keine Franchise: ab dem ersten Franken ${p} %, höchstens CHF ${m} im Jahr.`,
    ariaAdults: 'Erwachsene',
    ariaChildren: 'Kinder bis 18',
    ariaWith: (who, f, p, k, m) =>
      `${who} zahlen bis CHF ${f} Kosten alles selbst, danach ${p} %. Ab CHF ${k} Kosten höchstens CHF ${m} im Jahr.`,
    ariaNo: (who, p, k, m) =>
      `${who} zahlen keine Franchise, ab dem ersten Franken ${p} %. Ab CHF ${k} Kosten höchstens CHF ${m} im Jahr.`,
    adultsPay: 'Erwachsene zahlen',
    childrenPay: 'Kinder zahlen',
    slider: 'Kosten im Jahr',
    hint: 'Ziehen oder auf die Grafik tippen. Nur die Kosten ändern sich.',
    valueText: (k, a, c) => `CHF ${k} Kosten: Erwachsene zahlen CHF ${a}, Kinder CHF ${c}`,
    note: 'Ordentliche Franchise ohne Wahl. Mit einer gewählten Franchise verschiebt sich die Kurve. Prämie nicht eingerechnet. Gilt pro Kalenderjahr.',
  },
  fr: {
    title: 'Enfants et adultes : ce que vous payez vous-même',
    tag: 'Exemple : franchise ordinaire',
    axis: 'Coûts par année (CHF)',
    adults: 'Adultes',
    children: 'Enfants jusqu’à 18 ans',
    adultsShort: 'Adultes',
    childrenShort: 'Enfants',
    plotLabel: (who, m) => `${who} · max. CHF ${m}`,
    withFranchise: (f, p, cap, m) =>
      `Vous payez vous-même toute la franchise de CHF ${f}, ensuite ${p} % de quote-part, au maximum CHF ${cap}. Au maximum CHF ${m} par année.`,
    noFranchise: (p, m) => `Pas de franchise : ${p} % de quote-part dès le premier franc, au maximum CHF ${m} par année.`,
    ariaAdults: 'Les adultes',
    ariaChildren: 'Les enfants jusqu’à 18 ans',
    ariaWith: (who, f, p, k, m) =>
      `${who} paient tout jusqu’à CHF ${f} de coûts, ensuite ${p} %. Dès CHF ${k} de coûts, au maximum CHF ${m} par année.`,
    ariaNo: (who, p, k, m) =>
      `${who} ne paient pas de franchise, ${p} % dès le premier franc. Dès CHF ${k} de coûts, au maximum CHF ${m} par année.`,
    adultsPay: 'Les adultes paient',
    childrenPay: 'Les enfants paient',
    slider: 'Coûts par année',
    hint: 'Faites glisser ou touchez le graphique. Seuls les coûts changent.',
    valueText: (k, a, c) => `CHF ${k} de coûts : adultes CHF ${a}, enfants CHF ${c}`,
    note: 'Franchise ordinaire, sans choix. Avec une franchise choisie, la courbe se déplace. Prime non comprise. Valable par année civile.',
  },
  it: {
    title: 'Bambini e adulti: quanto paga di tasca propria',
    tag: 'Esempio: franchigia ordinaria',
    axis: 'Costi all’anno (CHF)',
    adults: 'Adulti',
    children: 'Bambini fino a 18 anni',
    adultsShort: 'Adulti',
    childrenShort: 'Bambini',
    plotLabel: (who, m) => `${who} · max. CHF ${m}`,
    withFranchise: (f, p, cap, m) =>
      `La franchigia di CHF ${f} la paga interamente lei, poi il ${p} % di aliquota, al massimo CHF ${cap}. Al massimo CHF ${m} all’anno.`,
    noFranchise: (p, m) => `Nessuna franchigia: dal primo franco il ${p} % di aliquota, al massimo CHF ${m} all’anno.`,
    ariaAdults: 'Gli adulti',
    ariaChildren: 'I bambini fino a 18 anni',
    ariaWith: (who, f, p, k, m) =>
      `${who} pagano tutto fino a CHF ${f} di costi, poi il ${p} %. Da CHF ${k} di costi al massimo CHF ${m} all’anno.`,
    ariaNo: (who, p, k, m) =>
      `${who} non pagano franchigia, il ${p} % dal primo franco. Da CHF ${k} di costi al massimo CHF ${m} all’anno.`,
    adultsPay: 'Gli adulti pagano',
    childrenPay: 'I bambini pagano',
    slider: 'Costi all’anno',
    hint: 'Trascini o tocchi il grafico. Cambiano solo i costi.',
    valueText: (k, a, c) => `CHF ${k} di costi: adulti CHF ${a}, bambini CHF ${c}`,
    note: 'Franchigia ordinaria, senza scelta. Con una franchigia scelta la curva si sposta. Premio non incluso. Vale per anno civile.',
  },
  en: {
    title: 'Children and adults: what you pay yourself',
    tag: 'Example: ordinary Franchise',
    axis: 'Costs per year (CHF)',
    adults: 'Adults',
    children: 'Children up to 18',
    adultsShort: 'Adults',
    childrenShort: 'Children',
    plotLabel: (who, m) => `${who} · max. CHF ${m}`,
    withFranchise: (f, p, cap, m) =>
      `You pay the Franchise (deductible) of CHF ${f} in full yourself, then ${p} % Selbstbehalt (co-payment) up to at most CHF ${cap}. At most CHF ${m} a year.`,
    noFranchise: (p, m) => `No Franchise (deductible): ${p} % Selbstbehalt (co-payment) from the first franc, at most CHF ${m} a year.`,
    ariaAdults: 'Adults',
    ariaChildren: 'Children up to 18',
    ariaWith: (who, f, p, k, m) =>
      `${who} pay everything up to CHF ${f} in costs, then ${p} %. From CHF ${k} in costs at most CHF ${m} a year.`,
    ariaNo: (who, p, k, m) =>
      `${who} pay no Franchise, ${p} % from the first franc. From CHF ${k} in costs at most CHF ${m} a year.`,
    adultsPay: 'Adults pay',
    childrenPay: 'Children pay',
    slider: 'Costs per year',
    hint: 'Drag or tap the chart. Only the costs change.',
    valueText: (k, a, c) => `CHF ${k} in costs: adults pay CHF ${a}, children CHF ${c}`,
    note: 'Ordinary Franchise, not a choice. With a chosen Franchise the curve shifts. Premium not included. Applies per calendar year.',
  },
};

export function ageTexts(lang: string): AgeTexts {
  return TEXTS[toLang(lang)] ?? TEXTS.de;
}

/** Legend text of one group: with or without a Franchise, numbers from the JSON. */
function groupText(g: CurveChart, t: AgeTexts): string {
  const pct = Math.round(g.satz * 100);
  return g.franchise > 0
    ? t.withFranchise(fmt(g.franchise), pct, fmt(g.max_selbstbehalt), fmt(g.max_selbst_bezahlt))
    : t.noFranchise(pct, fmt(g.max_selbst_bezahlt));
}

/** The aria sentence of one group. */
function groupAria(g: CurveChart, who: string, t: AgeTexts): string {
  const pct = Math.round(g.satz * 100);
  const [k, m] = [fmt(g.kosten_bis_max), fmt(g.max_selbst_bezahlt)];
  return g.franchise > 0 ? t.ariaWith(who, fmt(g.franchise), pct, k, m) : t.ariaNo(who, pct, k, m);
}

/** The two legend rows [adults, children]. */
export function ageLegend(c: AgeChart, lang = 'de'): { key: 'adults' | 'children'; title: string; text: string }[] {
  const t = ageTexts(lang);
  const [adults, children] = ageGroups(c);
  return [
    { key: 'adults', title: t.adults, text: groupText(adults, t) },
    { key: 'children', title: t.children, text: groupText(children, t) },
  ];
}

@Component({
  selector: 'css-vb-age-curves',
  encapsulation: ViewEncapsulation.ShadowDom,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrls: ['./tokens.css'],
  styles: `
    :host { display: block; }
    .card { background: var(--vb-surface); border: 1px solid var(--vb-border); border-radius: var(--vb-radius-lg); box-shadow: var(--vb-shadow-card); padding: var(--vb-space-16); display: flex; flex-direction: column; gap: var(--vb-space-12); }
    p { margin: 0; }
    .head { display: flex; flex-direction: column; align-items: flex-start; gap: var(--vb-space-4); }
    .label { font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text-muted); }
    .tag { font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-primary); background: var(--vb-primary-tint); border-radius: var(--vb-radius-sm); padding: 2px var(--vb-space-8); }
    svg.plot { display: block; width: 100%; height: auto; overflow: visible; stroke: none; fill: none; touch-action: none; cursor: pointer; }
    .plot text { font: 12px/16px var(--vb-font); fill: var(--vb-text-muted); font-variant-numeric: tabular-nums; stroke: none; }
    .plot text.lab { paint-order: stroke; stroke: var(--vb-surface); stroke-width: 3; stroke-linejoin: round; }
    .plot text.lab.adults { font-weight: 600; fill: var(--vb-text); }
    .plot text.lab.children { fill: var(--vb-accent); }
    .plot .axis { stroke: var(--vb-border-strong); stroke-width: 1; }
    .plot .grid { stroke: var(--vb-border); stroke-width: 1; }
    .plot .line { stroke-width: 2.5; stroke-linejoin: round; stroke-linecap: round; fill: none; }
    .plot .line.adults { stroke: var(--vb-primary); }
    .plot .line.children { stroke: var(--vb-accent); stroke-linecap: butt; }
    .plot .dot { fill: var(--vb-surface); stroke-width: 2; }
    .plot .dot.adults { stroke: var(--vb-primary); }
    .plot .dot.children { stroke: var(--vb-accent); }
    .plot .marker-line { stroke: var(--vb-border-strong); stroke-width: 1.5; }
    .plot .marker { stroke: var(--vb-surface); stroke-width: 2; }
    .plot .marker.adults { fill: var(--vb-primary); }
    .plot .marker.children { fill: var(--vb-accent); }
    .result { background: var(--vb-primary-tint); border-radius: var(--vb-radius-sm); padding: var(--vb-space-8) var(--vb-space-12); display: flex; flex-direction: column; gap: 2px; }
    .result-line { display: flex; justify-content: space-between; gap: var(--vb-space-8); font-weight: 600; }
    .result-line .amount { font-weight: 700; color: var(--vb-primary); font-variant-numeric: tabular-nums; white-space: nowrap; }
    .slider { display: flex; flex-direction: column; gap: var(--vb-space-4); }
    .slider-label { display: flex; justify-content: space-between; font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text-muted); }
    .slider-label output { color: var(--vb-text); font-variant-numeric: tabular-nums; }
    input[type='range'] { -webkit-appearance: none; appearance: none; width: 100%; height: var(--vb-size-tap); margin: 0; background: transparent; cursor: pointer;
      --pct: 0%; }
    input[type='range']::-webkit-slider-runnable-track { height: 4px; border-radius: 2px; background: linear-gradient(to right, var(--vb-primary) var(--pct), var(--vb-border-strong) var(--pct)); }
    input[type='range']::-moz-range-track { height: 4px; border-radius: 2px; background: var(--vb-border-strong); }
    input[type='range']::-moz-range-progress { height: 4px; border-radius: 2px; background: var(--vb-primary); }
    input[type='range']::-webkit-slider-thumb { -webkit-appearance: none; width: 24px; height: 24px; margin-top: -10px; border-radius: 50%; background: var(--vb-primary); border: 2px solid var(--vb-surface); box-shadow: var(--vb-shadow-card); }
    input[type='range']::-moz-range-thumb { width: 20px; height: 20px; border-radius: 50%; background: var(--vb-primary); border: 2px solid var(--vb-surface); box-shadow: var(--vb-shadow-card); }
    input[type='range']:focus-visible { outline: none; }
    input[type='range']:focus-visible::-webkit-slider-thumb { outline: 2px solid var(--vb-focus); outline-offset: 2px; }
    input[type='range']:focus-visible::-moz-range-thumb { outline: 2px solid var(--vb-focus); outline-offset: 2px; }
    ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--vb-space-8); }
    li { display: flex; gap: var(--vb-space-8); align-items: flex-start; }
    svg.sample { width: 24px; height: 22px; flex: none; stroke-width: 2.5; }
    .sample .adults { stroke: var(--vb-primary); }
    .sample .children { stroke: var(--vb-accent); stroke-linecap: butt; }
    .group-title { font-weight: 600; }
    .hint, .group-text, .note { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
  `,
  template: `
    @let g = geo();
    @let tx = t();
    @let p = paid();
    @let m = marker();
    <figure class="card" style="margin:0">
      <div class="head">
        <p class="label">{{ tx.title }}</p>
        <span class="tag">{{ tx.tag }}</span>
      </div>
      <svg #plot class="plot" [attr.viewBox]="'0 0 ' + W + ' ' + H" role="img" [attr.aria-label]="aria()"
           (pointerdown)="pointer($event, plot, true)" (pointermove)="pointer($event, plot, false)"
           (pointerup)="dragging = false" (pointercancel)="dragging = false">
        <line class="axis" [attr.x1]="L" [attr.y1]="B" [attr.x2]="R" [attr.y2]="B" />
        <line class="axis" [attr.x1]="L" [attr.y1]="T - 6" [attr.x2]="L" [attr.y2]="B" />
        @for (b of breaks(); track $index) {
          <line class="grid" [attr.x1]="b.x" [attr.y1]="b.y" [attr.x2]="b.x" [attr.y2]="B" />
        }
        <polyline class="line children" stroke-dasharray="6 4" [attr.points]="g.children.line" />
        <polyline class="line adults" [attr.points]="g.adults.line" />
        @for (b of breaks(); track $index) {
          <circle [class]="'dot ' + b.group" [attr.cx]="b.x" [attr.cy]="b.y" r="4" />
        }
        <!-- y axis: 0, children's maximum (if it has room), adults' maximum -->
        <text [attr.x]="L - 6" [attr.y]="B + 4" text-anchor="end">0</text>
        @if (showChildMaxY()) {
          <text [attr.x]="L - 6" [attr.y]="g.children.points[2][1] + 4" text-anchor="end">{{ fmt(chart().kinder_max) }}</text>
        }
        <text [attr.x]="L - 6" [attr.y]="g.adults.points[2][1] + 4" text-anchor="end">{{ fmt(chart().erwachsene_max) }}</text>
        <!-- x axis: break points that do not collide, axis title -->
        @for (tick of ticks(); track tick.cost) {
          <text [attr.x]="tick.x" [attr.y]="B + 16" text-anchor="middle">{{ fmt(tick.cost) }}</text>
        }
        <text [attr.x]="R" [attr.y]="B + 28" text-anchor="end">{{ tx.axis }}</text>
        <!-- marker line under the direct labels (their halo covers it), marker dots on top -->
        <line class="marker-line" [attr.x1]="m.x" [attr.y1]="min(m.adults, m.children)" [attr.x2]="m.x" [attr.y2]="B" />
        <!-- direct labels on the flat parts: the lines are told apart without colour -->
        <text class="lab adults" [attr.x]="R" [attr.y]="g.adults.points[2][1] - LABEL_LIFT" text-anchor="end">{{ adultsLabel() }}</text>
        <text class="lab children" [attr.x]="R" [attr.y]="g.children.points[2][1] - LABEL_LIFT" text-anchor="end">{{ childrenLabel() }}</text>
        <circle class="marker children" [attr.cx]="m.x" [attr.cy]="m.children" r="6" />
        <circle class="marker adults" [attr.cx]="m.x" [attr.cy]="m.adults" r="7" />
      </svg>
      <div class="result" aria-live="polite">
        <p class="result-line adults"><span>{{ tx.adultsPay }}</span><span class="amount">{{ chf(p.adults) }}</span></p>
        <p class="result-line children"><span>{{ tx.childrenPay }}</span><span class="amount">{{ chf(p.children) }}</span></p>
      </div>
      <div class="slider">
        <label class="slider-label" [attr.for]="sliderId">
          <span>{{ tx.slider }}</span><output>{{ chf(cost()) }}</output>
        </label>
        <input type="range" [id]="sliderId" min="0" [max]="maxCost()" step="100" [value]="cost()"
               [style.--pct]="(cost() / maxCost()) * 100 + '%'"
               [attr.aria-valuetext]="tx.valueText(fmt(cost()), fmt(p.adults), fmt(p.children))"
               (input)="cost.set(+$any($event.target).value)" />
        <p class="hint">{{ tx.hint }}</p>
      </div>
      <ul>
        @for (row of legend(); track row.key) {
          <li [class]="row.key">
            <svg class="sample" viewBox="0 0 24 22" aria-hidden="true">
              @if (row.key === 'adults') {
                <line class="adults" x1="2" y1="11" x2="22" y2="11" />
              } @else {
                <line class="children" x1="0" y1="11" x2="24" y2="11" stroke-dasharray="6 4" />
              }
            </svg>
            <div>
              <p class="group-title">{{ row.title }}</p>
              <p class="group-text">{{ row.text }}</p>
            </div>
          </li>
        }
      </ul>
      <figcaption class="note">{{ tx.note }}</figcaption>
    </figure>
  `,
})
export class AgeCurves {
  readonly chart = input.required<AgeChart>();
  readonly lang = input<string>('de');

  protected readonly W = W;
  protected readonly H = H;
  protected readonly L = L;
  protected readonly R = R;
  protected readonly T = T;
  protected readonly B = B;
  protected readonly LABEL_LIFT = LABEL_LIFT;
  protected readonly fmt = fmt;
  protected readonly chf = chf;
  protected readonly min = Math.min;

  protected readonly t = computed(() => ageTexts(this.lang()));
  protected readonly sliderId = `vb-age-cost-${++uid}`;
  protected dragging = false;

  /** Yearly costs picked with the slider or on the chart. Starts at the adults' Franchise + cap (300 -> 1'000). */
  readonly cost = linkedSignal(() => {
    const c = this.chart();
    return Math.min(c.erwachsene_franchise + c.erwachsene_max_selbstbehalt, ageSliderMax(c));
  });
  protected readonly maxCost = computed(() => ageSliderMax(this.chart()));
  protected readonly geo = computed(() => ageGeometry(this.chart()));
  protected readonly paid = computed(() => agePaidAt(this.chart(), this.cost()));
  protected readonly ticks = computed(() => ageTicks(this.chart(), this.geo()));
  protected readonly legend = computed(() => ageLegend(this.chart(), this.lang()));
  protected readonly adultsLabel = computed(() => this.t().plotLabel(this.t().adultsShort, fmt(this.chart().erwachsene_max)));
  protected readonly childrenLabel = computed(() => this.t().plotLabel(this.t().childrenShort, fmt(this.chart().kinder_max)));

  /** Marker position: one x, a y on each line. */
  protected readonly marker = computed(() => {
    const g = this.geo();
    const p = this.paid();
    return { x: round(g.x(this.cost())), adults: round(g.y(p.adults)), children: round(g.y(p.children)) };
  });

  /** Break points with a dot: end of Franchise (only with a Franchise) and cap reached, per group. */
  protected readonly breaks = computed(() => {
    const c = this.chart();
    const g = this.geo();
    const out: { group: 'adults' | 'children'; x: number; y: number }[] = [];
    const add = (group: 'adults' | 'children', franchise: number, pts: [number, number][]) => {
      if (franchise > 0) out.push({ group, x: pts[1][0], y: pts[1][1] });
      out.push({ group, x: pts[2][0], y: pts[2][1] });
    };
    add('children', c.kinder_franchise, g.children.points);
    add('adults', c.erwachsene_franchise, g.adults.points);
    return out;
  });

  protected readonly showChildMaxY = computed(() => {
    const g = this.geo();
    const yc = g.children.points[2][1];
    return B - yc > 18 && yc - g.adults.points[2][1] > 18;
  });

  protected readonly aria = computed(() => {
    const t = this.t();
    const [adults, children] = ageGroups(this.chart());
    return `${t.title}. ${groupAria(adults, t.ariaAdults, t)} ${groupAria(children, t.ariaChildren, t)}`;
  });

  /** Tap or drag on the chart: x position -> yearly costs, rounded to CHF 100. */
  protected pointer(e: PointerEvent, svg: Element, down: boolean): void {
    if (down) {
      this.dragging = true;
      svg.setPointerCapture?.(e.pointerId);
    } else if (!this.dragging) return;
    const box = svg.getBoundingClientRect();
    if (!box.width) return;
    const vx = ((e.clientX - box.left) / box.width) * W;
    const k = ((vx - L) / (R - L)) * this.geo().xMax;
    this.cost.set(Math.max(0, Math.min(this.maxCost(), Math.round(k / 100) * 100)));
  }
}
