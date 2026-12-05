import { ChangeDetectionStrategy, Component, computed, input, linkedSignal } from '@angular/core';

import { YearBar, yearViewOfSplit } from './chart-year';
import { SplitChart } from './chat-backend';
import { Lang, chf } from './i18n';

type Exempt = 'kind' | 'ausbildung' | 'mutterschaft';

interface SplitTexts {
  title: string;
  franchise: string;
  copay: string;
  hospital: (days: number, fee: string) => string;
  hospitalExempt: string;
  insurer: string;
  self: string;
  bill: string;
  days: string;
  hint: string;
  hintDays: string;
  /** Always shown with a hospital stay: CHF 15 per day and who pays none (KVV Art. 104). */
  hospitalNote: (fee: string) => string;
  exempt: Record<Exempt, string>;
  valueBill: (bill: string, self: string) => string;
  valueDays: (days: number, hospital: string) => string;
}

/** Texts of the split bar. Kept here (not in i18n.ts) so the chart stays one self-contained file. */
const SPLIT_TEXTS: Record<Lang, SplitTexts> = {
  de: {
    title: 'So teilt sich die Rechnung auf', franchise: 'Franchise', copay: 'Selbstbehalt 10 %',
    hospital: (d, f) => `Spitalbeitrag ${d} × ${f}`, hospitalExempt: 'Spitalbeitrag (entfällt)',
    insurer: 'Versicherung zahlt', self: 'Sie zahlen selbst', bill: 'Rechnungsbetrag', days: 'Spitaltage (ohne Austrittstag)',
    hint: 'Ziehen ändert nur den Rechnungsbetrag. Die Franchise bleibt fest.',
    hintDays: 'Ziehen ändert Rechnung oder Spitaltage. Die Franchise bleibt fest.',
    hospitalNote: (f) => `${f} pro Spitaltag, ohne Austrittstag, ohne Obergrenze. Kinder bis 18 und junge Erwachsene bis 25 in Ausbildung zahlen keinen Spitalbeitrag.`,
    exempt: {
      kind: 'Kein Spitalbeitrag: Kinder bis 18 zahlen ihn nicht.',
      ausbildung: 'Kein Spitalbeitrag: junge Erwachsene bis 25 in Ausbildung zahlen ihn nicht (Kinder bis 18 auch nicht).',
      mutterschaft: 'Kein Spitalbeitrag: für Mutterschaftsleistungen wird er nicht erhoben.',
    },
    valueBill: (b, s) => `Rechnung ${b}, Sie zahlen ${s}`,
    valueDays: (d, h) => `${d} Spitaltage, Spitalbeitrag ${h}`,
  },
  fr: {
    title: 'Répartition de la facture', franchise: 'Franchise', copay: 'Quote-part 10 %',
    hospital: (d, f) => `Contribution hospitalière ${d} × ${f}`, hospitalExempt: 'Contribution hospitalière (aucune)',
    insurer: 'L’assurance paie', self: 'Vous payez', bill: 'Montant de la facture', days: 'Jours d’hôpital (sans le jour de sortie)',
    hint: 'Faites glisser pour changer le montant. La franchise reste fixe.',
    hintDays: 'Faites glisser pour changer la facture ou les jours. La franchise reste fixe.',
    hospitalNote: (f) => `${f} par jour d’hôpital, sans le jour de sortie, sans plafond. Les enfants jusqu’à 18 ans et les jeunes adultes en formation jusqu’à 25 ans ne paient pas de contribution.`,
    exempt: {
      kind: 'Pas de contribution hospitalière : les enfants jusqu’à 18 ans ne la paient pas.',
      ausbildung: 'Pas de contribution hospitalière : les jeunes adultes en formation jusqu’à 25 ans ne la paient pas.',
      mutterschaft: 'Pas de contribution hospitalière pour les prestations de maternité.',
    },
    valueBill: (b, s) => `Facture ${b}, vous payez ${s}`,
    valueDays: (d, h) => `${d} jours d’hôpital, contribution ${h}`,
  },
  it: {
    title: 'Ripartizione della fattura', franchise: 'Franchigia', copay: 'Aliquota 10 %',
    hospital: (d, f) => `Contributo ospedaliero ${d} × ${f}`, hospitalExempt: 'Contributo ospedaliero (nessuno)',
    insurer: 'L’assicurazione paga', self: 'Lei paga', bill: 'Importo della fattura', days: 'Giorni in ospedale (senza il giorno di uscita)',
    hint: 'Trascini per cambiare l’importo. La franchigia resta fissa.',
    hintDays: 'Trascini per cambiare la fattura o i giorni. La franchigia resta fissa.',
    hospitalNote: (f) => `${f} per giorno di degenza, senza il giorno di uscita, senza limite. Bambini fino a 18 anni e giovani adulti in formazione fino a 25 anni non pagano il contributo.`,
    exempt: {
      kind: 'Nessun contributo ospedaliero: i bambini fino a 18 anni non lo pagano.',
      ausbildung: 'Nessun contributo ospedaliero: i giovani adulti in formazione fino a 25 anni non lo pagano.',
      mutterschaft: 'Nessun contributo ospedaliero per le prestazioni di maternità.',
    },
    valueBill: (b, s) => `Fattura ${b}, Lei paga ${s}`,
    valueDays: (d, h) => `${d} giorni in ospedale, contributo ${h}`,
  },
  en: {
    title: 'How the bill is split', franchise: 'Deductible (Franchise)', copay: 'Co-payment 10 %',
    hospital: (d, f) => `Hospital contribution ${d} × ${f}`, hospitalExempt: 'Hospital contribution (none)',
    insurer: 'Insurance pays', self: 'You pay', bill: 'Bill amount', days: 'Hospital days (without the day you leave)',
    hint: 'Drag to change only the bill amount. The Franchise stays fixed.',
    hintDays: 'Drag to change the bill or the days. The Franchise stays fixed.',
    hospitalNote: (f) => `${f} per day in hospital, not for the day you leave, no cap. Children up to 18 and young adults up to 25 in education pay none.`,
    exempt: {
      kind: 'No hospital contribution: children up to 18 pay none.',
      ausbildung: 'No hospital contribution: young adults up to 25 in education pay none.',
      mutterschaft: 'No hospital contribution for maternity services.',
    },
    valueBill: (b, s) => `Bill ${b}, you pay ${s}`,
    valueDays: (d, h) => `${d} hospital days, contribution ${h}`,
  },
};

/** A segment narrower than this share of the bar shows its amount only in the legend. */
export const MIN_LABEL_SHARE = 0.2;

/** The amounts of one bill: from the chart JSON, or recomputed for the slider values. */
export interface SplitParts {
  rechnung: number;
  franchise: number;
  selbstbehalt: number;
  /** null: no hospital stay named. */
  spitalbeitrag: number | null;
  versicherung: number;
  selbst_bezahlt: number;
  /** Chargeable hospital days, null without a hospital stay. */
  tage: number | null;
}

export interface SplitSegment {
  key: 'franchise' | 'copay' | 'hospital' | 'insurer';
  label: string;
  chf: number;
  /** Share of the bill, 0..1. */
  share: number;
  /** Amount shown inside the bar segment. */
  inside: boolean;
}

const cents = (n: number) => Math.round(n * 100) / 100;

/** The amounts exactly as the backend calculator sent them (stage-2 §6.1). */
export function partsOf(c: SplitChart): SplitParts {
  return {
    rechnung: c.rechnung, franchise: c.franchise, selbstbehalt: c.selbstbehalt, spitalbeitrag: c.spitalbeitrag ?? null,
    versicherung: c.versicherung, selbst_bezahlt: c.selbst_bezahlt, tage: c.spital_tage ?? null,
  };
}

/**
 * The bill split for another bill amount (and other hospital days), CSS-87 slider. Same formula as
 * src/calculator.py: Franchise still open before this bill first, then `satz` of the rest up to the
 * Selbstbehalt still open, then CHF `spital_tagesbeitrag` per day (none when exempt), never more than
 * what is left of the bill. The Franchise and what was already paid this year stay as sent.
 */
export function splitAt(c: SplitChart, bill: number, days: number | null = c.spital_tage ?? null): SplitParts {
  if (bill === c.rechnung && days === (c.spital_tage ?? null)) return partsOf(c);
  const rate = c.satz ?? 0.1;
  const openFranchise = c.franchise_offen_vorher ?? c.franchise_offen + c.franchise;
  const openCopay = c.selbstbehalt_offen_vorher ?? c.selbstbehalt_offen + c.selbstbehalt;
  const franchise = Math.min(bill, openFranchise);
  const selbstbehalt = Math.min(cents((bill - franchise) * rate), openCopay);
  let spitalbeitrag: number | null = null;
  if (c.spitalbeitrag != null) {
    spitalbeitrag = c.spital_befreit ? 0 : Math.min((days ?? 0) * (c.spital_tagesbeitrag ?? 15), cents(bill - franchise - selbstbehalt));
  }
  const self = cents(franchise + selbstbehalt + (spitalbeitrag ?? 0));
  return { rechnung: bill, franchise, selbstbehalt, spitalbeitrag, versicherung: cents(bill - self), selbst_bezahlt: self, tage: days };
}

/**
 * Segments of the bar, in the order Franchise, Selbstbehalt, Spitalbeitrag (only with a hospital stay),
 * insurance. Amounts are the chart JSON (built by src/chart.py from the calculator) or `splitAt` for the
 * slider values; only each segment's width is computed here.
 */
export function splitSegments(c: SplitChart, lang: Lang, p: SplitParts = partsOf(c)): SplitSegment[] {
  const t = SPLIT_TEXTS[lang] ?? SPLIT_TEXTS.de;
  const total = p.rechnung > 0 ? p.rechnung : p.franchise + p.selbstbehalt + (p.spitalbeitrag ?? 0) + p.versicherung;
  const parts: [SplitSegment['key'], string, number][] = [
    ['franchise', t.franchise, p.franchise],
    ['copay', t.copay, p.selbstbehalt],
  ];
  if (p.spitalbeitrag != null) {
    const label = c.spital_befreit ? t.hospitalExempt : t.hospital(p.tage ?? 0, chf(c.spital_tagesbeitrag ?? 15));
    parts.push(['hospital', label, p.spitalbeitrag]);
  }
  parts.push(['insurer', t.insurer, p.versicherung]);
  return parts.map(([key, label, amount]) => {
    const share = total > 0 ? Math.max(0, amount) / total : 0;
    return { key, label, chf: amount, share, inside: share >= MIN_LABEL_SHARE };
  });
}

/** Slider end for the bill: well past the point where the Selbstbehalt cap is reached, rounded to CHF 100. */
export function billMax(c: SplitChart): number {
  const openFranchise = c.franchise_offen_vorher ?? c.franchise_offen + c.franchise;
  const openCopay = c.selbstbehalt_offen_vorher ?? c.selbstbehalt_offen + c.selbstbehalt;
  const capReached = openFranchise + openCopay / (c.satz ?? 0.1);
  return Math.ceil((Math.max(c.rechnung * 2, capReached * 1.25, 1000)) / 100) * 100;
}

/** Slider end for the hospital days. */
export const daysMax = (c: SplitChart) => Math.max(30, (c.spital_tage ?? 0) * 2);

let uid = 0;

/**
 * Stacked bar for a calculated bill (CSS-83): Franchise / Selbstbehalt / what the insurance pays, plus
 * the Spitalbeitrag as its own block for a hospital stay (CSS-87, Figma 6a–6c). Shown under the
 * calculation card when the answer's `chart.type` is `split`. Plain HTML/CSS, no chart library; colours
 * are the design tokens (`--vb-*`) inherited from the widget. Colour is not the only cue: amounts sit in
 * the segments (when wide enough) and in the legend rows.
 *
 * Interactive (CSS-87): a slider changes the bill amount, a second one the hospital days; the bar, the
 * legend and «Sie zahlen selbst» follow, computed in the browser with the calculator's formula. Only the
 * bill and the days move: the Franchise and what was already paid stay fixed (G1, no Franchise control).
 * When the caller named earlier bills (CSS-87), the card also shows the year bar (`chart-year.ts`) under the
 * legend: what earlier bills cost, this bill and what can still come up to the annual maximum.
 */
@Component({
  selector: 'css-vb-split-bar',
  imports: [YearBar],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @let p = parts();
    <div class="card split">
      <p class="label">{{ t().title }} · {{ chf(p.rechnung) }}</p>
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
          <li [class]="'row-' + s.key">
            <span class="swatch" [class]="'swatch ' + s.key" aria-hidden="true"></span>
            <span class="name">{{ s.label }}</span>
            <span class="num">{{ chf(s.chf) }}</span>
          </li>
        }
        <li class="total" aria-live="polite">
          <span class="swatch none" aria-hidden="true"></span>
          <span class="name">{{ t().self }}</span>
          <span class="num">{{ chf(p.selbst_bezahlt) }}</span>
        </li>
      </ul>
      @if (hospital()) {
        <p class="note">{{ chart().spital_befreit ? t().exempt[chart().spital_befreit!] : t().hospitalNote(chf(chart().spital_tagesbeitrag ?? 15)) }}</p>
      }
      <!-- CSS-87 «several bills in a year»: the year so far, only when the caller named earlier bills -->
      @if (year(); as y) {
        <css-vb-year-bar [chart]="y" [lang]="lang()" [embedded]="true" />
      }
      <div class="slider">
        <label class="slider-label" [attr.for]="billId">
          <span>{{ t().bill }}</span><output>{{ chf(bill()) }}</output>
        </label>
        <input type="range" class="bill" [id]="billId" min="0" [max]="maxBill()" step="10" [value]="bill()"
               [style.--pct]="(bill() / maxBill()) * 100 + '%'"
               [attr.aria-valuetext]="t().valueBill(chf(bill()), chf(p.selbst_bezahlt))"
               (input)="bill.set(+$any($event.target).value)" />
        @if (!showDays()) { <p class="hint">{{ t().hint }}</p> }
      </div>
      @if (showDays()) {
        <div class="slider">
          <label class="slider-label" [attr.for]="daysId">
            <span>{{ t().days }}</span><output>{{ days() }}</output>
          </label>
          <input type="range" class="days" [id]="daysId" min="0" [max]="maxDays()" step="1" [value]="days()"
                 [style.--pct]="((days() ?? 0) / maxDays()) * 100 + '%'"
                 [attr.aria-valuetext]="t().valueDays(days() ?? 0, chf(p.spitalbeitrag ?? 0))"
                 (input)="days.set(+$any($event.target).value)" />
          <p class="hint">{{ t().hintDays }}</p>
        </div>
      }
    </div>
  `,
  styles: `
    :host { display: block; }
    .card { background: var(--vb-surface); border: 1px solid var(--vb-border); border-radius: var(--vb-radius-lg); box-shadow: var(--vb-shadow-card); padding: var(--vb-space-12) var(--vb-space-16); display: flex; flex-direction: column; gap: var(--vb-space-8); text-align: left; }
    p { margin: 0; }
    .label { font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text-muted); }
    .bar { display: flex; gap: 2px; min-height: 28px; border-radius: var(--vb-radius-sm); overflow: hidden; }
    .seg { flex: 0 1 0; min-width: 4px; display: flex; align-items: center; justify-content: center; padding: 0 var(--vb-space-4); font-size: 12px; line-height: 16px; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; }
    .franchise { background: var(--vb-primary); color: var(--vb-on-primary); }
    .copay { background: var(--vb-accent); color: var(--vb-on-primary); }
    .hospital { background: var(--vb-warning-tint); color: var(--vb-warning); box-shadow: inset 0 0 0 1px var(--vb-warning); }
    .insurer { background: var(--vb-primary-tint); color: var(--vb-primary); box-shadow: inset 0 0 0 1px var(--vb-border-strong); }
    .legend { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--vb-space-4); }
    .legend li { display: flex; align-items: center; gap: var(--vb-space-8); }
    .swatch { width: 12px; height: 12px; border-radius: 3px; flex: none; }
    .swatch.none { background: none; box-shadow: none; }
    .name { flex: 1; }
    .num { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
    .total { border-top: 1px solid var(--vb-border); padding-top: var(--vb-space-4); font-weight: 700; }
    .total .num { color: var(--vb-primary); }
    .note { font-size: 12px; line-height: 16px; color: var(--vb-warning); background: var(--vb-warning-tint); border-radius: var(--vb-radius-sm); padding: 6px var(--vb-space-8); }
    .slider { display: flex; flex-direction: column; gap: var(--vb-space-4); }
    .slider-label { display: flex; justify-content: space-between; font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text-muted); }
    .slider-label output { color: var(--vb-text); font-variant-numeric: tabular-nums; }
    .hint { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
    input[type='range'] { -webkit-appearance: none; appearance: none; width: 100%; height: var(--vb-size-tap); margin: 0; background: transparent; cursor: pointer; --pct: 0%; }
    input[type='range']::-webkit-slider-runnable-track { height: 4px; border-radius: 2px; background: linear-gradient(to right, var(--vb-primary) var(--pct), var(--vb-border-strong) var(--pct)); }
    input[type='range']::-moz-range-track { height: 4px; border-radius: 2px; background: var(--vb-border-strong); }
    input[type='range']::-moz-range-progress { height: 4px; border-radius: 2px; background: var(--vb-primary); }
    input[type='range']::-webkit-slider-thumb { -webkit-appearance: none; width: 24px; height: 24px; margin-top: -10px; border-radius: 50%; background: var(--vb-primary); border: 2px solid var(--vb-surface); box-shadow: var(--vb-shadow-card); }
    input[type='range']::-moz-range-thumb { width: 20px; height: 20px; border-radius: 50%; background: var(--vb-primary); border: 2px solid var(--vb-surface); box-shadow: var(--vb-shadow-card); }
    input[type='range']:focus-visible { outline: none; }
    input[type='range']:focus-visible::-webkit-slider-thumb { outline: 2px solid var(--vb-focus); outline-offset: 2px; }
    input[type='range']:focus-visible::-moz-range-thumb { outline: 2px solid var(--vb-focus); outline-offset: 2px; }
  `,
})
export class SplitBar {
  readonly chart = input.required<SplitChart>();
  readonly lang = input<Lang>('de');

  protected readonly billId = `vb-split-bill-${++uid}`;
  protected readonly daysId = `vb-split-days-${uid}`;

  /** Bill amount picked with the slider; starts at the calculated bill. */
  readonly bill = linkedSignal(() => this.chart().rechnung);
  /** Chargeable hospital days picked with the slider; null without a hospital stay. */
  readonly days = linkedSignal(() => this.chart().spital_tage ?? null);

  protected readonly t = computed(() => SPLIT_TEXTS[this.lang()] ?? SPLIT_TEXTS.de);
  protected readonly hospital = computed(() => this.chart().spitalbeitrag != null);
  /** Days only matter when a contribution is due (no slider for children, education, maternity). */
  protected readonly showDays = computed(() => this.hospital() && !this.chart().spital_befreit);
  protected readonly maxBill = computed(() => billMax(this.chart()));
  protected readonly maxDays = computed(() => daysMax(this.chart()));
  protected readonly parts = computed(() => splitAt(this.chart(), this.bill(), this.days()));
  protected readonly segments = computed(() => splitSegments(this.chart(), this.lang(), this.parts()));
  /** CSS-87: the year bar under the bill, following the bill slider; null without earlier bills. */
  protected readonly year = computed(() => {
    const p = this.parts();
    return yearViewOfSplit(this.chart(), { franchise: p.franchise, selbstbehalt: p.selbstbehalt });
  });
  protected readonly chf = chf;
  protected num(v: number): string {
    return chf(v).replace('CHF ', '');
  }
}
