/**
 * One remediation step. Real ids, copyable command, risk chip.
 *
 * `automatable` is rendered ONLY on LOW-risk steps. The backend asserts that
 * invariant in build_runbook, and the console does not second-guess it — but it
 * also does not render an execute affordance on anything else, so a contract
 * violation upstream cannot become a dangerous button down here.
 *
 * Nothing executes. The affordance is a marker, not a trigger: a console that
 * could restart a training job from a hover is not a console anyone would
 * install.
 */

import { useState } from "react";
import { Badge, type BadgeTone } from "./ui/badge";
import { cn } from "@/lib/utils";
import type { RemediationStep } from "@/types";

const RISK_TONE: Record<RemediationStep["risk"], BadgeTone> = {
  low: "neutral",
  medium: "warn",
  high: "critical",
};

export function RunbookStep({ step }: { step: RemediationStep }) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    if (!step.command) return;
    try {
      await navigator.clipboard.writeText(step.command);
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    } catch {
      // Clipboard can be blocked by permissions policy. Silently doing nothing
      // is correct: the command is on screen and readable either way.
    }
  };

  return (
    <li className="flex flex-col gap-1 py-2">
      <div className="flex items-baseline gap-2">
        <span className="font-mono text-[12px] text-fg-tertiary">{step.order}</span>
        <span className="flex-1 text-[13px] leading-[18px] text-fg">{step.action}</span>
        <Badge tone={RISK_TONE[step.risk]}>{step.risk}</Badge>
        {step.automatable && step.risk === "low" ? (
          <Badge tone="neutral" className="opacity-70">
            auto
          </Badge>
        ) : null}
      </div>
      {step.command ? (
        <button
          onClick={copy}
          title="copy"
          className={cn(
            "w-full truncate rounded-[4px] border border-hairline bg-elevated px-2 py-1 text-left",
            "font-mono text-[12px] text-fg-secondary",
            "transition-colors duration-[--duration-micro] hover:border-strong hover:text-fg",
          )}
        >
          {copied ? "copied" : step.command}
        </button>
      ) : null}
      <p className="text-[12px] leading-[16px] text-fg-tertiary">{step.rationale}</p>
    </li>
  );
}
