import { HelpCircle } from 'lucide-react';
import { ACTION_TERMS, CERTAINTY_TERMS, KIND_TERMS, RISK_TERMS, SEVERITY_TERMS, STATE_TERMS, type Entry } from '../glossary';
import { Popover } from './Popover';
import { STATE_LABEL } from './ui';

const SECTIONS: [string, Entry[]][] = [
  ['The basics', ACTION_TERMS],
  ['How sure it is', CERTAINTY_TERMS],
  ['Severity: how much harm', Object.values(SEVERITY_TERMS)],
  ['Risk: order within a severity', Object.values(RISK_TERMS)],
  ['Kinds of drift', Object.values(KIND_TERMS)],
  ['Where a drift stands', Object.entries(STATE_TERMS).map(([state, text]) => ({ name: STATE_LABEL[state as keyof typeof STATE_LABEL], text }))],
];
const KEYS: [string, string][] = [['j / k', 'Next / previous drift'], ['/', 'Search the list'], ['Esc', 'Back to all drifts'], ['Drag the divider', 'List, split or focus layout']];

export function Help() {
  return (
    <Popover title="Help" label={<HelpCircle size={14} />}>
      {() => (
        <div className="flex flex-col gap-3">
          <p className="text-muted">Any label with a dotted underline explains itself when clicked.</p>
          {SECTIONS.map(([title, entries], i) => (
            <details key={title} open={i < 2}>
              <summary className="cursor-pointer font-semibold">{title}</summary>
              <dl className="mt-2 flex flex-col gap-2 pl-3">{entries.map((e) => <div key={e.name}><dt className="font-medium">{e.name}</dt><dd className="text-muted">{e.text}</dd></div>)}</dl>
            </details>
          ))}
          <dl className="grid grid-cols-[110px_1fr] gap-y-1 border-t border-line pt-3 text-[12px]">
            {KEYS.map(([k, d]) => <div key={k} className="contents"><dt className="font-mono">{k}</dt><dd className="text-muted">{d}</dd></div>)}
          </dl>
        </div>
      )}
    </Popover>
  );
}
