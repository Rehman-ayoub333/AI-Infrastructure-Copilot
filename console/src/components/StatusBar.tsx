/**
 * Job · phase · connection · job picker.
 *
 * ══════════════════════════════════════════════════════════════════════════
 * THE CONNECTION DOT IS GREY. NEVER GREEN.
 * ══════════════════════════════════════════════════════════════════════════
 * `confirmed` emerald appears exactly once per session, at ground truth. A
 * green "connected" dot spends that colour in the first second on the least
 * interesting fact on screen, and by the time the reveal lands the eye has
 * been ignoring green for four minutes. Connected is NOMINAL, and nominal is
 * unlit — which is the same rule that makes a healthy worker grey.
 *
 * Disconnected is the exception, so disconnected is the one that lights up.
 *
 * This bar must not become the visual focus. It is furniture.
 */

import { JobPicker } from "./JobPicker";
import { cn } from "@/lib/utils";
import { selectors, useStore } from "@/store";

export function StatusBar({
  job,
  onJobChange,
}: {
  job: string;
  onJobChange: (job: string) => void;
}) {
  const connection = useStore(selectors.connection);
  const phase = useStore(selectors.phase);
  const run = useStore((s) => s.run);
  const error = useStore((s) => s.error);

  return (
    <header className="flex h-[56px] shrink-0 items-center gap-4 rounded-[8px] border border-hairline bg-panel px-3">
      <span className="text-[13px] font-medium tracking-wide text-fg uppercase">
        Infra Copilot
      </span>

      <JobPicker value={job} onChange={onJobChange} />

      {/* Baseline progress lives here as well as in its own panel: the
          presenter narrates this phase, and a number that only exists in one
          corner is a number nobody sees from ten metres. */}
      {phase ? (
        <span className="font-mono text-[12px] text-fg-secondary">{phase.label}</span>
      ) : null}

      {run ? (
        <span className="font-mono text-[12px] text-fg-tertiary">
          {run.gpu_count} workers · {run.speed}x
        </span>
      ) : null}

      {error ? <span className="font-mono text-[12px] text-warn">{error}</span> : null}

      <div className="ml-auto flex items-center gap-1.5" title={`stream ${connection}`}>
        <span
          className={cn(
            "size-1.5 rounded-full",
            // GREY when healthy. Amber only when something is actually wrong.
            connection === "open" ? "bg-nominal" : "bg-warn",
          )}
        />
        <span className="font-mono text-[11px] text-fg-tertiary">{connection}</span>
      </div>
    </header>
  );
}
