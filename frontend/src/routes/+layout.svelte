<script lang="ts">
	import './layout.css';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { history, server, theme } from '#lib/app.svelte.ts';
	import Icon from '#lib/components/Icon.svelte';
	import Logo from '#lib/components/Logo.svelte';
	import ServerBanner from '#lib/components/ServerBanner.svelte';
	import { timeAgo } from '#lib/format.ts';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	let drawer = $state(false);

	onMount(() => {
		theme.init();
		history.load();
		server.ensure().then(() => {
			if (server.state === 'ready') history.sync();
		});
	});

	$effect(() => {
		void page.url.pathname; // close mobile drawer on navigation
		drawer = false;
	});

	const statusDot: Record<string, string> = {
		done: 'bg-ok shadow-[0_0_8px_var(--ok)]',
		failed: 'bg-bad',
		awaiting_approval: 'bg-warn shadow-[0_0_8px_var(--warn)]',
		planning: 'bg-accent animate-pulse shadow-[0_0_8px_var(--accent)]',
		researching: 'bg-accent animate-pulse shadow-[0_0_8px_var(--accent)]',
		writing: 'bg-accent animate-pulse shadow-[0_0_8px_var(--accent)]'
	};
</script>

<svelte:head>
	<title>DeepResearch Agent</title>
</svelte:head>

<svelte:window onkeydown={(e) => e.key === 'Escape' && (drawer = false)} />

<a
	href="#main"
	class="sr-only z-50 rounded-md bg-accent px-3 py-2 text-on-accent focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
	>Skip to content</a
>

{#snippet themeToggle()}
	<button
		class="group relative inline-flex h-8 w-14 items-center rounded-full border border-line bg-surface-2 p-0.5 transition-colors hover:border-line-strong"
		onclick={() => theme.toggle()}
		aria-label="Switch to {theme.value === 'dark' ? 'light' : 'dark'} theme"
	>
		<span
			class="flex size-7 items-center justify-center rounded-full bg-surface-solid text-fg shadow-md transition-transform duration-300 {theme.value ===
			'dark'
				? 'translate-x-6'
				: 'translate-x-0'}"
		>
			<Icon name={theme.value === 'dark' ? 'moon' : 'sun'} size={14} />
		</span>
	</button>
{/snippet}

{#snippet sidebar()}
	<div class="flex h-full flex-col">
		<a href="/" class="flex items-center gap-3 px-5 pt-6 pb-5">
			<Logo size={34} />
			<div class="leading-tight">
				<p class="text-[15px] font-semibold tracking-tight">DeepResearch</p>
				<p class="text-xs text-fg-3">Verified multi-agent research</p>
			</div>
		</a>

		<div class="px-4">
			<a href="/" class="btn-primary w-full !justify-start !py-2.5"><Icon name="plus" /> New research</a>
		</div>

		<nav class="mt-7 flex-1 overflow-y-auto px-3" aria-label="Run history">
			<p class="label mb-2 px-2">Demo</p>
			<a
				href="/run/demo"
				class="group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors hover:bg-surface-2 hover:text-fg {page.url
					.pathname === '/run/demo'
					? 'bg-surface-2 text-fg'
					: 'text-fg-2'}"
			>
				<span class="flex size-6 items-center justify-center rounded-md bg-accent-soft text-accent-text">
					<Icon name="play" size={12} />
				</span>
				<span class="truncate">Recorded example run</span>
			</a>

			<p class="label mt-6 mb-2 px-2">Your runs</p>
			{#if !history.loaded}
				<div class="space-y-2 px-2">
					<div class="skeleton h-4 w-full"></div>
					<div class="skeleton h-4 w-3/4"></div>
				</div>
			{:else if history.items.length === 0}
				<div class="mx-1 rounded-lg border border-dashed border-line px-3 py-4 text-center">
					<Icon name="history" size={16} class="mx-auto mb-1.5 text-fg-3" />
					<p class="text-xs leading-relaxed text-fg-3">Runs you start appear here — kept in this browser only.</p>
				</div>
			{:else}
				<ul class="space-y-0.5">
					{#each history.items as run (run.id)}
						{@const active = page.url.pathname === `/run/${run.id}`}
						<li>
							<a
								href="/run/{run.id}"
								class="flex items-start gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors hover:bg-surface-2 {active
									? 'bg-surface-2'
									: ''}"
								aria-current={active ? 'page' : undefined}
							>
								<span class="mt-1.5 size-1.5 shrink-0 rounded-full {statusDot[run.status] ?? 'bg-fg-3'}"></span>
								<span class="min-w-0 flex-1">
									<span class="line-clamp-2 {active ? 'text-fg' : 'text-fg-2'}">{run.question}</span>
									<span class="text-xs text-fg-3">{timeAgo(run.created_at)}</span>
								</span>
							</a>
						</li>
					{/each}
				</ul>
			{/if}
		</nav>

		<div class="m-3 flex items-center justify-between rounded-xl border border-line bg-surface-2 px-3 py-2.5">
			<a
				href="https://github.com/Ayush-191203/deepresearch-agent"
				class="inline-flex items-center gap-2 text-xs font-medium text-fg-2 hover:text-fg"
				target="_blank"
				rel="noopener"
			>
				<Icon name="github" size={15} /> Source code
			</a>
			{@render themeToggle()}
		</div>
	</div>
{/snippet}

<div class="flex min-h-dvh">
	<aside class="no-print sticky top-0 hidden h-dvh w-[272px] shrink-0 p-3 pr-0 lg:block" aria-label="Sidebar">
		<div class="glass h-full rounded-2xl">
			{@render sidebar()}
		</div>
	</aside>

	{#if drawer}
		<div class="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
			<button class="absolute inset-0 bg-black/50 backdrop-blur-sm" aria-label="Close menu" onclick={() => (drawer = false)}></button>
			<aside class="absolute inset-y-2 left-2 w-72 max-w-[85vw] animate-rise rounded-2xl border border-line bg-surface-solid shadow-lg">
				{@render sidebar()}
			</aside>
		</div>
	{/if}

	<div class="flex min-w-0 flex-1 flex-col">
		<header
			class="no-print sticky top-0 z-30 flex items-center gap-3 border-b border-line bg-bg/75 px-4 py-3 blur-backdrop lg:hidden"
		>
			<button class="btn-ghost !px-2" onclick={() => (drawer = true)} aria-label="Open menu">
				<Icon name="menu" size={18} />
			</button>
			<a href="/" class="flex items-center gap-2 text-sm font-semibold">
				<Logo size={26} /> DeepResearch
			</a>
			<div class="ml-auto">{@render themeToggle()}</div>
		</header>
		<ServerBanner />
		<main id="main" class="flex-1">
			{@render children()}
		</main>
	</div>
</div>
