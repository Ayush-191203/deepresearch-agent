// README screenshots (3D forced on via SwiftShader). node scripts/readme-shots.mjs <baseUrl>
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const base = process.argv[2] ?? 'http://localhost:4173';
const out = resolve(dirname(fileURLToPath(import.meta.url)), '../../docs/screenshots');
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
	args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
});

async function open(theme, w, h) {
	const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: theme, deviceScaleFactor: w < 600 ? 2 : 1 });
	await ctx.addInitScript((t) => {
		localStorage.setItem('theme', t);
		localStorage.setItem('force3d', '1');
	}, theme);
	// README shots show a warm server (no "waking up" toast): stub the health check
	await ctx.route('**/health', (r) => r.fulfill({ json: { status: 'ok', llm_configured: true, version: 'shots' } }));
	await ctx.route('**/api/runs?ids=*', (r) => r.fulfill({ json: [] }));
	const p = await ctx.newPage();
	return { ctx, p };
}
const scene3d = (p) =>
	p.waitForFunction(() => [...document.querySelectorAll('canvas')].some((c) => c.classList.contains('opacity-100')), null, {
		timeout: 60000
	});

for (const [theme, w, h, tag] of [
	['dark', 1440, 900, 'desktop-dark'],
	['light', 1440, 900, 'desktop-light'],
	['dark', 390, 844, 'mobile-dark']
]) {
	const { ctx, p } = await open(theme, w, h);
	await p.goto(`${base}/`);
	await p.waitForLoadState('load');
	await p.mouse.move(w * 0.75, h * 0.35);
	await scene3d(p);
	await p.waitForTimeout(3500);
	await p.screenshot({ path: `${out}/home-${tag}.png` });

	await p.goto(`${base}/run/demo`);
	await p.getByRole('button', { name: /approve/i }).waitFor();
	await p.mouse.move(w * 0.6, h * 0.3);
	await scene3d(p);
	await p.waitForTimeout(1500);
	await p.screenshot({ path: `${out}/plan-${tag}.png` });
	await p.getByRole('button', { name: /approve/i }).click();
	await p.waitForTimeout(3000);
	await p.screenshot({ path: `${out}/trace-${tag}.png` });
	await p.getByRole('tab', { name: 'Report' }).waitFor({ timeout: 60000 });
	await p.waitForTimeout(600);
	const cite = p.locator('.cite').nth(1);
	if (w > 600) await cite.hover();
	else await cite.click();
	await p.waitForTimeout(600);
	await p.screenshot({ path: `${out}/report-${tag}.png` });
	await ctx.close();
	console.log('done', tag);
}
await browser.close();
