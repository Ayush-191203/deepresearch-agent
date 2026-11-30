<script lang="ts">
	import { onMount } from 'svelte';
	import { theme } from '#lib/app.svelte.ts';
	import type { AgentGraph, NodeStatus } from '#lib/three/agentGraph.ts';

	let {
		mode = 'hero',
		states = {},
		researchers = 4,
		labels = [],
		class: cls = '',
		ariaLabel = 'Animated 3D diagram of the agent pipeline: planner, parallel researchers, critic and writer'
	}: {
		mode?: 'hero' | 'live';
		states?: Record<string, NodeStatus>;
		researchers?: number;
		labels?: { id: string; text: string; sub?: string }[];
		class?: string;
		ariaLabel?: string;
	} = $props();

	let canvas = $state<HTMLCanvasElement>();
	let graph: AgentGraph | null = null;
	let ready = $state(false);
	const labelEls = new Map<string, HTMLElement>();

	function register(node: HTMLElement, id: string) {
		labelEls.set(id, node);
		return { destroy: () => labelEls.delete(id) };
	}

	/** Real GPU only: software rasterisers (SwiftShader, llvmpipe) would make the page janky. */
	function webglOk() {
		try {
			if (localStorage.getItem('force3d') === '1') return true;
		} catch {
			/* storage blocked */
		}
		try {
			const c = document.createElement('canvas');
			const gl = (c.getContext('webgl2') || c.getContext('webgl')) as WebGLRenderingContext | null;
			if (!gl) return false;
			const ext = gl.getExtension('WEBGL_debug_renderer_info');
			const renderer = ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : '';
			gl.getExtension('WEBGL_lose_context')?.loseContext();
			return !/swiftshader|llvmpipe|software|basic render/i.test(renderer);
		} catch {
			return false;
		}
	}

	onMount(() => {
		let disposed = false;
		if (!webglOk()) return;
		const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
		const boot = async () => {
			const { createAgentGraph } = await import('#lib/three/agentGraph.ts');
			if (disposed || !canvas) return;
			graph = createAgentGraph(canvas, {
				dark: theme.value === 'dark',
				mode,
				researchers,
				reducedMotion,
				labelEls,
				onReady: () => (ready = true)
			});
			lastN = researchers;
			graph.setStates(states);
		};
		// Never compete with first paint: wait for load, then the first interaction or ~5 s,
		// then an idle slot. Until then the static orb composition is shown.
		const ric = (window as any).requestIdleCallback ?? ((f: () => void) => setTimeout(f, 200));
		const events = ['pointermove', 'pointerdown', 'keydown', 'scroll', 'touchstart'] as const;
		let started = false;
		let timer: ReturnType<typeof setTimeout>;
		const go = () => {
			if (started) return;
			started = true;
			clearTimeout(timer);
			events.forEach((e) => removeEventListener(e, go));
			ric(boot, { timeout: 2000 });
		};
		const arm = () => {
			events.forEach((e) => addEventListener(e, go, { once: true, passive: true }));
			timer = setTimeout(go, 5000);
		};
		if (document.readyState === 'complete') arm();
		else addEventListener('load', arm, { once: true });
		return () => {
			clearTimeout(timer);
			events.forEach((e) => removeEventListener(e, go));
			removeEventListener('load', arm);
			disposed = true;
			graph?.dispose();
			graph = null;
		};
	});

	$effect(() => {
		const d = theme.value === 'dark';
		graph?.setTheme(d);
	});
	$effect(() => {
		const s = states;
		graph?.setStates(s);
	});
	let lastN = 0; // set when the graph is created
	$effect(() => {
		const n = researchers;
		if (graph && n !== lastN) {
			lastN = n;
			graph.setResearchers(n);
		}
	});
</script>

<div class="relative h-full w-full {cls}" role="img" aria-label={ariaLabel}>
	<!-- static fallback (pre-load, no GPU, reduced motion): same network as the 3D scene, as SVG -->
	<svg
		viewBox="0 0 640 300"
		preserveAspectRatio="xMidYMid meet"
		class="pointer-events-none absolute inset-0 h-full w-full transition-opacity duration-700 {ready ? 'opacity-0' : 'opacity-100'}"
		aria-hidden="true"
	>
		<defs>
			{#each [['p', '#8f80ff'], ['r', '#4fd6ff'], ['c', '#ffb86b'], ['w', '#45e0a2'], ['q', '#b9b9d6']] as [k, c] (k)}
				<radialGradient id="orb-{k}" cx="35%" cy="30%" r="70%">
					<stop offset="0" stop-color="#fff" stop-opacity=".95" />
					<stop offset=".35" stop-color={c} />
					<stop offset="1" stop-color={c} stop-opacity=".35" />
				</radialGradient>
				<radialGradient id="halo-{k}">
					<stop offset="0" stop-color={c} stop-opacity=".45" />
					<stop offset="1" stop-color={c} stop-opacity="0" />
				</radialGradient>
			{/each}
			<linearGradient id="wire" x1="0" x2="1">
				<stop offset="0" stop-color="#8f80ff" stop-opacity=".55" />
				<stop offset=".5" stop-color="#4fd6ff" stop-opacity=".45" />
				<stop offset="1" stop-color="#45e0a2" stop-opacity=".55" />
			</linearGradient>
		</defs>
		<g fill="none" stroke="url(#wire)" stroke-width="1.4">
			<path d="M52 152 Q100 140 150 146" />
			{#each [62, 122, 182, 242] as y (y)}
				<path d="M150 146 Q235 {(146 + y) / 2 - 18} 318 {y}" />
				<path d="M318 {y} Q395 {(158 + y) / 2 - 14} 462 158" />
			{/each}
			<path d="M462 158 Q525 140 576 148" />
		</g>
		{#each [[52, 152, 11, 'q'], [150, 146, 19, 'p'], [318, 62, 14, 'r'], [318, 122, 14, 'r'], [318, 182, 14, 'r'], [318, 242, 14, 'r'], [462, 158, 18, 'c'], [576, 148, 17, 'w']] as [x, y, r, k], i (i)}
			<circle cx={x} cy={y} r={Number(r) * 2.6} fill="url(#halo-{k})" />
			<circle cx={x} cy={y} r={r} fill="url(#orb-{k})" />
		{/each}
		<g font-family="Geist Variable, sans-serif" font-size="11" font-weight="600" text-anchor="middle" fill="currentColor" class="text-fg/80">
			<text x="150" y="182">Planner</text>
			<text x="318" y="276">Researchers</text>
			<text x="462" y="194">Critic</text>
			<text x="576" y="183">Writer</text>
		</g>
	</svg>
	<canvas bind:this={canvas} class="absolute inset-0 h-full w-full transition-opacity duration-700 {ready ? 'opacity-100' : 'opacity-0'}"></canvas>
	{#each labels as l (l.id)}
		<div
			use:register={l.id}
			class="pointer-events-none absolute top-0 left-0 text-center opacity-0 transition-opacity duration-300"
			aria-hidden="true"
		>
			<span class="block text-[11px] font-semibold tracking-wide whitespace-nowrap text-fg/90 [text-shadow:0_1px_8px_var(--bg)]">{l.text}</span>
			{#if l.sub}<span class="block font-mono text-[10px] whitespace-nowrap text-fg-3 [text-shadow:0_1px_8px_var(--bg)]">{l.sub}</span>{/if}
		</div>
	{/each}
</div>
