import { TestBed } from '@angular/core/testing';

import { splitAt } from './chart-split';
import { YearBar, YearView, markerAlign, markerShare, showFranchiseTick, yearSegments, yearViewOf, yearViewOfSplit } from './chart-year';
import { SplitChart, YearChart } from './chat-backend';

// Same shape as src/chart.py year_chart() (stage-2 §6.1), from the calculator's year_status.
const year = (franchise: number | null, paid: number | null = null, kind = false): YearChart => {
  const beispiel = franchise === null;
  const f = franchise ?? (kind ? 0 : 300);
  const cap = kind ? 350 : 700;
  const p = beispiel ? null : paid;
  const used = p === null ? null : Math.min(p, f);
  return {
    type: 'jahr', franchise: f, max_selbstbehalt: cap, max_selbst_bezahlt: f + cap,
    franchise_bisher: used, selbstbehalt_bisher: p === null ? null : p - used!, bisher_bezahlt: p,
    noch_offen: p === null ? null : f + cap - p, beispiel, kind,
  };
};

/**
 * Bill of CHF 800 with Franchise 1'000 after earlier bills of CHF 450 (src/chart.py split_chart with
 * deductible_used 450): CHF 550 Franchise + CHF 25 Selbstbehalt, CHF 675 still open up to CHF 1'700.
 */
const SPLIT_YEAR: SplitChart = {
  type: 'split', rechnung: 800, franchise: 550, selbstbehalt: 25, versicherung: 225, selbst_bezahlt: 575,
  franchise_gewaehlt: 1000, franchise_offen: 0, selbstbehalt_offen: 675, max_selbstbehalt: 700, kind: false,
  satz: 0.1, franchise_offen_vorher: 550, selbstbehalt_offen_vorher: 700,
  franchise_bisher: 450, selbstbehalt_bisher: 0, jahr_bisher: 450, jahr_rechnung: 575, max_selbst_bezahlt: 1700, jahr_offen: 675,
};

describe('year bar views (CSS-87)', () => {
  it('yearViewOf copies the JSON, with no bill of its own', () => {
    expect(yearViewOf(year(1000, 450))).toEqual({
      franchise: 1000, max_selbstbehalt: 700, max_selbst_bezahlt: 1700,
      franchise_bisher: 450, selbstbehalt_bisher: 0, bisher_bezahlt: 450,
      franchise_rechnung: 0, selbstbehalt_rechnung: 0, rechnung_bezahlt: 0,
      noch_offen: 1250, beispiel: false, kind: false,
    });
    expect(yearViewOf(year(null))).toMatchObject({ franchise: 300, bisher_bezahlt: null, noch_offen: null, beispiel: true });
  });

  it('yearViewOfSplit copies the jahr_* values without parts or with the chart’s own parts', () => {
    const expected: YearView = {
      franchise: 1000, max_selbstbehalt: 700, max_selbst_bezahlt: 1700,
      franchise_bisher: 450, selbstbehalt_bisher: 0, bisher_bezahlt: 450,
      franchise_rechnung: 550, selbstbehalt_rechnung: 25, rechnung_bezahlt: 575,
      noch_offen: 675, beispiel: false, kind: false,
    };
    expect(yearViewOfSplit(SPLIT_YEAR)).toEqual(expected);
    expect(yearViewOfSplit(SPLIT_YEAR, splitAt(SPLIT_YEAR, 800))).toEqual(expected);
  });

  it('yearViewOfSplit recomputes this bill and what is still open for other slider parts', () => {
    // Bill 2'000: Franchise 550 (all that was open), 10 % of 1'450 = 145.
    expect(yearViewOfSplit(SPLIT_YEAR, splitAt(SPLIT_YEAR, 2000))).toMatchObject({
      franchise_rechnung: 550, selbstbehalt_rechnung: 145, rechnung_bezahlt: 695, noch_offen: 555, bisher_bezahlt: 450,
    });
    expect(yearViewOfSplit(SPLIT_YEAR, { franchise: 300, selbstbehalt: 0.15 })).toMatchObject({ rechnung_bezahlt: 300.15, noch_offen: 949.85 });
    // Bill up to the cap: nothing left.
    expect(yearViewOfSplit(SPLIT_YEAR, splitAt(SPLIT_YEAR, 20000))).toMatchObject({ rechnung_bezahlt: 1250, noch_offen: 0 });
  });

  it('yearViewOfSplit is null without the year keys', () => {
    const { franchise_bisher, selbstbehalt_bisher, jahr_bisher, jahr_rechnung, max_selbst_bezahlt, jahr_offen, ...plain } = SPLIT_YEAR;
    expect(yearViewOfSplit(plain)).toBeNull();
    expect(yearViewOfSplit({ ...SPLIT_YEAR, jahr_offen: undefined })).toBeNull();
  });
});

describe('yearSegments and markerShare (CSS-87)', () => {
  const sum = (v: YearView) => yearSegments(v).reduce((a, s) => a + s.share, 0);

  it('two zones in order, widths as shares of the maximum that add up to 1', () => {
    const v = yearViewOf(year(1000, 450));
    const s = yearSegments(v);
    expect(s.map((x) => `${x.zone}-${x.part}`)).toEqual(
      ['franchise-before', 'franchise-bill', 'franchise-open', 'copay-before', 'copay-bill', 'copay-open']);
    expect(s.map((x) => x.chf)).toEqual([450, 0, 550, 0, 0, 700]);
    expect(Math.abs(sum(v) - 1)).toBeLessThan(1e-9);
    expect(s.filter((x) => x.zone === 'franchise').reduce((a, x) => a + x.share, 0)).toBeCloseTo(1000 / 1700, 9);
    for (const view of [yearViewOf(year(null)), yearViewOf(year(2500, 3000)), yearViewOfSplit(SPLIT_YEAR)!,
      yearViewOfSplit(SPLIT_YEAR, splitAt(SPLIT_YEAR, 1234.5))!]) {
      expect(Math.abs(sum(view) - 1)).toBeLessThan(1e-9);
    }
  });

  it('a child without Franchise has no Franchise zone; unknown before counts as 0', () => {
    const s = yearSegments(yearViewOf(year(null, null, true)));
    expect(s.map((x) => x.zone)).toEqual(['copay', 'copay', 'copay']);
    expect(s.map((x) => x.share)).toEqual([0, 0, 1]);
  });

  it('the split view draws this bill inside the zones', () => {
    const s = yearSegments(yearViewOfSplit(SPLIT_YEAR)!);
    expect(s.map((x) => x.chf)).toEqual([450, 550, 0, 0, 25, 675]);
  });

  it('marker: inside the Franchise, or Franchise full plus the Selbstbehalt paid', () => {
    expect(markerShare(yearViewOf(year(1000, 450)))).toBe(450 / 1700);
    expect(markerShare(yearViewOf(year(1000, 1200)))).toBe(1200 / 1700);
    expect(markerShare(yearViewOf(year(1000, 0)))).toBe(0);
    expect(markerShare(yearViewOf(year(1000)))).toBeNull();
    expect(markerShare(yearViewOfSplit(SPLIT_YEAR)!)).toBe(1025 / 1700);
    expect([0.05, 0.5, 0.95].map(markerAlign)).toEqual(['start', 'center', 'end']);
  });

  it('Franchise tick only where it has room', () => {
    expect(showFranchiseTick(yearViewOf(year(1000)))).toBe(true);
    expect(showFranchiseTick(yearViewOf(year(2500)))).toBe(false);
    expect(showFranchiseTick(yearViewOf(year(null, null, true)))).toBe(false);
  });
});

describe('YearBar (CSS-87)', () => {
  async function render(v: YearView, opts: { lang?: string; embedded?: boolean } = {}) {
    const f = TestBed.createComponent(YearBar);
    f.componentRef.setInput('chart', v);
    if (opts.lang) f.componentRef.setInput('lang', opts.lang);
    if (opts.embedded) f.componentRef.setInput('embedded', true);
    await f.whenStable();
    return f;
  }
  const rows = (el: HTMLElement) =>
    [...el.querySelectorAll('.legend li:not(.total)')].map((li) => [...li.querySelectorAll('span')].map((x) => x.textContent?.trim()).filter(Boolean).join(' '));
  const total = (el: HTMLElement) =>
    [...el.querySelectorAll('.total-line span')].map((x) => x.textContent?.trim()).filter(Boolean).join(' ');

  it('standalone: label, own Franchise tag, legend rows and the «Sie stehen hier» marker', async () => {
    const el = (await render(yearViewOf(year(1000, 450)))).nativeElement as HTMLElement;
    expect(el.querySelector('.card')).not.toBeNull();
    expect(el.querySelector('.label')!.textContent).toBe('So viel zahlen Sie höchstens im Jahr');
    expect(el.querySelector('.tag')!.textContent).toBe('Ihre Franchise: CHF 1’000');
    expect(rows(el)).toEqual(['Bisher dieses Jahr CHF 450', 'Noch höchstens bis zum Maximum CHF 1’250']);
    expect(total(el)).toBe('Maximum im Jahr CHF 1’700');
    expect(el.querySelector('.sub')!.textContent).toBe('Franchise CHF 1’000 + Selbstbehalt höchstens CHF 700');
    expect(el.querySelector('.here')!.textContent).toBe('Sie stehen hier');
    expect(el.querySelector('.pin')).not.toBeNull();
    expect(el.querySelector('.plot')!.getAttribute('aria-hidden')).toBe('true');
    expect(el.querySelectorAll('.zone')).toHaveLength(2);
    expect(el.querySelector('.ticks')!.textContent).toContain('Max. CHF 1’700');
    expect(el.querySelector('.tick.franchise')!.textContent).toBe('1’000');
    expect(el.querySelector('.note')!.textContent).toBe('Gilt pro Kalenderjahr. Prämie und Spitalbeitrag nicht eingerechnet.');
    expect(el.querySelector('input')).toBeNull(); // no Franchise control (G1)
  });

  it('example without what was paid: no marker, only the total, the note says where to set it', async () => {
    const el = (await render(yearViewOf(year(null)))).nativeElement as HTMLElement;
    expect(el.querySelector('.tag')!.textContent).toBe('Beispiel: Franchise CHF 300');
    expect(el.querySelector('.here')).toBeNull();
    expect(rows(el)).toEqual([]);
    expect(total(el)).toBe('Maximum im Jahr CHF 1’000');
    const note = el.querySelector('.note')!.textContent!;
    expect(note).toContain('Nur ein Beispiel');
    expect(note).toContain('oben einstellen');
  });

  it('child without Franchise: one zone, its own tag and sub-line', async () => {
    const el = (await render(yearViewOf(year(null, null, true)))).nativeElement as HTMLElement;
    expect(el.querySelector('.tag')!.textContent).toBe('Beispiel: Kind, ohne Franchise');
    expect(el.querySelectorAll('.zone')).toHaveLength(1);
    expect(el.querySelector('.zone.franchise')).toBeNull();
    expect(el.querySelector('.tick.franchise')).toBeNull();
    expect(el.querySelector('.sub')!.textContent).toBe('Keine Franchise, Selbstbehalt höchstens CHF 350');
  });

  it('embedded in the split card: no card, no marker, a «Diese Rechnung» row, live open row', async () => {
    const f = await render(yearViewOfSplit(SPLIT_YEAR)!, { embedded: true });
    const el = f.nativeElement as HTMLElement;
    expect(el.querySelector('.card')).toBeNull();
    expect(el.querySelector('.embedded')).not.toBeNull();
    expect(el.querySelector('.label')!.textContent).toBe('Ihr Jahr bis zum Maximum');
    expect(el.querySelector('.tag')).toBeNull();
    expect(el.querySelector('.here')).toBeNull();
    expect(el.querySelector('.zone.franchise .seg.bill')).not.toBeNull();
    expect(rows(el)).toEqual(['Bisher dieses Jahr CHF 450', 'Diese Rechnung CHF 575', 'Noch höchstens bis zum Maximum CHF 675']);
    expect(el.querySelector('.row-open')!.getAttribute('aria-live')).toBe('polite');
    expect(el.querySelector('.note')!.textContent).not.toContain('oben einstellen');

    f.componentRef.setInput('chart', yearViewOfSplit(SPLIT_YEAR, splitAt(SPLIT_YEAR, 2000))!);
    await f.whenStable();
    expect(rows(el)).toEqual(['Bisher dieses Jahr CHF 450', 'Diese Rechnung CHF 695', 'Noch höchstens bis zum Maximum CHF 555']);
  });

  it('speaks the caller’s language', async () => {
    const fr = (await render(yearViewOf(year(1000, 1200)), { lang: 'fr' })).nativeElement as HTMLElement;
    expect(fr.querySelector('.label')!.textContent).toBe('Ce que vous payez au maximum par année');
    expect(fr.querySelector('.here')!.textContent).toBe('Vous êtes ici');
    expect(rows(fr)[0]).toBe('Déjà payé cette année CHF 1’200');
    const ital = (await render(yearViewOf(year(null)), { lang: 'it' })).nativeElement as HTMLElement;
    expect(ital.querySelector('.tag')!.textContent).toBe('Esempio: franchigia CHF 300');
    const en = (await render(yearViewOf(year(500, 100)), { lang: 'en' })).nativeElement as HTMLElement;
    expect(en.querySelector('.sub')!.textContent).toBe('Franchise (deductible) CHF 500 + Selbstbehalt (co-payment) at most CHF 700');
  });
});
