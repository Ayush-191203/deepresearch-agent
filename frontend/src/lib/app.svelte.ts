/** App-wide singletons: server wake state, theme and local run history. */
import { api } from './api';
import type { RunSummary } from './types';

type ServerState = 'unknown' | 'checking' | 'waking' | 'ready' | 'down';

class Server {
	state = $state<ServerState>('unknown');
	wakingSince = $state<number | null>(null);
	llmConfigured = $state(true);
	private started = false;

	/** Pings /health. A sleeping Render free instance takes ~30-60 s to answer the first request. */
	async ensure() {
		if (this.started) return;
		this.started = true;
		this.state = 'checking';
		const slow = setTimeout(() => {
			if (this.state === 'checking') {
				this.state = 'waking';
				this.wakingSince = Date.now();
			}
		}, 1500);
		const deadline = Date.now() + 120_000;
		while (Date.now() < deadline) {
			try {
				const h = await api.health();
				clearTimeout(slow);
				this.llmConfigured = h.llm_configured;
				this.state = 'ready';
				return;
			} catch {
				if (this.state === 'checking') {
					this.state = 'waking';
					this.wakingSince ??= Date.now();
				}
				await new Promise((r) => setTimeout(r, 2500));
			}
		}
		this.state = 'down';
		this.started = false;
	}
}
export const server = new Server();

// ---------------------------------------------------------------- theme
type Theme = 'light' | 'dark';
class ThemeStore {
	value = $state<Theme>('dark');
	init() {
		this.value = document.documentElement.classList.contains('dark') ? 'dark' : 'light';
	}
	toggle() {
		this.value = this.value === 'dark' ? 'light' : 'dark';
		document.documentElement.classList.toggle('dark', this.value === 'dark');
		try {
			localStorage.setItem('theme', this.value);
		} catch {
			/* storage blocked */
		}
	}
}
export const theme = new ThemeStore();

// ---------------------------------------------------------------- history (kept in this browser)
const KEY = 'dra.history.v1';
class History {
	items = $state<RunSummary[]>([]);
	loaded = $state(false);

	load() {
		try {
			this.items = JSON.parse(localStorage.getItem(KEY) ?? '[]');
		} catch {
			this.items = [];
		}
		this.loaded = true;
	}
	private save() {
		try {
			localStorage.setItem(KEY, JSON.stringify(this.items.slice(0, 30)));
		} catch {
			/* storage blocked */
		}
	}
	upsert(s: Partial<RunSummary> & { id: string }) {
		const i = this.items.findIndex((x) => x.id === s.id);
		if (i >= 0) this.items[i] = { ...this.items[i], ...s };
		else this.items.unshift(s as RunSummary);
		this.save();
	}
	remove(id: string) {
		this.items = this.items.filter((x) => x.id !== id);
		this.save();
	}
	/** Refresh statuses from the server (only for ids this browser created). */
	async sync() {
		const ids = this.items.map((x) => x.id);
		try {
			const fresh = await api.listRuns(ids);
			for (const f of fresh) this.upsert(f);
		} catch {
			/* server asleep: keep local copy */
		}
	}
}
export const history = new History();
