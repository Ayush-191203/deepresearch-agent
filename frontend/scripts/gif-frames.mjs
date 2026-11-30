// Capture a frame sequence of the demo flow for the README GIF.
//   node scripts/gif-frames.mjs <baseUrl> <outDir>
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';

const [base = 'http://localhost:4173', out = './frames'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
	args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
});
const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, colorScheme: 'dark' });
await ctx.addInitScript(() => {
	localStorage.setItem('theme', 'dark');
	localStorage.setItem('force3d', '1');
});
await ctx.route('**/health', (r) => r.fulfill({ json: { status: 'ok', llm_configured: true } }));
await ctx.route('**/api/runs?ids=*', (r) => r.fulfill({ json: [] }));
const page = await ctx.newPage();
let n = 0;
const snap = async (times = 1, gap = 90) => {
	for (let i = 0; i < times; i++) {
		await page.screenshot({ path: `${out}/${String(n++).padStart(4, '0')}.png` });
		if (gap) await page.waitForTimeout(gap);
	}
};
const film = async (ms) => {
	const end = Date.now() + ms;
	while (Date.now() < end) await snap(1, 0);
};

await page.goto(`${base}/`);
await page.waitForLoadState('networkidle');
await page.mouse.move(900, 300);
await page.waitForFunction(() => [...document.querySelectorAll('canvas')].some((c) => c.classList.contains('opacity-100')), null, { timeout: 60000 });
await page.waitForTimeout(1500);
await snap(20);
await page.getByRole('link', { name: /try demo/i }).hover();
await snap(4);
await page.getByRole('link', { name: /try demo/i }).click();
await page.waitForURL('**/run/demo');
await page.getByRole('button', { name: /approve/i }).waitFor();
await page.mouse.move(800, 250);
await page.waitForTimeout(2500);
await snap(16);
await page.getByRole('button', { name: /approve/i }).hover();
await snap(4);
await page.getByRole('button', { name: /approve/i }).click();
await film(9000); // live trace
await page.getByRole('tab', { name: 'Report' }).waitFor({ timeout: 60000 });
await page.waitForTimeout(300);
await snap(14);
const cite = page.locator('.cite').nth(1);
await cite.hover();
await snap(14);
await cite.click();
await snap(18);
await browser.close();
console.log(`${n} frames -> ${out}`);
