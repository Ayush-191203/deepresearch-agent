<script lang="ts">
	import { goto } from '$app/navigation';
	import { api, ApiError } from '#lib/api.ts';
	import { history, server } from '#lib/app.svelte.ts';
	import AgentScene from '#lib/components/AgentScene.svelte';
	import Icon, { type IconName } from '#lib/components/Icon.svelte';
	import { tilt } from '#lib/tilt.ts';

	const MAX = 500;
	const examples: { icon: IconName; tag: string; q: string }[] = [
		{
			icon: 'shield',
			tag: 'Regulation',
			q: "What is the EU AI Act's risk-based classification, and when do obligations for general-purpose AI models apply?"
		},
		{ icon: 'layers', tag: 'Security', q: 'What changed between NIST Cybersecurity Framework 2.0 and version 1.1?' },
		{
			icon: 'search',
			tag: 'AI research',
			q: 'How do retrieval-augmented generation systems reduce hallucinations, and where do they still fail?'
		},
		{ icon: 'zap', tag: 'Fintech', q: "How has India's UPI grown since 2020, and what share of digital payments does it handle?" }
	];
	const metrics = [
		{ v: '95%', k: 'faithfulness', d: 'cited sentences backed by their quotes' },
		{ v: '71%', k: 'coverage', d: 'labelled key points found' },
		{ v: '$0.013', k: 'per run', d: 'mean LLM cost at list price' },
		{ v: '45s', k: 'median', d: 'research time per question' }
	];
	const steps: { icon: IconName; title: string; body: string; color: string }[] = [
		{ icon: 'sparkles', title: 'Plan', body: 'A planner splits your question into focused, searchable sub-questions.', color: '#8f80ff' },
		{ icon: 'user', title: 'You approve', body: 'The graph pauses. Edit, reorder or delete sub-questions before any search.', color: '#c4b5fd' },
		{ icon: 'search', title: 'Research in parallel', body: 'One researcher per sub-question reads credible pages and quotes them verbatim.', color: '#4fd6ff' },
		{ icon: 'shield', title: 'Verify, then write', body: 'Quotes must exist in the page; a critic checks each claim. Only verified claims are cited.', color: '#45e0a2' }
	];

	let question = $state('');
	let submitting = $state(false);
	let error = $state<string | null>(null);
	let focused = $state(false);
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
	function pick(q: string) {
		question = q;
		document.getElementById('q')?.focus();
	}
</script>

<svelte:head>
	<title>DeepResearch Agent — verified multi-agent research</title>
</svelte:head>

<div class="relative overflow-x-clip">
	<!-- ============================================================ HERO -->
	<section class="relative mx-auto flex max-w-7xl flex-col px-4 pt-4 pb-8 sm:px-8 lg:block lg:min-h-[640px] lg:pt-16">
		<div class="relative z-10 lg:max-w-[600px]">
			<a
				href="/run/demo"
				class="group mb-6 inline-flex items-center gap-2 rounded-full border border-line bg-surface-2 py-1 pr-3 pl-1 text-xs text-fg-2 transition-colors hover:border-line-strong hover:text-fg"
			>
				<span class="rounded-full bg-accent-gradient px-2 py-0.5 text-[11px] font-semibold text-on-accent">Live</span>
				Watch four agents research a question
				<Icon name="arrowRight" size={12} class="transition-transform group-hover:translate-x-0.5" />
			</a>
			<h1 class="text-[2.6rem] leading-[1.04] font-semibold tracking-[-0.035em] text-balance sm:text-6xl xl:text-[4.25rem]">
				Research that <span class="text-gradient">cites its sources.</span>
			</h1>
			<p class="mt-5 max-w-xl text-base text-pretty text-fg-2 sm:text-lg">
				Agents plan the research, search the web in parallel, check every claim against a verbatim quote, and write a
				report you can audit line by line.
			</p>

			<!-- command bar -->
			<form
				onsubmit={submit}
				class="edge glass relative mt-8 overflow-hidden rounded-2xl transition-shadow duration-300 {focused ? 'shadow-glow' : ''}"
				aria-label="New research"
			>
				<label for="q" class="sr-only">Your research question</label>
				<textarea
					id="q"
					bind:value={question}
					onkeydown={onKey}
					onfocus={() => (focused = true)}
					onblur={() => (focused = false)}
					rows="3"
					maxlength={MAX}
					placeholder="Ask a research question…"
					class="block w-full resize-none bg-transparent px-5 pt-5 pb-2 text-[17px] text-fg placeholder:text-fg-3 focus:outline-none"
				></textarea>
				<div class="flex flex-wrap items-center gap-2 px-3 pt-1 pb-3">
					<span class="ml-2 font-mono text-xs text-fg-3 tabular-nums" class:!text-bad={len > MAX}>{len}/{MAX}</span>
					<span class="hidden text-xs text-fg-3 sm:inline">· Ctrl + Enter</span>
					<div class="ml-auto flex items-center gap-2">
						<a href="/run/demo" class="btn-secondary"><Icon name="play" size={13} /> Try demo</a>
						<button type="submit" class="btn-primary" disabled={!canSubmit} aria-busy={submitting}>
							{#if submitting}
								<span class="size-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white"></span> Planning…
							{:else if server.state === 'waking' || server.state === 'checking'}
								Waking server…
							{:else}
								Start research <Icon name="arrowRight" size={14} />
							{/if}
						</button>
					</div>
				</div>
			</form>

			{#if error}
				<p class="mt-3 flex items-start gap-2 rounded-xl border border-bad/30 bg-bad-soft px-3 py-2 text-sm text-bad" role="alert">
					<Icon name="alert" class="mt-0.5" />{error}
				</p>
			{/if}

			<!-- proof strip (real eval numbers) -->
			<dl class="mt-8 grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
				{#each metrics as m (m.k)}
					<div title={m.d}>
						<dt class="sr-only">{m.k}: {m.d}</dt>
						<dd>
							<span class="block text-2xl font-semibold tracking-tight tabular-nums">{m.v}</span>
							<span class="text-xs text-fg-3">{m.k}</span>
						</dd>
					</div>
				{/each}
			</dl>
			<a
				href="https://github.com/Ayush-191203/deepresearch-agent#evaluation"
				target="_blank"
				rel="noopener"
				class="mt-3 inline-flex items-center gap-1 text-xs text-fg-3 hover:text-accent"
			>
				Measured on a 20-question labelled eval <Icon name="external" size={11} />
			</a>
		</div>

		<!-- 3D agent network -->
		<div class="relative order-first -mx-4 h-[250px] sm:mx-0 sm:h-[380px] lg:absolute lg:inset-y-0 lg:-right-6 lg:left-[47%] lg:mt-0 lg:h-auto">
			<div class="dot-grid absolute inset-0 [mask-image:radial-gradient(ellipse_at_center,#000_30%,transparent_70%)]"></div>
			<AgentScene
				mode="hero"
				researchers={4}
				labels={[
					{ id: 'planner', text: 'Planner' },
					{ id: 'r3', text: 'Researchers', sub: 'in parallel' },
					{ id: 'critic', text: 'Critic' },
					{ id: 'writer', text: 'Writer' }
				]}
			/>
		</div>
	</section>

	<!-- ============================================================ EXAMPLES -->
	<section class="mx-auto max-w-7xl px-4 pb-6 sm:px-8" aria-labelledby="ex">
		<h2 id="ex" class="label mb-3">Try an example</h2>
		<div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
			{#each examples as ex, i (ex.q)}
				<button
					type="button"
					use:tilt
					class="group edge glass relative flex animate-rise flex-col items-start gap-3 overflow-hidden rounded-xl p-4 text-left"
					style="animation-delay:{i * 70}ms"
					onclick={() => pick(ex.q)}
				>
					<span
						class="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover:opacity-100"
						style="background:radial-gradient(240px circle at var(--mx,50%) var(--my,50%),color-mix(in oklab,var(--accent) 14%,transparent),transparent 70%)"
					></span>
					<span class="flex items-center gap-2 text-xs font-medium text-fg-3">
						<span class="flex size-7 items-center justify-center rounded-lg bg-accent-soft text-accent-text"><Icon name={ex.icon} size={14} /></span>
						{ex.tag}
					</span>
					<span class="text-sm leading-relaxed text-fg-2 transition-colors group-hover:text-fg">{ex.q}</span>
					<span class="mt-auto inline-flex items-center gap-1 text-xs font-medium text-accent opacity-0 transition-opacity group-hover:opacity-100">
						Use this question <Icon name="arrowRight" size={12} />
					</span>
				</button>
			{/each}
		</div>
	</section>

	<!-- ============================================================ HOW IT WORKS -->
	<section class="mx-auto max-w-7xl px-4 py-14 sm:px-8" aria-labelledby="how">
		<div class="mb-8 max-w-2xl">
			<h2 id="how" class="label mb-2">How it works</h2>
			<p class="text-2xl font-semibold tracking-tight text-balance sm:text-3xl">
				A LangGraph pipeline with a human checkpoint and a verifier that fails closed.
			</p>
		</div>
		<ol class="relative grid gap-4 md:grid-cols-4">
			<span
				class="pointer-events-none absolute top-9 right-[12%] left-[12%] hidden h-px bg-[linear-gradient(90deg,#8f80ff,#4fd6ff,#45e0a2)] opacity-60 md:block"
				aria-hidden="true"
			></span>
			{#each steps as s, i (s.title)}
				<li use:tilt class="glass relative rounded-xl p-5">
					<span
						class="relative mb-4 flex size-10 items-center justify-center rounded-full text-white"
						style="background:radial-gradient(circle at 35% 30%,#ffffffaa,{s.color} 55%,{s.color}66);box-shadow:0 0 24px {s.color}88"
					>
						<Icon name={s.icon} size={16} stroke={2.2} />
					</span>
					<p class="font-mono text-[11px] text-fg-3">0{i + 1}</p>
					<p class="mt-1 font-semibold">{s.title}</p>
					<p class="mt-1.5 text-sm leading-relaxed text-fg-2">{s.body}</p>
				</li>
			{/each}
		</ol>
		<p class="mt-10 text-center text-xs text-fg-3">
			Personal project · public web sources only · rate-limited free demo server
		</p>
	</section>
</div>
