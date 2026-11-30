export type RunStatus =
	| 'planning'
	| 'awaiting_approval'
	| 'researching'
	| 'writing'
	| 'done'
	| 'failed';

export interface SubQuestion {
	id: string;
	question: string;
	rationale: string;
}

export interface Source {
	id: string;
	url: string;
	title: string;
	domain: string;
	snippet: string;
	credibility: number;
	credibility_label: 'high' | 'medium' | 'low';
	credibility_reasons: string[];
	fetched: boolean;
}

export type Verdict = 'supported' | 'partial' | 'unsupported' | 'pending';

export interface Evidence {
	id: string;
	subquestion_id: string;
	claim: string;
	quote: string;
	source_id: string;
	quote_found: boolean;
	verdict: Verdict;
	verdict_reason: string;
}

export interface Usage {
	prompt_tokens: number;
	completion_tokens: number;
	llm_calls: number;
	cost_usd: number;
}

export interface ReportSource {
	n: number;
	source_id: string;
	url: string;
	title: string;
	domain: string;
	credibility_label: string;
	quotes: string[];
}

export interface Report {
	markdown: string;
	sources: ReportSource[];
	cited_sentence_ratio: number;
	dropped_citations: number;
	unverified_claims: number;
}

export interface RunEvent {
	seq: number;
	type: string;
	ts: string;
	node: string | null;
	data: Record<string, any>;
}

export interface RunSummary {
	id: string;
	question: string;
	status: RunStatus;
	created_at: string;
	updated_at: string;
	cost_usd: number;
	total_tokens: number;
	latency_s: number | null;
	is_demo?: boolean;
}

export interface RunDetail extends RunSummary {
	plan: SubQuestion[];
	sources: Record<string, Source>;
	evidence: Evidence[];
	report: Report | null;
	usage: Usage;
	error: string | null;
	events: RunEvent[];
}

export interface ToolCall {
	tool: 'search' | 'fetch';
	query?: string;
	url?: string;
	ok?: boolean;
	cached?: boolean;
	results?: number;
	error?: string;
}

export type NodeStatus = 'idle' | 'running' | 'done' | 'error';

export interface WorkerRound {
	round: number;
	query: string;
	status: NodeStatus;
	toolCalls: ToolCall[];
	sourceIds: string[];
	evidenceIds: string[];
	seconds?: number;
	error?: string;
}

export interface Worker {
	sq: SubQuestion;
	rounds: WorkerRound[];
}

export interface CriticLoop {
	loop: number;
	status: NodeStatus;
	supported?: number;
	partial?: number;
	unsupported?: number;
	requeries?: string[];
	notes?: string[];
}
