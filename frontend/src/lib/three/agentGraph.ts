/**
 * 3D agent network: glass orbs (agents) connected by curved light paths with travelling pulses.
 * Pure Three.js, lazy-loaded by AgentScene.svelte so it never blocks first paint.
 *
 * - mode 'hero': plays a looping simulated run (plan → parallel research → verify → write)
 * - mode 'live': node states are driven by the real SSE event stream via setStates()
 *
 * Draw-call budget (~40): all connections are ONE merged mesh with per-vertex alpha, all
 * travelling pulses are ONE point cloud; only orbs are individual meshes.
 */
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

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
const PULSES_PER_EDGE = 3;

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
	intensity: number;
}

interface EdgeObj {
	from: string;
	to: string;
	curve: THREE.QuadraticBezierCurve3;
	color: THREE.Color;
	vStart: number; // vertex range inside the merged wire geometry
	vCount: number;
	activity: number;
	seed: number;
}

function glowTexture(): THREE.Texture {
	const c = document.createElement('canvas');
	c.width = c.height = 64;
	const g = c.getContext('2d')!;
	const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
	grd.addColorStop(0, 'rgba(255,255,255,1)');
	grd.addColorStop(0.25, 'rgba(255,255,255,0.45)');
	grd.addColorStop(0.6, 'rgba(255,255,255,0.08)');
	grd.addColorStop(1, 'rgba(255,255,255,0)');
	g.fillStyle = grd;
	g.fillRect(0, 0, 64, 64);
	const t = new THREE.CanvasTexture(c);
	t.colorSpace = THREE.SRGBColorSpace;
	return t;
}

/** Layout: a left→right pipeline with the researchers fanned out on an arc in depth. */
function layout(researchers: number): { id: string; kind: NodeKind; pos: THREE.Vector3; r: number }[] {
	const out: { id: string; kind: NodeKind; pos: THREE.Vector3; r: number }[] = [
		{ id: 'question', kind: 'question', pos: new THREE.Vector3(-5.6, 0.15, -0.4), r: 0.32 },
		{ id: 'planner', kind: 'planner', pos: new THREE.Vector3(-3.3, 0.35, 0.5), r: 0.5 }
	];
	const n = Math.max(1, Math.min(6, researchers));
	for (let i = 0; i < n; i++) {
		const t = n === 1 ? 0.5 : i / (n - 1);
		out.push({
			id: `r${i}`,
			kind: 'researcher',
			pos: new THREE.Vector3(-0.2 + Math.sin(t * Math.PI) * 0.6, 2.1 - t * 4.2, Math.cos((t - 0.5) * Math.PI) * 1.2 - 0.4),
			r: 0.38
		});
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
	let wire: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial> | null = null;
	let pulses: THREE.Points<THREE.BufferGeometry, THREE.PointsMaterial> | null = null;

	// ---------------------------------------------------------------- particles (1 draw call)
	const pCount = 360;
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
			new THREE.SphereGeometry(r, 32, 32),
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
			new THREE.TorusGeometry(r * 1.32, 0.011, 6, 64),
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

	function clearGraph() {
		for (const n of nodes.values()) {
			world.remove(n.group);
			n.group.traverse((o) => {
				const m = o as THREE.Mesh;
				m.geometry?.dispose?.();
				(m.material as THREE.Material | undefined)?.dispose?.();
			});
		}
		nodes.clear();
		for (const o of [wire, pulses]) {
			if (!o) continue;
			world.remove(o);
			o.geometry.dispose();
			o.material.dispose();
		}
		wire = null;
		pulses = null;
		edges = [];
	}

	function build(researchers: number) {
		clearGraph();
		for (const n of layout(researchers)) nodes.set(n.id, makeNode(n.id, n.kind, n.pos, n.r));
		const pairs: [string, string][] = [['question', 'planner']];
		const rs = [...nodes.values()].filter((n) => n.kind === 'researcher').map((n) => n.id);
		for (const r of rs) pairs.push(['planner', r]);
		for (const r of rs) pairs.push([r, 'critic']);
		pairs.push(['critic', 'writer']);

		// one merged tube mesh; per-vertex RGBA so each edge can glow independently
		const geos: THREE.BufferGeometry[] = [];
		let v = 0;
		pairs.forEach(([a, b], i) => {
			const p0 = nodes.get(a)!.base.clone();
			const p2 = nodes.get(b)!.base.clone();
			const mid = p0.clone().lerp(p2, 0.5);
			mid.z += 0.9;
			mid.y += (p2.y - p0.y) * 0.15 + 0.25;
			const curve = new THREE.QuadraticBezierCurve3(p0, mid, p2);
			const g = new THREE.TubeGeometry(curve, 36, 0.011, 5, false);
			const count = g.attributes.position.count;
			const color = new THREE.Color(KIND_COLOR[nodes.get(b)!.kind]);
			const rgba = new Float32Array(count * 4);
			for (let k = 0; k < count; k++) rgba.set([color.r, color.g, color.b, 0.1], k * 4);
			g.setAttribute('color', new THREE.BufferAttribute(rgba, 4));
			g.deleteAttribute('uv');
			g.deleteAttribute('normal');
			geos.push(g);
			edges.push({ from: a, to: b, curve, color, vStart: v, vCount: count, activity: 0, seed: i * 0.137 });
			v += count;
		});
		const merged = mergeGeometries(geos)!;
		geos.forEach((g) => g.dispose());
		wire = new THREE.Mesh(
			merged,
			new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false })
		);
		world.add(wire);

		// all pulses in one point cloud (RGBA per point → per-pulse fade)
		const n = edges.length * PULSES_PER_EDGE;
		const pg = new THREE.BufferGeometry();
		pg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(n * 3), 3));
		pg.setAttribute('color', new THREE.BufferAttribute(new Float32Array(n * 4), 4));
		pulses = new THREE.Points(
			pg,
			new THREE.PointsMaterial({
				map: glowTex,
				size: 0.34,
				vertexColors: true,
				transparent: true,
				depthWrite: false,
				sizeAttenuation: true
			})
		);
		world.add(pulses);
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
		if (pulses) {
			pulses.material.blending = blending;
			pulses.material.needsUpdate = true;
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
		const s: Record<string, NodeStatus> = { question: 'done' };
		s.planner = T < 1 ? 'idle' : T < 2.6 ? 'running' : 'done';
		let i = 0;
		for (const r of nodes.values()) {
			if (r.kind !== 'researcher') continue;
			const st = 2.6 + i++ * 0.35;
			s[r.id] = T < st ? 'idle' : T < st + 2.4 ? 'running' : 'done';
		}
		s.critic = T < 5.8 ? 'idle' : T < 7.6 ? 'running' : 'done';
		s.writer = T < 7.6 ? 'idle' : T < 10.2 ? 'running' : 'done';
		if (T > 11.4) for (const k of Object.keys(s)) if (k !== 'question') s[k] = 'idle';
		return s;
	}

	// ---------------------------------------------------------------- frame
	const mouse = new THREE.Vector2();
	const tmp = new THREE.Vector3();
	const tmp2 = new THREE.Vector3();
	let width = 1;
	let height = 1;
	const clock = new THREE.Clock();
	let raf = 0;
	let running = false;
	let lastFrame = 0;
	const minFrameMs = opts.mode === 'hero' ? 1000 / 30 : 1000 / 45; // gentle motion doesn't need 60 fps

	function tick(dt: number, t: number) {
		if (opts.mode === 'hero') {
			const s = heroStates(t);
			for (const n of nodes.values()) n.status = s[n.id] ?? 'idle';
		}
		const k = Math.min(1, dt * 2.5);
		world.rotation.y += (Math.sin(t * 0.18) * 0.16 + mouse.x * 0.22 - world.rotation.y) * k;
		world.rotation.x += (-0.06 + mouse.y * 0.1 - world.rotation.x) * k;
		particles.rotation.y = t * 0.012;

		const ki = Math.min(1, dt * 4);
		for (const n of nodes.values()) {
			const target =
				n.status === 'running' ? 1.6 + Math.sin(t * 5 + n.phase) * 0.5 : n.status === 'done' ? 0.95 : n.status === 'error' ? 1.2 : 0.18;
			n.intensity += (target - n.intensity) * ki;
			const col = n.status === 'error' ? ERROR_COLOR : KIND_COLOR[n.kind];
			n.core.material.emissive.setHex(col);
			n.core.material.color.setHex(col);
			n.core.material.emissiveIntensity = n.intensity;
			n.glow.material.color.setHex(col);
			n.glow.material.opacity = Math.min(1, (dark ? 0.18 : 0.22) + n.intensity * (dark ? 0.38 : 0.32));
			n.group.scale.setScalar(n.status === 'running' ? 1 + Math.sin(t * 5 + n.phase) * 0.05 : 1);
			const ringT = n.status === 'running' ? 0.85 : n.status === 'done' ? 0.25 : 0;
			n.ring.material.opacity += (ringT - n.ring.material.opacity) * ki;
			n.ring.rotation.z += dt * (n.status === 'running' ? 1.6 : 0.3);
			n.group.position.y = n.base.y + Math.sin(t * 0.8 + n.phase) * 0.06;
		}

		if (!wire || !pulses) return;
		const wc = wire.geometry.attributes.color as THREE.BufferAttribute;
		const pp = pulses.geometry.attributes.position as THREE.BufferAttribute;
		const pc = pulses.geometry.attributes.color as THREE.BufferAttribute;
		const ka = Math.min(1, dt * 3);
		edges.forEach((e, ei) => {
			const a = nodes.get(e.from)!;
			const b = nodes.get(e.to)!;
			const flowing = b.status === 'running' || (a.status === 'running' && b.status !== 'done');
			const target = flowing ? 1 : a.status === 'done' && b.status === 'done' ? 0.35 : 0;
			const prev = e.activity;
			e.activity += (target - e.activity) * ka;
			if (Math.abs(prev - e.activity) > 0.002 || t < 0.5) {
				const alpha = (dark ? 0.08 : 0.2) + e.activity * (dark ? 0.35 : 0.45);
				for (let v = e.vStart; v < e.vStart + e.vCount; v++) wc.setW(v, alpha);
				wc.needsUpdate = true;
			}
			for (let i = 0; i < PULSES_PER_EDGE; i++) {
				const idx = ei * PULSES_PER_EDGE + i;
				const u = (t * 0.45 + i / PULSES_PER_EDGE + e.seed) % 1;
				e.curve.getPoint(u, tmp);
				pp.setXYZ(idx, tmp.x, tmp.y, tmp.z);
				pc.setXYZW(idx, e.color.r, e.color.g, e.color.b, flowing ? Math.sin(u * Math.PI) * 0.95 : 0);
			}
		});
		pp.needsUpdate = true;
		pc.needsUpdate = true;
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
			tmp2.copy(tmp).addScaledVector(camera.up, n.shell.geometry.parameters.radius * 1.35);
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
		tick(0.5, opts.mode === 'hero' ? 9 : 1);
		renderer.render(scene, camera);
		updateLabels();
	}

	function loop(now: number) {
		if (!running) return;
		raf = requestAnimationFrame(loop);
		if (now - lastFrame < minFrameMs) return;
		lastFrame = now;
		const dt = Math.min(clock.getDelta(), 0.1);
		tick(dt, clock.elapsedTime);
		renderer.render(scene, camera);
		updateLabels();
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
		// distance that fits the pipeline (≈12.4 × 5.6 world units) in both directions
		const vHalf = THREE.MathUtils.degToRad(camera.fov / 2);
		const hHalf = Math.atan(Math.tan(vHalf) * camera.aspect);
		camera.position.set(0, 0.4, Math.max(6.25 / Math.tan(hHalf), 2.9 / Math.tan(vHalf)) + 0.3);
		camera.lookAt(0, 0, 0);
		camera.updateProjectionMatrix();
		if (opts.reducedMotion || !running) renderOnce();
	}
	let visible = true;
	const ro = new ResizeObserver(resize);
	ro.observe(canvas.parentElement!);
	const io = new IntersectionObserver(([e]) => {
		visible = e.isIntersecting;
		if (visible && ready) start();
		else stop();
	});
	io.observe(canvas);
	const onVis = () => (document.hidden ? stop() : visible && ready && start());
	document.addEventListener('visibilitychange', onVis);
	const onMove = (ev: PointerEvent) => {
		mouse.set((ev.clientX / window.innerWidth) * 2 - 1, (ev.clientY / window.innerHeight) * 2 - 1);
	};
	window.addEventListener('pointermove', onMove, { passive: true });

	build(opts.researchers);
	resize();
	// compile shaders without blocking the main thread (KHR_parallel_shader_compile where available)
	let ready = false;
	let disposed = false;
	renderer
		.compileAsync(scene, camera)
		.catch(() => undefined)
		.then(() => {
			if (disposed) return;
			ready = true;
			renderOnce();
			if (visible) start();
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
			disposed = true;
			stop();
			ro.disconnect();
			io.disconnect();
			document.removeEventListener('visibilitychange', onVis);
			window.removeEventListener('pointermove', onMove);
			clearGraph();
			pGeo.dispose();
			pMat.dispose();
			glowTex.dispose();
			envTex.dispose();
			pmrem.dispose();
			renderer.dispose();
		}
	};
}
