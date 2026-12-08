import { useEffect, useState } from 'react';
import { ArrowLeft, Check, Cpu, FileText, Flag, Map as MapIcon, Send, Sparkles, Undo2, UserRound } from 'lucide-react';
import { api } from '../api';
import { CERTAINTY_TERMS, KIND_TERMS, RISK_TERMS, SEVERITY_TERMS, STATE_TERMS, WHO_TERMS } from '../glossary';
import type { ActionId, Density, DriftRecord, Finding, Person, Principal, ProposedChange } from '../types';
import { FLAG_REASONS, FlagForm } from './Flag';
import { SourceEditor } from './SourceEditor';
import { Term } from './Term';
import { CATEGORY_LABEL, CodeExcerpt, Disclosure, SeverityChip, Spinner, STATE_LABEL, ago, certainty, fileName, plain, time } from './ui';

const SIDE_LABELS: Record<string, [string, string]> = {
  broken_call: ['Caller uses', 'Service exposes'],
  undocumented_route: ['Docs', 'Code exposes'],
  fields_changed: ['Only in doc', 'Only in code'],
  enum_changed: ['Only in doc', 'Only in code'],
  event_not_consumed: ['Doc says', 'Code'],
  request_mismatch: ['Caller sends', 'Service expects'],
  response_mismatch: ['Caller reads', 'Service returns'],
  deprecated_call: ['Caller uses', 'Service says'],
  event_payload_mismatch: ['Listener reads', 'Publisher sends'],
  event_no_publisher: ['Listener waits for', 'Code'],
};
const PM_ACTIONS: Partial<Record<ActionId, string>> = { update_doc: 'Product is right: update the spec', update_code: 'Spec is right: ask for a code fix' };
const DISMISS_REASONS = ['Intentional, doc update scheduled', 'Internal route', 'False positive'];

export function DriftView({ id, rev, me, density, demo, onChanged, onDone, onShowOnMap }: {
  rev: string;           // changes when someone else moves this drift on
  me: Principal | null;
  density: Density;
  demo: boolean;
  onDone: (message: string) => void;
  id: string;
  onChanged: () => void;
  onShowOnMap: (nodeId: string) => void;
}) {
  const [rec, setRec] = useState<DriftRecord | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dismissing, setDismissing] = useState(false);
  const [reason, setReason] = useState('');
  const [editing, setEditing] = useState(false);
  const [edits, setEdits] = useState<Record<number, string>>({});
  const [flagging, setFlagging] = useState(false);
  const [delegating, setDelegating] = useState(false);

  useEffect(() => {
    setRec(null); setError(null); setDismissing(false); setReason(''); setEditing(false); setEdits({}); setFlagging(false); setDelegating(false);
    api.drift(id).then(setRec).catch((e) => setError(e.message));
  }, [id]);

  useEffect(() => { api.drift(id).then(setRec).catch(() => {}); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [rev]);

  const run = async (label: string, fn: () => Promise<DriftRecord>) => {
    setBusy(label); setError(null);
    try {
      const next = await fn();
      setRec(next);
      setEditing(false); setDismissing(false); setFlagging(false); setDelegating(false); setEdits({});
      onChanged();
      onDone(label === 'assign' ? `Sent to ${next.assignment?.to.name}` : `${STATE_LABEL[next.state]}${next.viewer?.next_step ? `. Next: ${next.viewer.next_step}` : ''}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  if (!rec) return <div className="grid h-full place-items-center">{error ? <p className="text-crit">{error}</p> : <Spinner label="Loading" />}</div>;
  const f = rec.finding;
  const pm = me?.role === 'pm';
  const can = (a: string) => rec.viewer?.allowed.includes(a) ?? true;
  const [leftLabel, rightLabel] = SIDE_LABELS[f.kind] ?? (pm ? ['Spec says', 'Product does'] : ['Doc says', 'Code does']);
  const actions = f.actions.filter((a) => can(a.id));
  // Drift between two pieces of code: both sides of the verdict point at source files.
  const betweenCode = !f.doc && (f.category === 'integration' || f.category === 'events');
  const where = (s: Finding['code']) => (s ? `${s.label.split(' · ')[0]} · ${fileName(s.path)} · line ${s.line}` : '');
  const closed = rec.state === 'resolved' || rec.state === 'dismissed' || rec.state === 'invalid';
  const approve = () => {
    if (!demo && !window.confirm(`This writes the change into your real files (${rec.change?.path}). Continue?`)) return;
    run('approve', () => api.approve(f.id));
  };

  return (
    <article className="mx-auto flex max-w-[860px] flex-col px-8 py-7">
      {/* ---------- Level 1: the verdict ---------- */}
      <div className="flex flex-wrap items-center gap-2 text-[12px] text-muted">
        <Term {...SEVERITY_TERMS[f.severity]}><SeverityChip severity={f.severity} /></Term>
        <Term name={KIND_TERMS[f.kind]?.name ?? CATEGORY_LABEL[f.category]} text={KIND_TERMS[f.kind]?.text ?? ''}>{CATEGORY_LABEL[f.category]}</Term>
        <span>·</span>
        <span>{rec.viewer?.reason || f.service}</span>
        {rec.state !== 'open' && <><span>·</span><Term name={STATE_LABEL[rec.state]} text={STATE_TERMS[rec.state]} className="font-medium text-ink">{STATE_LABEL[rec.state]}</Term></>}
      </div>
      <h1 className="mt-2 font-display text-[28px] font-semibold leading-tight">{f.title}</h1>

      <div className={`mt-5 grid grid-cols-2 overflow-hidden rounded-xl border border-line bg-panel ${closed ? 'opacity-60' : ''}`}>
        <Value label={leftLabel} value={plain(f.doc_value)} tone="doc"
          source={betweenCode ? where(f.code) : f.doc ? `${f.doc.label} · line ${f.doc.line}` : 'No document'} />
        <Value label={rightLabel} value={plain(f.code_value)} tone="code" border
          source={pm ? f.service : betweenCode ? where(f.related) : f.code ? `${fileName(f.code.path)} · line ${f.code.line}` : ''} />
      </div>
      <p className="mt-3 text-[15px] text-ink-soft">{f.impact}</p>

      {error && <p className="mt-4 rounded-md border border-crit bg-crit-soft px-3 py-2 text-[13px] text-crit">{error}</p>}

      {rec.assignment && !closed && (
        <p className="mt-4 flex flex-wrap items-center gap-2 rounded-md border border-line bg-panel px-3 py-2 text-[13px]">
          <UserRound size={14} className="text-drift" />
          <span className="font-medium">{rec.viewer?.assigned_to_me ? `${rec.assignment.by.name} asked you to take this` : `${rec.assignment.by.id === me?.person_id ? 'You' : rec.assignment.by.name} asked ${rec.assignment.to.name}`}</span>
          {rec.assignment.note && <span className="text-ink-soft">“{rec.assignment.note}”</span>}
        </p>
      )}

      {/* ---------- Level 1: what to do ---------- */}
      <div className="mt-6 mb-6">
        {rec.state === 'open' && !dismissing && (
          <div className="flex flex-col gap-2.5">
            <h2 className="text-[13px] font-semibold uppercase tracking-[0.06em] text-muted">{!actions.length ? rec.viewer?.next_step : betweenCode ? 'What to do' : 'Which is right?'}</h2>
            <div className="flex flex-wrap gap-2">
              {actions.map((a) => (
                <button key={a.id} disabled={!!busy}
                  className={`btn ${a.primary ? 'btn-primary' : a.id === 'dismiss' ? 'btn-ghost' : ''}`}
                  onClick={() => (a.id === 'dismiss' ? setDismissing(true) : run(a.id, () => api.decide(f.id, a.id as ActionId)))}>
                  {busy === a.id && <Spinner />}{(pm && PM_ACTIONS[a.id]) || a.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {rec.state === 'open' && dismissing && (
          <form className="flex flex-col gap-2" onSubmit={(e) => { e.preventDefault(); run('dismiss', () => api.decide(f.id, 'dismiss', reason)); }}>
            <label htmlFor="reason" className="text-[13px] font-medium">Why is this not a problem? The reason stays with the drift.</label>
            <div className="flex flex-wrap gap-1.5">
              {DISMISS_REASONS.map((r) => (
                <button type="button" key={r} onClick={() => setReason(r)} className={`rounded-full border px-2.5 py-0.5 text-[12px] ${reason === r ? 'border-ink' : 'border-line hover:border-ink'}`}>{r}</button>
              ))}
            </div>
            <div className="flex gap-2">
              <input id="reason" value={reason} onChange={(e) => setReason(e.target.value)} className="flex-1 rounded-md border border-line px-3 py-1.5 outline-none focus:border-accent" placeholder="Reason" />
              <button className="btn btn-primary" disabled={!reason.trim() || !!busy}>{busy && <Spinner />}Dismiss</button>
              <button type="button" className="btn btn-ghost" onClick={() => setDismissing(false)}>Cancel</button>
            </div>
          </form>
        )}

        {rec.state === 'change_drafted' && rec.change && (
          <ChangeCard change={rec.change} editing={editing} edits={edits} setEdits={setEdits}>
            {can('send') && <button className="btn btn-primary" disabled={!!busy}
              onClick={() => run('send', () => api.send(f.id, Object.fromEntries(Object.entries(edits).map(([k, v]) => [Number(k), v.split('\n')]))))}>
              {busy === 'send' && <Spinner />}{rec.change.reviewer.name === me?.name ? 'Send to your review' : `Send to ${rec.change.reviewer.name}`}
            </button>}
            {can('send') && <button className="btn" onClick={() => setEditing((v) => !v)}>{editing ? 'Done editing' : 'Edit'}</button>}
            {can('reopen') && <button className="btn btn-ghost" disabled={!!busy} onClick={() => run('reopen', () => api.reopen(f.id))}><ArrowLeft size={14} />Change decision</button>}
            {!can('send') && <span className="text-[13px] text-muted">{rec.viewer?.next_step}</span>}
          </ChangeCard>
        )}

        {(rec.state === 'in_review' || rec.state === 'issue_open' || rec.state === 'resolved' || rec.state === 'dismissed') && (
          <Progress rec={rec} busy={busy} can={can}
            onApprove={approve}
            onReopen={() => run('reopen', () => api.reopen(f.id))} />
        )}

        {(rec.state === 'disputed' || rec.state === 'invalid') && (
          <div className={`flex flex-col gap-3 rounded-xl border p-4 ${rec.state === 'disputed' ? 'border-warn bg-warn-soft' : 'border-line bg-sunken'}`}>
            <p className="font-medium">{rec.state === 'disputed' ? 'Reported as wrong' : 'Marked wrong'}{rec.dispute && ` by ${rec.dispute.by.name}: ${FLAG_REASONS[rec.dispute.reason].toLowerCase()}`}</p>
            {rec.dispute?.comment && <p className="text-[13.5px]">“{rec.dispute.comment}”</p>}
            <p className="text-[12.5px] text-muted">{rec.state === 'disputed' ? 'It stays open until a tech lead checks it.' : 'It reopens if the values change.'}</p>
            <div className="flex flex-wrap items-center gap-2">
              {can('resolve_dispute') && rec.state === 'disputed' && <>
                <button className="btn btn-primary" disabled={!!busy} onClick={() => run('uphold', () => api.settle(f.id, true))}>{busy === 'uphold' && <Spinner />}Confirm: Stavvros is wrong</button>
                <button className="btn" disabled={!!busy} onClick={() => run('reject', () => api.settle(f.id, false))}>{busy === 'reject' && <Spinner />}Reject: the drift is real</button>
              </>}
              {can('resolve_dispute') && rec.state === 'invalid' && <button className="btn" disabled={!!busy} onClick={() => run('reject', () => api.settle(f.id, false))}><Undo2 size={14} />Restore the drift</button>}
              {!can('resolve_dispute') && <span className="text-[13px]">{rec.viewer?.next_step}</span>}
            </div>
          </div>
        )}

        {delegating && rec.viewer?.assignees.length ? (
          <DelegateForm assignees={rec.viewer.assignees} service={f.service} busy={busy === 'assign'}
            onCancel={() => setDelegating(false)} onSubmit={(to, note) => run('assign', () => api.assign(f.id, to, note))} />
        ) : can('assign') && rec.viewer?.assignees.length ? (
          <button className="btn mr-2 mt-3 whitespace-nowrap" onClick={() => setDelegating(true)}><Send size={13} />{rec.assignment ? 'Reassign' : 'Delegate'}</button>
        ) : null}

        {can('flag') && rec.state !== 'disputed' && !delegating && (flagging ? (
          <div className="mt-3"><FlagForm onCancel={() => setFlagging(false)} onSubmit={(reason, comment) => run('flag', () => api.flag(f.id, reason, comment))} /></div>
        ) : (
          <button className="btn btn-ghost mt-3 whitespace-nowrap" onClick={() => setFlagging(true)}><Flag size={13} />This is wrong</button>
        ))}
      </div>

      {/* ---------- Level 2: evidence ---------- */}
      <Disclosure key={`${f.id}-${density}-${me?.role}`} title="Evidence" defaultOpen={density === 'detailed' && !pm} hint={[f.doc && `${fileName(f.doc.path)}:${f.doc.line}`, f.code && `${fileName(f.code.path)}:${f.code.line}`].filter(Boolean).join('  ·  ')}>
        <div className="grid gap-4 md:grid-cols-2">
          {f.doc && <Side title={f.doc.label} path={f.doc.path} owner={`${f.doc.owner.name}, ${f.doc.owner.team}`} icon={<FileText size={14} />}><CodeExcerpt ex={f.doc.excerpt} tone="doc" /></Side>}
          {f.code && <Side title={f.code.label} path={f.code.path} owner={`${f.code.owner.name}, ${f.code.owner.team}`} icon={<Cpu size={14} />}><CodeExcerpt ex={f.code.excerpt} tone="code" /></Side>}
          {f.related && <Side title={f.related.label} path={f.related.path} owner={`${f.related.owner.name}, ${f.related.owner.team}`} icon={<Cpu size={14} />}><CodeExcerpt ex={f.related.excerpt} tone="code" /></Side>}
        </div>
        {f.callers.length > 0 && (
          <ul className="mt-3 flex flex-col gap-1 text-[12.5px] text-ink-soft">
            {f.callers.map((c) => <li key={c} className="font-mono text-[12px]">{c}</li>)}
          </ul>
        )}
        <div className="mt-4"><SourceEditor rec={rec} onDrafted={(r) => run('edit', async () => r)} /></div>
        <button className="mt-3 inline-flex items-center gap-1 text-[12.5px] text-accent hover:underline" onClick={() => onShowOnMap(f.code ? f.detection.fact_ids[0] ?? `service:${f.service}` : `service:${f.service}`)}>
          <MapIcon size={13} /> Show on the system map
        </button>
      </Disclosure>

      {/* ---------- Level 3: how it was found ---------- */}
      <Disclosure title="How Stavvros found this" hint={`${certainty(f.detection.engine)}${f.risk ? ` · ${f.risk.tier} risk` : ''}`}>
        <HowFound f={f} plainOnly={pm} />
      </Disclosure>

      {rec.timeline.length > 1 && (
        <Disclosure title="History" hint={`${rec.timeline.length} events`}>
          <ol className="flex flex-col gap-2 text-[13px]">
            {rec.timeline.map((e, i) => (
              <li key={i} className="grid grid-cols-[64px_1fr] gap-3">
                <span className="text-muted tabular-nums">{e.pending ? 'pending' : time(e.at)}</span>
                <span>{e.label}{e.detail && <span className="text-muted"> · {e.detail}</span>}</span>
              </li>
            ))}
          </ol>
        </Disclosure>
      )}
    </article>
  );
}

function DelegateForm({ assignees, service, busy, onSubmit, onCancel }: {
  assignees: Person[]; service: string; busy: boolean; onSubmit: (to: string, note: string) => void; onCancel: () => void;
}) {
  const [to, setTo] = useState(assignees[0].id);     // the owner of the affected service comes first
  const [note, setNote] = useState('');
  return (
    <form className="mt-3 flex flex-col gap-2 rounded-xl border border-line bg-panel p-3" onSubmit={(e) => { e.preventDefault(); onSubmit(to, note); }}>
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        <label htmlFor="assignee" className="font-medium">Send to</label>
        <select id="assignee" value={to} onChange={(e) => setTo(e.target.value)} className="rounded-md border border-line bg-panel px-2 py-1 outline-none focus:border-accent">
          {assignees.map((a) => <option key={a.id} value={a.id}>{a.name} · {a.team}{a.team === service ? ' (owner)' : ''}</option>)}
        </select>
      </div>
      <div className="flex flex-wrap gap-2">
        <input aria-label="Note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note (optional)" maxLength={500}
          className="min-w-[160px] flex-1 rounded-md border border-line bg-transparent px-3 py-1.5 outline-none focus:border-accent" />
        <button className="btn btn-primary" disabled={busy}>{busy && <Spinner />}Send request</button>
        <button type="button" className="btn btn-ghost" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function Value({ label, value, source, tone, border }: { label: string; value: string; source: string; tone: 'doc' | 'code'; border?: boolean }) {
  return (
    <div className={`flex min-w-0 flex-col gap-1 px-5 py-4 ${border ? 'border-l border-line' : ''}`}>
      <span className="eyebrow">{label}</span>
      <span className={`break-words font-display text-[24px] font-semibold leading-tight ${tone === 'doc' ? 'text-drift' : 'text-accent'}`}>{value}</span>
      <span className="truncate text-[12px] text-muted">{source}</span>
    </div>
  );
}

function Side({ title, path, owner, icon, children }: { title: string; path: string; owner: string; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <div className="flex items-center gap-1.5 text-[13px] font-medium">{icon}{title}</div>
      <div className="truncate font-mono text-[11px] text-muted">{path} · {owner}</div>
      {children}
    </div>
  );
}

function ChangeCard({ change, editing, edits, setEdits, children }: {
  change: ProposedChange; editing: boolean; edits: Record<number, string>; setEdits: (e: Record<number, string>) => void; children: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-ink bg-panel p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">{change.creates_file ? 'New doc' : change.target === 'doc' ? 'Doc fix' : 'Code fix'} <span className="font-mono text-[12px] font-normal text-muted">{change.path}</span></h2>
        <span className="text-[12.5px] text-muted">Reviewer: <span className="text-ink">{change.reviewer.name}</span>, {change.reviewer.team}</span>
      </div>
      <div className="overflow-x-auto rounded-md border border-line font-mono text-[11.5px] leading-[1.65]">
        {change.hunks.map((h) => (
          <div key={h.line}>
            {h.remove.map((l, i) => <div key={`r${i}`} className="whitespace-pre-wrap break-words bg-crit-soft px-3">- {l}</div>)}
            {editing ? (
              <textarea aria-label={`New text for line ${h.line}`} className="block w-full resize-y bg-ok-soft px-3 py-1 outline-none" rows={Math.max(1, h.add.length)}
                value={edits[h.line] ?? h.add.join('\n')} onChange={(e) => setEdits({ ...edits, [h.line]: e.target.value })} />
            ) : (
              (edits[h.line]?.split('\n') ?? h.add).map((l, i) => <div key={`a${i}`} className="whitespace-pre-wrap break-words bg-ok-soft px-3">+ {l}</div>)
            )}
          </div>
        ))}
      </div>
      {change.notes.map((n) => <p key={n} className="text-[12.5px] text-muted">{n}</p>)}
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  );
}

function Progress({ rec, busy, can, onApprove, onReopen }: { rec: DriftRecord; busy: string | null; can: (a: string) => boolean; onApprove: () => void; onReopen: () => void }) {
  const reviewer = rec.change?.reviewer.name;
  const steps =
    rec.state === 'issue_open' ? ['Decided', 'Issue opened', 'Code fixed']
      : rec.state === 'dismissed' ? ['Decided', 'Dismissed']
      : ['Decided', `With ${reviewer ?? 'reviewer'}`, 'Merged'];
  const current = rec.state === 'in_review' ? 1 : rec.state === 'issue_open' ? 1 : steps.length;
  const message = {
    in_review: `Waiting for ${reviewer} to approve the fix.`,
    issue_open: `${rec.issue?.team} has an issue to fix the code.`,
    resolved: 'Docs and code agree. The last scan no longer finds this drift.',
    dismissed: `Dismissed by ${rec.decided_by?.name ?? 'someone'}: “${rec.reason}”. It will not come back on rescans.`,
  }[rec.state as 'in_review' | 'issue_open' | 'resolved' | 'dismissed'];

  return (
    <div className={`flex flex-col gap-3 rounded-xl border p-4 ${rec.state === 'resolved' ? 'border-ok bg-ok-soft' : rec.state === 'dismissed' ? 'border-line bg-sunken' : 'border-line bg-panel'}`}>
      <ol className="flex items-center gap-2 text-[12.5px]">
        {steps.map((s, i) => (
          <li key={s} className="flex items-center gap-2">
            <span className={`grid h-5 w-5 place-items-center rounded-full text-[11px] ${i < current ? 'bg-ok text-onink' : i === current ? 'border-2 border-drift text-drift' : 'border border-line text-muted'}`}>
              {i < current ? <Check size={12} /> : i + 1}
            </span>
            <span className={i <= current ? 'text-ink' : 'text-muted'}>{s}</span>
            {i < steps.length - 1 && <span className="h-px w-6 bg-line" />}
          </li>
        ))}
      </ol>
      <p className="text-[13.5px]">{message}</p>
      {rec.state === 'in_review' && rec.change && (
        <details className="text-[12.5px]">
          <summary className="cursor-pointer text-muted">The change ({rec.change.path})</summary>
          <div className="mt-2 overflow-x-auto rounded-md border border-line bg-panel font-mono text-[11.5px] leading-[1.65]">
            {rec.change.hunks.map((h) => (
              <div key={h.line}>
                {h.remove.map((l, i) => <div key={`r${i}`} className="bg-crit-soft px-3">- {l}</div>)}
                {h.add.map((l, i) => <div key={`a${i}`} className="bg-ok-soft px-3">+ {l}</div>)}
              </div>
            ))}
          </div>
        </details>
      )}
      <div className="flex flex-wrap gap-2">
        {rec.state === 'in_review' && can('approve') && (
          <button className="btn btn-primary" disabled={!!busy} onClick={onApprove}>
            {busy === 'approve' ? <Spinner /> : <Sparkles size={14} />}Approve and write to file
          </button>
        )}
        {rec.state === 'in_review' && !can('approve') && <span className="self-center text-[13px] text-muted">Only {reviewer} can approve.</span>}
        {rec.state !== 'resolved' && can('reopen') && (
          <button className="btn btn-ghost" disabled={!!busy} onClick={onReopen}><Undo2 size={14} />Reopen</button>
        )}
      </div>
    </div>
  );
}

function HowFound({ f, plainOnly }: { f: Finding; plainOnly: boolean }) {
  const llm = f.detection.engine === 'ast+llm';
  const steps: { who: 'AST' | 'Parser' | 'LLM'; text: string }[] = [];
  const certain = CERTAINTY_TERMS[llm ? 1 : 0];
  if (f.kind === 'rule_mismatch') {
    steps.push({ who: 'LLM', text: `Read the doc and pulled out a checkable claim: “${f.doc?.excerpt.lines[f.doc.line - f.doc.excerpt.start_line]?.replace(/^[-*\d.\s]+/, '')}”` });
    steps.push({ who: 'AST', text: `Found the code facts that could settle it: ${f.detection.fact_ids.map((x) => x.split(':')[2]).join(', ')}` });
    steps.push({ who: 'LLM', text: `Compared the two and judged them different (${Math.round(f.detection.confidence * 100)}% confident).` });
    steps.push({ who: 'LLM', text: f.detection.llm_tasks.includes('summarize_finding') ? 'Drafted the doc fix and wrote this summary.' : 'Drafted the doc fix.' });
  } else if (f.kind === 'undocumented_route') {
    steps.push({ who: 'AST', text: `Found ${f.code_value} in ${f.code ? fileName(f.code.path) : f.service}, and no doc lists it.` });
    steps.push({ who: 'LLM', text: `Rated how much that matters (${f.severity}) using the docs for ${f.service}.` });
  } else if (!f.doc) {
    steps.push({ who: 'AST', text: f.category === 'events' ? 'Read what every service publishes and listens to.' : 'Read the outbound HTTP calls in every service, and the routes and models they reach.' });
    steps.push({ who: 'AST', text: `Compared the two sides (rule ${f.detection.rule}).` });
  } else {
    steps.push({ who: 'Parser', text: f.doc ? `Read the ${f.doc.label} table or list at line ${f.doc.line}.` : 'Read outbound HTTP calls in every service.' });
    steps.push({ who: 'AST', text: `Compared it with ${f.detection.fact_ids.map((x) => x.split(':').slice(1, 3).join(' ')).join(', ') || 'the code'} (rule ${f.detection.rule}).` });
  }
  return (
    <div className="flex flex-col gap-4 text-[13px]">
      <p className="text-ink-soft">{f.detection.reasoning}</p>
      {f.risk && (
        <div>
          <h3 className="eyebrow mb-1">Why it ranks <Term {...RISK_TERMS[f.risk.tier]}>{f.risk.tier} risk</Term> ({f.risk.score} of 100)</h3>
          <ul className="list-disc pl-5">{f.risk.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      )}
      <p className="text-[12.5px] text-muted"><span className="font-medium text-ink">{certain.name}{llm ? ` · ${Math.round(f.detection.confidence * 100)}% confident` : ''}.</span> {certain.text}</p>
      {plainOnly ? null : <>
      <ol className="flex flex-col gap-2">
        {steps.map((s, i) => (
          <li key={i} className="grid grid-cols-[56px_1fr] items-start gap-3">
            <Term name={s.who} text={WHO_TERMS[s.who]}><span className={`chip w-[56px] justify-center ${s.who === 'LLM' ? 'bg-drift-soft text-drift' : 'bg-accent-soft text-accent'}`}>{s.who}</span></Term>
            <span>{s.text}</span>
          </li>
        ))}
      </ol>
      <dl className="grid grid-cols-[120px_1fr] gap-y-1 text-[12px] text-muted">
        <dt>Engine</dt><dd className="text-ink">{llm ? 'Static analysis + LLM' : 'Static analysis only (deterministic)'}</dd>
        <dt>Rule</dt><dd className="font-mono text-ink">{f.detection.rule}</dd>
        <dt>ID</dt><dd className="font-mono text-ink">{f.id}</dd>
      </dl>
      </>}
    </div>
  );
}

export { ago };
