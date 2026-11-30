/**
 * Client-side run state. A single reducer (`apply`) turns the server's event stream into UI
 * state, so live runs, reloaded runs and the recorded demo all render through the same path.
 */
import { api } from './api';
import type {
	CriticLoop,
	Evidence,
	NodeStatus,
	Report,
	RunDetail,
	RunEvent,
	RunStatus,
	Source,
	SubQuestion,
	Usage,
	Worker,
	WorkerRound
} from './types';

const emptyUsage = (): Usage => ({ prompt_tokens: 0, completion_tokens: 0, llm_calls: 0, cost_usd: 0 });

export class RunState {
	id = $state('');
	question = $state('');
	status = $state<RunStatus>('planning');
	plan = $state<SubQuestion[]>([]);
	sources = $state<Record<string, Source>>({});
	evidence = $state<Record<string, Evidence>>({});
	workers = $state<Record<string, Worker>>({});
	planner = $state<NodeStatus>('idle');
	critic = $state<CriticLoop[]>([]);
	writer = $state<NodeStatus>('idle');
	draft = $state('');
	report = $state<Report | null>(null);
	usage = $state<Usage>(emptyUsage());
	notes = $state<string[]>([]);
	guarded = $state(0);
	error = $state<string | null>(null);
	latency = $state<number | null>(null);
	startedAt = $state<number | null>(null);
	lastSeq = -1;
	isDemo = $state(false);
	/** true once events arrive over SSE: then time with the browser clock (server clock may be skewed) */
	live = false;

	totalTokens = $derived(this.usage.prompt_tokens + this.usage.completion_tokens);
	sourceCount = $derived(Object.keys(this.sources).length);
	evidenceList = $derived(Object.values(this.evidence));
	verdictCounts = $derived.by(() => {
		const c = { supported: 0, partial: 0, unsupported: 0, pending: 0 };
		for (const e of this.evidenceList) c[e.verdict]++;
		return c;
	});

	constructor(id: string, question = '') {
		this.id = id;
		this.question = question;
	}

	private round(node: string | null): WorkerRound | undefined {
		const sqId = node?.split(':')[1];
		const w = sqId ? this.workers[sqId] : undefined;
		return w?.rounds[w.rounds.length - 1];
	}

	apply(e: RunEvent) {
		if (e.seq <= this.lastSeq) return;
		this.lastSeq = e.seq;
		const d = e.data;
		switch (e.type) {
			case 'run_status':
				this.status = d.status;
				if (d.question) this.question = d.question;
				if (d.status === 'planning') {
					this.planner = 'running';
					this.startedAt ??= this.live ? Date.now() : Date.parse(e.ts);
				}
				if (d.status === 'researching') this.startedAt = this.live ? Date.now() : Date.parse(e.ts);
				if (d.latency_s != null) this.latency = d.latency_s;
				if (d.error) this.error = d.error;
				break;
			case 'plan':
				this.plan = d.subquestions;
				this.planner = 'done';
				break;
			case 'plan_approved':
				this.plan = d.subquestions;
				break;
			case 'node_start':
				if (e.node === 'planner') this.planner = 'running';
				else if (e.node === 'critic') this.critic.push({ loop: (d.loop ?? 0) + 1, status: 'running' });
				else if (e.node === 'writer') this.writer = 'running';
				else if (e.node?.startsWith('researcher:')) {
					const sq: SubQuestion = d.subquestion;
					this.workers[sq.id] ??= { sq, rounds: [] };
					this.workers[sq.id].rounds.push({
						round: d.round ?? 0,
						query: d.query,
						status: 'running',
						toolCalls: [],
						sourceIds: [],
						evidenceIds: []
					});
				}
				break;
			case 'node_end':
				if (e.node === 'planner') this.planner = 'done';
				else if (e.node === 'writer') this.writer = 'done';
				else if (e.node === 'critic') {
					const c = this.critic[this.critic.length - 1];
					if (c) Object.assign(c, { status: 'done', ...d });
				} else {
					const r = this.round(e.node);
					if (r) {
						r.status = 'done';
						r.seconds = d.seconds;
					}
				}
				break;
			case 'tool_call': {
				const r = this.round(e.node);
				r?.toolCalls.push(d as any);
				break;
			}
			case 'source': {
				const s: Source = d.source;
				this.sources[s.id] = s;
				const r = this.round(e.node);
				if (r && !r.sourceIds.includes(s.id)) r.sourceIds.push(s.id);
				break;
			}
			case 'evidence': {
				const ev: Evidence = d.evidence;
				this.evidence[ev.id] = ev;
				this.round(e.node)?.evidenceIds.push(ev.id);
				break;
			}
			case 'verdict': {
				const ev = this.evidence[d.evidence_id];
				if (ev) {
					ev.verdict = d.verdict;
					ev.verdict_reason = d.verdict_reason ?? d.reason ?? '';
				}
				break;
			}
			case 'usage':
				this.usage = {
					prompt_tokens: this.usage.prompt_tokens + (d.prompt_tokens ?? 0),
					completion_tokens: this.usage.completion_tokens + (d.completion_tokens ?? 0),
					llm_calls: this.usage.llm_calls + (d.llm_calls ?? 0),
					cost_usd: this.usage.cost_usd + (d.cost_usd ?? 0)
				};
				break;
			case 'token':
				this.draft += d.text;
				break;
			case 'report':
				this.report = d.report;
				this.writer = 'done';
				break;
			case 'guard':
				this.guarded += d.neutralised_spans ?? 0;
				break;
			case 'note':
				this.notes.push(d.message);
				break;
			case 'error': {
				const r = this.round(e.node);
				if (r) {
					r.status = 'error';
					r.error = d.message;
				}
				break;
			}
		}
	}

	/** Hydrate from a stored run (events are replayed; report/evidence from the snapshot win). */
	hydrate(detail: RunDetail) {
		this.question = detail.question;
		for (const e of detail.events) this.apply(e);
		this.status = detail.status;
		this.plan = detail.plan.length ? detail.plan : this.plan;
		this.sources = { ...this.sources, ...detail.sources };
		for (const ev of detail.evidence) this.evidence[ev.id] = ev;
		if (detail.report) this.report = detail.report;
		this.usage = detail.usage;
		this.latency = detail.latency_s;
		this.error = detail.error;
		if (detail.status === 'done') {
			this.planner = 'done';
			this.writer = 'done';
		}
	}
}

/** Live connection: hydrate via REST, then follow the SSE stream from the last seen event. */
export function connect(run: RunState, onError: (msg: string) => void): () => void {
	let es: EventSource | null = null;
	let closed = false;
	let retries = 0;

	run.live = true;
	const open = () => {
		if (closed) return;
		es = new EventSource(api.eventsUrl(run.id, run.lastSeq));
		es.onmessage = (m) => {
			retries = 0;
			run.apply(JSON.parse(m.data));
		};
		es.addEventListener('end', () => {
			es?.close();
			if (run.status === 'awaiting_approval') return; // resumes after approval
		});
		es.onerror = () => {
			es?.close();
			if (closed || run.status === 'done' || run.status === 'failed') return;
			if (++retries > 6) {
				onError('Lost connection to the server. Refresh to try again.');
				return;
			}
			setTimeout(open, Math.min(1000 * 2 ** retries, 10000));
		};
	};
	open();
	return () => {
		closed = true;
		es?.close();
	};
}

/**
 * Replay a recorded run with compressed timing (demo mode, no server needed).
 * Pauses after the plan is proposed so the visitor can approve it, like a live run.
 */
export function replay(run: RunState, events: RunEvent[], speed = 5) {
	let i = 0;
	let timer: ReturnType<typeof setTimeout>;
	let cancelled = false;
	let paused = false;
	const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
	const step = () => {
		if (cancelled || paused) return;
		let n = 0;
		do {
			const e = events[i++];
			run.apply(e);
			n++;
			if (e.type === 'run_status' && e.data.status === 'awaiting_approval') {
				paused = true;
				return;
			}
		} while (i < events.length && (reduce || (events[i].type === 'token' && n < 8)));
		if (i >= events.length) return;
		const dt = Date.parse(events[i].ts) - Date.parse(events[i - 1].ts);
		timer = setTimeout(step, reduce ? 0 : Math.min(Math.max(dt / speed, 6), 450));
	};
	step();
	return {
		resume() {
			if (!paused) return;
			paused = false;
			step();
		},
		cancel() {
			cancelled = true;
			clearTimeout(timer);
		}
	};
}
