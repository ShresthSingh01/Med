import type {
  AnalyticsSummary,
  AnalyzeResponse,
  AuthSession,
  BlindTaskItem,
  GraphPayload,
  ReviewQueueItem,
  RoleName,
  SampleDiscussion,
} from '../types/api';

const BASE = '/api/v1';

let currentSession: AuthSession | null = null;

export function getStoredSession(): AuthSession | null {
  return currentSession;
}

export async function loginRole(actorId: string, role: RoleName): Promise<AuthSession> {
  const res = await fetch(`${BASE}/auth/session`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ actor_id: actorId, role }),
  });
  if (!res.ok) throw new Error('Failed to create session');
  const data = await res.json();
  currentSession = {
    access_token: data.access_token,
    actor_id: data.actor_id,
    role: data.role,
  };
  return currentSession;
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  };
  if (init.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (currentSession?.access_token) {
    headers['Authorization'] = `Bearer ${currentSession.access_token}`;
  }
  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err?.detail?.message || err?.detail || msg;
    } catch {
      // ignore json parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => apiFetch<{ status: string; active_ner: string; research_notice: string }>('/health'),
  samples: () => apiFetch<{ samples: SampleDiscussion[] }>('/samples'),
  analyze: (payload: {
    text: string;
    source_type: 'manual_demo' | 'cadec_sample';
    source_doc_key?: string;
    store_source_text: boolean;
    ner_backend: 'auto' | 'baseline' | 'transformer';
  }) => apiFetch<AnalyzeResponse>('/analyze', { method: 'POST', body: JSON.stringify(payload) }),
  analyticsSummary: (sourceType?: string) =>
    apiFetch<AnalyticsSummary>(`/analytics/summary${sourceType ? `?source_type=${encodeURIComponent(sourceType)}` : ''}`),
  graphRelations: (params: {
    includeUnreviewed: boolean;
    includeUncertain: boolean;
    includeRejected: boolean;
    relationLabel?: string;
  }) => {
    const q = new URLSearchParams({
      include_unreviewed: String(params.includeUnreviewed),
      include_uncertain: String(params.includeUncertain),
      include_rejected: String(params.includeRejected),
    });
    if (params.relationLabel) q.set('relation_label', params.relationLabel);
    return apiFetch<GraphPayload>(`/analytics/relations?${q.toString()}`);
  },
  modelMetrics: () => apiFetch<any>('/models/metrics'),
  reviewQueue: (reviewState = 'PENDING') =>
    apiFetch<{ total: number; items: ReviewQueueItem[] }>(`/reviews/queue?review_state=${encodeURIComponent(reviewState)}`),
  submitReview: (payload: {
    relation_id: string;
    decision: 'ACCEPT' | 'REJECT' | 'CORRECT';
    corrected_label: string;
    corrected_assertion: string;
    corrected_temporal: string;
    corrected_outcome: string;
    notes?: string;
  }) => apiFetch<any>('/reviews', { method: 'POST', body: JSON.stringify(payload) }),
  createBatchJob: (splitName: 'train' | 'dev' | 'test', limit: number, nerBackend: 'auto' | 'baseline' | 'transformer') =>
    apiFetch<any>('/batch-jobs', {
      method: 'POST',
      body: JSON.stringify({ dataset_name: 'CADECv2', split_name: splitName, limit, ner_backend: nerBackend }),
    }),
  getBatchJob: (jobId: string) => apiFetch<any>(`/batch-jobs/${jobId}`),
  seedBlindTasks: (splitName: 'train' | 'dev' | 'test', limit: number) =>
    apiFetch<{ created: number }>('/annotations/seed', {
      method: 'POST',
      body: JSON.stringify({ split_name: splitName, limit }),
    }),
  listBlindTasks: (blind: boolean) =>
    apiFetch<{ tasks: BlindTaskItem[]; label_definitions: Record<string, string> }>(`/annotations/tasks?blind=${blind}`),
  submitBlindAnnotation: (
    taskId: string,
    payload: {
      annotator_alias?: string;
      relation_label: string;
      assertion_label: string;
      temporal_label: string;
      outcome_label: string;
      evidence_start: number;
      evidence_end: number;
      notes?: string;
    }
  ) => apiFetch<any>(`/annotations/tasks/${taskId}/submit`, { method: 'POST', body: JSON.stringify(payload) }),
  adjudicateTask: (
    taskId: string,
    payload: {
      relation_label: string;
      assertion_label: string;
      temporal_label: string;
      outcome_label: string;
      evidence_start: number;
      evidence_end: number;
      adjudication_notes?: string;
    }
  ) => apiFetch<any>(`/annotations/tasks/${taskId}/adjudicate`, { method: 'POST', body: JSON.stringify(payload) }),
  annotationIaa: () =>
    apiFetch<{
      total_tasks: number;
      dual_annotated_count: number;
      adjudicated_count: number;
      relation_cohens_kappa: number | null;
      assertion_cohens_kappa: number | null;
    }>('/annotations/iaa'),
  exportUrl: (format: 'json' | 'csv', includeRawText: boolean) =>
    `${BASE}/analytics/export?format=${format}&include_raw_text=${includeRawText}`,
  downloadExport: async (format: 'json' | 'csv', includeRawText: boolean) => {
    const headers: Record<string, string> = {};
    if (currentSession?.access_token) {
      headers['Authorization'] = `Bearer ${currentSession.access_token}`;
    }
    const res = await fetch(`${BASE}/analytics/export?format=${format}&include_raw_text=${includeRawText}`, { headers });
    if (!res.ok) throw new Error(`Export failed (${res.status})`);
    return res.blob();
  },
};
