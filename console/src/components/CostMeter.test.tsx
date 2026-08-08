/**
 * The perf claim, asserted rather than profiled.
 *
 * FRONTEND_DESIGN section 5 says "verify with React DevTools: CostMeter must
 * not re-render on telemetry samples. Assume this gets got wrong once; profile
 * before the demo, not after it fails."
 *
 * A profiler check is a thing someone does once and then stops doing. This is
 * the same check, run by the gate, every time. It counts renders directly, so a
 * future commit that routes SAMPLE through the store — the exact regression the
 * ring buffer exists to prevent — fails here instead of quietly costing frames
 * during the reveal.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render } from "@testing-library/react";
import { CostMeter } from "./CostMeter";
import { ingestSample, resetTelemetry } from "@/hooks/useTelemetry";
import { useStore } from "@/store";
import type { SampleBatch } from "@/types";

let renders = 0;

vi.mock("./Panel", async () => {
  const actual = await vi.importActual<typeof import("./Panel")>("./Panel");
  return {
    Panel: (props: Parameters<typeof actual.Panel>[0]) => {
      renders += 1;
      return actual.Panel(props);
    },
  };
});

function batch(tick: number): SampleBatch {
  return {
    tick_ts: tick,
    cohort_median: 400,
    suspect_rank: null,
    suspect_value: null,
    nodes: [{ node_id: "n0", rank: 0, value: 401 + tick, status: "nominal" }],
  };
}

beforeEach(() => {
  cleanup();
  renders = 0;
  useStore.getState().reset();
  resetTelemetry();
});

describe("CostMeter", () => {
  it("does NOT re-render when telemetry arrives", () => {
    render(<CostMeter />);
    const baseline = renders;

    act(() => {
      for (let i = 0; i < 50; i++) ingestSample(batch(i));
    });

    expect(renders).toBe(baseline);
  });

  it("DOES re-render when a cost envelope arrives", () => {
    // Otherwise the test above would pass on a component that never renders.
    render(<CostMeter />);
    const baseline = renders;

    act(() => {
      useStore.getState().applyEvent({
        type: "cost",
        ts: 0,
        payload: {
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
        },
      });
    });

    expect(renders).toBeGreaterThan(baseline);
  });
});
