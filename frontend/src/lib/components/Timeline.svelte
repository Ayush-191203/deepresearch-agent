<script lang="ts">
	import type { RunState } from '#lib/run.svelte.ts';
	import type { NodeStatus, Verdict } from '#lib/types.ts';
	import { renderDraft, safeHref } from '#lib/markdown.ts';
	import CredBadge from './CredBadge.svelte';
	import Icon from './Icon.svelte';
	import SourceAvatar from './SourceAvatar.svelte';

	let { run }: { run: RunState } = $props();

	const workers = $derived(run.plan.map((sq) => run.workers[sq.id] ?? { sq, rounds: [] }));
	const researchStatus = $derived.by((): NodeStatus => {
		const rounds = Object.values(run.workers).flatMap((w) => w.rounds);
		if (!rounds.length) return run.status === 'researching' ? 'running' : 'idle';
		return rounds.some((r) => r.status === 'running') ? 'running' : 'done';
	});
	const verdictStyle: Record<Verdict, { icon: 'check' | 'x' | 'alert' | 'clock'; cls: string; label: string }> = {
		supported: { icon: 'check', cls: 'text-ok', label: 'Supported' },
		partial: { icon: 'alert', cls: 'text-warn', label: 'Partially supported' },
		unsupported: { icon: 'x', cls: 'text-bad', label: 'Unsupported — excluded' },
		pending: { icon: 'clock', cls: 'text-fg-3', label: 'Awaiting verification' }
	};
	function counts(ids: string[]) {
		const c = { supported: 0, partial: 0, unsupported: 0, pending: 0 };
		for (const id of ids) {
			const e = run.evidence[id];
			if (e) c[e.verdict]++;
		}
		return c;
	}
	let draftEl = $state<HTMLElement>();
	$effect(() => {
		void run.draft;
		if (draftEl) draftEl.scrollTop = draftEl.scrollHeight;
	});
</script>

{#snippet dot(status: NodeStatus)}
	<span
		class="relative z-10 flex size-6 items-center justify-center rounded-full border-2 bg-surface-solid transition-shadow
		{status === 'done'
			? 'border-ok text-ok shadow-[0_0_12px_-2px_var(--ok)]'
			: status === 'running'
				? 'border-accent text-accent shadow-[0_0_16px_-2px_var(--accent)]'
				: status === 'error'
					? 'border-bad text-bad'
					: 'border-line-strong text-fg-3'}"
	>
		{#if status === 'done'}
			<Icon name="check" size={12} stroke={3} />
		{:else if status === 'running'}
			<span class="size-2 animate-pulse rounded-full bg-accent"></span>
		{:else if status === 'error'}
			<Icon name="x" size={12} stroke={3} />
		{/if}
	</span>
{/snippet}

{#snippet stage(title: string, status: NodeStatus, meta: string, body?: import('svelte').Snippet)}
	<li class="relative flex gap-4 pb-7 last:pb-0">
		<span class="absolute top-6 bottom-0 left-[11px] w-0.5 bg-[linear-gradient(var(--border-strong),var(--border))]" aria-hidden="true"></span>
		{@render dot(status)}
		<div class="min-w-0 flex-1">
			<div class="flex flex-wrap items-baseline gap-x-2">
				<h3 class="text-sm font-semibold">{title}</h3>
				<span class="text-xs text-fg-3">{meta}</span>
			</div>
			{#if body}<div class="mt-3">{@render body()}</div>{/if}
		</div>
	</li>
{/snippet}

<ol aria-label="Agent trace" aria-live="polite" aria-busy={run.status === 'researching' || run.status === 'writing'}>
	{@render stage(
		'Planner',
		run.planner,
		run.planner === 'done' ? `proposed ${run.plan.length} sub-questions` : 'decomposing the question…'
	)}
	{@render stage(
		'Human review',
		run.status === 'awaiting_approval' ? 'running' : run.status === 'planning' ? 'idle' : 'done',
		run.status === 'awaiting_approval' ? 'waiting for your approval' : run.status === 'planning' ? '' : 'plan approved'
	)}

	{#snippet researchers()}
		<div class="grid gap-3 xl:grid-cols-2">
			{#each workers as w (w.sq.id)}
				{@const last = w.rounds[w.rounds.length - 1]}
				{@const allEv = w.rounds.flatMap((r) => r.evidenceIds)}
				{@const c = counts(allEv)}
				<article
					class="card min-w-0 animate-rise rounded-xl p-4 transition-shadow duration-500 {last?.status === 'running'
						? 'edge shadow-glow'
						: ''}"
				>
					<header class="flex items-start gap-2">
						<span class="mt-0.5 rounded bg-surface-3 px-1.5 font-mono text-[11px] text-fg-2">{w.sq.id}</span>
						<p class="min-w-0 flex-1 text-sm leading-snug font-medium">{w.sq.question}</p>
						{#if !last}
							<span class="text-xs text-fg-3">queued</span>
						{:else if last.status === 'running'}
							<span class="size-3.5 shrink-0 animate-spin rounded-full border-2 border-accent/30 border-t-accent" aria-label="running"></span>
						{:else if last.status === 'error'}
							<Icon name="alert" size={14} class="text-bad" />
						{:else}
							<Icon name="check" size={14} class="text-ok" stroke={2.5} />
						{/if}
					</header>

					{#if !last}
						<div class="mt-3 space-y-1.5"><div class="skeleton h-3 w-2/3"></div><div class="skeleton h-3 w-1/2"></div></div>
					{/if}

					{#each w.rounds as r, ri (ri)}
						<div class="mt-3 space-y-1.5 {ri > 0 ? 'border-t border-dashed border-line pt-3' : ''}">
							{#if ri > 0}<p class="label !text-[10px] !text-accent">Re-research · critic rewrote the query</p>{/if}
							<p class="flex items-start gap-1.5 font-mono text-xs text-fg-2">
								<Icon name="search" size={12} class="mt-0.5 text-fg-3" />
								<span class="min-w-0 flex-1 break-words">{r.query === w.sq.question ? 'web search' : r.query}</span>
								{#if r.toolCalls[0]?.results != null}
									<span class="shrink-0 text-fg-3">{r.toolCalls[0].results} hits{r.toolCalls[0].cached ? ' · cache' : ''}</span>
								{/if}
							</p>
							<ul class="space-y-1">
								{#each r.toolCalls.filter((t) => t.tool === 'fetch') as t (t.url)}
									{@const src = Object.values(run.sources).find((s) => s.url === t.url)}
									<li class="flex items-center gap-2 text-xs">
										<SourceAvatar domain={src?.domain ?? ''} size={16} />
										<a
											href={safeHref(t.url)}
											target="_blank"
											rel="noopener noreferrer"
											class="min-w-0 flex-1 truncate text-fg-2 hover:text-fg hover:underline"
											title={src?.title ?? t.url}>{src?.domain ?? t.url}</a
										>
										{#if src}<CredBadge label={src.credibility_label} reasons={src.credibility_reasons} />{/if}
										{#if t.ok === false}
											<span class="text-fg-3" title={t.error}>unreadable</span>
										{/if}
									</li>
								{/each}
							</ul>
							{#if r.error}<p class="text-xs text-bad">{r.error}</p>{/if}
						</div>
					{/each}

					{#if allEv.length}
						<details class="group mt-3 border-t border-line pt-2.5">
							<summary class="flex cursor-pointer list-none items-center gap-2 text-xs text-fg-2 hover:text-fg">
								<Icon name="chevronRight" size={12} class="transition-transform group-open:rotate-90" />
								<span>{allEv.length} claims extracted</span>
								<span class="ml-auto flex items-center gap-2 font-mono">
									{#if c.supported}<span class="text-ok" title="supported">✓{c.supported}</span>{/if}
									{#if c.partial}<span class="text-warn" title="partially supported">~{c.partial}</span>{/if}
									{#if c.unsupported}<span class="text-bad" title="unsupported">✕{c.unsupported}</span>{/if}
									{#if c.pending}<span class="text-fg-3">{c.pending} verifying…</span>{/if}
								</span>
							</summary>
							<ul class="mt-2 space-y-2">
								{#each allEv as id (id)}
									{@const e = run.evidence[id]}
									{@const v = verdictStyle[e.verdict]}
									<li class="flex gap-2 text-xs">
										<span title={v.label}><Icon name={v.icon} size={13} class="mt-0.5 {v.cls}" stroke={2.5} /></span>
										<div class="min-w-0">
											<p class="text-fg {e.verdict === 'unsupported' ? 'line-through decoration-bad/50' : ''}">{e.claim}</p>
											{#if e.verdict_reason && e.verdict !== 'supported'}
												<p class="mt-0.5 text-fg-3 italic">{e.verdict_reason}</p>
											{/if}
										</div>
									</li>
								{/each}
							</ul>
						</details>
					{/if}
				</article>
			{/each}
		</div>
	{/snippet}
	{@render stage(
		`Researchers ×${run.plan.length}`,
		researchStatus,
		researchStatus === 'idle' ? 'run in parallel after approval' : 'search → read → extract quoted claims',
		run.status === 'planning' || run.status === 'awaiting_approval' ? undefined : researchers
	)}

	{#snippet criticBody()}
		<div class="space-y-2">
			{#each run.critic as c (c.loop)}
				{@const total = (c.supported ?? 0) + (c.partial ?? 0) + (c.unsupported ?? 0)}
				<div class="card p-3">
					<div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
						<span class="font-medium">Loop {c.loop}</span>
						{#if c.status === 'running'}
							<span class="text-fg-3">checking each claim against its quote…</span>
						{:else}
							<span class="text-ok">{c.supported} supported</span>
							<span class="text-warn">{c.partial} partial</span>
							<span class="text-bad">{c.unsupported} rejected</span>
						{/if}
					</div>
					{#if c.status === 'done' && total}
						<div class="mt-2 flex h-1.5 overflow-hidden rounded-full bg-surface-3" aria-hidden="true">
							<div class="bg-ok" style="width:{(100 * (c.supported ?? 0)) / total}%"></div>
							<div class="bg-warn" style="width:{(100 * (c.partial ?? 0)) / total}%"></div>
							<div class="bg-bad" style="width:{(100 * (c.unsupported ?? 0)) / total}%"></div>
						</div>
					{/if}
					{#if c.requeries?.length}
						<p class="mt-2 text-xs text-fg-2">
							<Icon name="refresh" size={12} class="mr-1 inline text-accent" />Too little verified evidence — re-researching:
							{#each c.requeries as q (q)}<span class="mt-1 block font-mono text-fg-3">“{q}”</span>{/each}
						</p>
					{/if}
					{#each c.notes ?? [] as n (n)}<p class="mt-1 text-xs text-fg-3">{n}</p>{/each}
				</div>
			{/each}
			{#if run.guarded}
				<p class="flex items-center gap-1.5 text-xs text-fg-3">
					<Icon name="shield" size={12} /> Neutralised {run.guarded} prompt-injection-like span{run.guarded > 1 ? 's' : ''} in fetched pages
				</p>
			{/if}
		</div>
	{/snippet}
	{@render stage(
		'Critic / verifier',
		run.critic.length ? (run.critic.some((c) => c.status === 'running') ? 'running' : 'done') : 'idle',
		'claim ↔ quote entailment, bounded re-research',
		run.critic.length ? criticBody : undefined
	)}

	{#snippet writerBody()}
		{#if run.writer === 'running' && run.draft}
			<div
				bind:this={draftEl}
				class="prose prose-sm max-h-56 max-w-none overflow-y-auto rounded-md border border-line bg-surface-2/60 p-3 dark:prose-invert"
			>
				{@html renderDraft(run.draft)}<span class="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-accent align-middle"></span>
			</div>
		{:else if run.report}
			<p class="text-xs text-fg-2">
				Report ready · {Math.round(run.report.cited_sentence_ratio * 100)}% of sentences cited
				{#if run.report.dropped_citations}· {run.report.dropped_citations} invalid citation(s) removed{/if}
			</p>
		{/if}
	{/snippet}
	{@render stage(
		'Writer',
		run.writer,
		'cites only verified claims',
		run.writer !== 'idle' ? writerBody : undefined
	)}
</ol>
