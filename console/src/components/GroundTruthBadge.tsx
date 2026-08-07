/**
 * Act 5. THE ONLY EMERALD IN THE ENTIRE SESSION.
 *
 * `confirmed` green is used nowhere else — not for healthy workers, not for the
 * connection dot, not for a success toast. A colour a judge has not seen for
 * four minutes lands like a cymbal. Spend it once, here, and hold on it.
 *
 * A MISMATCH IS NEVER HIDDEN. If the derived label disagrees with the agent,
 * this renders in `warn` and says so. A confirmation badge that can only ever
 * confirm is worth nothing as evidence, and the one thing worse than being
 * wrong on stage is being caught hiding it.
 *
 * The label's provenance rides along: this dataset has no hand-annotated
 * incidents, every label is DERIVED by a stated method, and presenting a
 * derived label as authored would be the overclaim the whole project avoids.
 */

import { motion } from "motion/react";
import { Badge } from "./ui/badge";
import { cn } from "@/lib/utils";
import { motion as tokens } from "@/design/tokens";
import { duration } from "@/lib/format";
import { selectors, useStore } from "@/store";

export function GroundTruthBadge() {
  const groundTruth = useStore(selectors.groundTruth);
  if (groundTruth === null) return null;

  const match = groundTruth.matched && groundTruth.culprit_correct !== false;

  return (
    <motion.div
      initial={{ opacity: 0, transform: "translateY(8px)" }}
      animate={{ opacity: 1, transform: "translateY(0px)" }}
      transition={{ duration: tokens.beat, ease: tokens.easeExpoOut as unknown as number[] }}
      className={cn(
        "flex flex-wrap items-center gap-x-3 gap-y-1 rounded-[8px] border px-3 py-2",
        match ? "border-confirmed bg-confirmed/10" : "border-warn bg-warn/10",
      )}
    >
      <span
        className={cn(
          "font-mono text-[13px] font-medium tracking-wide uppercase",
          match ? "text-confirmed" : "text-warn",
        )}
      >
        {match ? "ground truth · match" : "ground truth · mismatch"}
      </span>

      {groundTruth.incident_id ? (
        <span className="font-mono text-[12px] text-fg-secondary">{groundTruth.incident_id}</span>
      ) : null}

      {groundTruth.time_to_detect_s !== undefined ? (
        <span className="font-mono text-[12px] text-fg-secondary">
          detected in {duration(groundTruth.time_to_detect_s)}
        </span>
      ) : null}

      {/* Not decoration. The label is derived, and it says so. */}
      {groundTruth.derived ? (
        <Badge tone="neutral" title={groundTruth.derivation_method}>
          derived label
        </Badge>
      ) : null}
    </motion.div>
  );
}
