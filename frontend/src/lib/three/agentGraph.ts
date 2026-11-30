/**
 * 3D agent network: glass orbs (agents) connected by curved light paths with travelling pulses.
 * Pure Three.js, lazy-loaded by AgentScene.svelte so it never blocks first paint.
 *
 * - mode 'hero': plays a looping simulated run (plan → parallel research → verify → write)
 * - mode 'live': node states are driven by the real SSE event stream via setStates()
 */
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export type NodeKind = 'question' | 'planner' | 'researcher' | 'critic' | 'writer' | 'report';
export type NodeStatus = 'idle' | 'running' | 'done' | 'error';

export interface GraphOptions {
	dark: boolean;
	mode: 'hero' | 'live';
	researchers: number;
	reducedMotion: boolean;
	labelEls?: Map<string, HTMLElement>;
	onReady?: () => void;
}

export interface AgentGraph {
	setStates(states: Record<string, NodeStatus>): void;
	setTheme(dark: boolean): void;
	setResearchers(n: number): void;
	dispose(): void;
}

const KIND_COLOR: Record<NodeKind, number> = {
	question: 0xb9b9d6,
	planner: 0x8f80ff,
	researcher: 0x4fd6ff,
	critic: 0xffb86b,
	writer: 0x45e0a2,
	report: 0xffffff
};
const ERROR_COLOR = 0xff6b7a;

interface NodeObj {
	id: string;
	kind: NodeKind;
	group: THREE.Group;
	core: THREE.Mesh<THREE.SphereGeometry, THREE.MeshStandardMaterial>;
	shell: THREE.Mesh<THREE.SphereGeometry, THREE.MeshPhysicalMaterial>;
	ring: THREE.Mesh<THREE.TorusGeometry, THREE.MeshBasicMaterial>;
	glow: THREE.Sprite;
	base: THREE.Vector3;
	phase: number;
	status: NodeStatus;
	intensity: number; // animated towards target
}

interface EdgeObj {
	from: string;
	to: string;
	curve: THREE.QuadraticBezierCurve3;
	tube: THREE.Mesh<THREE.TubeGeometry, THREE.MeshBasicMaterial>;
	packets: THREE.Sprite[];
	activity: number; // 0..1 animated
}

function glowTexture(): THREE.Texture {
	const c = document.createElement('canvas');
	c.width = c.height = 128;
	const g = c.getContext('2d')!;
	const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
	grd.addColorStop(0, 'rgba(255,255,255,1)');
	grd.addColorStop(0.25, 'rgba(255,255,255,0.45)');
	grd.addColorStop(0.6, 'rgba(255,255,255,0.08)');
	grd.addColorStop(1, 'rgba(255,255,255,0)');
	g.fillStyle = grd;
	g.fillRect(0, 0, 128, 128);
	const t = new THREE.CanvasTexture(c);
	t.colorSpace = THREE.SRGBColorSpace;
	return t;
}

/** Layout: a left→right pipeline with the researchers fanned out on an arc in depth. */
function layout(researchers: number): { id: string; kind: NodeKind; pos: THREE.Vector3; r: number }[] {
	const out = [
		{ id: 'question', kind: 'question' as NodeKind, pos: new THREE.Vector3(-5.6, 0.15, -0.4), r: 0.32 },
		{ id: 'planner', kind: 'planner' as NodeKind, pos: new THREE.Vector3(-3.3, 0.35, 0.5), r: 0.5 }
	];
	const n = Math.max(1, Math.min(6, researchers));
	for (let i = 0; i < n; i++) {
		const t = n === 1 ? 0.5 : i / (n - 1);
		const y = 2.1 - t * 4.2;
		const z = Math.cos((t - 0.5) * Math.PI) * 1.2 - 0.4;
		out.push({ id: `r${i}`, kind: 'researcher', pos: new THREE.Vector3(-0.2 + Math.sin(t * Math.PI) * 0.6, y, z), r: 0.38 });
	}
	out.push(
		{ id: 'critic', kind: 'critic', pos: new THREE.Vector3(2.9, -0.1, 0.4), r: 0.48 },
		{ id: 'writer', kind: 'writer', pos: new THREE.Vector3(5.1, 0.3, -0.2), r: 0.46 }
	);
	return out;
}

export function createAgentGraph(canvas: HTMLCanvasElement, opts: GraphOptions): AgentGraph {
	let dark = opts.dark;
	const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
	renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
	renderer.toneMapping = THREE.ACESFilmicToneMapping;
	renderer.toneMappingExposure = 1.05;
	renderer.outputColorSpace = THREE.SRGBColorSpace;

	const scene = new THREE.Scene();
	const pmrem = new THREE.PMREMGenerator(renderer);
	const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
	scene.environment = envTex;

	const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
	const world = new THREE.Group();
	scene.add(world);

	const key = new THREE.PointLight(0x8f80ff, 30, 30);
	key.position.set(-4, 4, 6);
	const fill = new THREE.PointLight(0x4fd6ff, 22, 30);
	fill.position.set(5, -3, 5);
	scene.add(key, fill, new THREE.AmbientLight(0xffffff, 0.35));

	const glowTex = glowTexture();
	const nodes = new Map<string, NodeObj>();
	let edges: EdgeObj[] = [];

	// ---------------------------------------------------------------- particles
	const pCount = 420;
	const pGeo = new THREE.BufferGeometry();
	const pPos = new Float32Array(pCount * 3);
	for (let i = 0; i < pCount; i++) {
		pPos[i * 3] = (Math.random() - 0.5) * 22;
		pPos[i * 3 + 1] = (Math.random() - 0.5) * 11;
		pPos[i * 3 + 2] = (Math.random() - 0.5) * 10 - 2;
	}
	pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
	const pMat = new THREE.PointsMaterial({ size: 0.035, transparent: true, opacity: 0.55, depthWrite: false });
	const particles = new THREE.Points(pGeo, pMat);
	scene.add(particles);

	// ---------------------------------------------------------------- build
	function makeNode(id: string, kind: NodeKind, pos: THREE.Vector3, r: number): NodeObj {
		const color = new THREE.Color(KIND_COLOR[kind]);
		const group = new THREE.Group();
		group.position.copy(pos);

		const core = new THREE.Mesh(
			new THREE.SphereGeometry(r * 0.5, 24, 24),
			new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.4, roughness: 0.35 })
		);
		// "cheap glass": clear-coated, env-reflective translucent shell (no transmission pass)
		const shell = new THREE.Mesh(
			new THREE.SphereGeometry(r, 36, 36),
			new THREE.MeshPhysicalMaterial({
				color,
				metalness: 0.1,
				roughness: 0.12,
				clearcoat: 1,
				clearcoatRoughness: 0.06,
				transparent: true,
				opacity: 0.38,
				envMapIntensity: 1.4,
				depthWrite: false
			})
		);
		const ring = new THREE.Mesh(
			new THREE.TorusGeometry(r * 1.32, 0.011, 6, 72),
			new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0 })
		);
		ring.rotation.x = Math.PI / 2.4;
		const glow = new THREE.Sprite(
			new THREE.SpriteMaterial({ map: glowTex, color, transparent: true, depthWrite: false, opacity: 0.25 })
		);
		glow.scale.setScalar(r * 5);
		group.add(glow, core, shell, ring);
		world.add(group);
		return { id, kind, group, core, shell, ring, glow, base: pos.clone(), phase: Math.random() * Math.PI * 2, status: 'idle', intensity: 0.3 };
	}

	function makeEdge(a: NodeObj, b: NodeObj): EdgeObj {
		const p0 = a.base.clone();
		const p2 = b.base.clone();
		const mid = p0.clone().lerp(p2, 0.5);
		mid.z += 0.9;
		mid.y += (p2.y - p0.y) * 0.15 + 0.25;
		const curve = new THREE.QuadraticBezierCurve3(p0, mid, p2);
		const tube = new THREE.Mesh(
			new THREE.TubeGeometry(curve, 40, 0.01, 5, false),
			new THREE.MeshBasicMaterial({ color: KIND_COLOR[b.kind], transparent: true, opacity: 0.12, depthWrite: false })
		);
		world.add(tube);
		const packets = [0, 1, 2].map(() => {
			const s = new THREE.Sprite(
				new THREE.SpriteMaterial({ map: glowTex, color: KIND_COLOR[b.kind], transparent: true, opacity: 0, depthWrite: false })
			);
			s.scale.setScalar(0.32);
			world.add(s);
			return s;
		});
		return { from: a.id, to: b.id, curve, tube, packets, activity: 0 };
	}

	function build(researchers: number) {
		for (const n of nodes.values()) world.remove(n.group);
		for (const e of edges) {
			world.remove(e.tube);
			e.packets.forEach((p) => world.remove(p));
			e.tube.geometry.dispose();
		}
		nodes.clear();
		edges = [];
		for (const n of layout(researchers)) nodes.set(n.id, makeNode(n.id, n.kind, n.pos, n.r));
		const get = (id: string) => nodes.get(id)!;
		edges.push(makeEdge(get('question'), get('planner')));
		const rs = [...nodes.values()].filter((n) => n.kind === 'researcher');
		for (const r of rs) edges.push(makeEdge(get('planner'), r));
		for (const r of rs) edges.push(makeEdge(r, get('critic')));
		edges.push(makeEdge(get('critic'), get('writer')));
		applyTheme();
	}

	function applyTheme() {
		const blending = dark ? THREE.AdditiveBlending : THREE.NormalBlending;
		for (const n of nodes.values()) {
			n.glow.material.blending = blending;
			n.glow.material.needsUpdate = true;
			n.shell.material.envMapIntensity = dark ? 1.4 : 1.8;
			n.shell.material.opacity = dark ? 0.38 : 0.5;
		}
		for (const e of edges) {
			e.packets.forEach((p) => {
				p.material.blending = blending;
				p.material.needsUpdate = true;
			});
		}
		pMat.color.set(dark ? 0xb8b0ff : 0x5b47f5);
		pMat.opacity = dark ? 0.55 : 0.28;
		renderer.toneMappingExposure = dark ? 1.05 : 0.95;
	}

	// ---------------------------------------------------------------- states
	let states: Record<string, NodeStatus> = {};
	function setStates(s: Record<string, NodeStatus>) {
		states = s;
		for (const n of nodes.values()) n.status = s[n.id] ?? 'idle';
		if (opts.reducedMotion) renderOnce();
	}

	/** Simulated run for the hero: a 12 s loop through the pipeline. */
	function heroStates(t: number): Record<string, NodeStatus> {
		const T = t % 12;
		const s: Record<string, NodeStatus> = {};
		const rs = [...nodes.values()].filter((n) => n.kind === 'researcher');
		s.question = 'done';
		s.planner = T < 1 ? 'idle' : T < 2.6 ? 'running' : 'done';
		rs.forEach((r, i) => {
			const st = 2.6 + i * 0.35;
			s[r.id] = T < st ? 'idle' : T < st + 2.4 ? 'running' : 'done';
		});
		s.critic = T < 5.8 ? 'idle' : T < 7.6 ? 'running' : 'done';
		s.writer = T < 7.6 ? 'idle' : T < 10.2 ? 'running' : 'done';
		if (T > 11.4) for (const k of Object.keys(s)) if (k !== 'question') s[k] = 'idle';
		return s;
	}

	// ---------------------------------------------------------------- frame
	const mouse = new THREE.Vector2();
	const tmp = new THREE.Vector3();
	const tmp2 = new THREE.Vector3();
	const camUp = new THREE.Vector3();
	let width = 1;
	let height = 1;
	const clock = new THREE.Clock();
	let raf = 0;
	let running = false;

	function tick(dt: number, t: number) {
		if (opts.mode === 'hero') {
			const s = heroStates(t);
			for (const n of nodes.values()) n.status = s[n.id] ?? 'idle';
		}
		// gentle sway + mouse parallax
		const targetY = Math.sin(t * 0.18) * 0.16 + mouse.x * 0.22;
		const targetX = -0.06 + mouse.y * 0.1;
		world.rotation.y += (targetY - world.rotation.y) * Math.min(1, dt * 2.5);
		world.rotation.x += (targetX - world.rotation.x) * Math.min(1, dt * 2.5);
		particles.rotation.y = t * 0.012;

		for (const n of nodes.values()) {
			const target = n.status === 'running' ? 1.6 + Math.sin(t * 5 + n.phase) * 0.5 : n.status === 'done' ? 0.95 : n.status === 'error' ? 1.2 : 0.18;
			n.intensity += (target - n.intensity) * Math.min(1, dt * 4);
			const col = n.status === 'error' ? ERROR_COLOR : KIND_COLOR[n.kind];
			n.core.material.emissive.setHex(col);
			n.core.material.color.setHex(col);
			n.core.material.emissiveIntensity = n.intensity;
			n.glow.material.color.setHex(col);
			n.glow.material.opacity = Math.min(1, (dark ? 0.18 : 0.22) + n.intensity * (dark ? 0.38 : 0.32));
			const s = n.status === 'running' ? 1 + Math.sin(t * 5 + n.phase) * 0.05 : 1;
			n.group.scale.setScalar(s);
			n.ring.material.opacity += ((n.status === 'running' ? 0.85 : n.status === 'done' ? 0.25 : 0) - n.ring.material.opacity) * Math.min(1, dt * 4);
			n.ring.rotation.z += dt * (n.status === 'running' ? 1.6 : 0.3);
			n.group.position.y = n.base.y + Math.sin(t * 0.8 + n.phase) * 0.06;
		}

		for (const e of edges) {
			const a = nodes.get(e.from)!;
			const b = nodes.get(e.to)!;
			const active = b.status === 'running' || (a.status === 'running' && b.status !== 'done');
			const flowing = active || (a.status === 'done' && b.status === 'running');
			e.activity += ((flowing ? 1 : a.status === 'done' && b.status === 'done' ? 0.35 : 0) - e.activity) * Math.min(1, dt * 3);
			e.tube.material.opacity = (dark ? 0.08 : 0.2) + e.activity * (dark ? 0.35 : 0.45);
			e.packets.forEach((p, i) => {
				const u = (t * 0.45 + i / e.packets.length + e.from.length * 0.13) % 1;
				e.curve.getPoint(u, tmp);
				p.position.copy(tmp);
				p.material.opacity = flowing ? Math.sin(u * Math.PI) * 0.95 : 0;
			});
		}
	}

	function updateLabels() {
		if (!opts.labelEls) return;
		for (const [id, el] of opts.labelEls) {
			const n = nodes.get(id);
			if (!n) {
				el.style.opacity = '0';
				continue;
			}
			n.group.getWorldPosition(tmp);
			tmp2.copy(tmp).add(camUp.copy(camera.up).multiplyScalar(n.shell.geometry.parameters.radius * 1.35));
			tmp.project(camera);
			tmp2.project(camera);
			const x = (tmp.x * 0.5 + 0.5) * width;
			const y = (-tmp.y * 0.5 + 0.5) * height;
			const pxR = Math.abs((tmp2.y - tmp.y) * 0.5 * height);
			el.style.transform = `translate(-50%, 0) translate(${x}px, ${y + pxR + 6}px)`;
			el.style.opacity = tmp.z < 1 ? '1' : '0';
		}
	}

	function renderOnce() {
		tick(0.016, opts.mode === 'hero' ? 9 : 0);
		renderer.render(scene, camera);
		updateLabels();
	}

	function loop() {
		if (!running) return;
		const dt = Math.min(clock.getDelta(), 0.05);
		tick(dt, clock.elapsedTime);
		renderer.render(scene, camera);
		updateLabels();
		raf = requestAnimationFrame(loop);
	}
	function start() {
		if (running || opts.reducedMotion) return;
		running = true;
		clock.getDelta();
		raf = requestAnimationFrame(loop);
	}
	function stop() {
		running = false;
		cancelAnimationFrame(raf);
	}

	// ---------------------------------------------------------------- sizing / visibility
	function resize() {
		const parent = canvas.parentElement!;
		width = parent.clientWidth;
		height = parent.clientHeight;
		renderer.setSize(width, height, false);
		camera.aspect = width / Math.max(1, height);
		// distance that fits the pipeline (≈12.4 × 5.6 world units) in both directions, plus margin
		const vHalf = THREE.MathUtils.degToRad(camera.fov / 2);
		const hHalf = Math.atan(Math.tan(vHalf) * camera.aspect);
		const dist = Math.max(6.25 / Math.tan(hHalf), 2.9 / Math.tan(vHalf)) + 0.3;
		camera.position.set(0, 0.4, dist);
		camera.lookAt(0, 0, 0);
		camera.updateProjectionMatrix();
		if (opts.reducedMotion) renderOnce();
	}
	const ro = new ResizeObserver(resize);
	ro.observe(canvas.parentElement!);
	const io = new IntersectionObserver(([e]) => (e.isIntersecting ? start() : stop()));
	io.observe(canvas);
	const onVis = () => (document.hidden ? stop() : start());
	document.addEventListener('visibilitychange', onVis);
	const onMove = (ev: PointerEvent) => {
		mouse.set((ev.clientX / window.innerWidth) * 2 - 1, (ev.clientY / window.innerHeight) * 2 - 1);
	};
	window.addEventListener('pointermove', onMove, { passive: true });

	build(opts.researchers);
	resize();
	// compile shaders without blocking the main thread (KHR_parallel_shader_compile where available)
	let disposedEarly = false;
	renderer
		.compileAsync(scene, camera)
		.catch(() => undefined)
		.then(() => {
			if (disposedEarly) return;
			if (opts.reducedMotion) renderOnce();
			else start();
			opts.onReady?.();
		});

	return {
		setStates,
		setTheme(d: boolean) {
			dark = d;
			applyTheme();
			if (opts.reducedMotion) renderOnce();
		},
		setResearchers(n: number) {
			build(n);
			setStates(states);
			if (opts.reducedMotion) renderOnce();
		},
		dispose() {
			disposedEarly = true;
			stop();
			ro.disconnect();
			io.disconnect();
			document.removeEventListener('visibilitychange', onVis);
			window.removeEventListener('pointermove', onMove);
			scene.traverse((o) => {
				const m = o as THREE.Mesh;
				m.geometry?.dispose?.();
				const mat = m.material as THREE.Material | THREE.Material[] | undefined;
				(Array.isArray(mat) ? mat : mat ? [mat] : []).forEach((x) => x.dispose());
			});
			glowTex.dispose();
			envTex.dispose();
			pmrem.dispose();
			renderer.dispose();
		}
	};
}
