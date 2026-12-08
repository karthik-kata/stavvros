import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeft, ChevronDown, ChevronUp, RotateCcw, X } from 'lucide-react';
import { api } from './api';
import type { Claims, Density, DriftListItem, Graph, InboxItem, People, RepoInfo, ScanReport } from './types';
import { DriftList, filterDrifts, tabOf, visibleDrifts, waitsOnMe, type Filter, type ListTab } from './components/DriftList';
import { FeedbackButton } from './components/FeedbackButton';
import { Help } from './components/Help';
import { Inbox, MESSAGE } from './components/Inbox';
import { Overview } from './components/Overview';
import { PersonPicker } from './components/PersonPicker';
import { DriftView } from './components/DriftView';
import { Matches } from './components/Matches';
import { RepoPicker } from './components/RepoPicker';
import { ScanStatus } from './components/ScanStatus';
import { DEFAULT_SPLIT, DETAIL_ONLY, LIST_ONLY, SplitPane, type Frac } from './components/SplitPane';
import { SystemMap } from './components/SystemMap';
import { Spinner } from './components/ui';

type View = 'drift' | 'overview' | 'map';
const VIEW_LABEL: Record<View, string> = { drift: 'Drift', overview: 'Overview', map: 'System map' };
const stored = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const store = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* ignore */ } };
// Each tab keeps its own person, so two tabs can play two people. `?as=maya` opens a tab as someone.
const tabPerson = () => { try { return sessionStorage.getItem('drift-person'); } catch { return null; } };
const keepPerson = (id: string) => { try { sessionStorage.setItem('drift-person', id); } catch { /* ignore */ } store('drift-person', id); };
const askedAs = new URLSearchParams(window.location.search).get('as');
if (askedAs) { try { sessionStorage.setItem('drift-person', askedAs); } catch { /* ignore */ } window.history.replaceState(null, '', window.location.pathname); }
const loadFrac = (): Frac => {
  try { const f = parseFloat(localStorage.getItem('drift-split') ?? ''); if (f >= 0 && f <= 1) return f; } catch { /* storage unavailable */ }
  return DEFAULT_SPLIT;
};

export default function App() {
  const [view, setView] = useState<View>('drift');
  const [items, setItems] = useState<DriftListItem[] | null>(null);
  const [report, setReport] = useState<ScanReport | null>(null);
  const [claims, setClaims] = useState<Claims | null>(null);
  const [graph, setGraph] = useState<Graph | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<ListTab>('decide');
  const [focus, setFocus] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [people, setPeople] = useState<People | null>(null);
  const [filter, setFilter] = useState<Filter>({ query: '', team: '' });
  const [density, setDensityState] = useState<Density>(() => (stored('drift-density') === 'detailed' ? 'detailed' : 'compact'));
  const setDensity = (d: Density) => { setDensityState(d); store('drift-density', d); };
  const [toast, setToast] = useState<string | null>(null);
  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), 5000);
    return () => window.clearTimeout(t);
  }, [toast]);
  const me = people?.me ?? null;
  const [frac, setFracState] = useState<Frac>(loadFrac);
  const [restore, setRestore] = useState<Frac>(() => { const f = loadFrac(); return f > 0 ? f : DEFAULT_SPLIT; });
  const setFrac = (f: Frac) => {
    setFracState(f);
    if (f > 0) setRestore(f);
    try { localStorage.setItem('drift-split', String(f)); } catch { /* ignore */ }
  };
  const mode = frac >= LIST_ONLY ? 'list' : frac <= DETAIL_ONLY ? 'focus' : 'split';
  const order = useMemo(() => (items ? visibleDrifts(filterDrifts(items, filter), tab) : []), [items, filter, tab]);
  const pos = selected ? order.findIndex((i) => i.id === selected) : -1;
  const step = useCallback((d: number) => { if (pos >= 0 && order[pos + d]) setSelected(order[pos + d].id); }, [order, pos]);
  /** In list-only mode a row opens the issue full-page (GitHub style); in split it just selects. */
  const pick = (id: string) => {
    setSelected(id);
    if (mode === 'list') setFrac(DETAIL_ONLY);
  };
  const leaveFocus = () => setFrac(restore);

  useEffect(() => {
    if (view !== 'drift' || mode === 'list') return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === 'j') step(1);
      else if (e.key === 'k') step(-1);
      else if (e.key === 'Escape' && mode === 'focus') leaveFocus();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  const [repos, setRepos] = useState<RepoInfo[]>([]);
  const [repoId, setRepoId] = useState<string | null>(null);
  const current = repos.find((r) => r.id === repoId) ?? null;
  const epoch = useRef(0);   // answers for a repository we've since left are dropped

  const refresh = useCallback(async () => {
    const mine = epoch.current;
    try {
      const [list, rep, cl, g] = await Promise.all([api.drifts(), api.lastScan(), api.claims(), api.graph()]);
      if (mine !== epoch.current) return;
      setItems(list); setReport(rep); setClaims(cl); setGraph(g); setError(null);
      setSelected((cur) => cur ?? list.find(waitsOnMe)?.id ?? list.find((i) => i.state === 'open' && (i.viewer?.relevant ?? true))?.id ?? null);
    } catch (e) {
      if (mine === epoch.current) setError((e as Error).message);
    }
  }, []);

  // The inbox is polled, so a request sent from another tab or browser shows up here within a few seconds.
  const [inbox, setInbox] = useState<InboxItem[]>([]);
  const seen = useRef<string | null>(null);
  const checkInbox = useCallback(async () => {
    const mine = epoch.current;
    try {
      const next = await api.inbox();
      if (mine !== epoch.current) return;
      setInbox(next);
      const signature = next.map((m) => `${m.id}:${m.read}`).join();
      if (seen.current !== null && seen.current !== signature) {
        const known = seen.current;
        const fresh = next.find((m) => !m.read && !known.includes(m.id));
        if (fresh) setToast(`${fresh.by.name} ${MESSAGE[fresh.kind]}: ${fresh.title}`);
        await refresh();
        setVersion((v) => v + 1);
      }
      seen.current = signature;
    } catch { /* the next poll, or the next action, will report a real outage */ }
  }, [refresh]);
  useEffect(() => {
    if (!people) return;
    checkInbox();
    const timer = window.setInterval(checkInbox, 3000);
    const back = () => { checkInbox(); refresh(); };
    window.addEventListener('focus', back);
    return () => { window.clearInterval(timer); window.removeEventListener('focus', back); };
  }, [people, checkInbox, refresh]);

  /** Look at the repository as one person: ask who is available, then load what they see. */
  const viewAs = useCallback(async (wanted?: string) => {
    epoch.current += 1;
    const mine = epoch.current;
    setItems(null); setPeople(null); setSelected(null); setInbox([]); seen.current = null; setFocus(null); setTab('decide'); setError(null);
    try {
      api.setPerson('');
      let who = await api.people();
      if (who.switchable) {
        const pick = [wanted, tabPerson(), stored('drift-person'), 'alex', who.people.find((p) => p.role === 'lead')?.person_id]
          .find((id) => id && who.people.some((p) => p.person_id === id));
        if (pick) { api.setPerson(pick); who = await api.people(); }
      }
      if (mine !== epoch.current) return;
      if (who.switchable) keepPerson(who.me.person_id);
      setPeople(who);
      setFilter({ query: '', team: '' });
      setView((v) => (who.me.role === 'exec' ? 'overview' : v === 'overview' ? 'drift' : v));
      await refresh();
    } catch (e) {
      if (mine === epoch.current) setError((e as Error).message);
    }
  }, [refresh]);

  const openRepo = useCallback((id: string) => {
    api.setRepo(id);
    store('drift-repo', id);
    setRepoId(id); setReport(null); setClaims(null); setGraph(null);
    viewAs();
  }, [viewAs]);

  /** Reload the repository list; open `selectId`, else keep the current one, else the last used, else the first. */
  const loadRepos = useCallback(async (selectId?: string) => {
    try {
      const list = await api.repos();
      setRepos(list);
      let saved: string | null = null;
      try { saved = localStorage.getItem('drift-repo'); } catch { /* ignore */ }
      const want = [selectId, repoId, saved].find((id) => id && list.some((r) => r.id === id)) ?? list[0]?.id;
      if (want && want !== repoId) openRepo(want);
      else if (!want) { setRepoId(null); setItems([]); setError('No repositories yet. Add one from the menu in the top bar.'); }
    } catch (e) {
      setError((e as Error).message);
    }
  }, [repoId, openRepo]);

  useEffect(() => { loadRepos(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);

  const scan = async (fn: () => Promise<ScanReport>) => {
    setScanning(true);
    try { await fn(); await refresh(); await loadRepos(); setVersion((v) => v + 1); } catch (e) { setError((e as Error).message); } finally { setScanning(false); }
  };

  const openDrift = (id: string) => {
    const it = items?.find((i) => i.id === id);
    if (it) setTab(tabOf(it));
    if (it && !filterDrifts([it], filter).length) setFilter({ query: '', team: '' });
    setSelected(id); setView('drift'); if (mode === 'list') setFrac(DEFAULT_SPLIT);
  };
  const reset = () => {
    if (!window.confirm('Reset the demo? This restores its files and clears every decision. Feedback and reports are kept.')) return;
    setSelected(null);
    scan(api.reset);
  };
  const views: View[] = me?.role === 'exec' || me?.role === 'admin' ? ['overview', 'drift', 'map'] : me?.role === 'lead' ? ['drift', 'overview', 'map'] : ['drift', 'map'];
  const openMessage = (m: InboxItem) => { api.markRead(m.drift_id).then(checkInbox).catch(() => {}); openDrift(m.drift_id); };
  const rev = (() => { const i = items?.find((x) => x.id === selected); return i ? `${i.state}|${i.assigned_to}` : ''; })();
  const screen = view === 'drift' ? (tab === 'matches' ? 'still true' : selected ? 'drift detail' : 'drift list') : VIEW_LABEL[view];
  const changed = () => { refresh(); loadRepos(); };

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-panel px-5 py-2.5">
        <div className="flex items-center gap-2.5">
          <span className="grid h-8 w-8 place-items-center rounded-md bg-ink font-display text-[17px] font-bold text-onink">S</span>
          <div className="font-display text-[16px] font-semibold">Stavvros</div>
        </div>
        <RepoPicker repos={repos} current={current} onSelect={openRepo} onChanged={loadRepos} />
        {people && <PersonPicker people={people} onSelect={viewAs} />}
        <nav className="flex items-center gap-1 text-[13px]" aria-label="Views">
          {views.map((v) => (
            <button key={v} onClick={() => setView(v)} aria-current={view === v ? 'page' : undefined}
              className={`rounded-md px-2.5 py-1.5 ${view === v ? 'bg-ink font-medium text-onink' : 'text-muted hover:bg-sunken hover:text-ink'}`}>
              {VIEW_LABEL[v]}
            </button>
          ))}
        </nav>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {people && <Inbox items={inbox} onOpen={openMessage} />}
          <ScanStatus report={report} scanning={scanning} onScan={() => scan(api.scan)} />
          <div role="group" aria-label="Amount of detail" className="flex rounded-md border border-line p-0.5 text-[12px]">
            {(['compact', 'detailed'] as const).map((d) => (
              <button key={d} aria-pressed={density === d} onClick={() => setDensity(d)}
                className={`rounded px-2 py-1 capitalize ${density === d ? 'bg-sunken text-ink' : 'text-muted hover:text-ink'}`}>{d}</button>
            ))}
          </div>
          {repoId && <FeedbackButton screen={screen} density={density} onSent={() => setToast('Feedback saved. Thank you.')} />}
          <Help />
          {current?.demo && (
            <button className="btn btn-ghost" title="Reset the demo: restore its files and clear decisions" aria-label="Reset demo" onClick={reset}>
              <RotateCcw size={14} /><span className="hidden 2xl:inline">Reset</span>
            </button>
          )}
        </div>
      </header>

      {error && (
        <div role="alert" className="flex items-center gap-3 border-b border-crit bg-crit-soft px-5 py-2 text-[13px] text-crit">
          <span className="min-w-0 flex-1">{error}</span>
          <button className="btn btn-ghost py-1" onClick={() => { setError(null); if (!items || !repoId) { if (repoId) viewAs(); else loadRepos(); } else refresh(); }}>Try again</button>
          <button aria-label="Dismiss message" onClick={() => setError(null)}><X size={14} /></button>
        </div>
      )}

      <main className="min-h-0 flex-1">
        {!items ? (
          <div className="grid h-full place-items-center">{error ? null : <Spinner label={`Scanning ${current?.name ?? ''}…`} />}</div>
        ) : view === 'drift' ? (
          <SplitPane frac={frac} onFrac={setFrac}
            left={(
              <>
                <DriftList items={items} selectedId={selected} onSelect={pick} tab={tab} filter={filter} onFilter={setFilter} me={me} density={density}
                  onTab={(t) => { setTab(t); if (t === 'matches') setSelected(null); }} verifiedCount={claims?.verified.length ?? 0}
                  unchecked={!!report && (!report.files_parsed || !report.docs_parsed)} />
                {mode === 'list' && tab === 'matches' && <Matches claims={claims} onFlagged={() => { refresh(); setToast('Reported. Thank you.'); }} />}
              </>
            )}
            right={
              <div className="flex min-h-full flex-col">
                {mode === 'focus' && (
                  <div className="sticky top-0 z-10 flex items-center gap-3 border-b border-line bg-panel px-5 py-2 text-[13px]">
                    <button className="flex items-center gap-1.5 text-muted hover:text-ink" onClick={leaveFocus}><ArrowLeft size={14} />All drifts</button>
                    <span className="ml-auto tabular-nums text-muted">{pos >= 0 ? `${pos + 1} of ${order.length}` : ''}</span>
                    <button className="btn btn-ghost px-1.5" aria-label="Previous drift" title="Previous (k)" disabled={pos <= 0} onClick={() => step(-1)}><ChevronUp size={14} /></button>
                    <button className="btn btn-ghost px-1.5" aria-label="Next drift" title="Next (j)" disabled={pos < 0 || pos >= order.length - 1} onClick={() => step(1)}><ChevronDown size={14} /></button>
                  </div>
                )}
                {tab === 'matches' ? <Matches claims={claims} onFlagged={() => { refresh(); setToast('Reported. Thank you.'); }} />
                  : selected ? <DriftView key={selected} id={selected} rev={`${rev}|${version}`} me={me} density={density} demo={!!current?.demo} onChanged={changed} onDone={setToast}
                      onShowOnMap={(n) => { setFocus(n); setView('map'); }} />
                  : <div className="grid h-full min-h-[240px] place-items-center text-muted">Select a drift</div>}
              </div>
            } />
        ) : view === 'overview' ? (
          <Overview version={version} onOpenDrift={openDrift} onOpenTeam={(team) => { setFilter({ query: '', team }); setTab('decide'); setSelected(null); setView('drift'); if (mode === 'focus') setFrac(DEFAULT_SPLIT); }} />
        ) : graph ? (
          <SystemMap graph={graph} drifts={items} focus={focus} onOpenDrift={openDrift} />
        ) : null}
      </main>
      <div role="status" aria-live="polite" className="pointer-events-none fixed bottom-4 left-1/2 z-50 -translate-x-1/2">
        {toast && <div className="rounded-lg border border-ok bg-panel px-4 py-2 text-[13px] shadow-[0_12px_32px_rgba(0,0,0,0.5)]">{toast}</div>}
      </div>
    </div>
  );
}
