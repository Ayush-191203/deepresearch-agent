<script lang="ts">
	import { download, renderReport, reportToMarkdown, safeHref, slug } from '#lib/markdown.ts';
	import type { Report, ReportSource } from '#lib/types.ts';
	import CredBadge from './CredBadge.svelte';
	import Icon from './Icon.svelte';
	import SourceAvatar from './SourceAvatar.svelte';

	let { report, question }: { report: Report; question: string } = $props();

	const html = $derived(renderReport(report.markdown, new Set(report.sources.map((s) => s.n))));
	const byN = $derived(new Map(report.sources.map((s) => [s.n, s])));

	let selected = $state<number | null>(null);
	let sheet = $state(false);
	let hover = $state<{ s: ReportSource; x: number; y: number } | null>(null);
	let panel = $state<HTMLElement>();

	function select(n: number) {
		selected = n;
		if (matchMedia('(min-width: 1024px)').matches) {
			panel?.querySelector(`[data-src="${n}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
		} else {
			sheet = true;
		}
	}
	function citeFrom(e: Event): HTMLElement | null {
		return (e.target as HTMLElement).closest?.('.cite') as HTMLElement | null;
	}
	function onClick(e: MouseEvent) {
		const b = citeFrom(e);
		if (b) select(Number(b.dataset.n));
	}
	function showHover(e: Event) {
		const b = citeFrom(e);
		if (!b || !matchMedia('(hover: hover)').matches) return;
		const s = byN.get(Number(b.dataset.n));
		if (!s) return;
		const r = b.getBoundingClientRect();
		hover = { s, x: Math.min(r.left, innerWidth - 340), y: r.bottom + 8 };
	}
	function hideHover(e: Event) {
		if (citeFrom(e)) hover = null;
	}

	const quality = $derived([
		{ k: 'Sentences cited', v: `${Math.round(report.cited_sentence_ratio * 100)}%` },
		{ k: 'Sources cited', v: String(report.sources.length) },
		{ k: 'Unverified claims excluded', v: String(report.unverified_claims) }
	]);
</script>

<svelte:window onscroll={() => (hover = null)} onkeydown={(e) => e.key === 'Escape' && ((sheet = false), (hover = null))} />

<div class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[minmax(0,1fr)_380px]">
	<div class="min-w-0">
		<div class="no-print mb-4 flex flex-wrap items-center gap-2">
			{#each quality as q (q.k)}
				<span class="chip"><span class="font-mono text-fg">{q.v}</span> {q.k.toLowerCase()}</span>
			{/each}
			<div class="ml-auto flex gap-2">
				<button
					class="btn-secondary !py-1.5"
					onclick={() => download(`${slug(question)}.md`, reportToMarkdown(question, report))}
				>
					<Icon name="download" size={14} /> Markdown
				</button>
				<button class="btn-secondary !py-1.5" onclick={() => print()}><Icon name="printer" size={14} /> PDF</button>
			</div>
		</div>

		<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
		<article
			class="report edge prose max-w-none rounded-2xl border border-line bg-surface-solid px-5 py-7 shadow-lg sm:px-10 sm:py-10 dark:prose-invert prose-headings:tracking-tight prose-h1:text-2xl prose-h1:font-semibold prose-h2:mt-8 prose-h2:text-lg prose-h2:font-semibold prose-p:leading-7 prose-a:text-accent prose-li:my-1"
			onclick={onClick}
			onmouseover={showHover}
			onmouseout={hideHover}
			onfocusin={showHover}
			onfocusout={hideHover}
		>
			{@html html}
		</article>

		<!-- print-only references -->
		<section class="hidden print:block">
			<h2 class="mt-6 text-lg font-semibold">Sources</h2>
			<ol class="mt-2 text-sm">
				{#each report.sources as s (s.n)}<li>[{s.n}] {s.title} — {s.url}</li>{/each}
			</ol>
		</section>
	</div>

	{#snippet sourceList()}
		<ul class="space-y-2">
			{#each report.sources as s (s.n)}
				{@const active = selected === s.n}
				<li data-src={s.n}>
					<div
						class="rounded-md border p-3 transition-colors {active
							? 'border-accent/60 bg-accent-soft/50'
							: 'border-line bg-surface hover:border-line-strong'}"
					>
						<button class="flex w-full items-start gap-2.5 text-left" onclick={() => (selected = active ? null : s.n)} aria-expanded={active}>
							<span class="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded bg-surface-3 font-mono text-[11px] font-semibold text-fg-2"
								>{s.n}</span
							>
							<span class="min-w-0 flex-1">
								<span class="line-clamp-2 text-sm leading-snug font-medium text-fg">{s.title}</span>
								<span class="mt-1 flex items-center gap-1.5 text-xs text-fg-3">
									<SourceAvatar domain={s.domain} size={14} />
									<span class="truncate">{s.domain}</span>
									<CredBadge label={s.credibility_label} />
								</span>
							</span>
						</button>
						{#if active}
							<div class="mt-3 space-y-2 border-t border-line pt-3">
								<p class="label !text-[10px]">Verified quotes used</p>
								{#each s.quotes as q (q)}
									<blockquote class="border-l-2 border-accent/60 pl-3 font-mono text-xs leading-relaxed text-fg-2">
										{q}
									</blockquote>
								{/each}
								<a
									href={safeHref(s.url)}
									target="_blank"
									rel="noopener noreferrer"
									class="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
								>
									Open source <Icon name="external" size={12} />
								</a>
							</div>
						{/if}
					</div>
				</li>
			{/each}
		</ul>
	{/snippet}

	<aside class="no-print hidden lg:block" aria-label="Sources">
		<div bind:this={panel} class="sticky top-4 max-h-[calc(100dvh-2rem)] overflow-y-auto pr-1">
			<p class="label mb-2.5 flex items-center gap-1.5"><Icon name="link" size={12} /> Sources</p>
			{@render sourceList()}
		</div>
	</aside>

	<!-- mobile: list below the report + bottom sheet on citation tap -->
	<section class="no-print lg:hidden" aria-label="Sources">
		<p class="label mb-2.5">Sources</p>
		{@render sourceList()}
	</section>
</div>

{#if hover}
	<div
		class="pointer-events-none fixed z-50 w-80 rounded-xl border border-line bg-surface-solid p-3.5 shadow-lg"
		style="left:{Math.max(8, hover.x)}px;top:{hover.y}px"
		role="tooltip"
	>
		<p class="flex items-center gap-1.5 text-xs text-fg-3">
			<SourceAvatar domain={hover.s.domain} size={14} />
			{hover.s.domain}
			<CredBadge label={hover.s.credibility_label} />
		</p>
		<p class="mt-1 line-clamp-2 text-sm font-medium">{hover.s.title}</p>
		{#if hover.s.quotes[0]}
			<p class="mt-2 line-clamp-4 border-l-2 border-accent/60 pl-2 font-mono text-xs text-fg-2">{hover.s.quotes[0]}</p>
		{/if}
		<p class="mt-2 text-[11px] text-fg-3">Click to pin in the source panel</p>
	</div>
{/if}

{#if sheet && selected != null}
	{@const s = byN.get(selected)}
	{#if s}
		<div class="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Source {s.n}">
			<button class="absolute inset-0 bg-black/50" aria-label="Close source" onclick={() => (sheet = false)}></button>
			<div class="absolute inset-x-0 bottom-0 max-h-[75dvh] overflow-y-auto rounded-t-2xl border-t border-line bg-surface-solid p-5 shadow-lg">
				<div class="mx-auto mb-4 h-1 w-10 rounded-full bg-line-strong"></div>
				<div class="flex items-start gap-2">
					<span class="flex size-6 shrink-0 items-center justify-center rounded bg-surface-3 font-mono text-xs font-semibold">{s.n}</span>
					<div class="min-w-0 flex-1">
						<p class="font-medium">{s.title}</p>
						<p class="mt-1 flex items-center gap-1.5 text-xs text-fg-3">{s.domain} <CredBadge label={s.credibility_label} /></p>
					</div>
					<button class="btn-ghost !p-1.5" onclick={() => (sheet = false)} aria-label="Close"><Icon name="x" /></button>
				</div>
				<div class="mt-4 space-y-2">
					{#each s.quotes as q (q)}
						<blockquote class="border-l-2 border-accent/60 pl-3 font-mono text-xs leading-relaxed text-fg-2">{q}</blockquote>
					{/each}
				</div>
				<a href={safeHref(s.url)} target="_blank" rel="noopener noreferrer" class="btn-secondary mt-4 w-full">
					Open source <Icon name="external" size={14} />
				</a>
			</div>
		</div>
	{/if}
{/if}

<style>
	.report :global(.cite) {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-width: 1.15rem;
		height: 1.15rem;
		margin: 0 0.1rem;
		padding: 0 0.25rem;
		border-radius: 0.3rem;
		background: var(--accent-soft);
		color: var(--accent-text);
		font: 600 0.68rem/1 var(--font-mono);
		vertical-align: 0.15em;
		cursor: pointer;
		transition: background-color 120ms;
	}
	.report :global(.cite:hover),
	.report :global(.cite:focus-visible) {
		background: var(--accent);
		color: var(--on-accent);
	}
	@media print {
		.report :global(.cite) {
			background: none;
			color: inherit;
		}
		.report :global(.cite)::before {
			content: '[';
		}
		.report :global(.cite)::after {
			content: ']';
		}
	}
</style>
