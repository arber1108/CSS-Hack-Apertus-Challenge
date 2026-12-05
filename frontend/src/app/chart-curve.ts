import { ChangeDetectionStrategy, Component, ViewEncapsulation, computed, input, linkedSignal } from '@angular/core';

import { CurveChart } from './chat-backend';
import { Lang, toLang } from './i18n';

/**
 * Explainer curve "costs in the year -> paid yourself" (CSS-84, Figma 5h–5j in the CSS-84 section).
 * Shown under an explain answer when `chart.type === 'curve'` (stage-2 §6.1). The backend sends only the
 * parameters; the points are computed here with
 * `paid(k) = min(k, franchise) + min(satz × max(k − franchise, 0), max_selbstbehalt)`.
 * One Franchise only, never two curves (G1, no comparison). Plain inline SVG, no chart library.
 *
 * Interactive (CSS-85, Figma 5k): a slider, or a tap / drag on the chart, picks the yearly costs; a marker
 * and a result row show what the caller pays at that point. Only the costs move: the Franchise stays
 * fixed (own or marked example), no Franchise picker, no comparison. Computed in the browser, no server call.
 */

/** Plot size in px (viewBox); the SVG scales to the card width. */
const W = 326;
const H = 176;
const L = 40;
const R = W - 8;
const T = 16;
const B = H - 28;

export interface CurveGeometry {
  /** The four corners of the line: start, end of Franchise, cap reached, right edge. */
  points: [number, number][];
  /** Polyline `points` attribute. */
  line: string;
  /** Filled area under the line. */
  area: string;
  x: (cost: number) => number;
  y: (paid: number) => number;
  xMax: number;
  yMax: number;
}

/** What the caller pays themselves for yearly costs `k` (same formula as src/calculator.py). */
export function paidYourself(c: CurveChart, k: number): number {
  const franchise = Math.min(k, c.franchise);
  const copay = Math.min(c.satz * Math.max(k - c.franchise, 0), c.max_selbstbehalt);
  return Math.round((franchise + copay) * 100) / 100;
}

/** What makes up the amount at yearly costs `k`: Franchise part, Selbstbehalt, total, insurer. */
export function splitAt(c: CurveChart, k: number) {
  const franchise = Math.min(k, c.franchise);
  const copay = Math.round(Math.min(c.satz * Math.max(k - c.franchise, 0), c.max_selbstbehalt) * 100) / 100;
  const paid = Math.round((franchise + copay) * 100) / 100;
  return { franchise, copay, paid, insurer: Math.round((k - paid) * 100) / 100 };
}

/** Phase at yearly costs `k`, counted from 0 like the legend rows (no Franchise: no phase "Franchise"). */
export function phaseAt(c: CurveChart, k: number): number {
  const offset = c.franchise > 0 ? 0 : -1;
  if (c.franchise > 0 && k <= c.franchise) return 0;
  return (k < c.kosten_bis_max ? 1 : 2) + offset;
}

/** Slider end: the right edge of the chart, rounded down to CHF 100. */
export const sliderMax = (c: CurveChart) => Math.floor((c.kosten_bis_max * 1.35) / 100) * 100;

export function curveGeometry(c: CurveChart): CurveGeometry {
  // A bit of room right of the cap (the flat part) and above the maximum (its label).
  const xMax = c.kosten_bis_max * 1.35;
  const yMax = c.max_selbst_bezahlt * 1.25;
  const x = (k: number) => L + ((R - L) * k) / xMax;
  const y = (v: number) => B - ((B - T) * v) / yMax;
  const ks = [0, c.franchise, c.kosten_bis_max, xMax];
  const points = ks.map((k) => [round(x(k)), round(y(paidYourself(c, k)))] as [number, number]);
  const line = points.map((p) => p.join(',')).join(' ');
  const area = `M${points[0][0]},${B} L${points.map((p) => p.join(',')).join(' L')} L${R},${B} Z`;
  return { points, line, area, x, y, xMax, yMax };
}

const round = (n: number) => Math.round(n * 10) / 10;
let uid = 0;

/** Swiss grouping like `chf()` in i18n.ts, without the currency: 7300 -> "7’300". */
export function fmt(n: number): string {
  const [int, dec] = n.toFixed(n % 1 ? 2 : 0).split('.');
  return int.replace(/\B(?=(\d{3})+(?!\d))/g, '’') + (dec ? '.' + dec : '');
}

type Phase = { title: string; text: string };

interface CurveTexts {
  title: string;
  own: (f: string) => string;
  example: (f: string) => string;
  exampleChild: string;
  axis: string;
  max: (m: string) => string;
  franchise: (f: string) => Phase;
  copay: (pct: number, cap: string) => Phase;
  cap: (k: string, m: string) => Phase;
  noteOwn: string;
  noteExample: string;
  aria: (f: string, pct: number, k: string, m: string) => string;
  pay: string;
  parts: (f: string, s: string, i: string) => string;
  slider: string;
  hint: string;
  valueText: (k: string, p: string) => string;
}

const TEXTS: Record<Lang, CurveTexts> = {
  de: {
    title: 'So viel zahlen Sie selbst im Jahr',
    own: (f) => `Ihre Franchise: CHF ${f}`,
    example: (f) => `Beispiel: Franchise CHF ${f}`,
    exampleChild: 'Beispiel: Kind, ohne Franchise',
    axis: 'Kosten im Jahr (CHF)',
    max: (m) => `Maximum CHF ${m} pro Jahr`,
    franchise: (f) => ({ title: 'Franchise', text: `Bis CHF ${f} Kosten zahlen Sie alles selbst.` }),
    copay: (p, cap) => ({ title: `Selbstbehalt ${p} %`, text: `Danach zahlen Sie ${p} % der weiteren Kosten, höchstens CHF ${cap}.` }),
    cap: (k, m) => ({ title: 'Maximum', text: `Ab CHF ${k} Kosten zahlen Sie nicht mehr als CHF ${m} im Jahr.` }),
    noteOwn: 'Prämie nicht eingerechnet. Gilt pro Kalenderjahr.',
    noteExample: 'Nur ein Beispiel, Ihre Franchise kann anders sein. Prämie nicht eingerechnet.',
    aria: (f, p, k, m) =>
      `Kurve: Bis CHF ${f} Kosten zahlen Sie alles selbst, danach ${p} %. Ab CHF ${k} Kosten bleibt es bei höchstens CHF ${m} im Jahr.`,
    pay: 'Sie zahlen selbst',
    parts: (f, s, i) => `Franchise CHF ${f} + Selbstbehalt CHF ${s} · Versicherung CHF ${i}`,
    slider: 'Kosten im Jahr',
    hint: 'Ziehen oder auf die Kurve tippen. Die Franchise bleibt fest.',
    valueText: (k, p) => `CHF ${k} Kosten, Sie zahlen CHF ${p} selbst`,
  },
  fr: {
    title: 'Ce que vous payez vous-même par année',
    own: (f) => `Votre franchise: CHF ${f}`,
    example: (f) => `Exemple: franchise CHF ${f}`,
    exampleChild: 'Exemple: enfant, sans franchise',
    axis: 'Coûts par année (CHF)',
    max: (m) => `Maximum CHF ${m} par année`,
    franchise: (f) => ({ title: 'Franchise', text: `Jusqu’à CHF ${f} de coûts, vous payez tout vous-même.` }),
    copay: (p, cap) => ({ title: `Quote-part ${p} %`, text: `Ensuite, vous payez ${p} % des autres coûts, au maximum CHF ${cap}.` }),
    cap: (k, m) => ({ title: 'Maximum', text: `Dès CHF ${k} de coûts, vous ne payez pas plus de CHF ${m} par année.` }),
    noteOwn: 'Prime non comprise. Valable par année civile.',
    noteExample: 'Seulement un exemple, votre franchise peut être différente. Prime non comprise.',
    aria: (f, p, k, m) =>
      `Courbe: jusqu’à CHF ${f} de coûts, vous payez tout, ensuite ${p} %. Dès CHF ${k} de coûts, au maximum CHF ${m} par année.`,
    pay: 'Vous payez vous-même',
    parts: (f, s, i) => `Franchise CHF ${f} + quote-part CHF ${s} · assurance CHF ${i}`,
    slider: 'Coûts par année',
    hint: 'Faites glisser ou touchez la courbe. La franchise reste fixe.',
    valueText: (k, p) => `CHF ${k} de coûts, vous payez CHF ${p}`,
  },
  it: {
    title: 'Quanto paga di tasca propria all’anno',
    own: (f) => `La sua franchigia: CHF ${f}`,
    example: (f) => `Esempio: franchigia CHF ${f}`,
    exampleChild: 'Esempio: bambino, senza franchigia',
    axis: 'Costi all’anno (CHF)',
    max: (m) => `Massimo CHF ${m} all’anno`,
    franchise: (f) => ({ title: 'Franchigia', text: `Fino a CHF ${f} di costi paga tutto lei.` }),
    copay: (p, cap) => ({ title: `Aliquota ${p} %`, text: `Poi paga il ${p} % degli altri costi, al massimo CHF ${cap}.` }),
    cap: (k, m) => ({ title: 'Massimo', text: `Da CHF ${k} di costi non paga più di CHF ${m} all’anno.` }),
    noteOwn: 'Premio non incluso. Vale per anno civile.',
    noteExample: 'Solo un esempio, la sua franchigia può essere diversa. Premio non incluso.',
    aria: (f, p, k, m) =>
      `Curva: fino a CHF ${f} di costi paga tutto, poi il ${p} %. Da CHF ${k} di costi al massimo CHF ${m} all’anno.`,
    pay: 'Paga lei',
    parts: (f, s, i) => `Franchigia CHF ${f} + aliquota CHF ${s} · assicurazione CHF ${i}`,
    slider: 'Costi all’anno',
    hint: 'Trascini o tocchi la curva. La franchigia resta fissa.',
    valueText: (k, p) => `CHF ${k} di costi, paga CHF ${p}`,
  },
  en: {
    title: 'What you pay yourself per year',
    own: (f) => `Your Franchise: CHF ${f}`,
    example: (f) => `Example: Franchise CHF ${f}`,
    exampleChild: 'Example: child, no Franchise',
    axis: 'Costs per year (CHF)',
    max: (m) => `Maximum CHF ${m} per year`,
    franchise: (f) => ({ title: 'Franchise (deductible)', text: `Up to CHF ${f} in costs you pay everything yourself.` }),
    copay: (p, cap) => ({ title: `Selbstbehalt ${p} %`, text: `After that you pay ${p} % of further costs, at most CHF ${cap}.` }),
    cap: (k, m) => ({ title: 'Maximum', text: `From CHF ${k} in costs you never pay more than CHF ${m} a year.` }),
    noteOwn: 'Premium not included. Applies per calendar year.',
    noteExample: 'Only an example, your Franchise may differ. Premium not included.',
    aria: (f, p, k, m) =>
      `Curve: up to CHF ${f} in costs you pay everything, then ${p} %. From CHF ${k} in costs at most CHF ${m} a year.`,
    pay: 'You pay yourself',
    parts: (f, s, i) => `Franchise CHF ${f} + Selbstbehalt CHF ${s} · insurer CHF ${i}`,
    slider: 'Costs per year',
    hint: 'Drag or tap the curve. The Franchise stays fixed.',
    valueText: (k, p) => `CHF ${k} in costs, you pay CHF ${p}`,
  },
};

export function curveTexts(lang: string): CurveTexts {
  return TEXTS[toLang(lang)] ?? TEXTS.de;
}

@Component({
  selector: 'css-vb-cost-curve',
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
    svg.plot { display: block; width: 100%; height: auto; overflow: visible; stroke: none; fill: none; }
    .plot text { font: 12px/16px var(--vb-font); fill: var(--vb-text-muted); font-variant-numeric: tabular-nums; stroke: none; }
    .plot text.max { font-weight: 600; fill: var(--vb-text); }
    .plot .area { fill: var(--vb-primary-tint); }
    .plot .axis { stroke: var(--vb-border-strong); stroke-width: 1; }
    .plot .grid { stroke: var(--vb-border); stroke-width: 1; }
    .plot .capline { stroke: var(--vb-text-muted); stroke-width: 1; stroke-dasharray: 4 4; }
    .plot .line { stroke: var(--vb-primary); stroke-width: 2.5; stroke-linejoin: round; stroke-linecap: round; fill: none; }
    .plot .dot { fill: var(--vb-surface); stroke: var(--vb-primary); stroke-width: 2; }
    .plot .badge circle { fill: var(--vb-primary); }
    .plot .badge text { fill: var(--vb-on-primary); font-weight: 600; }
    ol { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--vb-space-8); }
    li { display: flex; gap: var(--vb-space-8); align-items: flex-start; }
    .num { flex: none; width: 24px; height: 24px; border-radius: 12px; background: var(--vb-primary-tint); color: var(--vb-primary); font-size: 12px; font-weight: 600; display: grid; place-items: center; }
    .phase-title { font-weight: 600; }
    li.active { background: var(--vb-primary-tint); border-radius: var(--vb-radius-sm); }
    li { padding: var(--vb-space-4); margin: calc(-1 * var(--vb-space-4)); }
    .plot { touch-action: none; cursor: pointer; }
    .plot .marker-line { stroke: var(--vb-primary); stroke-width: 1.5; }
    .plot .marker { fill: var(--vb-primary); stroke: var(--vb-surface); stroke-width: 2; }
    .result { background: var(--vb-primary-tint); border-radius: var(--vb-radius-sm); padding: var(--vb-space-8) var(--vb-space-12); display: flex; flex-direction: column; gap: 2px; }
    .result-line { display: flex; justify-content: space-between; gap: var(--vb-space-8); font-weight: 600; }
    .result-line .amount { font-weight: 700; color: var(--vb-primary); font-variant-numeric: tabular-nums; }
    .result-parts { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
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
    .hint { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
    .phase-text, .note { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
  `,
  template: `
    @let c = chart();
    @let g = geo();
    @let tx = t();
    <figure class="card" style="margin:0">
      <div class="head">
        <p class="label">{{ tx.title }}</p>
        <span class="tag">{{ tag() }}</span>
      </div>
      <svg #plot class="plot" [attr.viewBox]="'0 0 ' + W + ' ' + H" role="img" [attr.aria-label]="aria()"
           (pointerdown)="pointer($event, plot, true)" (pointermove)="pointer($event, plot, false)"
           (pointerup)="dragging = false" (pointercancel)="dragging = false">
        <path class="area" [attr.d]="g.area" />
        <line class="axis" [attr.x1]="L" [attr.y1]="B" [attr.x2]="R" [attr.y2]="B" />
        <line class="axis" [attr.x1]="L" [attr.y1]="T - 6" [attr.x2]="L" [attr.y2]="B" />
        <line class="capline" [attr.x1]="L" [attr.y1]="g.points[2][1]" [attr.x2]="R" [attr.y2]="g.points[2][1]" />
        <line class="grid" [attr.x1]="g.points[2][0]" [attr.y1]="g.points[2][1]" [attr.x2]="g.points[2][0]" [attr.y2]="B" />
        @if (c.franchise > 0) {
          <line class="grid" [attr.x1]="g.points[1][0]" [attr.y1]="g.points[1][1]" [attr.x2]="g.points[1][0]" [attr.y2]="B" />
        }
        <polyline class="line" [attr.points]="g.line" />
        @if (c.franchise > 0) {
          <circle class="dot" [attr.cx]="g.points[1][0]" [attr.cy]="g.points[1][1]" r="4" />
        }
        <circle class="dot" [attr.cx]="g.points[2][0]" [attr.cy]="g.points[2][1]" r="4" />
        <!-- y axis: 0, Franchise (if it has room), maximum -->
        <text [attr.x]="L - 6" [attr.y]="B + 4" text-anchor="end">0</text>
        @if (showFranchiseY()) {
          <text [attr.x]="L - 6" [attr.y]="g.points[1][1] + 4" text-anchor="end">{{ fmt(c.franchise) }}</text>
        }
        <text [attr.x]="L - 6" [attr.y]="g.points[2][1] + 4" text-anchor="end">{{ fmt(c.max_selbst_bezahlt) }}</text>
        <!-- x axis: Franchise, cap reached, axis title -->
        @if (c.franchise > 0) {
          <text [attr.x]="max(g.points[1][0], L + 14)" [attr.y]="B + 16" text-anchor="middle">{{ fmt(c.franchise) }}</text>
        }
        <text [attr.x]="g.points[2][0]" [attr.y]="B + 16" text-anchor="middle">{{ fmt(c.kosten_bis_max) }}</text>
        <text [attr.x]="R" [attr.y]="B + 28" text-anchor="end">{{ tx.axis }}</text>
        <text class="max" [attr.x]="L + 8" [attr.y]="g.points[2][1] - 8">{{ tx.max(fmt(c.max_selbst_bezahlt)) }}</text>
        <line class="marker-line" [attr.x1]="marker()[0]" [attr.y1]="marker()[1]" [attr.x2]="marker()[0]" [attr.y2]="B" />
        @for (b of badges(); track b.n) {
          <g class="badge" aria-hidden="true">
            <circle [attr.cx]="b.x" [attr.cy]="b.y" r="9" />
            <text [attr.x]="b.x" [attr.y]="b.y + 4" text-anchor="middle">{{ b.n }}</text>
          </g>
        }
        <!-- marker line under the badges, marker dot on top: the badges stay visible while the slider moves -->
        <circle class="marker" [attr.cx]="marker()[0]" [attr.cy]="marker()[1]" r="7" />
      </svg>
      @let s = split();
      <div class="result" aria-live="polite">
        <p class="result-line"><span>{{ tx.pay }}</span><span class="amount">CHF {{ fmt(s.paid) }}</span></p>
        <p class="result-parts">{{ tx.parts(fmt(s.franchise), fmt(s.copay), fmt(s.insurer)) }}</p>
      </div>
      <div class="slider">
        <label class="slider-label" [attr.for]="sliderId">
          <span>{{ tx.slider }}</span><output>CHF {{ fmt(cost()) }}</output>
        </label>
        <input type="range" [id]="sliderId" min="0" [max]="maxCost()" step="100" [value]="cost()"
               [style.--pct]="(cost() / maxCost()) * 100 + '%'"
               [attr.aria-valuetext]="tx.valueText(fmt(cost()), fmt(s.paid))"
               (input)="cost.set(+$any($event.target).value)" />
        <p class="hint">{{ tx.hint }}</p>
      </div>
      <ol>
        @for (p of phases(); track $index) {
          <li [class.active]="$index === activePhase()">
            <span class="num" aria-hidden="true">{{ $index + 1 }}</span>
            <div>
              <p class="phase-title">{{ p.title }}</p>
              <p class="phase-text">{{ p.text }}</p>
            </div>
          </li>
        }
      </ol>
      <figcaption class="note">{{ c.beispiel ? tx.noteExample : tx.noteOwn }}</figcaption>
    </figure>
  `,
})
export class CostCurve {
  readonly chart = input.required<CurveChart>();
  readonly lang = input<string>('de');

  protected readonly W = W;
  protected readonly H = H;
  protected readonly L = L;
  protected readonly R = R;
  protected readonly T = T;
  protected readonly B = B;
  protected readonly fmt = fmt;
  protected readonly max = Math.max;

  protected readonly t = computed(() => curveTexts(this.lang()));
  protected readonly sliderId = `vb-curve-cost-${++uid}`;
  protected dragging = false;

  /** Yearly costs picked with the slider or on the chart. Starts at Franchise + cap (e.g. 300 -> 1'000). */
  readonly cost = linkedSignal(() => {
    const c = this.chart();
    return Math.min(c.franchise + c.max_selbstbehalt, sliderMax(c));
  });
  protected readonly maxCost = computed(() => sliderMax(this.chart()));
  protected readonly split = computed(() => splitAt(this.chart(), this.cost()));
  protected readonly activePhase = computed(() => phaseAt(this.chart(), this.cost()));
  protected readonly marker = computed(() => {
    const g = this.geo();
    return [round(g.x(this.cost())), round(g.y(this.split().paid))] as const;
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
  protected readonly geo = computed(() => curveGeometry(this.chart()));

  protected readonly tag = computed(() => {
    const c = this.chart();
    const t = this.t();
    if (!c.beispiel) return t.own(fmt(c.franchise));
    return c.kind && c.franchise === 0 ? t.exampleChild : t.example(fmt(c.franchise));
  });

  /** The legend rows; without a Franchise (children) phase 1 is left out. */
  protected readonly phases = computed(() => curvePhases(this.chart(), this.t()));

  protected readonly showFranchiseY = computed(() => {
    const c = this.chart();
    const g = this.geo();
    return c.franchise > 0 && g.points[1][1] - g.points[2][1] > 18 && B - g.points[1][1] > 18;
  });

  /** Numbered markers on the line, matching the legend rows. Always shown, also while the slider moves. */
  protected readonly badges = computed(() => {
    const c = this.chart();
    const [p0, p1, p2, p3] = this.geo().points;
    const out: { n: number; x: number; y: number }[] = [];
    if (c.franchise > 0) out.push({ n: 1, x: p1[0] + 16, y: Math.min((p0[1] + p1[1]) / 2 + 6, B - 14) });
    out.push({ n: out.length + 1, x: (p1[0] + p2[0]) / 2, y: (p1[1] + p2[1]) / 2 + 16 });
    out.push({ n: out.length + 1, x: (p2[0] + p3[0]) / 2, y: p2[1] + 14 });
    return out;
  });

  protected readonly aria = computed(() => {
    const c = this.chart();
    return this.t().aria(fmt(c.franchise), Math.round(c.satz * 100), fmt(c.kosten_bis_max), fmt(c.max_selbst_bezahlt));
  });
}

export function curvePhases(c: CurveChart, t: CurveTexts = TEXTS.de): Phase[] {
  const pct = Math.round(c.satz * 100);
  return [
    ...(c.franchise > 0 ? [t.franchise(fmt(c.franchise))] : []),
    t.copay(pct, fmt(c.max_selbstbehalt)),
    t.cap(fmt(c.kosten_bis_max), fmt(c.max_selbst_bezahlt)),
  ];
}
