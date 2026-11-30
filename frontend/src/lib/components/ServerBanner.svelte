<script lang="ts">
	import { page } from '$app/state';
	import { server } from '#lib/app.svelte.ts';
	import Icon from './Icon.svelte';

	const EXPECTED = 50; // seconds a sleeping Render free instance typically needs
	let now = $state(Date.now());
	$effect(() => {
		if (server.state !== 'waking') return;
		const t = setInterval(() => (now = Date.now()), 1000);
		return () => clearInterval(t);
	});
	const elapsed = $derived(server.wakingSince ? (now - server.wakingSince) / 1000 : 0);
	// eased progress that approaches but never hits 100% until the server answers
	let dismissed = $state(false);
	// the recorded demo never needs the server, so don't nag there
	const show = $derived(!dismissed && page.url.pathname !== '/run/demo');
	const pct = $derived(Math.min(95, 100 * (1 - Math.exp(-elapsed / (EXPECTED / 2)))));
</script>

<!-- Floating toast (fixed): never shifts layout; top on mobile so it can't cover actions. -->
{#if show && server.state === 'waking'}
	<div class="no-print fixed inset-x-3 top-16 z-40 flex justify-center sm:top-auto sm:right-5 sm:bottom-5 sm:left-auto" role="status" aria-live="polite">
		<div class="flex w-full max-w-sm animate-rise items-center gap-3 rounded-2xl border border-line bg-surface-solid px-4 py-3 shadow-lg">
			<span class="flex size-9 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent-text ring-1 ring-accent/30">
				<Icon name="zap" size={16} />
			</span>
			<div class="min-w-0 flex-1">
				<p class="text-sm font-medium">Waking up the research server</p>
				<p class="text-xs text-fg-3">Free tier sleeps when idle · ~{EXPECTED}s once · the demo works now</p>
				<div
					class="mt-2 h-1 overflow-hidden rounded-full bg-surface-3"
					role="progressbar"
					aria-label="Server wake-up progress"
					aria-valuenow={Math.round(pct)}
					aria-valuemin={0}
					aria-valuemax={100}
				>
					<div class="h-full origin-left rounded-full bg-accent-gradient" style="width:{pct}%"></div>
				</div>
			</div>
			<span class="font-mono text-xs text-fg-3 tabular-nums">{Math.floor(elapsed)}s</span>
			<button class="btn-ghost -mr-1 !p-1.5" onclick={() => (dismissed = true)} aria-label="Dismiss">
				<Icon name="x" size={14} />
			</button>
		</div>
	</div>
{:else if show && server.state === 'down'}
	<div class="no-print fixed inset-x-3 top-16 z-40 flex justify-center sm:top-auto sm:right-5 sm:bottom-5 sm:left-auto" role="alert">
		<div class="flex w-full max-w-md items-center gap-3 rounded-2xl border border-bad/30 bg-surface-solid px-4 py-3 text-sm shadow-lg">
			<Icon name="alert" class="text-bad" />
			<p class="flex-1 text-fg-2">The research server isn't responding. The recorded demo still works.</p>
			<button class="btn-ghost !py-1 text-bad" onclick={() => server.ensure()}>Retry</button>
		</div>
	</div>
{/if}
