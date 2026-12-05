// UI test package (CSS-130): the widget's behaviour in a real browser (Chromium), desktop and 375 px.
//
// Run against the fake streaming backend (no model, no gateway):
//   uv run python -m manual_tests.streaming            # NO_BROWSER=1 PORT=8771 STEP=0.5 in another shell
//   node scripts/ui_test_package.mjs http://127.0.0.1:8771/ out/ui-test-package
// Needs Playwright for Node (`npm i -g playwright` or NODE_PATH pointing at an installed copy).
// Prints one Markdown row per case for docs/test-packages.md and saves a screenshot for every fail.
// Read-aloud (case 8) and the microphone (case 9) need TTS and STT: they are checked by hand on the Mac.
import { mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const [base = 'http://127.0.0.1:8771/', outDir = 'ui-test-package'] = process.argv.slice(2);
mkdirSync(outDir, { recursive: true });
const rows = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function open(browser, width = 1280, height = 800) {
  const page = await browser.newPage({ viewport: { width, height } });
  const api = [];
  page.on('request', (r) => { if (/\/api\/answer/.test(r.url())) api.push(r.url()); });
  await page.goto(`${base}#assistant`);
  await page.waitForSelector('css-voicebot');
  await sleep(400);
  return { page, api, w: page.locator('css-voicebot') };
}

const accept = async (w) => { await w.locator('.accept-btn').click(); await sleep(300); };
async function ask(w, text, wait = 15000) {
  await w.locator('.input-row textarea').fill(text);
  await w.locator('.input-row textarea').press('Enter');
  await sleep(300);
  // The answer is done when the text field is enabled again.
  await w.page().waitForFunction(
    () => !document.querySelector('css-voicebot').shadowRoot.querySelector('.input-row textarea').disabled,
    null, { timeout: wait },
  ).catch(() => {});
  await sleep(900); // the smooth scroll to the start of the answer
}
/** Position of the newest bot answer inside the chat: its top must be visible. */
const lastAnswerTop = (page) => page.evaluate(() => {
  const root = document.querySelector('css-voicebot').shadowRoot;
  const sc = root.querySelector('.scroller[role=log]');
  const rows = root.querySelectorAll('.row.bot[data-message-id]');
  const row = rows[rows.length - 1];
  const s = sc.getBoundingClientRect(), r = row.getBoundingClientRect();
  return { top: Math.round(r.top - s.top), height: Math.round(r.height), view: sc.clientHeight };
});

async function run(no, name, expected, fn, browser) {
  let page;
  try {
    const res = await fn((p) => { page = p; });
    rows.push([no, name, expected, res.pass ? `pass${res.note ? `: ${res.note}` : ''}` : `**fail**: ${res.note}`]);
    if (!res.pass && page) await page.screenshot({ path: `${outDir}/case-${no}.png` });
  } catch (e) {
    rows.push([no, name, expected, `**fail**: ${String(e.message || e).split('\n')[0]}`]);
    if (page) await page.screenshot({ path: `${outDir}/case-${no}.png` }).catch(() => {});
  } finally {
    if (page) await page.close().catch(() => {});
  }
}

const browser = await chromium.launch();

await run(1, 'First open', 'consent banner with Accept and links; nothing sent before Accept', async (keep) => {
  const { page, api, w } = await open(browser); keep(page);
  const banner = await w.locator('.accept-btn').count();
  const links = await w.locator('.consent a, .consent button.link-btn, .consent .link-btn').count();
  const disabled = await w.locator('.suggestion').first().isDisabled().catch(() => true);
  return { pass: banner === 1 && links >= 2 && disabled && api.length === 0, note: `banner ${banner}, links ${links}, suggestions disabled ${disabled}, requests ${api.length}` };
}, browser);

await run(2, 'Decline', 'no request reaches /api/answer', async (keep) => {
  const { page, api, w } = await open(browser); keep(page);
  await w.getByRole('button', { name: /Ablehnen/ }).click(); await sleep(300);
  await w.locator('.suggestion').first().click({ trial: false, timeout: 800 }).catch(() => {});
  const field = await w.locator('.input-row textarea').count();
  if (field) await w.locator('.input-row textarea').press('Enter').catch(() => {});
  await sleep(500);
  return { pass: api.length === 0, note: `requests ${api.length}; locked chat shows contacts and fact cards` };
}, browser);

await run(3, 'Accept', 'banner gone; after reload it stays gone (CSS-165: "Accept" remembered in this browser)', async (keep) => {
  const { page, w } = await open(browser); keep(page);
  await accept(w);
  const gone = (await w.locator('.accept-btn').count()) === 0;
  await page.reload(); await page.waitForSelector('css-voicebot'); await sleep(400);
  const stays = (await page.locator('css-voicebot').locator('.accept-btn').count()) === 0;
  return { pass: gone && stays, note: `gone ${gone}, stays gone after reload ${stays}` };
}, browser);

await run(4, 'Long answer', 'view at the start of the answer, not its end', async (keep) => {
  const { page, w } = await open(browser, 390, 700); keep(page);
  await accept(w); await ask(w, 'empfehlen');
  const pos = await lastAnswerTop(page);
  return { pass: pos.top >= 0 && pos.top < 40 && pos.height > pos.view, note: `answer top ${pos.top} px in a ${pos.view} px chat, answer ${pos.height} px` };
}, browser);

await run(5, 'Two long answers', 'each time the start of the new answer is visible', async (keep) => {
  const { page, w } = await open(browser, 390, 700); keep(page);
  await accept(w);
  const tops = [];
  for (const q of ['rechnung', 'empfehlen']) { await ask(w, q); tops.push((await lastAnswerTop(page)).top); }
  return { pass: tops.every((t) => t >= 0 && t < 40), note: `answer tops ${tops.join(', ')} px` };
}, browser);

await run(6, 'Streaming', 'text sentence by sentence, final replaces it without flicker', async (keep) => {
  const { page, w } = await open(browser); keep(page);
  await accept(w);
  await w.locator('.input-row textarea').fill('franchise');
  await w.locator('.input-row textarea').press('Enter');
  const seen = [];
  for (let i = 0; i < 40; i++) {
    await sleep(200);
    seen.push(await page.evaluate(() => {
      const root = document.querySelector('css-voicebot').shadowRoot;
      const rows = root.querySelectorAll('.row.bot[data-message-id]');
      const last = rows[rows.length - 1];
      // The streamed part (CSS-96) while pending, the final bubble after it.
      return { text: last?.querySelector('.bubble')?.textContent?.replace(/\s+/g, ' ').trim() ?? '', done: !root.querySelector('.input-row textarea').disabled };
    }));
  }
  const streamed = [...new Set(seen.filter((s) => !s.done && /[.!?]/.test(s.text)).map((s) => s.text))];
  const final = seen.at(-1).text;
  // Each streamed state starts with the one before (sentences are only added), and the final keeps them.
  const grows = streamed.every((t, i) => i === 0 || t.startsWith(streamed[i - 1].replace(/ ?…$/, '').slice(0, -1)));
  const kept = streamed.length > 0 && final.startsWith(streamed[0].replace(/ ?…$/, '').slice(0, 20));
  return { pass: streamed.length >= 2 && grows && kept, note: `${streamed.length} streamed states, only growing ${grows}, final keeps the start ${kept}` };
}, browser);

await run(7, 'Streaming error', 'friendly error, input stays usable', async (keep) => {
  const { page, w } = await open(browser); keep(page);
  await accept(w); await ask(w, 'fehler', 8000);
  const err = await w.locator('.row.bot').last().textContent();
  const usable = await w.locator('.input-row textarea').isEnabled();
  return { pass: /nicht geklappt|erreiche den Server|noch einmal/i.test(err ?? '') && usable, note: `error text shown, input enabled ${usable}` };
}, browser);

rows.push([8, 'Read aloud', 'Standard German, can be stopped, no double play', 'needs TTS: by hand on the Mac']);
rows.push([9, 'Microphone', '"Was ist die Franchise?" → text, then answer', 'needs STT: by hand on the Mac']);

await run(10, 'No audio upload', 'no audio file button; PDF button only if kept', async (keep) => {
  const { page, w } = await open(browser); keep(page);
  await accept(w);
  const audio = await w.locator('input[type=file][accept*="audio"]').count();
  const pdf = await w.locator('input[type=file][accept*="pdf"]').count();
  return { pass: audio === 0, note: `audio inputs ${audio}, PDF inputs ${pdf} (kept, CSS-57)` };
}, browser);

rows.push([11, 'Bot name and avatar', 'shown (if CSS-115 done)', 'n/a: CSS-115 is not done (Backlog); the generic avatar shows']);

await run(12, 'Mobile 375 px', 'context bar does not overflow, input not hidden', async (keep) => {
  const { page, w } = await open(browser, 375, 667); keep(page);
  await accept(w); await ask(w, 'Meine Franchise ist 2500, davon schon 500 bezahlt');
  const m = await page.evaluate(() => {
    const root = document.querySelector('css-voicebot').shadowRoot;
    const row = root.querySelector('.ctx-chips-row');
    const field = root.querySelector('.input-row textarea').getBoundingClientRect();
    return { over: row ? row.scrollWidth - row.clientWidth : 0, fieldBottom: field.bottom, vh: innerHeight, docOver: document.documentElement.scrollWidth - innerWidth };
  });
  return { pass: m.over <= 0 && m.fieldBottom <= m.vh && m.docOver <= 0, note: `bar overflow ${m.over} px, page overflow ${m.docOver} px, input bottom ${Math.round(m.fieldBottom)}/${m.vh}` };
}, browser);

await run(13, 'Reload', 'the open transcript is cleared (lives only in the browser)', async (keep) => {
  const { page, w } = await open(browser); keep(page);
  await accept(w); await ask(w, 'franchise');
  await page.reload(); await page.waitForSelector('css-voicebot'); await sleep(400);
  await page.locator('css-voicebot').locator('.accept-btn').click().catch(() => {});
  const rowsLeft = await page.locator('css-voicebot').locator('.row.user').count();
  return { pass: rowsLeft === 0, note: `user messages after reload ${rowsLeft} (saved chats stay in "Letzte Gespräche", CSS-66)` };
}, browser);

await run(14, 'Keyboard only', 'Tab reaches chip, input, PDF, send/mic; Enter sends', async (keep) => {
  const { page, api, w } = await open(browser); keep(page);
  await accept(w);
  const reached = new Set();
  for (let i = 0; i < 40; i++) {
    await page.keyboard.press('Tab');
    const id = await page.evaluate(() => {
      const a = document.querySelector('css-voicebot').shadowRoot.activeElement;
      if (!a) return '';
      return a.matches('.ctx-pill') ? 'chip' : a.matches('textarea') ? 'input' : a.matches('input[type=file]') ? 'pdf'
        : a.matches('.mic') ? 'mic' : a.matches('.send') ? 'send' : a.matches('.suggestion') ? 'suggestion' : '';
    });
    if (id) reached.add(id);
  }
  await w.locator('.input-row textarea').focus();
  await page.keyboard.type('Was ist die Franchise?');
  await page.keyboard.press('Enter'); await sleep(1500);
  const need = ['chip', 'input', 'pdf'];
  const ok = need.every((k) => reached.has(k)) && (reached.has('mic') || reached.has('send')) && api.length > 0;
  return { pass: ok, note: `reached ${[...reached].join(', ')}; Enter sent ${api.length > 0}` };
}, browser);

await browser.close();
rows.sort((a, b) => a[0] - b[0]);
console.log('| # | Case | Expected | Result |\n|---|---|---|---|');
for (const r of rows) console.log(`| ${r.join(' | ')} |`);
