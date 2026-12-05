import { TestBed } from '@angular/core/testing';

import { toAnswerReply } from './answer-backend';
import { SplitBar, splitSegments } from './chart-split';
import { BotReply, CHAT_BACKEND, ChatBackend, SplitChart } from './chat-backend';
import { CHAT_STORE, LocalChatStore } from './chat-store';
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
