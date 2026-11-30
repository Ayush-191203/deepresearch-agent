<script lang="ts">
	import { goto } from '$app/navigation';
	import { api, ApiError } from '#lib/api.ts';
	import { history, server } from '#lib/app.svelte.ts';
	import Icon, { type IconName } from '#lib/components/Icon.svelte';

	const MAX = 500;
	const examples = [
		"What is the EU AI Act's risk-based classification, and when do obligations for general-purpose AI models apply?",
		'What changed between NIST Cybersecurity Framework 2.0 and version 1.1?',
		'How do retrieval-augmented generation systems reduce hallucinations, and where do they still fail?',
		"How has India's UPI grown since 2020, and what share of digital payments does it handle?"
	];
	const steps: { icon: IconName; title: string; body: string }[] = [
		{ icon: 'sparkles', title: 'Plan', body: 'A planner splits your question into focused sub-questions.' },
		{ icon: 'user', title: 'You approve', body: 'Edit, reorder or delete sub-questions before any search runs.' },
		{ icon: 'search', title: 'Research in parallel', body: 'One researcher per sub-question searches, reads and quotes sources.' },
		{ icon: 'shield', title: 'Verify, then write', body: 'A critic checks each claim against its quote; only verified claims are cited.' }
	];

	let question = $state('');
	let submitting = $state(false);
	let error = $state<string | null>(null);
	const len = $derived(question.trim().length);
	const canSubmit = $derived(len >= 10 && len <= MAX && !submitting && server.state === 'ready');

	async function submit(e?: Event) {
		e?.preventDefault();
		if (!canSubmit) return;
		submitting = true;
		error = null;
		try {
			const run = await api.createRun(question.trim());
			history.upsert(run);
			await goto(`/run/${run.id}`);
		} catch (err) {
			error = err instanceof ApiError ? err.message : 'Something went wrong. Please try again.';
			submitting = false;
		}
	}

	function onKey(e: KeyboardEvent) {
		if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) submit();
	}
</script>

<svelte:head>
	<title>DeepResearch Agent — cited multi-agent research</title>
</svelte:head>

<div class="mx-auto max-w-3xl px-4 pt-12 pb-20 sm:px-6 sm:pt-20">
	<div class="mb-8 text-center sm:mb-10">
		<span class="chip mb-5 !border-accent/20 !bg-accent-soft !text-accent-text">
			<Icon name="shield" size={12} /> Every claim checked against a verbatim source quote
		</span>
		<h1 class="text-3xl font-semibold tracking-tight text-balance sm:text-[2.6rem] sm:leading-[1.15]">
			Research any question.<br class="hidden sm:block" />
			<span class="text-fg-3">Get a report you can verify.</span>
		</h1>
		<p class="mx-auto mt-4 max-w-xl text-base text-pretty text-fg-2">
			A team of agents plans the research, searches the web in parallel, verifies every claim, and writes a
			report with clickable citations.
		</p>
	</div>

	<form onsubmit={submit} class="card overflow-hidden shadow-md focus-within:border-accent/50" aria-label="New research">
		<label for="q" class="sr-only">Your research question</label>
		<textarea
			id="q"
			bind:value={question}
			onkeydown={onKey}
			rows="3"
			maxlength={MAX}
			placeholder="Ask a research question, e.g. How do the EU AI Act's GPAI obligations work?"
			class="block w-full resize-none bg-transparent px-4 pt-4 pb-2 text-base text-fg placeholder:text-fg-3 focus:outline-none"
		></textarea>
		<div class="flex flex-wrap items-center gap-2 border-t border-line bg-surface-2/50 px-3 py-2.5">
			<span class="text-xs text-fg-3 tabular-nums" class:!text-bad={len > MAX}>{len}/{MAX}</span>
			<span class="hidden text-xs text-fg-3 sm:inline">· <kbd class="font-mono">Ctrl</kbd>+<kbd class="font-mono">Enter</kbd> to start</span>
			<div class="ml-auto flex items-center gap-2">
				<a href="/run/demo" class="btn-secondary"><Icon name="play" size={14} /> Try demo</a>
				<button type="submit" class="btn-primary" disabled={!canSubmit} aria-busy={submitting}>
					{#if submitting}
						<span class="size-3.5 animate-spin rounded-full border-2 border-on-accent/40 border-t-on-accent"></span>
						Planning…
					{:else if server.state === 'waking' || server.state === 'checking'}
						Server waking…
					{:else}
						Start research <Icon name="arrowRight" size={14} />
					{/if}
				</button>
			</div>
		</div>
	</form>

	{#if error}
		<p class="mt-3 flex items-start gap-2 rounded-md border border-bad/30 bg-bad-soft px-3 py-2 text-sm text-bad" role="alert">
			<Icon name="alert" class="mt-0.5" />
			{error}
		</p>
	{/if}

	<div class="mt-6">
		<p class="label mb-2.5">Try an example</p>
		<div class="grid gap-2 sm:grid-cols-2">
			{#each examples as ex (ex)}
				<button
					type="button"
					class="rounded-md border border-line bg-surface px-3 py-2.5 text-left text-sm text-fg-2 transition-colors hover:border-line-strong hover:text-fg"
					onclick={() => {
						question = ex;
						document.getElementById('q')?.focus();
					}}
				>
					{ex}
				</button>
			{/each}
		</div>
	</div>

	<section class="mt-16" aria-labelledby="how">
		<h2 id="how" class="label mb-4 text-center">How it works</h2>
		<ol class="grid gap-3 sm:grid-cols-4">
			{#each steps as s, i (s.title)}
				<li class="card p-4">
					<div class="mb-3 flex items-center gap-2">
						<span class="flex size-7 items-center justify-center rounded-md bg-accent-soft text-accent-text">
							<Icon name={s.icon} size={15} />
						</span>
						<span class="font-mono text-xs text-fg-3">0{i + 1}</span>
					</div>
					<p class="text-sm font-medium">{s.title}</p>
					<p class="mt-1 text-xs leading-relaxed text-fg-3">{s.body}</p>
				</li>
			{/each}
		</ol>
		<p class="mt-6 text-center text-xs text-fg-3">
			Personal project · public web sources only · runs are rate-limited on the free demo server
		</p>
	</section>
</div>
