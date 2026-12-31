import type { ReactNode } from "react";
import type { Review } from "@/lib/schemas";
import { VERDICT_WORDS } from "@/lib/words";

export type Point = (ids: Iterable<number>) => void;

/** One claim. Pointing at it lights up its payments on the map. */
export function Finding({ claim, ids, onPoint, children }: { claim: string; ids: number[]; onPoint: Point; children?: ReactNode }) {
  return (
    <button type="button" onPointerEnter={() => onPoint(ids)} onPointerLeave={() => onPoint([])} onFocus={() => onPoint(ids)} onBlur={() => onPoint([])}
      className="w-full rounded border border-line bg-panel px-4 py-3 text-left leading-relaxed transition-colors hover:border-link focus-visible:border-link">
      {claim}
      {ids.length > 0 && (
        <span className="mt-1 block font-mono text-xs text-muted">
          {ids.slice(0, 5).map((id) => `#${id}`).join(" ")}{ids.length > 5 && ` and ${ids.length - 5} more`}
        </span>
      )}
      {children}
    </button>
  );
}

const STYLES = { holds: "bg-note text-note-text", weak: "border border-muted text-ink", wrong: "border border-alarm text-alarm" };

export function Verdict({ check }: { check: Review["checks"][number] }) {
  return (
    <span className="mt-3 flex flex-wrap items-start gap-x-3 gap-y-1 border-t border-line pt-3 text-sm">
      <span className={`shrink-0 rounded px-2 leading-6 font-medium ${STYLES[check.verdict]}`}>{VERDICT_WORDS[check.verdict]}</span>
      <span className="min-w-52 flex-1 text-muted">{check.reason}</span>
    </span>
  );
}
