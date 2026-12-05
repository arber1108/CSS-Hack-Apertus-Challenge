import { TestBed } from '@angular/core/testing';

import { AgeCurves, ageGeometry, ageGroups, ageLegend, agePaidAt, ageSliderMax, ageTicks } from './chart-age';
import { AgeChart } from './chat-backend';

// Same shape as src/chart.py age_chart() (CSS-87): ordinary Franchise per age group, fixed by law.
const AGE: AgeChart = {
  type: 'alter', satz: 0.1,
  erwachsene_franchise: 300, erwachsene_max_selbstbehalt: 700, erwachsene_kosten_bis_max: 7300, erwachsene_max: 1000,
  kinder_franchise: 0, kinder_max_selbstbehalt: 350, kinder_kosten_bis_max: 3500, kinder_max: 350,
  beispiel: true,
};

const render = (c: AgeChart = AGE, lang = 'de') => {
  const f = TestBed.createComponent(AgeCurves);
  f.componentRef.setInput('chart', c);
  f.componentRef.setInput('lang', lang);
  f.detectChanges();
  return { f, root: f.nativeElement.shadowRoot as ShadowRoot };
};

describe('age-group curves (CSS-87)', () => {
  it('builds one curve per age group with its ordinary Franchise', () => {
    const [adults, children] = ageGroups(AGE);
    expect(adults).toEqual({
      type: 'curve', franchise: 300, satz: 0.1, max_selbstbehalt: 700, kosten_bis_max: 7300,
      max_selbst_bezahlt: 1000, beispiel: true, kind: false,
    });
    expect(children).toEqual({
      type: 'curve', franchise: 0, satz: 0.1, max_selbstbehalt: 350, kosten_bis_max: 3500,
      max_selbst_bezahlt: 350, beispiel: true, kind: true,
    });
  });

  it('matches the calculator for both groups', () => {
    expect(agePaidAt(AGE, 1000)).toEqual({ adults: 370, children: 100 });
    expect(agePaidAt(AGE, 20000)).toEqual({ adults: 1000, children: 350 });
    expect(agePaidAt(AGE, 200)).toEqual({ adults: 200, children: 20 });
  });

  it('puts both lines on the same axes, breaking at the caps', () => {
    const g = ageGeometry(AGE);
    expect(g.xMax).toBeCloseTo(8760);
    expect(g.yMax).toBe(1250);
    expect(g.adults.points[1][0]).toBeCloseTo(g.x(300), 0);
    expect(g.adults.points[2][0]).toBeCloseTo(g.x(7300), 0);
    expect(g.adults.points[2][1]).toBeCloseTo(g.y(1000), 0);
    expect(g.children.points[2][0]).toBeCloseTo(g.x(3500), 0);
    expect(g.children.points[2][1]).toBeCloseTo(g.y(350), 0);
    // Flat after the cap; the children start at 0 (no Franchise).
    expect(g.adults.points[3][1]).toBe(g.adults.points[2][1]);
    expect(g.children.points[3][1]).toBe(g.children.points[2][1]);
    expect(g.children.points[1]).toEqual(g.children.points[0]);
  });

  it('labels the adults’ break points and the children’s cap, and skips colliding labels', () => {
    expect(ageTicks(AGE).map((t) => t.cost)).toEqual([300, 7300, 3500]);
    // A children's cap 100 francs from the adults' cap is too close to label.
    expect(ageTicks({ ...AGE, kinder_kosten_bis_max: 7200 }).map((t) => t.cost)).toEqual([300, 7300]);
    // «6’400» and «7’300» are each about 32 px wide: 28.6 px apart they would overlap, so one is left out ...
    expect(ageTicks({ ...AGE, kinder_kosten_bis_max: 6400 }).map((t) => t.cost)).toEqual([300, 7300]);
    // ... 41 px apart both have room.
    expect(ageTicks({ ...AGE, kinder_kosten_bis_max: 6000 }).map((t) => t.cost)).toEqual([300, 7300, 6000]);
    expect(ageSliderMax(AGE)).toBe(8700);
  });

  it('keeps the direct labels clear of the markers and over the marker line', () => {
    const { f, root } = render();
    f.componentInstance.cost.set(8700); // both markers on the flat parts, right under the labels
    f.detectChanges();
    for (const group of ['adults', 'children']) {
      const marker = root.querySelector(`circle.marker.${group}`)!;
      const label = root.querySelector(`text.lab.${group}`)!;
      const ringTop = +marker.getAttribute('cy')! - +marker.getAttribute('r')! - 1; // 2 px white ring
      expect(+label.getAttribute('y')!).toBeLessThanOrEqual(ringTop - 1);
    }
    // Drawn before the labels, so the labels' halo covers the line instead of the line striking through them.
    const order = [...root.querySelectorAll('svg.plot > *')].map((e) => e.getAttribute('class') ?? '');
    expect(order.indexOf('marker-line')).toBeLessThan(order.indexOf('lab children'));
    expect(order.indexOf('marker-line')).toBeLessThan(order.indexOf('lab adults'));
  });

  it('describes each group with numbers from the JSON', () => {
    const [adults, children] = ageLegend(AGE);
    expect(adults.title).toBe('Erwachsene');
    expect(adults.text).toBe(
      'Franchise CHF 300 zahlen Sie ganz selbst, danach 10 % bis höchstens CHF 700 Selbstbehalt. Höchstens CHF 1’000 im Jahr.',
    );
    expect(children.title).toBe('Kinder bis 18');
    expect(children.text).toBe('Keine Franchise: ab dem ersten Franken 10 %, höchstens CHF 350 im Jahr.');
    expect(ageLegend(AGE, 'it')[1].title).toBe('Bambini fino a 18 anni');
  });

  it('renders two lines, one dashed, with direct labels and both legend rows', () => {
    const { root } = render();
    const lines = root.querySelectorAll('svg.plot polyline');
    expect(lines).toHaveLength(2);
    const dashed = [...lines].filter((l) => l.getAttribute('stroke-dasharray'));
    expect(dashed).toHaveLength(1);
    expect(dashed[0].classList).toContain('children');
    expect(root.querySelector('.lab.adults')?.textContent).toBe('Erwachsene · max. CHF 1’000');
    expect(root.querySelector('.lab.children')?.textContent).toBe('Kinder · max. CHF 350');
    const titles = [...root.querySelectorAll('.group-title')].map((e) => e.textContent);
    expect(titles).toEqual(['Erwachsene', 'Kinder bis 18']);
    expect(root.querySelector('.tag')?.textContent).toBe('Beispiel: ordentliche Franchise');
    const aria = root.querySelector('svg.plot')?.getAttribute('aria-label') ?? '';
    expect(aria).toContain('Erwachsene zahlen bis CHF 300 Kosten alles selbst');
    expect(aria).toContain('Kinder bis 18 zahlen keine Franchise');
    // Age groups, not Franchises to choose between: no control but the cost slider (G1).
    expect(root.querySelectorAll('input')).toHaveLength(1);
    expect(root.querySelectorAll('select, button')).toHaveLength(0);
  });

  it('the slider moves the costs and both results follow', () => {
    const { f, root } = render();
    const amounts = () => [...root.querySelectorAll('.result .amount')].map((e) => e.textContent);
    expect(amounts()).toEqual(['CHF 370', 'CHF 100']);
    const slider = root.querySelector('input[type="range"]') as HTMLInputElement;
    expect(slider.max).toBe('8700');
    slider.value = '200';
    slider.dispatchEvent(new Event('input'));
    f.detectChanges();
    expect(amounts()).toEqual(['CHF 200', 'CHF 20']);
    expect(slider.getAttribute('aria-valuetext')).toBe('CHF 200 Kosten: Erwachsene zahlen CHF 200, Kinder CHF 20');
    f.componentInstance.cost.set(20000);
    f.detectChanges();
    expect(amounts()).toEqual(['CHF 1’000', 'CHF 350']);
  });

  it('speaks the other languages', () => {
    const fr = render(AGE, 'fr').root;
    expect(fr.querySelector('.lab.children')?.textContent).toBe('Enfants · max. CHF 350');
    expect([...fr.querySelectorAll('.group-title')].map((e) => e.textContent)).toEqual(['Adultes', 'Enfants jusqu’à 18 ans']);
    const en = render(AGE, 'en').root;
    expect(en.querySelector('.result-line.children')?.textContent).toContain('Children pay');
    expect(en.querySelector('li.adults .group-text')?.textContent).toContain('Franchise (deductible) of CHF 300');
  });
});
