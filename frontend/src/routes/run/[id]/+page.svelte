<script lang="ts">
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import { api, ApiError } from '#lib/api.ts';
	import { history, server } from '#lib/app.svelte.ts';
	import Icon from '#lib/components/Icon.svelte';
	import PlanEditor from '#lib/components/PlanEditor.svelte';
	import ReportView from '#lib/components/ReportView.svelte';
	import Stats from '#lib/components/Stats.svelte';
	import Stepper from '#lib/components/Stepper.svelte';
	import MissionControl from '#lib/components/MissionControl.svelte';
	import Timeline from '#lib/components/Timeline.svelte';
	import { connect, replay, RunState } from '#lib/run.svelte.ts';
	import type { RunEvent, SubQuestion } from '#lib/types.ts';

	const id = $derived(page.params.id ?? '');
	const isDemo = $derived(id === 'demo');

	let run = $state<RunState | null>(null);
	let loadError = $state<{ title: string; body: string; retry: boolean } | null>(null);
	let approving = $state(false);
	let actionError = $state<string | null>(null);
	let tab = $state<'report' | 'trace'>('trace');
	let demoCtl: ReturnType<typeof replay> | null = null;
	/** current SSE connection; replaced on approval (a stream replayed from storage may have ended) */
	let disconnect: (() => void) | null = null;

	// (re)load whenever the route id changes
	$effect(() => {
		const rid = id;
		run = null;
		loadError = null;
		actionError = null;
		tab = 'trace';
		let cleanup: (() => void) | undefined;
		let cancelled = false;

		(async () => {
			if (rid === 'demo') {
				try {
					const r = await fetch('/demo/run.json');
					const data: { question: string; events: RunEvent[] } = await r.json();
					if (cancelled) return;
					const rs = new RunState('demo', data.question);
					rs.isDemo = true;
					run = rs;
					demoCtl = replay(rs, data.events);
					cleanup = () => demoCtl?.cancel();
				} catch {
					loadError = { title: 'Could not load the demo', body: 'Please refresh the page.', retry: true };
				}
				return;
			}
			await server.ensure();
			if (cancelled) return;
			try {
				const detail = await api.getRun(rid);
				if (cancelled) return;
				const rs = new RunState(rid, detail.question);
				rs.hydrate(detail);
				run = rs;
				if (detail.status === 'done') tab = 'report';
				if (detail.status !== 'done' && detail.status !== 'failed') {
					disconnect = connect(rs, (msg) => (actionError = msg));
					cleanup = () => {
						disconnect?.();
						disconnect = null;
					};
				}
			} catch (e) {
				if (e instanceof ApiError && e.status === 404) {
					history.remove(rid);
					loadError = {
						title: 'Run not found',
						body: 'Runs live on a free-tier server whose storage resets when it restarts, so older runs can disappear. Start a new one or open the recorded demo.',
						retry: false
					};
				} else {
					loadError = {
						title: 'Could not load this run',
						body: e instanceof Error ? e.message : 'Unknown error',
						retry: true
					};
				}
			}
		})();
		return () => {
			cancelled = true;
			cleanup?.();
		};
	});

	// keep local history + tab in sync with the run
	$effect(() => {
		if (!run || run.isDemo) return;
		const entry = {
			id: run.id,
			question: run.question,
			status: run.status,
			cost_usd: run.usage.cost_usd,
			latency_s: run.latency
		};
		// upsert reads + writes history.items; untracked so this effect only depends on the run
		untrack(() => history.upsert(entry));
	});
	$effect(() => {
		if (run?.report && run.status === 'done') tab = 'report';
	});

	async function approve(plan: SubQuestion[]) {
		if (!run) return;
		actionError = null;
		if (run.isDemo) {
			demoCtl?.resume();
			return;
		}
		approving = true;
		try {
			await api.approvePlan(run.id, plan);
			// resume streaming from the last event we have (no duplicates: the reducer skips seen seqs)
			disconnect?.();
			disconnect = connect(run, (msg) => (actionError = msg));
		} catch (e) {
			actionError = e instanceof Error ? e.message : 'Could not start research';
		} finally {
			approving = false;
		}
	}
</script>

<svelte:head>
	<title>{run?.question ? `${run.question.slice(0, 60)} — DeepResearch` : 'Research run — DeepResearch'}</title>
</svelte:head>

<div class="mx-auto max-w-7xl px-4 py-6 sm:px-8 sm:py-8">
	{#if loadError}
		<div class="mx-auto mt-16 max-w-md text-center" role="alert">
			<div class="mx-auto mb-4 flex size-11 items-center justify-center rounded-full bg-surface-2 text-fg-3">
				<Icon name="file" size={20} />
			</div>
			<h1 class="text-lg font-semibold">{loadError.title}</h1>
			<p class="mt-2 text-sm text-fg-2">{loadError.body}</p>
			<div class="mt-6 flex justify-center gap-2">
				{#if loadError.retry}<button class="btn-secondary" onclick={() => location.reload()}><Icon name="refresh" size={14} /> Retry</button>{/if}
				<a href="/run/demo" class="btn-secondary"><Icon name="play" size={14} /> Open demo</a>
				<a href="/" class="btn-primary"><Icon name="plus" size={14} /> New research</a>
			</div>
		</div>
	{:else if !run}
		<!-- loading skeleton -->
		<div aria-busy="true" aria-label="Loading run">
			<div class="skeleton mb-3 h-4 w-24"></div>
			<div class="skeleton mb-2 h-7 w-3/4"></div>
			<div class="skeleton mb-8 h-7 w-1/2"></div>
			<div class="grid gap-3 sm:grid-cols-2">
				{#each [0, 1, 2, 3] as i (i)}<div class="skeleton h-32"></div>{/each}
			</div>
			{#if server.state === 'waking'}
				<p class="mt-6 text-center text-sm text-fg-3">Waiting for the server to wake up…</p>
			{/if}
		</div>
	{:else}
		<header class="mb-5">
			<div class="mb-3 flex flex-wrap items-center gap-2">
				{#if run.isDemo}
					<span class="chip !border-accent/25 !bg-accent-soft !text-accent-text"><Icon name="play" size={11} /> Recorded demo · real run, replayed 5× faster</span>
				{/if}
				{#if run.status === 'failed'}<span class="chip !border-bad/30 !bg-bad-soft !text-bad">Failed</span>{/if}
			</div>
			<h1 class="max-w-4xl text-2xl leading-tight font-semibold tracking-tight text-balance sm:text-[1.85rem]">{run.question}</h1>
		</header>

		<div class="no-print mb-6">
			{#if run.report && tab === 'report'}
				<div class="glass flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-2.5">
					<Stepper {run} />
					<Stats {run} />
				</div>
			{:else}
				<MissionControl {run} />
			{/if}
		</div>

		{#if actionError}
			<p class="mb-4 flex items-start gap-2 rounded-md border border-bad/30 bg-bad-soft px-3 py-2 text-sm text-bad" role="alert">
				<Icon name="alert" class="mt-0.5" />{actionError}
			</p>
		{/if}

		{#if run.status === 'failed'}
			<div class="mb-6 rounded-lg border border-bad/30 bg-bad-soft p-4 text-sm text-bad" role="alert">
				<p class="font-medium">This run stopped: {run.error ?? 'unknown error'}</p>
				<p class="mt-1 text-bad/80">The trace below shows how far it got. You can start a new run with the same question.</p>
			</div>
		{/if}

		{#if run.status === 'planning'}
			<div class="card animate-rise p-5" aria-busy="true">
				<p class="mb-4 flex items-center gap-2 text-sm text-fg-2">
					<span class="size-3.5 animate-spin rounded-full border-2 border-accent/30 border-t-accent"></span>
					The planner is breaking your question into sub-questions…
				</p>
				<div class="space-y-3">
					{#each [0, 1, 2, 3] as i (i)}<div class="skeleton h-5" style="width:{85 - i * 12}%"></div>{/each}
				</div>
			</div>
		{:else if run.status === 'awaiting_approval'}
			<PlanEditor plan={run.plan} busy={approving} demo={run.isDemo} onapprove={approve} />
		{:else}
			{#if run.report}
				<div class="no-print mb-5 inline-flex rounded-xl border border-line bg-surface-2 p-1" role="tablist" aria-label="Run views">
					{#each [['report', 'Report'], ['trace', 'Agent trace']] as [k, label] (k)}
						<button
							role="tab"
							aria-selected={tab === k}
							class="rounded-lg px-4 py-1.5 text-sm font-medium transition-all {tab === k
								? 'bg-surface-solid text-fg shadow-md'
								: 'text-fg-3 hover:text-fg'}"
							onclick={() => (tab = k as 'report' | 'trace')}>{label}</button
						>
					{/each}
				</div>
			{/if}
			{#if run.report && tab === 'report'}
				<ReportView report={run.report} question={run.question} />
			{:else}
				<div class="max-w-4xl"><Timeline {run} /></div>
			{/if}
		{/if}
	{/if}
</div>
