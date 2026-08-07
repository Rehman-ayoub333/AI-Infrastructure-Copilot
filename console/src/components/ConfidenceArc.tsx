/**
 * Confidence as an arc, not a bar.
 *
 * A bar reads as a progress indicator — "78% done". An arc reads as a gauge,
 * which is what this is.
 *
 * NEVER ROUNDS UP, and never de-emphasises a low number. The measured mean
 * stated confidence is 0.50 against 60% accuracy (AI_AGENT_DESIGN section 9),
 * and that CALIBRATION is the strongest claim the agent has. Displaying 0.55 as
 * "60%" would quietly destroy it. A visibly honest 55% is worth more than a
 * flattering 60%.
 */

import { semantic } from "@/design/tokens";
import { confidence as fmt } from "@/lib/format";

const SIZE = 76;
const STROKE = 6;
const R = (SIZE - STROKE) / 2;
const CIRC = 2 * Math.PI * R;
/** Three-quarter arc, opening at the bottom. */
const SWEEP = 0.75;

export function ConfidenceArc({ value, accent }: { value: number; accent?: string }) {
  const clamped = Math.max(0, Math.min(1, value));
  const track = CIRC * SWEEP;

  return (
    <div className="flex flex-col items-center gap-1">
      <svg width={SIZE} height={SIZE} viewBox={`0 0 ${SIZE} ${SIZE}`} aria-hidden>
        <g transform={`rotate(135 ${SIZE / 2} ${SIZE / 2})`}>
          <circle
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={R}
            fill="none"
            stroke={semantic.nominal}
            strokeWidth={STROKE}
            strokeDasharray={`${track} ${CIRC}`}
            strokeLinecap="round"
            opacity={0.35}
          />
          <circle
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={R}
            fill="none"
            stroke={accent ?? semantic.agent}
            strokeWidth={STROKE}
            strokeDasharray={`${track * clamped} ${CIRC}`}
            strokeLinecap="round"
            style={{
              transition: "stroke-dasharray var(--duration-reveal) var(--ease-expo-out)",
            }}
          />
        </g>
        <text
          x="50%"
          y="52%"
          textAnchor="middle"
          dominantBaseline="middle"
          fill="currentColor"
          className="fill-fg font-mono tabular-nums"
          style={{ fontSize: 20 }}
        >
          {fmt(clamped)}
        </text>
      </svg>
      <span className="text-[11px] tracking-wide text-fg-tertiary uppercase">confidence</span>
    </div>
  );
}
