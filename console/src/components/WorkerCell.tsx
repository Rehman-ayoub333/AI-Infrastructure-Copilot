/**
 * One worker in the cohort grid.
 *
 * NOMINAL IS UNLIT. A healthy worker is grey — not green. Painting healthy
 * green trains the eye to ignore colour, so when something finally is wrong the
 * warning competes with nine greens for attention (DESIGN.md rule 1).
 *
 * Colour is never the only signal: the ring, the rank label and the divergence
 * figure all carry the same information, because roughly 8% of men have some
 * colour vision deficiency and a judging panel is large enough for that to be a
 * real consideration rather than a checkbox.
 *
 * Memoised on its own props. The grid re-renders at 10 Hz; a cell whose value
 * has not moved must not repaint with it.
 */

import { memo } from "react";
import { cn } from "@/lib/utils";
import { signedPercent } from "@/lib/format";
import type { WorkerStatus } from "@/store";

export interface WorkerCellProps {
  rank: number;
  status: WorkerStatus;
  divergencePct: number | null;
}

const STATUS: Record<WorkerStatus, { cell: string; ring: string; text: string }> = {
  nominal: { cell: "border-hairline bg-elevated", ring: "", text: "text-fg-tertiary" },
  warn: { cell: "border-warn bg-warn/10", ring: "ring-2 ring-warn/60", text: "text-warn" },
  critical: {
    cell: "border-critical bg-critical/10",
    ring: "ring-2 ring-critical/60",
    text: "text-critical",
  },
  confirmed: {
    cell: "border-confirmed bg-confirmed/10",
    ring: "ring-2 ring-confirmed/70",
    text: "text-confirmed",
  },
};

export const WorkerCell = memo(function WorkerCell({
  rank,
  status,
  divergencePct,
}: WorkerCellProps) {
  const s = STATUS[status];
  return (
    <div
      className={cn(
        "flex flex-col justify-between rounded-[4px] border p-2",
        "transition-colors duration-[--duration-panel] ease-[--ease-expo-out]",
        s.cell,
        s.ring,
      )}
      // The rank is visible in the cell as text; this is for screen readers and
      // for anyone reading the DOM during debugging.
      aria-label={`worker rank ${rank}, ${status}`}
    >
      {/* WORKER IDS ARE VISIBLE IN THE CELL. A grid of anonymous squares makes
          the presenter say "the third one along"; a grid of labelled cells lets
          them say "rank 0" and lets the audience verify it against the
          diagnosis panel. */}
      <span className="font-mono text-[11px] leading-none text-fg-secondary">r{rank}</span>
      <span className={cn("font-mono text-[13px] leading-none tabular-nums", s.text)}>
        {divergencePct === null ? "—" : signedPercent(divergencePct)}
      </span>
    </div>
  );
});
