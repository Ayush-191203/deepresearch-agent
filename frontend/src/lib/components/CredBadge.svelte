<script lang="ts">
	let { label, reasons = [] }: { label: string; reasons?: string[] } = $props();
	const cls = $derived(
		label === 'high'
			? 'bg-ok-soft text-ok border-ok/25'
			: label === 'low'
				? 'bg-bad-soft text-bad border-bad/25'
				: 'bg-warn-soft text-warn border-warn/25'
	);
</script>

<span
	class="inline-flex items-center rounded-full border px-1.5 py-px text-[11px] font-medium {cls}"
	title={reasons.length ? `Credibility: ${label} — ${reasons.join('; ')}` : `Credibility: ${label}`}
>
	{label}
</span>
