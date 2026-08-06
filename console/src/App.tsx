/**
 * Layout only. No logic, no store subscriptions beyond `act`.
 *
 * Instrument bento — see docs/DESIGN.md section 4 for the grid and section 6
 * for what each act looks like.
 *
 *   ┌──────────────────────────────────────────────────────────────────┐
 *   │ StatusBar                                                 56px   │
 *   ├───────────────────────────────────┬──────────────────────────────┤
 *   │ FleetGrid                  ~38%   │ DiagnosisPanel               │
 *   ├───────────────────────────────────┤  + ConfidenceArc             │
 *   │ DivergenceChart            ~40%   │  + EvidenceChain      ~62%   │
 *   ├──────────────────┬────────────────┼──────────────────────────────┤
 *   │ CostMeter  ~22%  │ GroundTruth    │ RunbookPanel          ~38%   │
 *   └──────────────────┴────────────────┴──────────────────────────────┘
 *          left column 62%                    right column 38%
 *
 * Target 1920x1080. Must not break at 1440x900.
 * Nothing scrolls except EvidenceChain.
 *
 * TODO F-24: implement.
 */

export default function App() {
  throw new Error("F-24");
}

/**
 * Notes:
 *
 * - Mount useStream() here, once. Never in a panel.
 * - Apply the `.grain` class to the root element.
 * - Apply `.breathe` to the FleetGrid container during Act 0 only — one
 *   animation on the container, not 64 independent ones.
 * - This component reads `act` and nothing else. Every panel derives its own
 *   state from the store with a narrow selector. Do not thread props down
 *   through the layout; that is what the store is for.
 * - Grid gap 12px, panel radius 8px, no shadows.
 */
