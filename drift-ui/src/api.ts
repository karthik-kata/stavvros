import type { ActionId, InboxItem, RepoInfo, Claims, DriftListItem, DriftRecord, Feedback, FlagReason, Graph, Overview, People, ScanReport, SourceView } from './types';

const BASE = '/api';

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  // The one place identity is sent. A real login would replace this header with a session or token.
  if (person) headers['X-Stavvros-Person'] = person;
  try {
    res = await fetch(`${BASE}${path}`, { headers, ...init });
  } catch {
    throw new Error('Cannot reach the drift service on port 8100. Start it with: uvicorn stavvros_drift.api:create_app --factory --port 8100');
  }
  if (!res.ok) {
    let detail = '';
    try { detail = (await res.json()).detail; } catch { /* not json */ }
    throw new Error(detail || `Request failed (HTTP ${res.status})`);
  }
  return res.json();
}
const post = <T>(path: string, body?: unknown) => call<T>(path, { method: 'POST', body: JSON.stringify(body ?? {}) });

const del = <T>(path: string) => call<T>(path, { method: 'DELETE' });

/** The repository every per-repo call is about. Set by App when the user picks one. */
let repo = '';
let person = '';
const r = (p: string) => `/repos/${encodeURIComponent(repo)}${p}`;

export const api = {
  setRepo: (id: string) => { repo = id; },
  setPerson: (id: string) => { person = id; },
  people: () => call<People>(r('/people')),
  inbox: () => call<InboxItem[]>(r('/inbox')),
  markRead: (id: string) => post<{ ok: boolean }>(r(`/inbox/${id}/read`)),
  assign: (id: string, to: string, note: string) => post<DriftRecord>(r(`/drifts/${id}/assign`), { to, note }),
  flag: (id: string, reason: FlagReason, comment: string) => post<DriftRecord>(r(`/drifts/${id}/flag`), { reason, comment }),
  settle: (id: string, uphold: boolean) => post<DriftRecord>(r(`/drifts/${id}/dispute`), { uphold }),
  sources: (id: string) => call<SourceView[]>(r(`/drifts/${id}/sources`)),
  edit: (id: string, s: SourceView, lines: string[]) => post<DriftRecord>(r(`/drifts/${id}/edit`), { path: s.path, start: s.start, end: s.end, lines, hash: s.hash }),
  flagClaim: (id: string, reason: FlagReason, comment: string) => post<{ ok: boolean }>(r(`/claims/${id}/flag`), { reason, comment }),
  overview: () => call<Overview>(r('/overview')),
  feedback: (f: Feedback) => post<{ ok: boolean }>(r('/feedback'), f),
  feedbackCsvUrl: () => `${BASE}${r('/feedback.csv')}`,
  labelsUrl: () => `${BASE}${r('/labels')}`,
  repos: () => call<RepoInfo[]>('/repos'),
  addRepo: (location: string, name?: string) => post<RepoInfo>('/repos', { location, name: name || undefined }),
  removeRepo: (id: string) => del<{ ok: boolean }>(`/repos/${encodeURIComponent(id)}`),
  lastScan: () => call<ScanReport>(r('/scan')),
  scan: () => post<ScanReport>(r('/scan')),
  reset: () => post<ScanReport>(r('/reset')),
  drifts: () => call<DriftListItem[]>(r('/drifts')),
  drift: (id: string) => call<DriftRecord>(r(`/drifts/${id}`)),
  decide: (id: string, action: ActionId, reason?: string) => post<DriftRecord>(r(`/drifts/${id}/decision`), { action, reason }),
  send: (id: string, edited?: Record<number, string[]>) => post<DriftRecord>(r(`/drifts/${id}/send`), { edited }),
  approve: (id: string) => post<DriftRecord>(r(`/drifts/${id}/approve`)),
  reopen: (id: string) => post<DriftRecord>(r(`/drifts/${id}/reopen`)),
  claims: () => call<Claims>(r('/claims')),
  graph: () => call<Graph>(r('/graph')),
};
