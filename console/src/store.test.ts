/**
 * Store invariants that would otherwise fail silently.
 *
 * `act` being derived and SAMPLE staying out of the store are both the kind of
 * rule that holds until the one commit that breaks it, and neither produces a
 * visible error when broken — the console just gets slower, or two panels start
 * disagreeing about where the demo is.
 */

import { beforeEach, describe, expect, it } from "vitest";
import { ACT } from "./design/tokens";
import { selectAct, useStore, type StoreState } from "./store";
import type { Envelope } from "./types";

const envelope = (type: Envelope["type"], payload: Record<string, unknown>): Envelope => ({
  type,
  ts: 0,
  payload,
});

const start = envelope("scenario_start", {
  run_id: "run-1",
  job_id: "job_1",
  gpu_count: 10,
  duration_s: 2988,
  start_ts: 0,
  speed: 60,
  seed: 1337,
  diagnosis_source: "recorded",
  baseline_windows: 5,
});

const anomaly = envelope("anomaly", {
  anomaly_id: "a1",
  detected_ts: 960,
  onset_ts: 600,
  suspect_rank: 0,
  anomaly_class: "silent",
  context: {},
});

function state(): StoreState {
  return useStore.getState();
}

describe("store", () => {
  beforeEach(() => {
    state().reset();
  });

  it("IGNORES sample envelopes entirely", () => {
    // The whole performance strategy. Samples go through the ring buffer; a
    // store write here means ~10 full subscriber notifications per second,
    // re-rendering the cost meter for data it does not display.
    state().applyEvent(start);
    const before = state();

    state().applyEvent(
      envelope("sample", {
        tick_ts: 10,
        cohort_median: 400,
        suspect_rank: null,
        suspect_value: null,
        nodes: [{ node_id: "n0", rank: 0, value: 401, status: "nominal" }],
      }),
    );

    // Same object identity: zustand did not notify anyone.
    expect(state()).toBe(before);
  });

  it("ignores unknown envelope types rather than throwing", () => {
    state().applyEvent(start);
    expect(() =>
      state().applyEvent({ type: "something_new" as Envelope["type"], ts: 0, payload: {} }),
    ).not.toThrow();
  });

  describe("act is derived", () => {
    it("has no setter", () => {
      expect("setAct" in state()).toBe(false);
      expect("act" in state()).toBe(false);
    });

    it("walks 0 -> 5 as the data arrives", () => {
      state().applyEvent(start);
      expect(selectAct(state())).toBe(ACT.NOMINAL);

      state().applyEvent(anomaly);
      expect(selectAct(state())).toBe(ACT.DETECTION);

      state().applyEvent(
        envelope("diagnosis", {
          diagnosis_id: "d1",
          anomaly_id: "a1",
          created_ts: 960,
          fault_class: "silent_straggler",
          confidence: 0.55,
          explanation: "x",
          evidence: [{ step: 1, tool: "t", query: {}, finding: "f", supports_hypothesis: true }],
          alternatives_considered: [],
          used_fallback: false,
        }),
      );
      expect(selectAct(state())).toBe(ACT.REASONING);

      state().applyEvent(
        envelope("cost", {
          anomaly_id: "a1",
          gpu_count: 10,
          degradation_factor: 0.12,
          burn_rate_gpu_hours_per_min: 0.02,
          elapsed_waste_gpu_hours: 0.2,
          projected_waste_gpu_hours: 0.4,
          usd_per_gpu_hour: null,
          price_source: null,
          burn_rate_usd_per_min: null,
          elapsed_waste_usd: null,
          projected_waste_usd: null,
          estimated: true,
        }),
      );
      expect(selectAct(state())).toBe(ACT.IMPACT);

      state().applyEvent(
        envelope("runbook", {
          runbook_id: "r1",
          diagnosis_id: "d1",
          created_ts: 960,
          title: "t",
          steps: [],
          estimated_recovery_min: 15,
          estimated_savings_gpu_hours: 0.4,
          estimated_savings_usd: null,
        }),
      );
      expect(selectAct(state())).toBe(ACT.ACTION);

      state().applyEvent(envelope("ground_truth", { job_id: "job_1", matched: true, culprit_rank: 0 }));
      expect(selectAct(state())).toBe(ACT.CONFIRMATION);
    });
  });

  it("lights exactly one worker on anomaly, and only at ground truth turns it confirmed", () => {
    // The emerald rule, at the data layer: `confirmed` cannot appear before
    // ground_truth because nothing else sets that status.
    state().applyEvent(start);
    state().applyEvent(anomaly);

    const flagged = Object.values(state().workers).filter((w) => w.status !== "nominal");
    expect(flagged.map((w) => w.rank)).toEqual([0]);
    expect(flagged[0].status).toBe("warn");
    expect(Object.values(state().workers).some((w) => w.status === "confirmed")).toBe(false);

    state().applyEvent(envelope("ground_truth", { job_id: "job_1", matched: true, culprit_rank: 0 }));
    expect(state().workers[0].status).toBe("confirmed");
  });

  it("keeps every worker un-flagged on the negative control", () => {
    // NON-EVENT 2 and 3 at the data layer: job_2 emits no anomaly at all, so
    // nothing may light up, and the run still reports an explicit outcome.
    state().applyEvent(envelope("scenario_start", { ...start.payload, job_id: "job_2" }));
    state().applyEvent(envelope("scenario_end", { anomalies: 0, negative_control: true }));

    expect(Object.values(state().workers).every((w) => w.status === "nominal")).toBe(true);
    expect(selectAct(state())).toBe(ACT.NOMINAL);
    expect(state().summary).toEqual({ anomalies: 0, negativeControl: true });
  });

  it("unpacks baselines for every worker, flagged or not", () => {
    // BaselinePanel is never-cut and the UN-FLAGGED rows are the point.
    state().applyEvent(start);
    state().applyEvent(
      envelope("phase", {
        phase: "detecting",
        windows_done: 5,
        windows_required: 5,
        progress: 1,
        label: "DETECTING",
        baselines: { "0": 5.64, "5": 8.6 },
      }),
    );

    expect(state().baselines[0]).toBe(5.64);
    expect(state().baselines[5]).toBe(8.6);
  });

  it("does not invent a baseline for a worker that never established one", () => {
    // Rendering a missing baseline as 0.0 would read as "normal".
    state().applyEvent(start);
    state().applyEvent(
      envelope("phase", {
        phase: "detecting",
        windows_done: 5,
        windows_required: 5,
        progress: 1,
        label: "DETECTING",
        baselines: { "0": 5.64 },
      }),
    );

    expect(state().baselines[3]).toBeUndefined();
  });
});
