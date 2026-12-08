// Mirrors drift-service/stavvros_drift/models.py

export type Severity = 'critical' | 'high' | 'medium' | 'low';
export type Category = 'contract' | 'behavior' | 'events' | 'coverage' | 'integration';
export type DriftState = 'open' | 'change_drafted' | 'in_review' | 'issue_open' | 'disputed' | 'resolved' | 'dismissed' | 'invalid';
export type Role = 'admin' | 'developer' | 'lead' | 'pm' | 'exec';
export type FlagReason = 'misread_doc' | 'misread_code' | 'no_conflict' | 'wrong_severity' | 'other';
export type Density = 'compact' | 'detailed';
export type Engine = 'ast' | 'ast+llm';
export type ActionId = 'update_doc' | 'update_code' | 'dismiss';

export interface Person { id: string; name: string; role: string; team: string }
export interface Principal { person_id: string; name: string; role: Role; title: string; team: string; services: string[]; generic: boolean }
export interface People { switchable: boolean; me: Principal; people: Principal[] }
export interface Excerpt { path: string; start_line: number; highlight: number[]; lines: string[] }
export interface SideRef { path: string; line: number; label: string; owner: Person; excerpt: Excerpt }
export interface Hunk { line: number; remove: string[]; add: string[] }
export interface ProposedChange { target: 'doc' | 'code'; path: string; hunks: Hunk[]; reviewer: Person; notes: string[]; creates_file: boolean }
export interface Detection {
  engine: Engine; rule: string; confidence: number; reasoning: string;
  fact_ids: string[]; claim_id: string | null; llm_tasks: string[];
}
export interface Action { id: ActionId; label: string; primary: boolean }

export interface RiskSignal { level: 'value' | 'function' | 'contract' | 'service' | 'dependents'; points: number; reason: string }
export interface Risk { score: number; tier: 'high' | 'elevated' | 'low'; reasons: string[]; signals: RiskSignal[]; scorer: string; escalate_to: Severity | null }

export interface Finding {
  id: string; kind: string; category: Category; severity: Severity;
  title: string; doc_value: string; code_value: string; impact: string; service: string;
  doc: SideRef | null; code: SideRef | null; related: SideRef | null; callers: string[];
  detection: Detection; actions: Action[]; fixes: Partial<Record<ActionId, ProposedChange | null>>;
  risk: Risk | null;
}

export interface TimelineEvent { at: string; label: string; detail: string; pending: boolean; actor_id: string }
export interface Dispute { reason: FlagReason; comment: string; by: Person; at: string; prior_state: DriftState }
export interface ViewerInfo {
  relevant: boolean; involved: boolean; reason: string; next_step: string; allowed: string[];
  assignees: Person[]; assigned_to_me: boolean;
}
export interface Assignment { to: Person; by: Person; note: string; at: string }
export interface Message { id: string; to: string; by: Person; kind: 'assigned' | 'review_requested' | 'approved' | 'returned'; note: string; at: string; read: boolean }
export interface InboxItem extends Message { drift_id: string; title: string; severity: Severity; state: DriftState }
export interface SourceView {
  side: 'doc' | 'code' | 'related'; kind: 'doc' | 'code'; path: string; label: string; line: number;
  start: number; end: number; lines: string[]; hash: string; editable: boolean; editor_url: string; web_url: string | null;
}
export interface Issue { title: string; team: string; body: string }

export interface DriftRecord {
  finding: Finding; state: DriftState; first_seen: string;
  decision: ActionId | null; decided_by: Person | null; reason: string | null;
  change: ProposedChange | null; issue: Issue | null; timeline: TimelineEvent[];
  dispute: Dispute | null; viewer: ViewerInfo | null;
  assignment: Assignment | null; messages: Message[];
}

export interface DriftListItem {
  id: string; title: string; severity: Severity; category: Category; state: DriftState;
  service: string; doc_title: string | null; doc_value: string; code_value: string; engine: Engine; first_seen: string;
  team: string; risk: Risk | null; assigned_to: string; viewer: ViewerInfo | null;
}

export interface ScanReport {
  scanned_at: string; duration_ms: number; codebase: string; llm_backend: string;
  files_parsed: number; docs_parsed: number;
  facts: Record<string, number>; claims: Record<string, number>; llm_calls: Record<string, number>;
  findings: Record<string, number>; verified_claims: number; warnings: string[];
}

export interface DocClaim { id: string; kind: string; doc_path: string; line: number; section: string; text: string; source: 'parser' | 'llm' }
export interface VerifiedClaim { claim: DocClaim; doc_title: string; evidence: string; engine: Engine }
export interface Claims { verified: VerifiedClaim[]; unverified: DocClaim[]; flagged: string[] }

export interface TeamHealth {
  team: string; services: string[]; open: Record<Severity, number>; disputed: number; matching: number; differing: number;
  oldest: string | null; worst: { id: string; title: string; score: number; reason: string } | null;
}
export interface Overview { totals: { open: number; urgent: number; disputed: number; matching: number; differing: number; marked_wrong: number }; teams: TeamHealth[] }
export interface Feedback { text_amount: 'too_little' | 'about_right' | 'too_much'; usefulness: number; comment: string; screen: string; density: Density }

export interface GraphNode { id: string; type: 'service' | 'route' | 'doc'; label: string; detail: string; service?: string; services?: string[]; drift_ids: string[]; outside?: boolean }
export interface GraphEdge { id: string; source: string; target: string; kind: 'exposes' | 'documents' | 'calls' | 'event' | 'drift'; label?: string; drift_id?: string; severity?: Severity }
export interface Graph { nodes: GraphNode[]; edges: GraphEdge[] }

export interface RepoInfo {
  id: string; name: string; source: 'path' | 'git'; location: string; demo: boolean;
  added_at: string; last_scanned: string | null; open_drifts: number | null; error: string | null;
}
