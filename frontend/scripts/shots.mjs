// Visual QA + README assets.
//   node scripts/shots.mjs og                 -> static/og.png (1280x640)
//   node scripts/shots.mjs pages <baseUrl>    -> ../docs/screenshots/*.png (desktop+mobile, light+dark)
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const [mode = 'og', base = 'http://localhost:4173'] = process.argv.slice(2);
const browser = await chromium.launch();

if (mode === 'og') {
	const page = await browser.newPage({ viewport: { width: 1280, height: 640 } });
	await page.goto(pathToFileURL(resolve(here, 'og.html')).href);
	await page.waitForTimeout(400);
	await page.screenshot({ path: resolve(here, '../static/og.png') });
	console.log('static/og.png');
} else {
	const out = resolve(here, '../../docs/screenshots');
	mkdirSync(out, { recursive: true });
	const sizes = { desktop: { width: 1440, height: 900 }, mobile: { width: 375, height: 812 } };
	for (const theme of ['dark', 'light']) {
		for (const [size, viewport] of Object.entries(sizes)) {
			const ctx = await browser.newContext({ viewport, deviceScaleFactor: 2, colorScheme: theme });
			await ctx.addInitScript((t) => (localStorage.setItem('theme', t), localStorage.setItem('force3d', '1')), theme);
			const page = await ctx.newPage();
			await page.goto(`${base}/`);
			await page.waitForTimeout(600);
			await page.screenshot({ path: `${out}/home-${size}-${theme}.png` });

			await page.goto(`${base}/run/demo`);
			await page.getByRole('button', { name: /approve/i }).waitFor();
			await page.screenshot({ path: `${out}/plan-${size}-${theme}.png` });
			await page.getByRole('button', { name: /approve/i }).click();
			await page.waitForTimeout(1800);
			await page.screenshot({ path: `${out}/trace-${size}-${theme}.png`, fullPage: size === 'desktop' });
			await page.getByRole('tab', { name: 'Report' }).waitFor({ timeout: 60000 });
			await page.waitForTimeout(500);
			await page.screenshot({ path: `${out}/report-${size}-${theme}.png` });
			const cite = page.locator('.cite').first();
			await cite.click();
			await page.waitForTimeout(500);
			await page.screenshot({ path: `${out}/citation-${size}-${theme}.png` });
			await page.getByRole('tab', { name: 'Agent trace' }).click().catch(() => {});
			await page.keyboard.press('Escape');
			await page.getByRole('tab', { name: 'Agent trace' }).click();
			await page.waitForTimeout(300);
			await page.screenshot({ path: `${out}/trace-done-${size}-${theme}.png`, fullPage: true });
			await ctx.close();
			console.log('shots', theme, size);
		}
	}
}
await browser.close();
