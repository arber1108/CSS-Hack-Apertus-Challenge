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

  // CSS-112: table of the ways people state (or do not state) their own Franchise.
  const child = (franchise: number): Profile => ({ child: true, franchise, paid: 0, origin: 'picked' });
  const cases: [string, Profile, { child: boolean; franchise: number; paid?: number } | null][] = [
    ['Meine Franchise ist 2500', EMPTY_PROFILE, { child: false, franchise: 2500 }],
    ["ich han d Franschi 1'500", EMPTY_PROFILE, { child: false, franchise: 1500 }],
    ['Franchise 300, davon schon 120 bezahlt', EMPTY_PROFILE, { child: false, franchise: 300, paid: 120 }],
    ["j'ai une franchise de 1500", EMPTY_PROFILE, { child: false, franchise: 1500 }],
    ['ho una franchigia di 2000', EMPTY_PROFILE, { child: false, franchise: 2000 }],
    ['Franchise 350', adult(300), null],
    ['Ich hätte gern eine Franchise von 300 CHF', EMPTY_PROFILE, null],
    ['Soll ich die Franchise 2500 nehmen?', adult(300), null],
    ['was wäre wenn ich Franchise 500 hätte', adult(300), null],
    ['Ist eine höhere Franchise besser, zum Beispiel 2500?', adult(300), null],
    ['Devrais-je prendre une franchise de 2500 ?', adult(300), null],
    // CSS-135: a children-only value does not switch an adult bar ...
    ['Franchise 400', adult(300), null],
    ['Franchise 100', adult(300), null],
    // ... unless the text names a child, or the bar is already a child's.
    ['Mein Kind hat Franchise 100', adult(300), { child: true, franchise: 100 }],
    ['Franchise 400', child(0), { child: true, franchise: 400 }],
    ['Franchise 300', child(0), { child: true, franchise: 300 }],
    ['Franchise 1500', child(0), { child: false, franchise: 1500 }],
    // Spoken numbers as words (STT).
    ['Meine Franchise ist zweitausendfünfhundert', EMPTY_PROFILE, { child: false, franchise: 2500 }],
    ['mini Franchise isch füfhundert', EMPTY_PROFILE, { child: false, franchise: 500 }],
    ['ma franchise est de mille cinq cents francs', EMPTY_PROFILE, { child: false, franchise: 1500 }],
    ['la mia franchigia è di trecento franchi', EMPTY_PROFILE, { child: false, franchise: 300 }],
    // CSS-136: a correction without the word Franchise when the bar already has one.
    ['Ich habe eigentlich 1500', adult(300), { child: false, franchise: 1500 }],
    ['Ich habe eigentlich 1500', EMPTY_PROFILE, null],
    ['Ich habe eine Rechnung von 1500', adult(300), null],
    ['Ich habe schon 500 bezahlt', adult(300), { child: false, franchise: 300, paid: 500 }],
  ];
  it.each(cases)('reads %j (CSS-112, CSS-135, CSS-136)', (text, before, expected) => {
    const next = detect(text, before);
    if (expected === null) expect(next).toBeNull();
    else expect(next).toEqual({ paid: 0, ...expected, origin: 'chat' });
  });

  it('takes a bare amount only right after the bot asked for the Franchise (CSS-136)', () => {
    expect(detect('CHF 500', EMPTY_PROFILE)).toBeNull();
    expect(detect('CHF 500', EMPTY_PROFILE, { askedForFranchise: true })).toMatchObject({ franchise: 500, origin: 'chat' });
    expect(detect("1'500 Franken", EMPTY_PROFILE, { askedForFranchise: true })?.franchise).toBe(1500);
    expect(detect('CHF 350', EMPTY_PROFILE, { askedForFranchise: true })).toBeNull();
  });

  it('resets the paid amount when another Franchise is named', () => {
    const first = detect('Franchise 2500, schon 500 bezahlt', EMPTY_PROFILE)!;
    expect(first.paid).toBe(500);
    expect(detect('Nein, Franchise 1000', first)).toMatchObject({ franchise: 1000, paid: 0 });
  });
});
