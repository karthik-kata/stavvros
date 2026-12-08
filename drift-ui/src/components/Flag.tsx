import { useState } from 'react';
import type { FlagReason } from '../types';
import { Spinner } from './ui';

export const FLAG_REASONS: Record<FlagReason, string> = {
  misread_doc: 'Misread the doc', misread_code: 'Misread the code', no_conflict: 'These do not conflict',
  wrong_severity: 'Wrong severity', other: 'Something else',
};

/** "This is wrong": says Stavvros made a mistake. Different from dismissing a real but accepted drift. */
export function FlagForm({ onSubmit, onCancel }: { onSubmit: (reason: FlagReason, comment: string) => Promise<unknown>; onCancel: () => void }) {
  const [reason, setReason] = useState<FlagReason | null>(null);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  return (
    <form className="flex flex-col gap-2 rounded-lg border border-line bg-panel p-3 text-left" aria-label="Report as wrong"
      onSubmit={async (e) => { e.preventDefault(); if (!reason) return; setBusy(true); try { await onSubmit(reason, comment); } finally { setBusy(false); } }}>
      <fieldset className="min-w-0">
        <legend className="mb-1.5 text-[13px] font-medium">What did Stavvros get wrong?</legend>
        <div className="flex flex-wrap gap-1.5">
        {(Object.keys(FLAG_REASONS) as FlagReason[]).map((r) => (
          <label key={r} className={`cursor-pointer rounded-full border px-2.5 py-0.5 text-[12px] focus-within:border-accent ${reason === r ? 'border-ink bg-sunken' : 'border-line hover:border-ink'}`}>
            <input type="radio" name="flag-reason" className="sr-only" checked={reason === r} onChange={() => setReason(r)} />{FLAG_REASONS[r]}
          </label>
        ))}
        </div>
      </fieldset>
      <div className="flex flex-wrap gap-2">
        <input aria-label="Comment (optional)" value={comment} maxLength={2000} onChange={(e) => setComment(e.target.value)} placeholder="Comment (optional)"
          className="min-w-[160px] flex-1 rounded-md border border-line bg-panel px-3 py-1.5 outline-none focus:border-accent" />
        <button className="btn btn-primary" disabled={!reason || busy}>{busy && <Spinner />}Report</button>
        <button type="button" className="btn btn-ghost" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
