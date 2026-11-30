<script lang="ts">
	let { size = 32 }: { size?: number } = $props();
</script>

<!-- three stacked orbs: planner → researchers → writer -->
<span
	class="relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-[30%] bg-accent-gradient shadow-glow"
	style="width:{size}px;height:{size}px"
	aria-hidden="true"
>
	<svg viewBox="0 0 32 32" width={size * 0.72} height={size * 0.72} fill="none">
		<path d="M8 16 L16 9 M8 16 L16 16 M8 16 L16 23 M16 9 L24 16 M16 16 L24 16 M16 23 L24 16" stroke="white" stroke-opacity=".55" stroke-width="1.4" stroke-linecap="round" />
		<circle cx="8" cy="16" r="3" fill="white" />
		<circle cx="16" cy="9" r="2.3" fill="white" fill-opacity=".9" />
		<circle cx="16" cy="16" r="2.3" fill="white" fill-opacity=".9" />
		<circle cx="16" cy="23" r="2.3" fill="white" fill-opacity=".9" />
		<circle cx="24" cy="16" r="3" fill="white" />
	</svg>
	<span class="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgb(255_255_255/.35),transparent_55%)]"></span>
</span>
