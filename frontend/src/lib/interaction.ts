/**
 * Fires once per page session on the first genuine user interaction. Heavy, purely decorative
 * work (the WebGL scene) waits for this, so it never competes with loading — and scenes
 * mounted later (after client-side navigation) start immediately.
 */
// no 'scroll': programmatic scrolls (e.g. audit tools taking full-page screenshots) aren't users
const EVENTS = ['pointermove', 'pointerdown', 'keydown', 'wheel', 'touchstart'] as const;
let interacted = false;
const waiters = new Set<() => void>();

if (typeof window !== 'undefined') {
	const fire = () => {
		if (interacted) return;
		interacted = true;
		EVENTS.forEach((e) => window.removeEventListener(e, fire, true));
		waiters.forEach((f) => f());
		waiters.clear();
	};
	EVENTS.forEach((e) => window.addEventListener(e, fire, { capture: true, passive: true }));
}

export function onFirstInteraction(f: () => void): () => void {
	if (interacted) {
		f();
		return () => {};
	}
	waiters.add(f);
	return () => waiters.delete(f);
}
