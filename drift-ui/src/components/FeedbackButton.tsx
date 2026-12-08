import { useState } from 'react';
import { MessageSquare } from 'lucide-react';
import { api } from '../api';
import type { Density, Feedback } from '../types';
import { Popover } from './Popover';
import { Spinner } from './ui';

const AMOUNTS: [Feedback['text_amount'], string][] = [['too_little', 'Too little'], ['about_right', 'About right'], ['too_much', 'Too much']];

/** What a person thinks of the screen in front of them. Stored with the screen, their role and the density. */
export function FeedbackButton({ screen, density, onSent }: { screen: string; density: Density; onSent: () => void }) {
  return (
    <Popover title="Give feedback on this screen" label={<><MessageSquare size={14} /><span className="hidden xl:inline">Feedback</span></>}>
      {(close) => <Form screen={screen} density={density} done={() => { close(); onSent(); }} />}
    </Popover>
  );
}

function Form({ screen, density, done }: { screen: string; density: Density; done: () => void }) {
  const [amount, setAmount] = useState<Feedback['text_amount'] | null>(null);
  const [useful, setUseful] = useState<number | null>(null);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pill = (on: boolean) => `cursor-pointer rounded-md border px-2.5 py-1 text-center text-[12.5px] focus-within:border-accent ${on ? 'border-ink bg-sunken' : 'border-line hover:border-ink'}`;
  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!amount || !useful) return;
    setBusy(true); setError(null);
    try { await api.feedback({ text_amount: amount, usefulness: useful, comment, screen, density }); done(); }
    catch (err) { setError((err as Error).message); setBusy(false); }
  };
  return (
    <form onSubmit={send} className="flex flex-col gap-3">
      <fieldset>
        <legend className="mb-1.5 font-medium">The amount of text on this screen is</legend>
        <div className="flex gap-1.5">{AMOUNTS.map(([v, l]) => <label key={v} className={`flex-1 ${pill(amount === v)}`}><input type="radio" name="amount" className="sr-only" checked={amount === v} onChange={() => setAmount(v)} />{l}</label>)}</div>
      </fieldset>
      <fieldset>
        <legend className="mb-1.5 font-medium">How useful is it for your work?</legend>
        <div className="flex gap-1.5">{[1, 2, 3, 4, 5].map((n) => <label key={n} className={`flex-1 ${pill(useful === n)}`}><input type="radio" name="useful" className="sr-only" checked={useful === n} onChange={() => setUseful(n)} />{n}</label>)}</div>
        <div className="mt-1 flex justify-between text-[11px] text-muted"><span>Not at all</span><span>Very</span></div>
      </fieldset>
      <textarea aria-label="Comment" placeholder="What was missing, confusing or in the way?" value={comment} maxLength={2000} rows={3} onChange={(e) => setComment(e.target.value)}
        className="resize-y rounded-md border border-line bg-panel px-3 py-1.5 outline-none focus:border-accent" />
      {error && <p role="alert" className="text-crit">{error}</p>}
      <div className="flex items-center justify-between gap-2">
        <span className="flex gap-3 text-[12px]">
          <a className="text-accent hover:underline" href={api.feedbackCsvUrl()}>Export feedback</a>
          <a className="text-accent hover:underline" href={api.labelsUrl()} target="_blank" rel="noreferrer">Export reports</a>
        </span>
        <button className="btn btn-primary" disabled={!amount || !useful || busy}>{busy && <Spinner />}Send</button>
      </div>
    </form>
  );
}
