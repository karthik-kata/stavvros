import { useEffect, useState } from 'react';
import { ExternalLink, Pencil } from 'lucide-react';
import { api } from '../api';
import type { DriftRecord, SourceView } from '../types';
import { Spinner } from './ui';

/** The files behind a drift: open them in your own tools, or edit here. Edits become a draft for review. */
export function SourceEditor({ rec, onDrafted }: { rec: DriftRecord; onDrafted: (r: DriftRecord) => void }) {
  const [sources, setSources] = useState<SourceView[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = rec.finding.id;

  const load = () => api.sources(id).then(setSources).catch((e) => setError(e.message));
  useEffect(() => { setOpen(null); setError(null); load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [id, rec.state]);

  const current = sources?.find((s) => s.side === open);
  const before = current?.lines.join('\n') ?? '';
  const save = async () => {
    if (!current) return;
    setBusy(true); setError(null);
    try { onDrafted(await api.edit(id, current, text.split('\n'))); setOpen(null); }
    catch (e) { setError((e as Error).message); load(); }
    finally { setBusy(false); }
  };

  if (!sources) return error ? <p className="text-[12.5px] text-crit">{error}</p> : <Spinner label="Loading sources" />;
  return (
    <div className="flex flex-col gap-2">
      <h3 className="eyebrow">Sources</h3>
      <ul className="flex flex-col gap-1.5">
        {sources.map((s) => (
          <li key={s.side} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px]">
            <span className="min-w-0 truncate font-mono text-[12px]">{s.path}:{s.line}</span>
            <a className="inline-flex items-center gap-1 text-accent hover:underline" href={s.editor_url}><ExternalLink size={12} />Open in VS Code</a>
            {s.web_url && <a className="inline-flex items-center gap-1 text-accent hover:underline" href={s.web_url} target="_blank" rel="noreferrer"><ExternalLink size={12} />View on GitHub</a>}
            {s.editable && open !== s.side && (
              <button className="inline-flex items-center gap-1 text-accent hover:underline" onClick={() => { setOpen(s.side); setText(s.lines.join('\n')); setError(null); }}><Pencil size={12} />Edit here</button>
            )}
          </li>
        ))}
      </ul>
      {current && (
        <div className="flex flex-col gap-2 rounded-lg border border-ink bg-panel p-3">
          <label htmlFor="source-text" className="text-[13px] font-medium">{current.path}, lines {current.start} to {current.end}</label>
          <textarea id="source-text" value={text} spellCheck={false} onChange={(e) => setText(e.target.value)} rows={Math.min(24, text.split('\n').length + 1)}
            className="resize-y overflow-x-auto whitespace-pre rounded-md border border-line bg-sunken p-2.5 font-mono text-[12px] leading-5 outline-none focus:border-accent" />
          {text !== before && <Preview before={current.lines} after={text.split('\n')} />}
          <div className="flex flex-wrap items-center gap-2">
            <button className="btn btn-primary" disabled={busy || text === before} onClick={save}>{busy && <Spinner />}Save as draft</button>
            <button className="btn btn-ghost" onClick={() => setOpen(null)}>Cancel</button>
            <span className="text-[12px] text-muted">Nothing is written until a reviewer approves.</span>
          </div>
        </div>
      )}
      {error && <p role="alert" className="text-[12.5px] text-crit">{error}</p>}
    </div>
  );
}

/** The changed block: common first and last lines are left out. */
function Preview({ before, after }: { before: string[]; after: string[] }) {
  let head = 0;
  while (head < Math.min(before.length, after.length) && before[head] === after[head]) head++;
  let tail = 0;
  while (tail < Math.min(before.length, after.length) - head && before[before.length - 1 - tail] === after[after.length - 1 - tail]) tail++;
  return (
    <div aria-label="Preview of the change" className="overflow-x-auto rounded-md border border-line font-mono text-[11.5px] leading-[1.65]">
      {before.slice(head, before.length - tail).map((l, i) => <div key={`r${i}`} className="whitespace-pre-wrap bg-crit-soft px-3">- {l}</div>)}
      {after.slice(head, after.length - tail).map((l, i) => <div key={`a${i}`} className="whitespace-pre-wrap bg-ok-soft px-3">+ {l}</div>)}
    </div>
  );
}
