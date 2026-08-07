/**
 * Downsampling ring buffer. THE performance defence.
 *
 * The backend already batches to ~10 envelopes/second (measured: 6.1 mean,
 * 14 peak). This is the second line: it guarantees the chart never sees more
 * than CHART_MAX_POINTS regardless of how long a run goes or how fast it is
 * replayed. Memory is constant.
 *
 * This is why Recharts is sufficient and uPlot/Tremor are unnecessary — the
 * problem is solved in the data layer, not the chart layer.
 * See docs/FRONTEND_DESIGN.md section 5.
 *
 * ══════════════════════════════════════════════════════════════════════════
 * TWO PROPERTIES THIS FILE EXISTS TO GUARANTEE
 * ══════════════════════════════════════════════════════════════════════════
 * 1. STABLE ARRAY REFERENCE. `cohort` and `suspect` are the SAME array objects
 *    across renders, mutated in place. Allocating fresh arrays on every push
 *    defeats Recharts' memoisation entirely and you lose exactly the frames you
 *    were trying to save. The chart is told to re-read via a version counter.
 * 2. BUCKETED AVERAGING, not last-write-wins. When the incoming rate exceeds
 *    capacity, samples are averaged into the current slot. Last-write-wins
 *    makes a smooth divergence look noisy and jittery, which undermines the
 *    visual argument the chart exists to make.
 */

import { useCallback, useMemo, useRef, useState } from "react";
import { CHART_MAX_POINTS } from "../design/tokens";
import type { Point } from "../store";

export interface SampleBuffer {
  /** STABLE reference. Mutated in place; read `version` to know it changed. */
  cohort: Point[];
  /** STABLE reference. Empty until the first non-null suspect value. */
  suspect: Point[];
  /** Increments on every commit. Use as a React key/dep, not the arrays. */
  version: number;
  push: (t: number, cohortValue: number, suspectValue: number | null) => void;
  clear: () => void;
}

interface Slot {
  t: number;
  sum: number;
  n: number;
}

export function useSampleBuffer(capacity: number = CHART_MAX_POINTS): SampleBuffer {
  // Stable output arrays. Never reassigned, only mutated.
  const cohort = useRef<Point[]>([]).current;
  const suspect = useRef<Point[]>([]).current;

  // Accumulators, parallel to the output arrays.
  const cohortSlots = useRef<Slot[]>([]).current;
  const suspectSlots = useRef<Slot[]>([]).current;

  // Virtual seconds per slot, chosen from the first two timestamps we see and
  // then DOUBLED whenever the buffer fills. Doubling halves the resolution and
  // frees half the buffer, so a run of any length converges to <= capacity
  // points without ever reallocating.
  const bucketSpan = useRef(0);
  const firstTs = useRef<number | null>(null);

  const [version, setVersion] = useState(0);

  const clear = useCallback(() => {
    cohort.length = 0;
    suspect.length = 0;
    cohortSlots.length = 0;
    suspectSlots.length = 0;
    bucketSpan.current = 0;
    firstTs.current = null;
    setVersion((v) => v + 1);
  }, [cohort, suspect, cohortSlots, suspectSlots]);

  const push = useCallback(
    (t: number, cohortValue: number, suspectValue: number | null) => {
      if (firstTs.current === null) {
        firstTs.current = t;
        // Start fine; halve the resolution later only if we actually need to.
        bucketSpan.current = 1;
      }

      const commit = (
        slots: Slot[],
        out: Point[],
        ts: number,
        value: number,
        base: number,
      ): void => {
        const index = Math.floor((ts - base) / bucketSpan.current);
        const last = slots.length - 1;
        if (last >= 0 && Math.floor((slots[last].t - base) / bucketSpan.current) === index) {
          // AVERAGE into the open bucket. Not overwrite — see the header.
          slots[last].sum += value;
          slots[last].n += 1;
          out[last] = { t: slots[last].t, v: slots[last].sum / slots[last].n };
          return;
        }
        slots.push({ t: ts, sum: value, n: 1 });
        out.push({ t: ts, v: value });
      };

      commit(cohortSlots, cohort, t, cohortValue, firstTs.current);
      if (suspectValue !== null) {
        // The suspect line only exists once an anomaly does. Its APPEARING is
        // the Act 1 beat, so we never backfill it with a flat placeholder.
        commit(suspectSlots, suspect, t, suspectValue, firstTs.current);
      }

      // Over capacity: halve the resolution IN PLACE by merging adjacent pairs.
      if (cohort.length > capacity) {
        bucketSpan.current *= 2;
        halve(cohortSlots, cohort);
        halve(suspectSlots, suspect);
      }

      setVersion((v) => v + 1);
    },
    [capacity, cohort, suspect, cohortSlots, suspectSlots],
  );

  return useMemo(
    () => ({ cohort, suspect, version, push, clear }),
    [cohort, suspect, version, push, clear],
  );
}

/**
 * Merge adjacent slot pairs, in place, preserving the weighted mean.
 *
 * Weighted, not a mean-of-means: buckets can hold different sample counts after
 * several halvings, and averaging the averages would silently distort the
 * divergence shape the chart is the entire argument for.
 */
function halve(slots: Slot[], out: Point[]): void {
  let write = 0;
  for (let read = 0; read < slots.length; read += 2) {
    const a = slots[read];
    const b = slots[read + 1];
    if (b === undefined) {
      slots[write] = a;
    } else {
      slots[write] = { t: a.t, sum: a.sum + b.sum, n: a.n + b.n };
    }
    out[write] = { t: slots[write].t, v: slots[write].sum / slots[write].n };
    write++;
  }
  slots.length = write;
  out.length = write;
}
