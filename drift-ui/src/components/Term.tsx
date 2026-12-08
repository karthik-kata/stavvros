import { useEffect, useRef, useState, type ReactNode } from 'react';

/** A label that explains itself when clicked. It adds no text to the screen until asked. */
export function Term({ name, text, children, className = '' }: { name: string; text: string; children: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const click = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); } };
    document.addEventListener('mousedown', click);
    document.addEventListener('keydown', key, true);
    return () => { document.removeEventListener('mousedown', click); document.removeEventListener('keydown', key, true); };
  }, [open]);
  return (
    <span ref={ref} className={`relative inline-flex ${className}`}>
      <button type="button" title={`What does “${name}” mean?`} aria-expanded={open} onClick={() => setOpen((v) => !v)}
        className="cursor-help underline decoration-dotted decoration-muted underline-offset-4">
        {children}
      </button>
      {open && (
        <span role="note" className="absolute left-0 top-full z-40 mt-1.5 block w-[260px] rounded-lg border border-ink bg-panel p-3 text-left font-sans text-[12.5px] font-normal normal-case leading-snug tracking-normal text-ink shadow-[0_12px_32px_rgba(0,0,0,0.5)]">
          <span className="mb-1 block font-semibold">{name}</span>
          {text}
        </span>
      )}
    </span>
  );
}
