import { UserRound } from 'lucide-react';
import type { People, Principal, Role } from '../types';

export const ROLE_LABEL: Record<Role, string> = { admin: 'Everything', developer: 'Developer', lead: 'Tech lead', pm: 'Product', exec: 'Leadership' };

const group = (p: Principal) => (p.role === 'exec' ? 'Leadership' : p.role === 'pm' ? 'Product' : p.team || 'People');
const option = (p: Principal) => `${p.name} · ${ROLE_LABEL[p.role]}${p.role === 'developer' && p.services.length ? ` (${p.services.join(', ')})` : ''}`;

/** "View as": shapes what is shown. Not a login; when real sign-in exists, `switchable` is false and only the name shows. */
export function PersonPicker({ people, onSelect }: { people: People; onSelect: (id: string) => void }) {
  return (
    <label className="flex items-center gap-2 rounded-md border border-line px-2.5 py-1 text-[13px]">
      <UserRound size={15} className="text-muted" />
      <span className="text-muted">{people.switchable ? 'View as' : ''}</span>
      {people.switchable ? (
        <select value={people.me.person_id} onChange={(e) => onSelect(e.target.value)} className="bg-panel py-0.5 font-medium outline-none">
          {[...new Set(people.people.map(group))].map((g) => (
            <optgroup key={g} label={g}>
              {people.people.filter((p) => group(p) === g).map((p) => <option key={p.person_id} value={p.person_id}>{option(p)}</option>)}
            </optgroup>
          ))}
        </select>
      ) : <span className="font-medium">{people.me.name}</span>}
    </label>
  );
}
