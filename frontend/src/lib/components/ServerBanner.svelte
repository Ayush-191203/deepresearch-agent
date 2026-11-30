<script lang="ts">
	import { server } from '#lib/app.svelte.ts';
	import Icon from './Icon.svelte';

	const EXPECTED = 50; // seconds a sleeping Render free instance typically needs
	let now = $state(Date.now());
	$effect(() => {
		if (server.state !== 'waking') return;
		const t = setInterval(() => (now = Date.now()), 250);
		return () => clearInterval(t);
	});
	const elapsed = $derived(server.wakingSince ? (now - server.wakingSince) / 1000 : 0);
	// eased progress that approaches but never hits 100% until the server answers
	const pct = $derived(Math.min(95, 100 * (1 - Math.exp(-elapsed / (EXPECTED / 2)))));
</script>

{#if server.state === 'waking'}
	<div
		class="no-print border-b border-line bg-accent-soft/60 px-4 py-2.5 text-sm text-accent-text"
		role="status"
		aria-live="polite"
	>
		<div class="mx-auto flex max-w-5xl flex-wrap items-center gap-x-4 gap-y-2">
			<span class="relative flex size-2.5">
				<span class="absolute inline-flex size-full animate-ping rounded-full bg-accent opacity-60"></span>
				<span class="relative inline-flex size-2.5 rounded-full bg-accent"></span>
			</span>
			<p class="flex-1">
				<span class="font-medium">Waking up the server</span>
				<span class="text-accent-text/80">
					— free-tier instances sleep when idle; this takes ~{EXPECTED}s once. The recorded demo works right
					away.</span
				>
			</p>
			<div class="flex items-center gap-2">
				<div
					class="h-1.5 w-28 overflow-hidden rounded-full bg-accent/15"
					role="progressbar"
					aria-label="Server wake-up progress"
					aria-valuenow={Math.round(pct)}
					aria-valuemin={0}
					aria-valuemax={100}
				>
					<div class="h-full rounded-full bg-accent transition-[width] duration-300" style="width:{pct}%"></div>
				</div>
				<span class="w-9 text-right font-mono text-xs tabular-nums">{Math.floor(elapsed)}s</span>
			</div>
		</div>
	</div>
{:else if server.state === 'down'}
	<div class="no-print border-b border-line bg-bad-soft px-4 py-2.5 text-sm text-bad" role="alert">
		<div class="mx-auto flex max-w-5xl items-center gap-3">
			<Icon name="alert" />
			<p class="flex-1">The research server is not responding. You can still explore the recorded demo run.</p>
			<button class="btn-ghost !py-1 text-bad" onclick={() => server.ensure()}>Retry</button>
		</div>
	</div>
{/if}
