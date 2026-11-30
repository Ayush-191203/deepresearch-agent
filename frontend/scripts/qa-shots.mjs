// Visual QA with WebGL enabled (SwiftShader) — node scripts/qa-shots.mjs <baseUrl> <outDir> [which]
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';

const [base = 'http://localhost:4173', out = './qa', which = 'all'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
	args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
});
const errors = [];
const configs = [
	['dark', 1440, 900, 'd'],
	['light', 1440, 900, 'l'],
	['dark', 390, 844, 'm'],
	['light', 390, 844, 'ml']
];
for (const [theme, w, h, tag] of configs) {
	const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: theme });
	await ctx.addInitScript((t) => (localStorage.setItem('theme', t), localStorage.setItem('force3d', '1')), theme);
	const p = await ctx.newPage();
	p.on('pageerror', (e) => errors.push(e.message));
	await p.goto(`${base}/`);
	await p.waitForLoadState('load');
	await p.mouse.move(w * 0.7, h * 0.4);
	await p.waitForTimeout(4000);
	await p.screenshot({ path: `${out}/home-${tag}.png` });
	if (which === 'home') {
		await ctx.close();
		continue;
	}
	await p.screenshot({ path: `${out}/home-full-${tag}.png`, fullPage: true });
	await p.goto(`${base}/run/demo`);
	await p.getByRole('button', { name: /approve/i }).waitFor();
	await p.mouse.move(w * 0.6, h * 0.3);
	await p.waitForTimeout(3000);
	await p.screenshot({ path: `${out}/plan-${tag}.png` });
	await p.getByRole('button', { name: /approve/i }).click();
	await p.waitForTimeout(3200);
	await p.screenshot({ path: `${out}/trace-${tag}.png` });
	await p.getByRole('tab', { name: 'Report' }).waitFor({ timeout: 60000 });
	await p.waitForTimeout(800);
	await p.screenshot({ path: `${out}/report-${tag}.png` });
	await p.getByRole('tab', { name: 'Agent trace' }).click();
	await p.waitForTimeout(2500);
	await p.screenshot({ path: `${out}/trace-done-${tag}.png`, fullPage: true });
	await ctx.close();
}
console.log(errors.length ? errors.slice(0, 5) : 'no page errors');
await browser.close();
