import { Inbox as InboxIcon } from 'lucide-react';
import type { InboxItem } from '../types';
import { Popover } from './Popover';
import { SeverityChip, ago } from './ui';

export const MESSAGE: Record<InboxItem['kind'], string> = {
  assigned: 'asked you to take this',
  review_requested: 'sent you a fix to review',
  approved: 'approved the fix',
  returned: 'sent your fix back',
};

/** Requests addressed to the person you are viewing as. */
export function Inbox({ items, onOpen }: { items: InboxItem[]; onOpen: (item: InboxItem) => void }) {
  const unread = items.filter((i) => !i.read).length;
  return (
    <Popover title={`Inbox, ${unread} unread`} width={360}
      label={<><InboxIcon size={14} />Inbox{unread > 0 && <span className="rounded-full bg-drift px-1.5 text-[11px] font-semibold tabular-nums text-onink">{unread}</span>}</>}>
      {(close) => items.length === 0 ? <p className="text-muted">Nothing yet. Requests from your team appear here.</p> : (
        <ul className="flex flex-col gap-2">
          {items.map((m) => (
            <li key={m.id}>
              <button onClick={() => { close(); onOpen(m); }}
                className={`flex w-full flex-col gap-1 rounded-lg border px-3 py-2 text-left hover:border-ink ${m.read ? 'border-line opacity-70' : 'border-drift bg-drift-soft'}`}>
                <span className="flex items-baseline justify-between gap-2">
                  <span><span className="font-semibold">{m.by.name}</span> {MESSAGE[m.kind]}</span>
                  <span className="shrink-0 text-[11px] text-muted">{ago(m.at)}</span>
                </span>
                <span className="flex items-center gap-2"><SeverityChip severity={m.severity} /><span className="min-w-0 truncate">{m.title}</span></span>
                {m.note && <span className="text-[12.5px] text-ink-soft">“{m.note}”</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Popover>
  );
}
