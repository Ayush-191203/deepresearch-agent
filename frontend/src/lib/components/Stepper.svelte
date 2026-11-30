<script lang="ts">
	import type { RunState } from '#lib/run.svelte.ts';
	import Icon from './Icon.svelte';

	let { run }: { run: RunState } = $props();

	const steps = ['Plan', 'Review', 'Research', 'Verify', 'Write'] as const;
	const current = $derived.by(() => {
		if (run.status === 'done') return 5;
		if (run.status === 'planning') return 0;
		if (run.status === 'awaiting_approval') return 1;
		if (run.writer !== 'idle') return 4;
		if (run.critic.some((c) => c.status === 'running')) return 3;
		return 2;
	});
	const failed = $derived(run.status === 'failed');
</script>

<ol class="flex items-center gap-1 text-xs sm:gap-2" aria-label="Run progress">
	{#each steps as s, i (s)}
		{@const done = i < current}
		{@const active = i === current && !failed}
		<li class="flex items-center gap-1 sm:gap-2" aria-current={active ? 'step' : undefined}>
			<span
				class="flex items-center gap-1.5 rounded-full px-2 py-1 font-medium transition-colors
				{active ? 'bg-accent-soft text-accent-text' : done ? 'text-fg-2' : 'text-fg-3'}"
			>
				{#if done}
					<Icon name="check" size={12} stroke={2.5} class="text-ok" />
				{:else if active}
					<span class="size-1.5 animate-pulse rounded-full bg-accent"></span>
				{:else}
					<span class="size-1.5 rounded-full bg-line-strong"></span>
				{/if}
				<span class={active ? '' : 'hidden sm:inline'}>{s}</span>
			</span>
			{#if i < steps.length - 1}<span class="h-px w-2 bg-line sm:w-4" aria-hidden="true"></span>{/if}
		</li>
	{/each}
</ol>
