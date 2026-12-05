import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { MaternityChart } from './chat-backend';
import { Lang } from './i18n';

/**
 * Maternity timeline (CSS-87, design-standards «Maternity timeline»): when cost sharing stops in pregnancy.
 * Shown under an explain answer when `chart.type === 'mutterschaft'` (src/chart.py `maternity_chart`).
 * Three rows on one week axis, from the start of pregnancy to a short tail after the 8 weeks after birth:
 *
 * - maternity services (check-ups, ultrasound, birth): always free of Franchise and Selbstbehalt;
 * - other treatments until 31.12.2026: free from week 13 until 8 weeks after birth;
 * - other treatments from 1.1.2027: free from the first day until 8 weeks after birth.
 *
 * The date of the treatment counts, no retroactive effect (bag-mutterschaft, KVG Art. 64 para. 7). Every
 * week number and year comes from the chart JSON; the birth week only places «Geburt» on the axis and is
 * never shown as a number. Plain HTML/CSS, no chart library; bars, guides and ticks are `aria-hidden`, the
 * row titles and sub-lines carry the facts. Colour is never the only cue: «frei» inside the free parts, the
 * legend text and the row texts. No amounts, no Franchise picker (G1).
 */

export type MaternityRowKey = 'leistungen' | 'bisher' | 'neu';

/** One part of a row, in weeks from the start of pregnancy (week n runs from n − 1 to n). */
export interface TimelineSegment {
  from: number;
  to: number;
  /** No Franchise and no Selbstbehalt in this part. */
  free: boolean;
}

export interface TimelineRow {
  key: MaternityRowKey;
  segments: TimelineSegment[];
}

export type TickKey = 'start' | 'bisher' | 'geburt' | 'nachher';

export interface TimelineTick {
  key: TickKey;
  week: number;
  /** Position on the axis, 0..1. */
  share: number;
  /** Text line under the bars: 0 upper, 1 lower (neighbouring ticks alternate so labels never overlap). */
  line: 0 | 1;
  /** Dashed guide line through each bar (not through the row texts) and down to the label. */
  guide: boolean;
}

/** Weeks drawn after the end of the 8 weeks after birth, so the return to usual cost sharing shows. */
export const TAIL_WEEKS = 4;
/** A free part narrower than this share shows no «frei» label inside. */
export const MIN_FREE_LABEL_SHARE = 0.15;
/** A part with usual cost sharing narrower than this share shows no «Franchise + Selbstbehalt» inside. */
export const MIN_COST_LABEL_SHARE = 0.6;

/** Right end of the axis in weeks: birth + weeks after birth + a short tail. */
export const timelineEnd = (c: MaternityChart) => c.geburt_woche + c.wochen_nach_geburt + TAIL_WEEKS;

/** Position of `week` on the axis, 0 at the start of pregnancy and 1 at the right end. */
export function weekToShare(c: MaternityChart, week: number): number {
  const end = timelineEnd(c);
  return end > 0 ? Math.min(1, Math.max(0, week / end)) : 0;
}

/** Usual cost sharing until `freeFromWeek` starts, free until birth + weeks after birth, usual again after. */
function treatmentRow(c: MaternityChart, freeFromWeek: number): TimelineSegment[] {
  const end = timelineEnd(c);
  const start = Math.min(end, Math.max(0, freeFromWeek - 1));
  const stop = Math.min(end, Math.max(start, c.geburt_woche + c.wochen_nach_geburt));
  const out: TimelineSegment[] = [];
  if (start > 0) out.push({ from: 0, to: start, free: false });
  if (stop > start) out.push({ from: start, to: stop, free: true });
  if (end > stop) out.push({ from: stop, to: end, free: false });
  return out;
}

/** The three rows in weeks: maternity services, other treatments until 31.12. of the old rule, from 1.1. of the new. */
export function timelineRows(c: MaternityChart): TimelineRow[] {
  return [
    { key: 'leistungen', segments: [{ from: 0, to: timelineEnd(c), free: true }] },
    { key: 'bisher', segments: treatmentRow(c, c.befreit_ab_woche_bisher) },
    { key: 'neu', segments: treatmentRow(c, c.befreit_ab_woche_neu) },
  ];
}

/** Ticks under the bars: week 1, the first free week of the old rule, birth, end of the weeks after birth. */
export function timelineTicks(c: MaternityChart): TimelineTick[] {
  const ticks: [TickKey, number, boolean][] = [
    ['start', 0, false],
    ['bisher', Math.max(0, c.befreit_ab_woche_bisher - 1), true],
    ['geburt', c.geburt_woche, true],
    ['nachher', c.geburt_woche + c.wochen_nach_geburt, true],
  ];
  return ticks.map(([key, week, guide], i) => ({ key, week, share: weekToShare(c, week), line: (i % 2) as 0 | 1, guide }));
}

interface MaternityTexts {
  title: string;
  rows: Record<MaternityRowKey, (c: MaternityChart) => { title: string; sub: string }>;
  free: string;
  cost: string;
  ticks: Record<TickKey, (c: MaternityChart) => string>;
  legendFree: string;
  legendCost: string;
  note: (c: MaternityChart) => string;
}

/** Last year of the old rule (the new one starts on 1.1. of `neue_regel_ab_jahr`). */
const oldYear = (c: MaternityChart) => c.neue_regel_ab_jahr - 1;

/** Texts of the timeline. Kept here (not in i18n.ts) so the chart stays one self-contained file. */
const TEXTS: Record<Lang, MaternityTexts> = {
  de: {
    title: 'Schwangerschaft: wann Sie nichts selber zahlen',
    rows: {
      leistungen: () => ({ title: 'Kontrollen, Ultraschall, Geburt', sub: 'Immer ohne Franchise und Selbstbehalt' }),
      bisher: (c) => ({
        title: `Andere Behandlungen bis 31.12.${oldYear(c)}`,
        sub: `Frei ab der ${c.befreit_ab_woche_bisher}. Woche bis ${c.wochen_nach_geburt} Wochen nach der Geburt`,
      }),
      neu: (c) => ({
        title: `Andere Behandlungen ab 1.1.${c.neue_regel_ab_jahr}`,
        sub: c.befreit_ab_woche_neu <= 1
          ? `Frei ab dem ersten Tag bis ${c.wochen_nach_geburt} Wochen nach der Geburt`
          : `Frei ab der ${c.befreit_ab_woche_neu}. Woche bis ${c.wochen_nach_geburt} Wochen nach der Geburt`,
      }),
    },
    free: 'frei',
    cost: 'Franchise + Selbstbehalt',
    ticks: {
      start: () => 'Woche 1',
      bisher: (c) => `Woche ${c.befreit_ab_woche_bisher}`,
      geburt: () => 'Geburt',
      nachher: (c) => `+${c.wochen_nach_geburt} Wochen`,
    },
    legendFree: 'Keine Franchise, kein Selbstbehalt',
    legendCost: 'Franchise und Selbstbehalt wie üblich',
    note: (c) =>
      `Es zählt das Datum der Behandlung: Für Behandlungen im Jahr ${oldYear(c)} gilt die Regel ab der ` +
      `${c.befreit_ab_woche_bisher}. Woche, auch wenn die Schwangerschaft ${c.neue_regel_ab_jahr} weitergeht. ` +
      'Für Mutterschaftsleistungen gibt es auch keinen Spitalbeitrag.',
  },
  fr: {
    title: 'Grossesse : quand vous ne payez rien vous-même',
    rows: {
      leistungen: () => ({ title: 'Contrôles, échographie, accouchement', sub: 'Toujours sans franchise ni quote-part' }),
      bisher: (c) => ({
        title: `Autres traitements jusqu’au 31.12.${oldYear(c)}`,
        sub: `Exonérés dès la ${c.befreit_ab_woche_bisher}e semaine et jusqu’à ${c.wochen_nach_geburt} semaines après la naissance`,
      }),
      neu: (c) => ({
        title: `Autres traitements dès le 1.1.${c.neue_regel_ab_jahr}`,
        sub: c.befreit_ab_woche_neu <= 1
          ? `Exonérés dès le premier jour et jusqu’à ${c.wochen_nach_geburt} semaines après la naissance`
          : `Exonérés dès la ${c.befreit_ab_woche_neu}e semaine et jusqu’à ${c.wochen_nach_geburt} semaines après la naissance`,
      }),
    },
    free: 'exonéré',
    cost: 'Franchise + quote-part',
    ticks: {
      start: () => 'Semaine 1',
      bisher: (c) => `Semaine ${c.befreit_ab_woche_bisher}`,
      geburt: () => 'Naissance',
      nachher: (c) => `+${c.wochen_nach_geburt} semaines`,
    },
    legendFree: 'Pas de franchise, pas de quote-part',
    legendCost: 'Franchise et quote-part comme d’habitude',
    note: (c) =>
      `C’est la date du traitement qui compte : pour les traitements en ${oldYear(c)}, la règle dès la ` +
      `${c.befreit_ab_woche_bisher}e semaine s’applique, même si la grossesse continue en ${c.neue_regel_ab_jahr}. ` +
      'Pour les prestations de maternité, il n’y a pas non plus de contribution hospitalière.',
  },
  it: {
    title: 'Gravidanza: quando non paga nulla di tasca propria',
    rows: {
      leistungen: () => ({ title: 'Controlli, ecografia, parto', sub: 'Sempre senza franchigia né aliquota' }),
      bisher: (c) => ({
        title: `Altri trattamenti fino al 31.12.${oldYear(c)}`,
        sub: `Esenti dalla ${c.befreit_ab_woche_bisher}ª settimana fino a ${c.wochen_nach_geburt} settimane dopo la nascita`,
      }),
      neu: (c) => ({
        title: `Altri trattamenti dal 1.1.${c.neue_regel_ab_jahr}`,
        sub: c.befreit_ab_woche_neu <= 1
          ? `Esenti dal primo giorno fino a ${c.wochen_nach_geburt} settimane dopo la nascita`
          : `Esenti dalla ${c.befreit_ab_woche_neu}ª settimana fino a ${c.wochen_nach_geburt} settimane dopo la nascita`,
      }),
    },
    free: 'esente',
    cost: 'Franchigia + aliquota',
    ticks: {
      start: () => 'Settimana 1',
      bisher: (c) => `Settimana ${c.befreit_ab_woche_bisher}`,
      geburt: () => 'Nascita',
      nachher: (c) => `+${c.wochen_nach_geburt} settimane`,
    },
    legendFree: 'Nessuna franchigia, nessuna aliquota',
    legendCost: 'Franchigia e aliquota come di consueto',
    note: (c) =>
      `Conta la data del trattamento: per i trattamenti nel ${oldYear(c)} vale la regola dalla ` +
      `${c.befreit_ab_woche_bisher}ª settimana, anche se la gravidanza continua nel ${c.neue_regel_ab_jahr}. ` +
      'Per le prestazioni di maternità non c’è nemmeno il contributo ospedaliero.',
  },
  en: {
    title: 'Pregnancy: when you pay nothing yourself',
    rows: {
      leistungen: () => ({
        title: 'Check-ups, ultrasound, birth',
        sub: 'Always without Franchise (deductible) and Selbstbehalt (co-payment)',
      }),
      bisher: (c) => ({
        title: `Other treatments until 31.12.${oldYear(c)}`,
        sub: `No cost sharing from week ${c.befreit_ab_woche_bisher} until ${c.wochen_nach_geburt} weeks after birth`,
      }),
      neu: (c) => ({
        title: `Other treatments from 1.1.${c.neue_regel_ab_jahr}`,
        sub: c.befreit_ab_woche_neu <= 1
          ? `No cost sharing from the first day until ${c.wochen_nach_geburt} weeks after birth`
          : `No cost sharing from week ${c.befreit_ab_woche_neu} until ${c.wochen_nach_geburt} weeks after birth`,
      }),
    },
    free: 'free',
    cost: 'Franchise + Selbstbehalt',
    ticks: {
      start: () => 'Week 1',
      bisher: (c) => `Week ${c.befreit_ab_woche_bisher}`,
      geburt: () => 'Birth',
      nachher: (c) => `+${c.wochen_nach_geburt} weeks`,
    },
    legendFree: 'No Franchise (deductible), no Selbstbehalt (co-payment)',
    legendCost: 'Franchise and Selbstbehalt as usual',
    note: (c) =>
      `The date of the treatment counts: for treatments in ${oldYear(c)} the rule from week ` +
      `${c.befreit_ab_woche_bisher} applies, even if the pregnancy continues into ${c.neue_regel_ab_jahr}. ` +
      'For maternity services there is no hospital contribution either.',
  },
};

export function maternityTexts(lang: Lang): MaternityTexts {
  return TEXTS[lang] ?? TEXTS.de;
}

interface SegmentView extends TimelineSegment {
  share: number;
  /** Text inside the bar part, empty when it is too narrow. */
  label: string;
}

@Component({
  selector: 'css-vb-maternity-timeline',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @let tx = t();
    <div class="card maternity">
      <p class="label">{{ tx.title }}</p>
      <div class="plot">
        <ul class="rows">
          @for (r of rows(); track r.key) {
            <li [class]="'tl-row row-' + r.key">
              <p class="row-title">{{ r.title }}</p>
              <p class="row-sub">{{ r.sub }}</p>
              <div class="lane" aria-hidden="true">
                <div class="bar" aria-hidden="true">
                  @for (s of r.segments; track s.from) {
                    <span class="seg" [class.free]="s.free" [class.cost]="!s.free" [style.flex-grow]="s.share">
                      @if (s.label) { <span class="seg-label">{{ s.label }}</span> }
                    </span>
                  }
                </div>
                @for (k of guides(); track k.key) {
                  <span class="guide" [style.left.%]="k.share * 100"></span>
                }
              </div>
            </li>
          }
        </ul>
        <div class="ticks" aria-hidden="true">
          @for (k of guides(); track k.key) {
            <span class="guide" [class.low]="k.line === 1" [style.left.%]="k.share * 100"></span>
          }
          @for (k of ticks(); track k.key) {
            <span [class]="'tick tick-' + k.key" [class.low]="k.line === 1" [style.left.%]="k.share * 100"
                  [style.transform]="k.shift">{{ k.label }}</span>
          }
        </div>
      </div>
      <ul class="legend">
        <li class="legend-free"><span class="swatch free" aria-hidden="true"></span><span>{{ tx.legendFree }}</span></li>
        <li class="legend-cost"><span class="swatch cost" aria-hidden="true"></span><span>{{ tx.legendCost }}</span></li>
      </ul>
      <p class="note">{{ tx.note(chart()) }}</p>
    </div>
  `,
  styles: `
    :host { display: block; }
    .card { background: var(--vb-surface); border: 1px solid var(--vb-border); border-radius: var(--vb-radius-lg); box-shadow: var(--vb-shadow-card); padding: var(--vb-space-16); display: flex; flex-direction: column; gap: var(--vb-space-12); text-align: left; }
    p { margin: 0; }
    ul { list-style: none; margin: 0; padding: 0; }
    .label { font-size: 12px; line-height: 16px; font-weight: 600; color: var(--vb-text-muted); }
    .plot { display: flex; flex-direction: column; gap: var(--vb-space-4); }
    .rows { display: flex; flex-direction: column; gap: var(--vb-space-12); }
    /* Not .row: the chat rows of voicebot.css (.row) would leak in and stop the bars from stretching. */
    .tl-row { display: flex; flex-direction: column; align-items: stretch; gap: 2px; }
    .row-title { font-weight: 600; }
    .row-sub { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
    /* Dashed week guides only through the bars and down to the tick labels, never through the row texts. */
    .lane { position: relative; margin-top: 2px; }
    .guide { position: absolute; border-left: 1px dashed var(--vb-border-strong); transform: translateX(-0.5px); pointer-events: none; }
    .lane .guide { top: calc(-1 * var(--vb-space-4)); bottom: calc(-1 * var(--vb-space-4)); }
    .ticks .guide { top: calc(-1 * var(--vb-space-4)); height: var(--vb-space-4); }
    .ticks .guide.low { height: calc(var(--vb-space-4) + 16px); }
    .bar { display: flex; gap: 2px; height: 20px; }
    .seg { flex: 0 1 0; min-width: 2px; display: flex; align-items: center; justify-content: center; padding: 0 var(--vb-space-4); overflow: hidden; }
    .seg:first-child { border-top-left-radius: var(--vb-radius-sm); border-bottom-left-radius: var(--vb-radius-sm); }
    .seg:last-child { border-top-right-radius: var(--vb-radius-sm); border-bottom-right-radius: var(--vb-radius-sm); }
    .seg-label { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; line-height: 16px; font-weight: 600; }
    .free { background: var(--vb-success-tint); color: var(--vb-success); box-shadow: inset 0 0 0 1px var(--vb-success); }
    .cost { background: var(--vb-surface-alt); color: var(--vb-text); box-shadow: inset 0 0 0 1px var(--vb-border-strong); }
    .ticks { position: relative; height: 32px; }
    .tick { position: absolute; top: 0; font-size: 12px; line-height: 16px; color: var(--vb-text-muted); white-space: nowrap; }
    .tick.low { top: 16px; }
    .legend { display: flex; flex-direction: column; gap: var(--vb-space-4); font-size: 12px; line-height: 16px; }
    .legend li { display: flex; align-items: center; gap: var(--vb-space-8); }
    .swatch { width: 12px; height: 12px; border-radius: 3px; flex: none; }
    .note { font-size: 12px; line-height: 16px; color: var(--vb-text-muted); }
  `,
})
export class MaternityTimeline {
  readonly chart = input.required<MaternityChart>();
  readonly lang = input<Lang>('de');

  protected readonly t = computed(() => maternityTexts(this.lang()));

  /** Rows with their texts and each part's width; a part gets its label inside only when wide enough. */
  protected readonly rows = computed(() => {
    const c = this.chart();
    const tx = this.t();
    const end = timelineEnd(c);
    return timelineRows(c).map((r) => ({
      key: r.key,
      ...tx.rows[r.key](c),
      segments: r.segments.map((s): SegmentView => {
        const share = end > 0 ? (s.to - s.from) / end : 0;
        const inside = share >= (s.free ? MIN_FREE_LABEL_SHARE : MIN_COST_LABEL_SHARE);
        return { ...s, share, label: inside ? (s.free ? tx.free : tx.cost) : '' };
      }),
    }));
  });

  /** Ticks with a dashed guide: drawn through each bar and down to its label, not through the row texts. */
  protected readonly guides = computed(() => timelineTicks(this.chart()).filter((k) => k.guide));

  protected readonly ticks = computed(() => {
    const c = this.chart();
    const tx = this.t();
    // Anchored at its own share: «Woche 1» starts at the left edge, the last tick never runs past the right one.
    return timelineTicks(c).map((k) => ({ ...k, label: tx.ticks[k.key](c), shift: `translateX(${-k.share * 100}%)` }));
  });
}
