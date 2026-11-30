<script lang="ts">
	import type { RunState } from '#lib/run.svelte.ts';
	import type { NodeStatus } from '#lib/three/agentGraph.ts';
	import AgentScene from './AgentScene.svelte';
	import Stats from './Stats.svelte';
	import Stepper from './Stepper.svelte';

	let { run }: { run: RunState } = $props();

	const nR = $derived(Math.max(3, Math.min(6, run.plan.length || 3)));

	const states = $derived.by(() => {
		const s: Record<string, NodeStatus> = { question: 'done' };
		const pre = run.status === 'planning' || run.status === 'awaiting_approval';
		s.planner = run.status === 'planning' ? 'running' : 'done';
		run.plan.slice(0, 6).forEach((sq, i) => {
			const w = run.workers[sq.id];
			const last = w?.rounds[w.rounds.length - 1];
			s[`r${i}`] = pre || !last ? 'idle' : last.status;
		});
		const c = run.critic;
		s.critic = !c.length ? 'idle' : c.some((x) => x.status === 'running') ? 'running' : 'done';
		s.writer = run.status === 'done' ? 'done' : run.writer;
		if (run.status === 'failed') {
			for (const k of Object.keys(s)) if (s[k] === 'running') s[k] = 'error';
		}
		return s;
	});

	const labels = $derived([
		{ id: 'planner', text: 'Planner' },
		...run.plan.slice(0, 6).map((sq, i) => ({ id: `r${i}`, text: sq.id })),
		{ id: 'critic', text: 'Critic', sub: run.critic.length ? `loop ${run.critic.length}` : undefined },
		{ id: 'writer', text: 'Writer' }
	]);

	const statusLine = $derived.by(() => {
		const running = Object.values(run.workers).filter((w) => w.rounds.at(-1)?.status === 'running').length;
		switch (run.status) {
			case 'planning':
				return 'Planner is breaking your question into sub-questions';
			case 'awaiting_approval':
				return 'Paused — waiting for you to approve the plan';
			case 'writing':
				return 'Writer is composing the report from verified claims';
			case 'done':
				return `Complete · ${run.sourceCount} sources read · ${run.verdictCounts.supported} claims verified`;
			case 'failed':
				return 'Run stopped';
			default:
				if (states.critic === 'running') return 'Critic is checking every claim against its quote';
				return running ? `${running} researcher${running > 1 ? 's' : ''} searching and reading in parallel` : 'Researching…';
		}
	});
	const live = $derived(run.status !== 'done' && run.status !== 'failed' && run.status !== 'awaiting_approval');
</script>

<section class="edge glass overflow-hidden rounded-2xl" aria-label="Agent activity">
	<div class="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
		<p class="flex items-center gap-2.5 text-sm font-medium" aria-live="polite">
			<span class="relative flex size-2.5">
				{#if live}<span class="absolute inline-flex size-full animate-ping rounded-full bg-accent opacity-60"></span>{/if}
				<span
					class="relative inline-flex size-2.5 rounded-full {run.status === 'done'
						? 'bg-ok'
						: run.status === 'failed'
							? 'bg-bad'
							: run.status === 'awaiting_approval'
								? 'bg-warn'
								: 'bg-accent'}"
				></span>
			</span>
			{statusLine}
		</p>
		<Stats {run} />
	</div>
	<div class="relative h-[210px] sm:h-[270px]">
		<div class="dot-grid absolute inset-0 opacity-70 [mask-image:radial-gradient(ellipse_at_center,#000_25%,transparent_75%)]"></div>
		<AgentScene mode="live" {states} researchers={nR} {labels} ariaLabel="Live 3D view of which agents are working" />
	</div>
	<div class="border-t border-line px-4 py-2.5 sm:px-5">
		<Stepper {run} />
	</div>
</section>
