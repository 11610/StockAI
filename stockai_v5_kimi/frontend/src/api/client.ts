const API_BASE = import.meta.env.VITE_API_BASE || '';

async function fetchJSON<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${path} error: ${res.status} ${text}`);
  }
  return res.json();
}

export interface PipelineSummary {
  pipeline_id: string;
  date: string;
  status: string;
  current_stage: string;
  total_tokens: number;
  total_cost: number;
  created_at: string;
}

export interface PipelineState {
  pipeline_id: string;
  date: string;
  current_stage: string;
  current_phase: string;
  status: string;
  products: Record<string, any>;
  gate_results: any[];
  execution_log: ExecutionLogEntry[];
  retry_counts: Record<string, number>;
  audit_feedback: Record<string, string>;
  total_tokens: number;
  total_cost: number;
  metrics: Record<string, Record<string, number>>;
}

export interface ExecutionLogEntry {
  stage: string;
  action: string;
  phase: string;
  timestamp: string;
  [key: string]: any;
}

export const api = {
  listPipelines: (): Promise<PipelineSummary[]> =>
    fetchJSON('/api/v1/pipeline'),

  getPipeline: (id: string): Promise<PipelineState> =>
    fetchJSON(`/api/v1/pipeline/${id}/state`),

  triggerPipeline: (date: string): Promise<{ pipeline_id: string; status: string }> =>
    fetchJSON('/api/v1/pipeline', {
      method: 'POST',
      body: JSON.stringify({ date }),
    }),

  getHealth: (): Promise<any> =>
    fetchJSON('/api/v1/health'),
};
