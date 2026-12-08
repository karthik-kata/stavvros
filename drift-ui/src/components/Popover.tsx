import { useEffect, useRef, useState, type ReactNode } from 'react';

/** A top-bar button with a panel. Closes on outside click or Escape. */
export function Popover({ label, title, children, width = 340 }: { label: ReactNode; title: string; children: (close: () => void) => ReactNode; width?: number }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const click = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); } };
    document.addEventListener('mousedown', click);
    document.addEventListener('keydown', key, true);
    return () => { document.removeEventListener('mousedown', click); document.removeEventListener('keydown', key, true); };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button className="btn btn-ghost" title={title} aria-label={title} aria-expanded={open} onClick={() => setOpen((v) => !v)}>{label}</button>
      {open && (
        <div role="dialog" aria-label={title} style={{ width }} className="absolute right-0 top-11 z-40 max-h-[75vh] overflow-y-auto rounded-xl border border-ink bg-panel p-4 text-[13px] shadow-[0_12px_32px_rgba(0,0,0,0.5)]">
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}
