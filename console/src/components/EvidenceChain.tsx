/**
 * The evidence chain. THE ONLY SCROLLING ELEMENT IN THE CONSOLE.
 *
 * Entries stagger in at 40ms — fast enough not to feel sluggish, slow enough
 * not to read as a glitch. The stagger is diegetic: each entry really was a
 * separate tool call against DuckDB, so the sequence encodes work that actually
 * happened. It is not a fade-in for decoration.
 *
 * The animation is keyed to the chain's identity, not to every parent render,
 * so a cost tick does not restart the whole cascade mid-reveal.
 */

import { AnimatePresence, motion } from "motion/react";
import { EvidenceEntry } from "./EvidenceEntry";
import { motion as tokens } from "@/design/tokens";
import type { Evidence } from "@/types";

export function EvidenceChain({ evidence }: { evidence: Evidence[] }) {
  if (evidence.length === 0) {
    return (
      <p className="font-mono text-[12px] text-fg-tertiary">
        no evidence gathered yet
      </p>
    );
  }

  return (
    <ol className="min-h-0 divide-y divide-hairline overflow-y-auto pr-1">
      <AnimatePresence initial={false}>
        {evidence.map((entry, i) => (
          <motion.div
            key={`${entry.step}-${entry.tool}`}
            initial={{ opacity: 0, transform: "translateY(6px)" }}
            animate={{ opacity: 1, transform: "translateY(0px)" }}
            transition={{
              duration: tokens.panel,
              delay: i * tokens.stagger,
              ease: tokens.easeExpoOut as unknown as number[],
            }}
          >
            <EvidenceEntry entry={entry} />
          </motion.div>
        ))}
      </AnimatePresence>
    </ol>
  );
}
