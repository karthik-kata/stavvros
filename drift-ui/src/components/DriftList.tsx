import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Search, X } from 'lucide-react';
import { SEVERITY_TERMS } from '../glossary';
import type { Density, DriftListItem, Principal, Severity } from '../types';
import { SEV_BAR, SEV_LABEL, SEV_TEXT, STATE_LABEL, isActive, plain } from './ui';

export type ListTab = 'decide' | 'progress' | 'closed' | 'matches';
export interface Filter { query: string; team: string }

export function filterDrifts(items: DriftListItem[], f: Filter): DriftListItem[] {
  const q = f.query.trim().toLowerCase();
  return items.filter((i) => (!f.team || i.team === f.team)
    && (!q || [i.title, i.service, i.doc_title, i.team, i.doc_value, i.code_value].join(' ').toLowerCase().includes(q)));
}

/** The one-sentence summary, in terms of what this person can do. */
function headline(open: DriftListItem[], me: Principal | null, scoped: boolean) {
  const n = scoped && me?.role === 'lead' ? open.filter(waitsOnMe).length : open.length, s = n === 1 ? '' : 's';
  if (!n) return scoped ? 'Nothing waiting on you' : 'Docs and code agree';
  if (!scoped || !me || me.role === 'admin') return `${n} drift${s} to decide`;
  if (me.role === 'pm') return `${n} place${s} your specs differ from the product`;
  if (me.role === 'lead') return `${n} drift${s} need a decision`;
  return `${n} drift${s} affect your work`;
}

const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low'];

const may = (i: DriftListItem, ...actions: string[]) => actions.some((a) => i.viewer?.allowed.includes(a));
/** Handed to someone else and still with them. */
const delegated = (i: DriftListItem) => !!i.assigned_to && !i.viewer?.assigned_to_me && (i.state === 'open' || i.state === 'change_drafted');
/** Can this person move it forward right now: decide it, settle a report, or approve a fix? */
export const waitsOnMe = (i: DriftListItem) => (!delegated(i) && i.state === 'open' && may(i, 'update_doc', 'update_code', 'dismiss'))
  || (i.state === 'change_drafted' && !!i.viewer?.assigned_to_me)
  || (i.state === 'disputed' && may(i, 'resolve_dispute')) || (i.state === 'in_review' && may(i, 'approve'));
export const tabOf = (i: DriftListItem): Exclude<ListTab, 'matches'> => ((i.state === 'open' && !delegated(i)) || waitsOnMe(i) ? 'decide' : isActive(i.state) ? 'progress' : 'closed');

/** Drifts shown under a tab, in on-screen order (by severity). Used for prev/next in focus mode. */
export function visibleDrifts(items: DriftListItem[], tab: ListTab): DriftListItem[] {
  if (tab === 'matches') return [];
  const inTab = items.filter((i) => tabOf(i) === tab);
  return SEVERITIES.flatMap((sev) => inTab.filter((i) => i.severity === sev));
}

export function DriftList({
  items: all, selectedId, onSelect, tab, onTab, verifiedCount, filter, onFilter, me, density, unchecked,
}: {
  filter: Filter;
  onFilter: (f: Filter) => void;
  me: Principal | null;
  density: Density;
  items: DriftListItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  tab: ListTab;
  onTab: (t: ListTab) => void;
  verifiedCount: number;
  unchecked: boolean;     // the last scan had no code or no docs to compare
}) {
  // Rows morph continuously with the pane width: t=0 is the sidebar row (title + muted line),
  // t=1 is the table row (title + service / doc / state columns). Measured, so it also follows the snap animation.
  const root = useRef<HTMLDivElement>(null);
  const [t, setT] = useState(0);
  useEffect(() => {
    if (!root.current) return;
    const ro = new ResizeObserver(([e]) => setT(Math.min(1, Math.max(0, (e.contentRect.width - 520) / 220))));
    ro.observe(root.current);
    return () => ro.disconnect();
  }, []);

  const items = useMemo(() => filterDrifts(all, filter), [all, filter]);
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== '/' || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement).tagName)) return;
      e.preventDefault(); search.current?.focus();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const groups = useMemo(() => ({
    decide: items.filter((i) => tabOf(i) === 'decide'),
    progress: items.filter((i) => tabOf(i) === 'progress'),
    closed: items.filter((i) => tabOf(i) === 'closed'),
  }), [items]);

  const tabs: { id: ListTab; label: string; n: number }[] = [
    { id: 'decide', label: 'To decide', n: groups.decide.length },
    { id: 'progress', label: 'In progress', n: groups.progress.length },
    { id: 'closed', label: 'Closed', n: groups.closed.length },
    { id: 'matches', label: 'Still true', n: verifiedCount },
  ];
  const shown = tab === 'matches' ? [] : groups[tab];
  const critical = groups.decide.filter((i) => i.severity === 'critical').length;
  const everyone = me?.role === 'admin' || me?.role === 'exec';
  const scoped = !everyone && !filter.team && !filter.query;
  const ordered = SEVERITIES.flatMap((sev) => groups.decide.filter((i) => i.severity === sev));
  const first = ordered.find(waitsOnMe) ?? ordered[0];
  const others = scoped && me?.role === 'lead' ? groups.decide.filter((i) => !waitsOnMe(i)).length : 0;

  return (
    <div ref={root} className="flex min-h-full flex-col bg-panel">
      {/* Level 0 summary: one sentence */}
      <div className="px-5 pb-3 pt-5">
        <h1 className="font-display text-[22px] font-semibold leading-tight">
          {unchecked && !all.length ? 'Nothing could be checked' : headline(groups.decide, me, scoped)}
        </h1>
        <p className="mt-1 text-[13px] text-muted">
          {critical > 0 ? <span className="mr-2 font-medium text-crit">{critical} critical</span> : null}
          {unchecked && !all.length ? 'Open “Scanned” at the top to see why' : first ? <button className="text-left hover:text-ink hover:underline" onClick={() => onSelect(first.id)}>Start with: {first.title}</button> : 'Nothing to decide here'}
          {others > 0 && <span> · {others} more affect you</span>}
        </p>
        <div className="mt-3 flex items-center gap-2">
          <label className="flex min-w-0 flex-1 items-center gap-1.5 rounded-md border border-line px-2 py-1 focus-within:border-accent">
            <Search size={13} className="shrink-0 text-muted" />
            <input ref={search} aria-label="Search drifts" placeholder="Search" value={filter.query}
              onChange={(e) => onFilter({ ...filter, query: e.target.value })} className="w-full min-w-0 bg-transparent text-[13px] outline-none" />
          </label>
          {filter.team && (
            <button className="btn btn-ghost py-1" onClick={() => onFilter({ ...filter, team: '' })} aria-label={`Clear team filter ${filter.team}`}>{filter.team}<X size={12} /></button>
          )}
        </div>
      </div>
      <div role="tablist" className="no-scrollbar flex gap-3 overflow-x-auto border-b border-line px-5 text-[13px]">
        {tabs.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => onTab(t.id)}
            className={`-mb-px flex items-center gap-1 whitespace-nowrap border-b-2 pb-2 ${tab === t.id ? 'border-ink font-semibold text-ink' : 'border-transparent text-muted hover:text-ink'}`}>
            {t.label}<span className="tabular-nums text-muted">{t.n}</span>
          </button>
        ))}
      </div>

      <div className="flex-1 pb-4">
        {tab !== 'matches' && shown.length === 0 && (
          <div className="flex flex-col items-center gap-2 px-6 py-16 text-center text-muted">
            <Check size={20} className="text-ok" />
            {filter.query ? `No drift matches “${filter.query}” in this tab.` : tab === 'decide' ? 'Nothing left to decide.' : tab === 'progress' ? 'No fixes in progress.' : 'Nothing closed yet.'}
          </div>
        )}
        {SEVERITIES.map((sev) => {
          const rows = shown.filter((i) => i.severity === sev);
          if (!rows.length) return null;
          return (
            <section key={sev}>
              <h2 title={SEVERITY_TERMS[sev].text} className={`px-5 pb-1 pt-4 font-mono text-[11px] uppercase tracking-[0.08em] ${SEV_TEXT[sev]}`}>
                {SEV_LABEL[sev]} · {rows.length}
              </h2>
              <ul>
                {rows.map((i) => (
                  <li key={i.id}>
                    <button
                      onClick={() => onSelect(i.id)}
                      aria-current={i.id === selectedId}
                      className={`relative flex w-full items-center py-2.5 pl-6 pr-5 text-left transition-colors ${i.id === selectedId ? 'bg-accent-soft' : 'hover:bg-sunken/70'}`}
                    >
                      <span className={`absolute bottom-2 left-2.5 top-2 w-[3px] rounded-full ${SEV_BAR[i.severity]}`} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium leading-snug">{i.title}</span>
                        <span className="block overflow-hidden truncate text-[12px] text-muted" style={{ maxHeight: 18 * (1 - t), opacity: 1 - t * 1.6 }}>
                          {i.viewer?.reason || i.service}{i.doc_title ? ` · ${i.doc_title}` : ''}{tab !== 'decide' || i.state !== 'open' ? ` · ${STATE_LABEL[i.state]}` : ''}
                        </span>
                        {density === 'detailed' && (
                          <span className="mt-0.5 block truncate text-[12px]">
                            <span className="text-drift">{plain(i.doc_value)}</span><span className="text-muted"> → </span><span className="text-accent">{plain(i.code_value)}</span>
                            {i.viewer?.next_step && <span className="text-muted"> · {i.viewer.next_step}</span>}
                          </span>
                        )}
                      </span>
                      <span className="flex shrink-0 gap-4 overflow-hidden whitespace-nowrap text-[12.5px] text-muted"
                        style={{ width: t * 400, opacity: t, marginLeft: t * 16 }} aria-hidden={t < 0.5}>
                        <span className="w-[100px] truncate">{i.service}</span>
                        <span className="w-[150px] truncate">{i.doc_title ?? ''}</span>
                        <span className="w-[100px] truncate text-right">{STATE_LABEL[i.state]}</span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>
    </div>
  );
}
