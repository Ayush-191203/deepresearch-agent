import type { RunDetail, RunSummary, SubQuestion } from './types';

export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '');

export class ApiError extends Error {
	constructor(
		public status: number,
		message: string
	) {
		super(message);
	}
}

async function req<T>(path: string, init?: RequestInit & { timeoutMs?: number }): Promise<T> {
	const ctrl = new AbortController();
	const timer = setTimeout(() => ctrl.abort(), init?.timeoutMs ?? 20000);
	try {
		const r = await fetch(`${API_URL}${path}`, {
			...init,
			signal: ctrl.signal,
			headers: { 'content-type': 'application/json', ...(init?.headers ?? {}) }
		});
		if (!r.ok) {
			let msg = `Request failed (${r.status})`;
			try {
				const body = await r.json();
				if (typeof body.detail === 'string') msg = body.detail;
				else if (Array.isArray(body.detail)) msg = body.detail.map((d: any) => d.msg).join('; ');
			} catch {
				/* not json */
			}
			throw new ApiError(r.status, msg);
		}
		return (await r.json()) as T;
	} catch (e) {
		if (e instanceof ApiError) throw e;
		if ((e as Error).name === 'AbortError') throw new ApiError(0, 'The server took too long to respond.');
		throw new ApiError(0, 'Could not reach the server.');
	} finally {
		clearTimeout(timer);
	}
}

export const api = {
	health: () => req<{ status: string; llm_configured: boolean }>('/health', { timeoutMs: 4000 }),
	createRun: (question: string) =>
		req<RunSummary>('/api/runs', { method: 'POST', body: JSON.stringify({ question }) }),
	getRun: (id: string) => req<RunDetail>(`/api/runs/${encodeURIComponent(id)}`),
	listRuns: (ids: string[]) =>
		ids.length ? req<RunSummary[]>(`/api/runs?ids=${ids.map(encodeURIComponent).join(',')}`) : Promise.resolve([]),
	approvePlan: (id: string, subquestions: SubQuestion[]) =>
		req<RunSummary>(`/api/runs/${encodeURIComponent(id)}/plan`, {
			method: 'POST',
			body: JSON.stringify({ subquestions })
		}),
	eventsUrl: (id: string, after = -1) => `${API_URL}/api/runs/${encodeURIComponent(id)}/events?after=${after}`
};
