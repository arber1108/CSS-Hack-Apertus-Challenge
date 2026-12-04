import { EMPTY_PROFILE, Profile, detect, maxPaid, split, toRequest, withFranchise } from './context-bar';

const adult = (franchise: number, paid = 0): Profile => ({ child: false, franchise, paid, origin: 'picked' });

describe('context bar (CSS-71)', () => {
  it('counts paid amounts to the Franchise first, then to the Selbstbehalt', () => {
    expect(split(adult(500, 620))).toEqual({ franchisePaid: 500, copayPaid: 120 });
    expect(split(adult(2500, 500))).toEqual({ franchisePaid: 500, copayPaid: 0 });
    expect(maxPaid(adult(300))).toBe(1000);
    expect(maxPaid({ ...EMPTY_PROFILE, child: true, franchise: 0 })).toBe(350);
  });

  it('keeps the paid amount inside the new Franchise plus cap', () => {
    expect(withFranchise(adult(2500, 2000), 300).paid).toBe(1000);
  });

  it('sends nothing until something is picked', () => {
    expect(toRequest(EMPTY_PROFILE)).toBeUndefined();
    expect(toRequest(adult(1000, 200))).toEqual({ deductible: 1000, paid: 200, is_child: false });
  });

  it('reads Franchise and paid amount from the chat', () => {
    expect(detect("Franchise 2'500, davon schon 500 bezahlt", EMPTY_PROFILE)).toEqual({
      child: false, franchise: 2500, paid: 500, origin: 'chat',
    });
    expect(detect('Mini Franchise isch 300 Franke', EMPTY_PROFILE)?.franchise).toBe(300);
    expect(detect('Ma franchise est de 1500 francs', EMPTY_PROFILE)?.franchise).toBe(1500);
    expect(detect('Franchise 300, schon 120 Franken Selbstbehalt bezahlt', EMPTY_PROFILE)?.paid).toBe(420);
  });

  it('ignores Franchises that do not exist and text without one', () => {
    expect(detect('Franchise 350, Rechnung 800', EMPTY_PROFILE)).toBeNull();
    expect(detect('Was ist eine Franchise?', EMPTY_PROFILE)).toBeNull();
  });

  it('takes a children-only Franchise as a child', () => {
    expect(detect('Mein Sohn hat Franchise 0', EMPTY_PROFILE)).toMatchObject({ child: true, franchise: 0 });
  });
});
