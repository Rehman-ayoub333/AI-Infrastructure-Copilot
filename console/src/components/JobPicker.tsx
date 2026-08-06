/**
 * JobPicker — choose which real job to replay.
 *
 * Canonical name. Supersedes ScenarioPicker.tsx (tombstone): we replay real
 * jobs from the dataset, not synthetic scenarios. Synthetic scenarios were cut
 * (FEATURES.md "Removed in the data-analysis pass").
 *
 * TODO F-05: implement.
 */

export interface JobPickerProps {
  jobs: { id: string; label: string; note: string }[];
  current: string | null;
  onSelect: (jobId: string) => void;
  disabled?: boolean;
}

/**
 * Implementation notes:
 *
 * - Lives in StatusBar. Small, mono, fg-tertiary. Must NOT look like a toy --
 *   a playful control undercuts the "production tooling" framing instantly.
 * - Keyboard: keys 1-4 select. You may need to drive this one-handed while
 *   talking; hunting for a dropdown on stage looks exactly as bad as it sounds.
 * - Disable during a run; re-enable on scenario_end.
 * - ORDER: job_2 FIRST. Being able to show the console sitting silent on the
 *   control job is a real answer to "what's your false positive rate?" and it
 *   costs nothing to offer.
 *
 *     job_2  "control -- no straggler"      <- first
 *     job_1  "silent + loud straggler"      <- the demo
 *     job_3  "multiple stragglers"
 *     job_4  "multiple, fluctuating"
 */
export function JobPicker(_props: JobPickerProps) {
  throw new Error("F-05");
}
