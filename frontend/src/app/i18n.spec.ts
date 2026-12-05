import { chf, safeLink, toLang } from './i18n';

describe('i18n', () => {
  it('formats Swiss francs', () => {
    expect(chf(1200)).toBe('CHF 1’200');
    expect(chf(300)).toBe('CHF 300');
    expect(chf(12.5)).toBe('CHF 12.50');
  });

  it('falls back to German', () => {
    expect(toLang('fr-CH')).toBe('fr');
    expect(toLang('en')).toBe('en'); // CSS-77
    expect(toLang('es')).toBe('de');
    expect(toLang(null)).toBe('de');
  });

  it('opens only https source links (CSS-119)', () => {
    expect(safeLink('https://www.bag.admin.ch/de/x')).toBe('https://www.bag.admin.ch/de/x');
    expect(safeLink('http://evil.example/login')).toBeNull();
    expect(safeLink('javascript:alert(1)')).toBeNull();
    expect(safeLink(' JavaScript:alert(1)')).toBeNull();
    expect(safeLink('data:text/html;base64,PHNjcmlwdD4=')).toBeNull();
    expect(safeLink('data/synthetic_leistungsabrechnung.pdf')).toBeNull();
    expect(safeLink('https://x.example/"onmouseover="a')).toBeNull();
    expect(safeLink(null)).toBeNull();
  });
});
