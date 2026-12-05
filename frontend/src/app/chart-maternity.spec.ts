import { TestBed } from '@angular/core/testing';

import { MaternityTimeline, maternityTexts, timelineEnd, timelineRows, timelineTicks, weekToShare } from './chart-maternity';
import { MaternityChart } from './chat-backend';
import { LANGS, Lang } from './i18n';

// Same shape as src/chart.py maternity_chart() (stage-2 §6.1).
const MATERNITY: MaternityChart = {
  type: 'mutterschaft', befreit_ab_woche_bisher: 13, befreit_ab_woche_neu: 1, neue_regel_ab_jahr: 2027,
  wochen_nach_geburt: 8, geburt_woche: 40,
};

describe('maternity timeline helpers (CSS-87)', () => {
  it('spans from the start of pregnancy to 8 weeks after birth plus a short tail', () => {
    expect(timelineEnd(MATERNITY)).toBe(52);
  });

  it('has three rows in weeks: services always free, old rule from week 13, new rule from the first day', () => {
    expect(timelineRows(MATERNITY)).toEqual([
      { key: 'leistungen', segments: [{ from: 0, to: 52, free: true }] },
      { key: 'bisher', segments: [{ from: 0, to: 12, free: false }, { from: 12, to: 48, free: true }, { from: 48, to: 52, free: false }] },
      { key: 'neu', segments: [{ from: 0, to: 48, free: true }, { from: 48, to: 52, free: false }] },
    ]);
  });

  it('maps weeks to the axis, clamped to 0..1', () => {
    expect(weekToShare(MATERNITY, 0)).toBe(0);
    expect(weekToShare(MATERNITY, 52)).toBe(1);
    expect(weekToShare(MATERNITY, 26)).toBe(0.5);
    expect(weekToShare(MATERNITY, -3)).toBe(0);
    expect(weekToShare(MATERNITY, 60)).toBe(1);
  });

  it('puts the ticks at week 1, week 13, birth and +8 weeks, alternating lines', () => {
    expect(timelineTicks(MATERNITY).map((k) => [k.key, k.week, k.line, k.guide])).toEqual([
      ['start', 0, 0, false], ['bisher', 12, 1, true], ['geburt', 40, 0, true], ['nachher', 48, 1, true],
    ]);
  });

  it('never uses recommendation words', () => {
    const all = LANGS.map((l) => JSON.stringify(Object.values(maternityTexts(l).rows).map((f) => f(MATERNITY)))
      + maternityTexts(l).note(MATERNITY) + maternityTexts(l).legendFree + maternityTexts(l).legendCost).join(' ');
    expect(all).not.toMatch(/lohnt|besser|empfehl|recommand|conseill|consigli|raccomand|recommend|better/i);
  });
});

describe('MaternityTimeline', () => {
  async function render(lang: Lang = 'de') {
    const f = TestBed.createComponent(MaternityTimeline);
    f.componentRef.setInput('chart', MATERNITY);
    f.componentRef.setInput('lang', lang);
    await f.whenStable();
    return f.nativeElement as HTMLElement;
  }
  const texts = (el: HTMLElement, sel: string) => [...el.querySelectorAll(sel)].map((x) => x.textContent?.trim());

  it('renders the three rows with their years, the ticks and the legend', async () => {
    const el = await render();
    expect(el.querySelector('.label')!.textContent).toBe('Schwangerschaft: wann Sie nichts selber zahlen');
    expect(texts(el, '.row-title')).toEqual([
      'Kontrollen, Ultraschall, Geburt', 'Andere Behandlungen bis 31.12.2026', 'Andere Behandlungen ab 1.1.2027',
    ]);
    expect(texts(el, '.row-sub')).toEqual([
      'Immer ohne Franchise und Selbstbehalt',
      'Frei ab der 13. Woche bis 8 Wochen nach der Geburt',
      'Frei ab dem ersten Tag bis 8 Wochen nach der Geburt',
    ]);
    expect(texts(el, '.tick')).toEqual(['Woche 1', 'Woche 13', 'Geburt', '+8 Wochen']);
    expect(texts(el, '.legend li')).toEqual(['Keine Franchise, kein Selbstbehalt', 'Franchise und Selbstbehalt wie üblich']);
    expect(el.querySelector('.note')!.textContent).toContain('Es zählt das Datum der Behandlung');
    expect(el.querySelector('.note')!.textContent).toContain('keinen Spitalbeitrag');
  });

  it('draws the week guides only through the bars and down to the ticks, never through the row texts', async () => {
    const el = await render();
    const guides = [...el.querySelectorAll<HTMLElement>('.guide')];
    // 3 guides (Woche 13, Geburt, +8 Wochen) in each of the 3 bar lanes, plus their 3 tick connectors.
    expect(guides).toHaveLength(12);
    expect(guides.every((g) => g.closest('.lane, .ticks') !== null)).toBe(true);
    expect(guides.some((g) => g.closest('.row-title, .row-sub') !== null)).toBe(false);
    const lefts = (root: Element) => [...root.querySelectorAll<HTMLElement>(':scope > .guide')].map((g) => parseFloat(g.style.left));
    const expected = timelineTicks(MATERNITY).filter((k) => k.guide).map((k) => k.share * 100);
    for (const lane of el.querySelectorAll('.lane')) {
      expect(lane.getAttribute('aria-hidden')).toBe('true');
      lefts(lane).forEach((left, i) => expect(left).toBeCloseTo(expected[i], 4));
    }
    lefts(el.querySelector('.ticks')!).forEach((left, i) => expect(left).toBeCloseTo(expected[i], 4));
  });

  it('draws the parts per row, labels the wide free parts, hides the bars from screen readers', async () => {
    const el = await render();
    const bars = [...el.querySelectorAll('.bar')];
    expect(bars.map((b) => b.getAttribute('aria-hidden'))).toEqual(['true', 'true', 'true']);
    expect(bars.map((b) => [...b.querySelectorAll('.seg')].map((s) => (s.classList.contains('free') ? 'free' : 'cost'))))
      .toEqual([['free'], ['cost', 'free', 'cost'], ['free', 'cost']]);
    expect(texts(el, '.seg.free .seg-label')).toEqual(['frei', 'frei', 'frei']);
    expect(el.querySelector('.seg.cost .seg-label')).toBeNull(); // too narrow at 12 and 4 of 52 weeks
    expect(Number(el.querySelector<HTMLElement>('.row-bisher .seg.free')!.style.flexGrow)).toBeCloseTo(36 / 52, 4);
  });

  it('has no control at all: no Franchise picker, nothing to choose', async () => {
    const el = await render();
    expect(el.querySelectorAll('input, select, button')).toHaveLength(0);
  });

  it('renders the French texts in French', async () => {
    const el = await render('fr');
    expect(el.querySelector('.label')!.textContent).toBe('Grossesse : quand vous ne payez rien vous-même');
    expect(texts(el, '.row-title')).toEqual([
      'Contrôles, échographie, accouchement', 'Autres traitements jusqu’au 31.12.2026', 'Autres traitements dès le 1.1.2027',
    ]);
    expect(texts(el, '.tick')).toEqual(['Semaine 1', 'Semaine 13', 'Naissance', '+8 semaines']);
    expect(texts(el, '.legend li')).toEqual(['Pas de franchise, pas de quote-part', 'Franchise et quote-part comme d’habitude']);
    expect(el.querySelector('.note')!.textContent).toContain('date du traitement');
  });

  it('has texts in Italian and English too', async () => {
    expect(texts(await render('it'), '.row-title')[1]).toBe('Altri trattamenti fino al 31.12.2026');
    const en = await render('en');
    expect(texts(en, '.row-sub')[2]).toBe('No cost sharing from the first day until 8 weeks after birth');
    expect(texts(en, '.tick')[2]).toBe('Birth');
  });
});
