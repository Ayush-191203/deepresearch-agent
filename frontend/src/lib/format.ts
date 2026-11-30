export const fmtCost = (usd: number) =>
	usd === 0 ? '$0.00' : usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(3)}`;

export const fmtTokens = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(1)}k` : `${n}`);

export const fmtSeconds = (s: number) =>
	s < 60 ? `${s.toFixed(s < 10 ? 1 : 0)}s` : `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;

export function timeAgo(iso: string): string {
	const s = (Date.now() - Date.parse(iso)) / 1000;
	if (s < 60) return 'just now';
	if (s < 3600) return `${Math.floor(s / 60)}m ago`;
	if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
	return `${Math.floor(s / 86400)}d ago`;
}

export const domainInitial = (domain: string) => (domain.replace(/^www\./, '')[0] ?? '?').toUpperCase();

/** Stable hue per domain for the source avatar. */
export function domainHue(domain: string): number {
	let h = 0;
	for (const ch of domain) h = (h * 31 + ch.charCodeAt(0)) % 360;
	return h;
}
