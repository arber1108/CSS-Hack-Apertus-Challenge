import { TestBed } from '@angular/core/testing';

import { toAnswerReply } from './answer-backend';
import { SplitBar, billMax, splitAt, splitSegments } from './chart-split';
import { BotReply, CHAT_BACKEND, ChatBackend, SplitChart } from './chat-backend';
import { CHAT_STORE, LocalChatStore } from './chat-store';
import { CONSENT_STORE, LocalConsentStore } from './consent-store';
import { MemoryStorage } from './memory-storage.testing';
import { Voicebot } from './voicebot';

/** Bill of CHF 800 with Franchise 300 (example of the Linear issue, stage-2 §6.1). */
const SPLIT: SplitChart = {
  type: 'split', rechnung: 800, franchise: 300, selbstbehalt: 50, versicherung: 450, selbst_bezahlt: 350,
  franchise_gewaehlt: 300, franchise_offen: 0, selbstbehalt_offen: 650, max_selbstbehalt: 700, kind: false,
};

describe('splitSegments (CSS-83)', () => {
  it('copies the amounts from the chart JSON in the order Franchise, Selbstbehalt, insurance', () => {
    const s = splitSegments(SPLIT, 'de');
    expect(s.map((x) => [x.label, x.chf])).toEqual([['Franchise', 300], ['Selbstbehalt 10 %', 50], ['Versicherung zahlt', 450]]);
    expect(s.map((x) => x.share)).toEqual([0.375, 0.0625, 0.5625]);
  });

  it('shows small segments only in the legend', () => {
    expect(splitSegments(SPLIT, 'de').map((x) => x.inside)).toEqual([true, false, true]);
  });

  it('handles a bill fully inside the Franchise (insurance pays nothing)', () => {
    const s = splitSegments({ ...SPLIT, rechnung: 200, franchise: 200, selbstbehalt: 0, versicherung: 0, selbst_bezahlt: 200 }, 'fr');
    expect(s.map((x) => x.share)).toEqual([1, 0, 0]);
    expect(s[2].label).toBe('L’assurance paie');
  });
});

/** Hospital stay (CSS-87): bill 8'000, Franchise 300, 4 chargeable days (Figma 6b). */
const HOSPITAL: SplitChart = {
  type: 'split', rechnung: 8000, franchise: 300, selbstbehalt: 700, versicherung: 6940, selbst_bezahlt: 1060,
  franchise_gewaehlt: 300, franchise_offen: 0, selbstbehalt_offen: 0, max_selbstbehalt: 700, kind: false,
  satz: 0.1, franchise_offen_vorher: 300, selbstbehalt_offen_vorher: 700,
  spitalbeitrag: 60, spital_tage: 4, spital_tagesbeitrag: 15, spital_befreit: null,
};

describe('splitAt: slider values, same formula as the calculator (CSS-87)', () => {
  const withInputs: SplitChart = { ...SPLIT, satz: 0.1, franchise_offen_vorher: 300, selbstbehalt_offen_vorher: 700 };

  it('returns the JSON amounts unchanged at the calculated bill', () => {
    expect(splitAt(withInputs, 800)).toEqual({ rechnung: 800, franchise: 300, selbstbehalt: 50, spitalbeitrag: null, versicherung: 450, selbst_bezahlt: 350, tage: null });
  });

  it('recomputes for other bills: inside the Franchise, 10 % above it, the cap', () => {
    expect(splitAt(withInputs, 200)).toMatchObject({ franchise: 200, selbstbehalt: 0, versicherung: 0, selbst_bezahlt: 200 });
    expect(splitAt(withInputs, 1000)).toMatchObject({ franchise: 300, selbstbehalt: 70, versicherung: 630, selbst_bezahlt: 370 });
    expect(splitAt(withInputs, 12000)).toMatchObject({ selbstbehalt: 700, versicherung: 11000, selbst_bezahlt: 1000 });
    expect(splitAt(withInputs, 1234.5).selbstbehalt).toBe(93.45);
  });

  it('keeps what was already paid fixed (only the bill moves)', () => {
    const used: SplitChart = { ...withInputs, franchise_offen_vorher: 100, selbstbehalt_offen_vorher: 600 };
    expect(splitAt(used, 2000)).toMatchObject({ franchise: 100, selbstbehalt: 190, selbst_bezahlt: 290 });
  });

  it('works for older chart JSON without the slider inputs', () => {
    expect(splitAt(SPLIT, 1000)).toMatchObject({ franchise: 300, selbstbehalt: 70, selbst_bezahlt: 370 });
  });

  it('adds CHF 15 per hospital day on top, also for other days', () => {
    expect(splitAt(HOSPITAL, 8000, 4)).toMatchObject({ spitalbeitrag: 60, selbst_bezahlt: 1060, versicherung: 6940 });
    expect(splitAt(HOSPITAL, 8000, 10)).toMatchObject({ spitalbeitrag: 150, selbst_bezahlt: 1150, versicherung: 6850 });
    expect(splitAt(HOSPITAL, 2000, 4)).toMatchObject({ franchise: 300, selbstbehalt: 170, spitalbeitrag: 60, selbst_bezahlt: 530 });
    expect(splitAt(HOSPITAL, 320, 5)).toMatchObject({ spitalbeitrag: 18, versicherung: 0 });
  });

  it('charges nothing when exempt', () => {
    const student: SplitChart = { ...HOSPITAL, spitalbeitrag: 0, spital_befreit: 'ausbildung', selbst_bezahlt: 1000, versicherung: 7000 };
    expect(splitAt(student, 5000, 4)).toMatchObject({ spitalbeitrag: 0, selbst_bezahlt: 770 });
  });

  it('slider end lies past the cap', () => {
    expect(billMax({ ...SPLIT, satz: 0.1, franchise_offen_vorher: 300, selbstbehalt_offen_vorher: 700 })).toBe(9200);
  });
});

describe('SplitBar', () => {
  it('draws one segment per non-zero part and a legend with CHF amounts', async () => {
    const f = TestBed.createComponent(SplitBar);
    f.componentRef.setInput('chart', SPLIT);
    await f.whenStable();
    const el = f.nativeElement as HTMLElement;
    expect(el.querySelectorAll('.seg').length).toBe(3);
    expect(el.querySelector('.seg.franchise')!.textContent?.trim()).toBe('300');
    expect(el.querySelector('.seg.copay')!.textContent?.trim()).toBe('');
    const rows = [...el.querySelectorAll('.legend li')].map((li) => [...li.querySelectorAll('span')].map((x) => x.textContent?.trim()).filter(Boolean).join(' '));
    expect(rows).toEqual(['Franchise CHF 300', 'Selbstbehalt 10 % CHF 50', 'Versicherung zahlt CHF 450', 'Sie zahlen selbst CHF 350']);
    expect(el.textContent).toContain('CHF 800');
  });
});

describe('SplitBar interactive (CSS-87)', () => {
  async function bar(chart: SplitChart) {
    const f = TestBed.createComponent(SplitBar);
    f.componentRef.setInput('chart', chart);
    await f.whenStable();
    return f;
  }
  const rows = (el: HTMLElement) =>
    [...el.querySelectorAll('.legend li')].map((li) => [...li.querySelectorAll('span')].map((x) => x.textContent?.trim()).filter(Boolean).join(' '));

  it('moving the bill slider recomputes the bar and the total', async () => {
    const f = await bar({ ...SPLIT, satz: 0.1, franchise_offen_vorher: 300, selbstbehalt_offen_vorher: 700 });
    const el = f.nativeElement as HTMLElement;
    const range = el.querySelector<HTMLInputElement>('input.bill')!;
    expect(el.querySelector('input.days')).toBeNull();
    range.value = '1000';
    range.dispatchEvent(new Event('input'));
    await f.whenStable();
    expect(rows(el)).toEqual(['Franchise CHF 300', 'Selbstbehalt 10 % CHF 70', 'Versicherung zahlt CHF 630', 'Sie zahlen selbst CHF 370']);
    expect(el.querySelector('.label')!.textContent).toContain('CHF 1’000');
    expect(range.getAttribute('aria-valuetext')).toBe('Rechnung CHF 1’000, Sie zahlen CHF 370');
  });

  it('shows the Spitalbeitrag as its own block with a note and a days slider', async () => {
    const f = await bar(HOSPITAL);
    const el = f.nativeElement as HTMLElement;
    expect(el.querySelector('.seg.hospital')).not.toBeNull();
    expect(rows(el)).toEqual(['Franchise CHF 300', 'Selbstbehalt 10 % CHF 700', 'Spitalbeitrag 4 × CHF 15 CHF 60',
      'Versicherung zahlt CHF 6’940', 'Sie zahlen selbst CHF 1’060']);
    expect(el.querySelector('.note')!.textContent).toContain('junge Erwachsene bis 25 in Ausbildung');
    const days = el.querySelector<HTMLInputElement>('input.days')!;
    days.value = '10';
    days.dispatchEvent(new Event('input'));
    await f.whenStable();
    expect(rows(el)[2]).toBe('Spitalbeitrag 10 × CHF 15 CHF 150');
    expect(rows(el)[4]).toBe('Sie zahlen selbst CHF 1’150');
  });

  it('exempt: CHF 0 row, no block, no days slider, the reason as note', async () => {
    const f = await bar({ ...HOSPITAL, spitalbeitrag: 0, spital_befreit: 'ausbildung', selbst_bezahlt: 1000, versicherung: 7000 });
    const el = f.nativeElement as HTMLElement;
    expect(el.querySelector('.seg.hospital')).toBeNull();
    expect(el.querySelector('input.days')).toBeNull();
    expect(rows(el)[2]).toBe('Spitalbeitrag (entfällt) CHF 0');
    expect(el.querySelector('.note')!.textContent).toContain('Kein Spitalbeitrag');
  });
});

/** CSS-87 «several bills in a year»: bill 1'000, Franchise 500, 400 Franchise and 100 Selbstbehalt paid before. */
const EARLIER: SplitChart = {
  type: 'split', rechnung: 1000, franchise: 100, selbstbehalt: 90, versicherung: 810, selbst_bezahlt: 190,
  franchise_gewaehlt: 500, franchise_offen: 0, selbstbehalt_offen: 510, max_selbstbehalt: 700, kind: false,
  satz: 0.1, franchise_offen_vorher: 100, selbstbehalt_offen_vorher: 600,
  franchise_bisher: 400, selbstbehalt_bisher: 100, jahr_bisher: 500, jahr_rechnung: 190, max_selbst_bezahlt: 1200, jahr_offen: 510,
};

describe('SplitBar with earlier bills (CSS-87)', () => {
  beforeEach(() => TestBed.configureTestingModule({ imports: [SplitBar] }));

  async function bar(chart: SplitChart) {
    const f = TestBed.createComponent(SplitBar);
    f.componentRef.setInput('chart', chart);
    await f.whenStable();
    return f;
  }

  it('shows the year bar under the bill only when earlier bills were named', async () => {
    const plain = (await bar(SPLIT)).nativeElement as HTMLElement;
    expect(plain.querySelector('css-vb-year-bar')).toBeNull();
    const el = (await bar(EARLIER)).nativeElement as HTMLElement;
    const year = el.querySelector('css-vb-year-bar')!;
    expect(year).not.toBeNull();
    expect(year.textContent).toContain('CHF 500');   // before this bill
    expect(year.textContent).toContain('CHF 190');   // this bill
    expect(year.textContent).toContain('CHF 510');   // still open up to the maximum
    expect(year.textContent).toContain('CHF 1’200'); // annual maximum
  });

  it('follows the bill slider: a bigger bill leaves less open this year', async () => {
    const f = await bar(EARLIER);
    const el = f.nativeElement as HTMLElement;
    const range = el.querySelector<HTMLInputElement>('input.bill')!;
    range.value = '2000';
    range.dispatchEvent(new Event('input'));
    await f.whenStable();
    const year = el.querySelector('css-vb-year-bar')!;
    expect(year.textContent).toContain('CHF 290'); // Franchise 100 + Selbstbehalt 190
    expect(year.textContent).toContain('CHF 410'); // 1'200 - 500 - 290
  });
});

describe('toAnswerReply: chart (CSS-82)', () => {
  it('passes the chart on, null when the answer has none', () => {
    expect(toAnswerReply({ route: 'calculate', answer_text: 'x', chart: SPLIT }).chart).toEqual(SPLIT);
    expect(toAnswerReply({ route: 'clarify', answer_text: 'x' }).chart).toBeNull();
  });
});

describe('Voicebot with a split chart', () => {
  async function replyWith(reply: BotReply) {
    const backend: ChatBackend = { send: async () => reply };
    TestBed.configureTestingModule({
      imports: [Voicebot],
      providers: [
        { provide: CHAT_BACKEND, useValue: backend },
        { provide: CHAT_STORE, useValue: new LocalChatStore(new MemoryStorage()) },
        { provide: CONSENT_STORE, useValue: new LocalConsentStore(new MemoryStorage()) },
      ],
    });
    const f = TestBed.createComponent(Voicebot);
    await f.whenStable();
    const root = (f.nativeElement as HTMLElement).shadowRoot!;
    root.querySelector<HTMLButtonElement>('.accept-btn')!.click();
    await f.whenStable();
    root.querySelector<HTMLButtonElement>('.suggestion')!.click();
    await f.whenStable();
    return root;
  }

  it('shows the bar under a calculated answer', async () => {
    const root = await replyWith({
      text: 'Sie zahlen CHF 350.', route: 'calculate', chart: SPLIT,
      calculation: [{ step: 'Franchise', chf: 300 }, { step: '10 % Selbstbehalt', chf: 50 }, { step: 'Ihr Anteil', chf: 350 }],
    });
    expect(root.querySelector('css-vb-split-bar .seg.franchise')).not.toBeNull();
  });

  it('shows no bar without a chart (clarify, decline, emergency)', async () => {
    const root = await replyWith({ text: 'Wie hoch ist Ihre Franchise?', route: 'clarify', chart: null });
    expect(root.querySelector('css-vb-split-bar')).toBeNull();
  });
});
