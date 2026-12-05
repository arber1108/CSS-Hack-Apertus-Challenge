import { chf, toLang } from './i18n';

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
});
