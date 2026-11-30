<script lang="ts">
	import { fmtCost, fmtSeconds, fmtTokens } from '#lib/format.ts';
	import type { RunState } from '#lib/run.svelte.ts';
	import Icon, { type IconName } from './Icon.svelte';

	let { run }: { run: RunState } = $props();

	let now = $state(Date.now());
	$effect(() => {
		if (run.status === 'done' || run.status === 'failed' || run.status === 'awaiting_approval') return;
		const t = setInterval(() => (now = Date.now()), 500);
		return () => clearInterval(t);
	});

	const seconds = $derived(run.latency ?? (run.startedAt && !run.isDemo ? Math.max(0, (now - run.startedAt) / 1000) : null));
	const items = $derived<{ icon: IconName; label: string; value: string; title: string }[]>([
		{ icon: 'coins', label: 'Cost', value: fmtCost(run.usage.cost_usd), title: 'LLM cost at list price for this run' },
		{
			icon: 'clock',
			label: 'Time',
			value: seconds != null ? fmtSeconds(seconds) : '—',
			title: 'Research time after plan approval'
		},
		{
			icon: 'cpu',
			label: 'Tokens',
			value: fmtTokens(run.totalTokens),
			title: `${run.usage.prompt_tokens} in / ${run.usage.completion_tokens} out over ${run.usage.llm_calls} LLM calls`
		},
		{ icon: 'globe', label: 'Sources', value: String(run.sourceCount), title: 'Unique pages read (deduplicated)' }
	]);
</script>

<dl class="flex flex-wrap gap-2">
	{#each items as it (it.label)}
		<div class="flex items-center gap-1.5 rounded-md border border-line bg-surface px-2.5 py-1 text-xs" title={it.title}>
			<Icon name={it.icon} size={13} class="text-fg-3" />
			<dt class="sr-only">{it.label}</dt>
			<dd class="font-mono font-medium tabular-nums text-fg">{it.value}</dd>
		</div>
	{/each}
</dl>
