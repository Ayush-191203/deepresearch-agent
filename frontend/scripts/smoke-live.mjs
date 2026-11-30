// End-to-end smoke test against a deployed site (real LLM + search).
//   node scripts/smoke-live.mjs https://deepresearch-agent-3qiy.onrender.com [outDir]
import { chromium } from '@playwright/test';

const [base, out = '.'] = process.argv.slice(2);
if (!base) throw new Error('usage: smoke-live.mjs <siteUrl> [outDir]');
const t0 = Date.now();
const log = (m) => console.log(`${((Date.now() - t0) / 1000).toFixed(1).padStart(6)}s  ${m}`);
const errors = [];

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
page.on('pageerror', (e) => errors.push(e.message));

// 1. demo works with zero backend dependency
await page.goto(`${base}/run/demo`);
await page.getByRole('button', { name: /approve/i }).click();
await page.getByRole('tab', { name: 'Report' }).waitFor({ timeout: 60_000 });
log(`demo replay OK (${await page.locator('.cite').count()} citations)`);

// 2. real run: home -> wait for server -> ask
await page.goto(base);
const start = page.getByRole('button', { name: /start research/i });
await page.getByLabel('Your research question').fill(
	'What is Reciprocal Rank Fusion and why is it used in hybrid search?'
);
await page.waitForFunction(
	() => {
		const b = [...document.querySelectorAll('button')].find((x) => /start research/i.test(x.textContent ?? ''));
		return b && !b.disabled;
	},
	null,
	{ timeout: 120_000 }
);
log('server ready, starting run');
await start.click();
await page.waitForURL(/\/run\/[a-f0-9]+$/, { timeout: 30_000 });
log(`run page ${page.url()}`);

// 3. plan approval (human-in-the-loop)
const approve = page.getByRole('button', { name: /approve/i });
await approve.waitFor({ timeout: 120_000 });
const n = await page.locator('textarea[id^="sq-"]').count();
log(`plan proposed with ${n} sub-questions`);
await page.screenshot({ path: `${out}/live-plan.png` });
await approve.click();

// 4. live trace -> report
await page.getByText(/Researchers ×/).waitFor({ timeout: 30_000 });
log('research started (live trace streaming)');
await page.waitForTimeout(8000);
await page.screenshot({ path: `${out}/live-trace.png` });
await page.getByRole('tab', { name: 'Report' }).waitFor({ timeout: 300_000 });
const cites = await page.locator('.cite').count();
const stats = await page.locator('dl dd').allTextContents();
log(`report ready: ${cites} citation buttons; stats ${stats.join(' | ')}`);
await page.locator('.cite').first().click();
await page.waitForTimeout(400);
await page.screenshot({ path: `${out}/live-report.png` });

await browser.close();
log(errors.length ? `console errors:\n  ${errors.join('\n  ')}` : 'no console errors');
process.exit(errors.length ? 1 : 0);
