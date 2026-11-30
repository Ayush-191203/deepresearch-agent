<script lang="ts">
	import { domainHue, domainInitial } from '#lib/format.ts';
	let { domain, size = 20 }: { domain: string; size?: number } = $props();
	const hue = $derived(domainHue(domain));
</script>

<span
	class="inline-flex shrink-0 items-center justify-center rounded-md font-mono font-semibold"
	style="width:{size}px;height:{size}px;font-size:{Math.round(size * 0.5)}px;background:hsl({hue} 70% 50% / 0.14);color:hsl({hue} 60% 42%)"
	title={domain}
	aria-hidden="true">{domainInitial(domain)}</span
>
