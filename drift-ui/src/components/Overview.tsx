import { useEffect, useState } from 'react';
import { api } from '../api';
import type { Overview as Data, Severity } from '../types';
import { SEV_CHIP, SEV_LABEL, Spinner, ago } from './ui';

const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low'];

/** Health per team, for people who steer rather than fix. Every number leads to the drifts behind it. */
export function Overview({ version, onOpenDrift, onOpenTeam }: { version: number; onOpenDrift: (id: string) => void; onOpenTeam: (team: string) => void }) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.overview().then((d) => { setData(d); setError(null); }).catch((e) => setError(e.message)); }, [version]);
  if (!data) return <div className="grid h-full place-items-center">{error ? <p role="alert" className="text-crit">{error}</p> : <Spinner label="Loading" />}</div>;
  const t = data.totals;
  const share = (m: number, d: number) => (m + d ? `${Math.round((100 * m) / (m + d))}%` : '–');
  const top = data.teams.find((x) => x.worst);
  return (
    <div className="h-full overflow-y-auto">
      <article className="mx-auto flex max-w-[960px] flex-col gap-6 px-8 py-7">
        <div>
          <h1 className="font-display text-[28px] font-semibold leading-tight">{t.urgent ? `${t.urgent} urgent drift${t.urgent === 1 ? '' : 's'}${data.teams.length > 1 ? ` across ${data.teams.filter((x) => x.open.critical + x.open.high).length} teams` : ` in ${data.teams[0]?.team}`}` : 'Nothing urgent'}</h1>
          {top?.worst && (
            <p className="mt-1 text-ink-soft">Start with {top.team}: <button className="text-accent hover:underline" onClick={() => onOpenDrift(top.worst!.id)}>{top.worst.title}</button>. {top.worst.reason}.</p>
          )}
        </div>
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Tile label="Open drifts" value={String(t.open)} />
          <Tile label="Documented claims that hold" value={share(t.matching, t.differing)} hint={`${t.matching} of ${t.matching + t.differing}`} />
          <Tile label="Awaiting a check" value={String(t.disputed)} hint="reported as wrong" />
          <Tile label="Confirmed mistakes" value={String(t.marked_wrong)} hint="by Stavvros" />
        </dl>
        <div className="overflow-x-auto rounded-lg border border-line bg-panel">
          <table className="w-full text-left text-[13px]">
            <thead className="eyebrow border-b border-line"><tr>{['Team', 'Open', 'Claims that hold', 'Oldest', 'Riskiest'].map((h) => <th key={h} className="px-4 py-2 font-medium">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-line">
              {data.teams.map((x) => (
                <tr key={x.team} className="align-top">
                  <td className="px-4 py-3"><button className="text-left font-medium text-accent hover:underline" onClick={() => onOpenTeam(x.team)}>{x.team}</button><div className="text-[12px] text-muted">{x.services.join(', ')}</div></td>
                  <td className="px-4 py-3"><div className="flex flex-wrap gap-1">{SEVERITIES.filter((s) => x.open[s]).map((s) => <span key={s} className={`chip ${SEV_CHIP[s]}`}>{x.open[s]} {SEV_LABEL[s]}</span>)}{!SEVERITIES.some((s) => x.open[s]) && <span className="text-muted">None</span>}</div></td>
                  <td className="px-4 py-3 tabular-nums">{share(x.matching, x.differing)}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-muted">{x.oldest ? ago(x.oldest) : '–'}</td>
                  <td className="px-4 py-3">{x.worst ? <button className="text-left hover:underline" onClick={() => onOpenDrift(x.worst!.id)}>{x.worst.title}</button> : <span className="text-muted">–</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </article>
    </div>
  );
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="card flex flex-col gap-1 px-4 py-3">
      <dt className="text-[12px] text-muted">{label}</dt>
      <dd className="font-display text-[26px] font-semibold leading-none">{value}</dd>
      {hint && <span className="text-[11.5px] text-muted">{hint}</span>}
    </div>
  );
}
