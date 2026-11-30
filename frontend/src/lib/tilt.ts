/** Subtle 3D tilt + moving highlight that follows the pointer. No-op on touch / reduced motion. */
export function tilt(node: HTMLElement, max = 6) {
	const fine = matchMedia('(hover: hover) and (pointer: fine)').matches;
	const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
	if (!fine || reduce) return {};
	node.style.transformStyle = 'preserve-3d';
	node.style.transition = 'transform 220ms cubic-bezier(.2,.8,.2,1)';
	const move = (e: PointerEvent) => {
		const r = node.getBoundingClientRect();
		const px = (e.clientX - r.left) / r.width;
		const py = (e.clientY - r.top) / r.height;
		node.style.transform = `perspective(900px) rotateX(${(0.5 - py) * max}deg) rotateY(${(px - 0.5) * max}deg) translateZ(0)`;
		node.style.setProperty('--mx', `${px * 100}%`);
		node.style.setProperty('--my', `${py * 100}%`);
	};
	const leave = () => {
		node.style.transform = '';
	};
	node.addEventListener('pointermove', move);
	node.addEventListener('pointerleave', leave);
	return {
		destroy() {
			node.removeEventListener('pointermove', move);
			node.removeEventListener('pointerleave', leave);
		}
	};
}
