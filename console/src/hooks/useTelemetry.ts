/**
 * Per-worker current values, published at FLEET_UPDATE_HZ.
 *
 * WHY THIS IS NOT IN THE ZUSTAND STORE
 * ------------------------------------
 * `SAMPLE` envelopes must never reach the store (FRONTEND_DESIGN section 5).
 * Zustand notifies every subscriber on every `set`, so routing ~10 sample
 * batches/second through it re-renders the cost meter, the diagnosis panel and
 * the runbook ten times a second for data none of them display.
 *
 * But CohortGrid and BaselinePanel genuinely need current per-worker values. So
 * this is a tiny external store with its own subscriber list, read through
 * `useSyncExternalStore`. Only components that call `useTelemetry()` re-render,
 * and they do so at 10 Hz rather than per envelope — the eye cannot use more,
 * and 10 cells at 60 Hz is waste.
 *
 * The snapshot object is replaced only when a publish actually happens, so
 * `useSyncExternalStore`'s identity check does the throttling for free.
 */

import { useSyncExternalStore } from "react";
import { FLEET_UPDATE_HZ } from "../design/tokens";
import type { SampleBatch } from "../types";

export interface WorkerReading {
  rank: number;
  nodeId: string;
  value: number;
  /** Divergence from the cohort median at this tick, percent. */
  divergencePct: number;
}

export interface TelemetrySnapshot {
  tickTs: number;
  cohortMedian: number;
  workers: Record<number, WorkerReading>;
}

const EMPTY: TelemetrySnapshot = { tickTs: 0, cohortMedian: 0, workers: {} };

let snapshot: TelemetrySnapshot = EMPTY;
let pending: TelemetrySnapshot | null = null;
let lastPublish = 0;
let timer: ReturnType<typeof setTimeout> | null = null;
const listeners = new Set<() => void>();

const MIN_INTERVAL_MS = 1000 / FLEET_UPDATE_HZ;

function publish(): void {
  if (pending === null) return;
  snapshot = pending;
  pending = null;
  lastPublish = Date.now();
  for (const l of listeners) l();
}

/** Called by useStream for every `sample` envelope. Cheap, and throttled. */
export function ingestSample(batch: SampleBatch): void {
  const workers: Record<number, WorkerReading> = {};
  const median = batch.cohort_median;
  for (const node of batch.nodes) {
    workers[node.rank] = {
      rank: node.rank,
      nodeId: node.node_id,
      value: node.value,
      // Guard the divide: a zero median means an empty or degenerate cohort,
      // and Infinity on screen is worse than a flat zero.
      divergencePct: median > 0 ? ((node.value - median) / median) * 100 : 0,
    };
  }
  pending = { tickTs: batch.tick_ts, cohortMedian: median, workers };

  const since = Date.now() - lastPublish;
  if (since >= MIN_INTERVAL_MS) {
    if (timer !== null) {
      clearTimeout(timer);
      timer = null;
    }
    publish();
  } else if (timer === null) {
    // Trailing edge: guarantees the LAST batch is always shown, so the grid
    // never ends a run holding a stale frame.
    timer = setTimeout(() => {
      timer = null;
      publish();
    }, MIN_INTERVAL_MS - since);
  }
}

export function resetTelemetry(): void {
  if (timer !== null) {
    clearTimeout(timer);
    timer = null;
  }
  pending = null;
  snapshot = EMPTY;
  lastPublish = 0;
  for (const l of listeners) l();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getSnapshot(): TelemetrySnapshot {
  return snapshot;
}

export function useTelemetry(): TelemetrySnapshot {
  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}
