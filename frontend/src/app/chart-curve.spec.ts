import { TestBed } from '@angular/core/testing';

import { CostCurve, curveGeometry, curvePhases, paidYourself, phaseAt, sliderMax, splitAt } from './chart-curve';
import { CurveChart } from './chat-backend';

// Same shape as src/chart.py curve_chart() (stage-2 §6.1).
const curve = (franchise: number, kind = false, beispiel = false): CurveChart => {
  const cap = kind ? 350 : 700;
  return {
    type: 'curve', franchise, satz: 0.1, max_selbstbehalt: cap,
    kosten_bis_max: franchise + cap / 0.1, max_selbst_bezahlt: franchise + cap, beispiel, kind,
  };
};

describe('explainer curve (CSS-84)', () => {
  it('matches the calculator cases (tests/test_calculator.py)', () => {
    expect(paidYourself(curve(300), 1000)).toBe(370);
    expect(paidYourself(curve(500), 1200)).toBe(570);
    expect(paidYourself(curve(2500), 1200)).toBe(1200);
    expect(paidYourself(curve(300), 20000)).toBe(1000);
    expect(paidYourself(curve(0, true), 1000)).toBe(100);
  });

  it('breaks at the Franchise and at the cap, flat after', () => {
    const c = curve(300);
    const g = curveGeometry(c);
    expect(g.points).toHaveLength(4);
    expect(g.points[1][0]).toBeCloseTo(g.x(300), 0);
    expect(g.points[1][1]).toBeCloseTo(g.y(300), 0);
    expect(g.points[2][0]).toBeCloseTo(g.x(7300), 0);
    expect(g.points[2][1]).toBeCloseTo(g.y(1000), 0);
    expect(g.points[3][1]).toBe(g.points[2][1]);
  });

  it('has three phases, two for a child without Franchise', () => {
    expect(curvePhases(curve(300)).map((p) => p.title)).toEqual(['Franchise', 'Selbstbehalt 10 %', 'Maximum']);
    expect(curvePhases(curve(0, true)).map((p) => p.title)).toEqual(['Selbstbehalt 10 %', 'Maximum']);
    expect(curvePhases(curve(2500))[2].text).toBe('Ab CHF 9’500 Kosten zahlen Sie nicht mehr als CHF 3’200 im Jahr.');
  });

  it('labels an example as an example, and the own Franchise as the own', () => {
    const render = (c: CurveChart, lang = 'de') => {
      const f = TestBed.createComponent(CostCurve);
      f.componentRef.setInput('chart', c);
      f.componentRef.setInput('lang', lang);
      f.detectChanges();
      return f.nativeElement.shadowRoot as ShadowRoot;
    };
    const ex = render(curve(300, false, true));
    expect(ex.querySelector('.tag')?.textContent).toContain('Beispiel: Franchise CHF 300');
    expect(ex.querySelector('.note')?.textContent).toContain('Nur ein Beispiel');
    expect(ex.querySelectorAll('polyline')).toHaveLength(1); // one Franchise, never two curves
    expect(ex.querySelector('svg')?.getAttribute('aria-label')).toContain('CHF 1’000');

    expect(render(curve(2500)).querySelector('.tag')?.textContent).toContain('Ihre Franchise: CHF 2’500');
    expect(render(curve(0, true, true)).querySelector('.tag')?.textContent).toContain('Kind, ohne Franchise');
    expect(render(curve(300, false, true), 'fr').querySelector('.tag')?.textContent).toContain('Exemple');
  });

  it('slider values match the calculator: below the Franchise, in the 10 % phase, at the cap (CSS-85)', () => {
    expect(splitAt(curve(300), 200)).toEqual({ franchise: 200, copay: 0, paid: 200, insurer: 0 });
    expect(splitAt(curve(300), 1000)).toEqual({ franchise: 300, copay: 70, paid: 370, insurer: 630 });
    expect(splitAt(curve(300), 20000)).toEqual({ franchise: 300, copay: 700, paid: 1000, insurer: 19000 });
    expect(splitAt(curve(0, true), 1000)).toEqual({ franchise: 0, copay: 100, paid: 100, insurer: 900 });
    expect([200, 1000, 9000].map((k) => phaseAt(curve(300), k))).toEqual([0, 1, 2]);
    expect([500, 4000].map((k) => phaseAt(curve(0, true), k))).toEqual([0, 1]);
    expect(sliderMax(curve(300))).toBe(9800);
  });

  it('moves only the costs: slider updates the result, no Franchise control exists (CSS-85)', () => {
    const f = TestBed.createComponent(CostCurve);
    f.componentRef.setInput('chart', curve(300, false, true));
    f.detectChanges();
    const root = f.nativeElement.shadowRoot as ShadowRoot;
    expect(root.querySelector('.result .amount')?.textContent).toContain('CHF 370');
    const inputs = root.querySelectorAll('input');
    expect(inputs).toHaveLength(1);
    const slider = inputs[0] as HTMLInputElement;
    slider.value = '200';
    slider.dispatchEvent(new Event('input'));
    f.detectChanges();
    expect(root.querySelector('.result .amount')?.textContent).toContain('CHF 200');
    expect(root.querySelector('li.active .phase-title')?.textContent).toBe('Franchise');
    expect(slider.getAttribute('aria-valuetext')).toBe('CHF 200 Kosten, Sie zahlen CHF 200 selbst');
  });
});
