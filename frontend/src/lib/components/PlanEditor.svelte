<script lang="ts">
	import type { SubQuestion } from '#lib/types.ts';
	import Icon from './Icon.svelte';

	let {
		plan,
		busy = false,
		demo = false,
		max = 6,
		onapprove
	}: {
		plan: SubQuestion[];
		busy?: boolean;
		demo?: boolean;
		max?: number;
		onapprove: (plan: SubQuestion[]) => void;
	} = $props();

	// local editable copy; re-seed if the incoming plan changes
	let items = $state<SubQuestion[]>([]);
	$effect(() => {
		items = plan.map((p) => ({ ...p }));
	});

	const valid = $derived(items.length > 0 && items.every((q) => q.question.trim().length >= 5));
	const edited = $derived(JSON.stringify(items.map((i) => i.question)) !== JSON.stringify(plan.map((p) => p.question)));

	function move(i: number, d: -1 | 1) {
		const j = i + d;
		if (j < 0 || j >= items.length) return;
		[items[i], items[j]] = [items[j], items[i]];
	}
	function add() {
		if (items.length >= max) return;
		items.push({ id: `q${items.length + 1}`, question: '', rationale: 'Added by you' });
		queueMicrotask(() => document.getElementById(`sq-${items.length - 1}`)?.focus());
	}
	function approve() {
		onapprove(items.map((q, i) => ({ ...q, id: `q${i + 1}`, question: q.question.trim() })));
	}
</script>

<section class="card overflow-hidden" aria-labelledby="plan-title">
	<header class="flex flex-wrap items-start gap-3 border-b border-line px-5 py-4">
		<div class="flex size-8 items-center justify-center rounded-md bg-warn-soft text-warn">
			<Icon name="user" size={16} />
		</div>
		<div class="min-w-0 flex-1">
			<h2 id="plan-title" class="font-semibold">Review the research plan</h2>
			<p class="text-sm text-fg-3">
				Nothing has been searched yet. Edit, reorder or remove sub-questions — each one gets its own parallel researcher.
			</p>
		</div>
		{#if edited}<span class="chip !border-accent/25 !bg-accent-soft !text-accent-text">Edited</span>{/if}
	</header>

	<ol class="divide-y divide-line">
		{#each items as sq, i (i)}
			<li class="group flex gap-3 px-5 py-3.5">
				<span class="mt-2 font-mono text-xs text-fg-3">q{i + 1}</span>
				<div class="min-w-0 flex-1">
					<label for="sq-{i}" class="sr-only">Sub-question {i + 1}</label>
					<textarea
						id="sq-{i}"
						bind:value={sq.question}
						rows="1"
						readonly={demo}
						maxlength={300}
						class="field-sizing-content block w-full resize-none rounded-md border border-transparent bg-transparent px-2 py-1.5 text-sm text-fg hover:border-line focus:border-accent/60 focus:bg-surface-2 focus:outline-none"
					></textarea>
					{#if sq.rationale}
						<p class="px-2 text-xs text-fg-3">{sq.rationale}</p>
					{/if}
				</div>
				{#if !demo}
					<div class="flex shrink-0 items-start gap-0.5 opacity-100 sm:opacity-60 sm:group-hover:opacity-100 sm:focus-within:opacity-100">
						<button class="btn-ghost !p-1.5" onclick={() => move(i, -1)} disabled={i === 0} aria-label="Move q{i + 1} up">
							<Icon name="arrowUp" size={14} />
						</button>
						<button
							class="btn-ghost !p-1.5"
							onclick={() => move(i, 1)}
							disabled={i === items.length - 1}
							aria-label="Move q{i + 1} down"><Icon name="arrowDown" size={14} /></button
						>
						<button
							class="btn-ghost !p-1.5 hover:!text-bad"
							onclick={() => items.splice(i, 1)}
							disabled={items.length === 1}
							aria-label="Remove q{i + 1}"><Icon name="trash" size={14} /></button
						>
					</div>
				{/if}
			</li>
		{/each}
	</ol>

	<footer class="flex flex-wrap items-center gap-2 border-t border-line bg-surface-2/50 px-5 py-3">
		{#if demo}
			<p class="text-xs text-fg-3">Demo replay — in a live run you can edit this plan.</p>
		{:else}
			<button class="btn-ghost" onclick={add} disabled={items.length >= max}>
				<Icon name="plus" size={14} /> Add sub-question
			</button>
			<span class="text-xs text-fg-3">{items.length}/{max}</span>
		{/if}
		<button class="btn-primary ml-auto" onclick={approve} disabled={!valid || busy} aria-busy={busy}>
			{#if busy}
				<span class="size-3.5 animate-spin rounded-full border-2 border-on-accent/40 border-t-on-accent"></span> Starting…
			{:else}
				<Icon name="check" size={14} /> Approve & run research
			{/if}
		</button>
	</footer>
</section>
