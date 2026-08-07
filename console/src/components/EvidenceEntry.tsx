/**
 * One step in the agent's evidence chain.
 *
 * CONTRADICTIONS RENDER MORE PROMINENTLY THAN CONFIRMATIONS, not less.
 *
 * An agent that only ever shows supporting evidence looks like a system
 * narrating a conclusion it had already reached. An agent visibly discarding
 * its own hypothesis is the single most convincing thing on screen, and it is
 * the direct answer to "is this just a wrapper?". So a ✗ entry gets a brighter
 * marker and a struck-through tool label rather than being greyed out.
 */

import { memo } from "react";
import { cn } from "@/lib/utils";
import type { Evidence } from "@/types";

export const EvidenceEntry = memo(function EvidenceEntry({ entry }: { entry: Evidence }) {
  const contradicts = !entry.supports_hypothesis;

  return (
    <li className="flex gap-2 py-1.5">
      <span
        className={cn(
          "mt-[2px] w-3 shrink-0 text-center font-mono text-[12px] leading-none",
          contradicts ? "text-warn" : "text-fg-tertiary",
        )}
        aria-label={contradicts ? "did not support the hypothesis" : "supported the hypothesis"}
      >
        {contradicts ? "✗" : "✓"}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-[11px] text-fg-tertiary">{entry.step}</span>
          <span
            className={cn(
              "font-mono text-[12px]",
              contradicts ? "text-warn line-through decoration-warn/50" : "text-fg-secondary",
            )}
          >
            {entry.tool}
          </span>
        </div>
        <p
          className={cn(
            "text-[13px] leading-[18px]",
            contradicts ? "text-fg" : "text-fg-secondary",
          )}
        >
          {entry.finding}
        </p>
      </div>
    </li>
  );
});
