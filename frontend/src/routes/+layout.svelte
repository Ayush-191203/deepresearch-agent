<script lang="ts">
	import './layout.css';
	import favicon from '#lib/assets/favicon.svg';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { history, server, theme } from '#lib/app.svelte.ts';
	import Icon from '#lib/components/Icon.svelte';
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
		done: 'bg-ok',
		failed: 'bg-bad',
		awaiting_approval: 'bg-warn',
		planning: 'bg-accent animate-pulse',
		researching: 'bg-accent animate-pulse',
		writing: 'bg-accent animate-pulse'
	};
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>DeepResearch Agent</title>
</svelte:head>

<svelte:window onkeydown={(e) => e.key === 'Escape' && (drawer = false)} />

<a
	href="#main"
	class="sr-only z-50 rounded-md bg-accent px-3 py-2 text-on-accent focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
	>Skip to content</a
>

{#snippet sidebar()}
	<div class="flex h-full flex-col">
		<a href="/" class="flex items-center gap-2.5 px-4 pt-5 pb-4">
			<div class="flex size-8 items-center justify-center rounded-lg bg-accent text-on-accent shadow-sm">
				<Icon name="layers" size={17} stroke={2} />
			</div>
			<div class="leading-tight">
				<p class="text-sm font-semibold tracking-tight">DeepResearch</p>
				<p class="text-xs text-fg-3">Cited multi-agent research</p>
			</div>
		</a>

		<div class="px-3">
			<a href="/" class="btn-primary w-full justify-start"><Icon name="plus" /> New research</a>
		</div>

		<nav class="mt-6 flex-1 overflow-y-auto px-3" aria-label="Run history">
			<p class="label mb-2 px-2">Demo</p>
			<a
				href="/run/demo"
				class="flex items-center gap-2.5 rounded-md px-2 py-2 text-sm hover:bg-surface-2 hover:text-fg {page.url
					.pathname === '/run/demo'
					? 'bg-surface-2 text-fg'
					: 'text-fg-2'}"
			>
				<Icon name="play" size={14} class="text-accent" />
				<span class="truncate">Recorded example run</span>
			</a>

			<p class="label mt-5 mb-2 px-2">Your runs</p>
			{#if !history.loaded}
				<div class="space-y-2 px-2">
					<div class="skeleton h-4 w-full"></div>
					<div class="skeleton h-4 w-3/4"></div>
				</div>
			{:else if history.items.length === 0}
				<p class="px-2 text-xs leading-relaxed text-fg-3">
					Runs you start appear here. They're remembered in this browser only.
				</p>
			{:else}
				<ul class="space-y-0.5">
					{#each history.items as run (run.id)}
						{@const active = page.url.pathname === `/run/${run.id}`}
						<li>
							<a
								href="/run/{run.id}"
								class="flex items-start gap-2.5 rounded-md px-2 py-2 text-sm hover:bg-surface-2 {active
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

		<div class="flex items-center justify-between border-t border-line px-3 py-3">
			<a
				href="https://github.com/Ayush-191203/deepresearch-agent"
				class="btn-ghost !px-2"
				target="_blank"
				rel="noopener"
			>
				<Icon name="github" /> <span class="text-xs">Source code</span>
			</a>
			<button
				class="btn-ghost !px-2"
				onclick={() => theme.toggle()}
				aria-label="Switch to {theme.value === 'dark' ? 'light' : 'dark'} theme"
			>
				<Icon name={theme.value === 'dark' ? 'sun' : 'moon'} />
			</button>
		</div>
	</div>
{/snippet}

<div class="flex min-h-dvh">
	<aside
		class="no-print sticky top-0 hidden h-dvh w-64 shrink-0 border-r border-line bg-surface lg:block"
		aria-label="Sidebar"
	>
		{@render sidebar()}
	</aside>

	{#if drawer}
		<div class="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
			<button class="absolute inset-0 bg-black/50" aria-label="Close menu" onclick={() => (drawer = false)}
			></button>
			<aside class="absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-line bg-surface shadow-lg">
				{@render sidebar()}
			</aside>
		</div>
	{/if}

	<div class="flex min-w-0 flex-1 flex-col">
		<header
			class="no-print sticky top-0 z-30 flex items-center gap-3 border-b border-line bg-bg/85 px-4 py-3 backdrop-blur lg:hidden"
		>
			<button class="btn-ghost !px-2" onclick={() => (drawer = true)} aria-label="Open menu">
				<Icon name="menu" size={18} />
			</button>
			<a href="/" class="flex items-center gap-2 text-sm font-semibold">
				<span class="flex size-6 items-center justify-center rounded-md bg-accent text-on-accent">
					<Icon name="layers" size={13} stroke={2} />
				</span>
				DeepResearch
			</a>
			<button
				class="btn-ghost ml-auto !px-2"
				onclick={() => theme.toggle()}
				aria-label="Switch to {theme.value === 'dark' ? 'light' : 'dark'} theme"
			>
				<Icon name={theme.value === 'dark' ? 'sun' : 'moon'} />
			</button>
		</header>
		<ServerBanner />
		<main id="main" class="flex-1">
			{@render children()}
		</main>
	</div>
</div>
