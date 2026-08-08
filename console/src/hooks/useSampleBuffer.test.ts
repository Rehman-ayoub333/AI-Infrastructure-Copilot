/**
 * The buffer is THE performance strategy, so its two guarantees get tests
 * rather than comments.
 *
 * These would each have been silent failures: a buffer that reallocates still
 * renders correctly and just drops frames, and last-write-wins still draws a
 * line — a noisier one. Neither shows up as a bug until the demo stutters or
 * the chart looks wrong on a projector, which is far too late.
 */

import { describe, expect, it } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useSampleBuffer } from "./useSampleBuffer";

describe("useSampleBuffer", () => {
  it("returns the SAME array objects across pushes", () => {
    // Recharts memoises on reference. Allocating fresh arrays defeats it
    // entirely and loses exactly the frames the buffer exists to save.
    const { result } = renderHook(() => useSampleBuffer(300));
    const cohortRef = result.current.cohort;
    const suspectRef = result.current.suspect;

    act(() => {
      result.current.push(0, 400, null);
      result.current.push(10, 410, 450);
    });

    expect(result.current.cohort).toBe(cohortRef);
    expect(result.current.suspect).toBe(suspectRef);
  });

  it("bumps version so a memoised chart still knows to re-read", () => {
    // The corollary of stable references: identity cannot signal change, so
    // something else must.
    const { result } = renderHook(() => useSampleBuffer(300));
    const before = result.current.version;

    act(() => {
      result.current.push(0, 400, null);
    });

    expect(result.current.version).toBeGreaterThan(before);
  });

  it("never exceeds the hard cap, however long the run", () => {
    const { result } = renderHook(() => useSampleBuffer(300));

    act(() => {
      // 5000 ticks -- far more than a real run, and ~16x the cap.
      for (let i = 0; i < 5000; i++) result.current.push(i, 400 + (i % 7), null);
    });

    expect(result.current.cohort.length).toBeLessThanOrEqual(300);
    expect(result.current.cohort.length).toBeGreaterThan(0);
  });

  it("AVERAGES into a bucket rather than last-write-wins", () => {
    // Last-write makes a smooth divergence look noisy and jittery, which
    // undermines the visual argument the chart exists to make. With a cap of 2
    // over 8 alternating samples, a last-write buffer would show the extremes;
    // averaging shows the level.
    const { result } = renderHook(() => useSampleBuffer(2));

    act(() => {
      for (let i = 0; i < 8; i++) result.current.push(i, i % 2 === 0 ? 300 : 500, null);
    });

    for (const point of result.current.cohort) {
      expect(point.v).toBeGreaterThan(300);
      expect(point.v).toBeLessThan(500);
    }
  });

  it("preserves the mean when it halves resolution", () => {
    // Merging must be WEIGHTED. After several halvings, buckets hold different
    // sample counts, and a mean-of-means would quietly distort the divergence
    // shape -- the one thing the chart is drawn to show.
    const { result } = renderHook(() => useSampleBuffer(4));

    act(() => {
      for (let i = 0; i < 64; i++) result.current.push(i, 400, null);
    });

    for (const point of result.current.cohort) {
      expect(point.v).toBeCloseTo(400, 6);
    }
  });

  it("leaves the suspect series empty until a suspect value arrives", () => {
    // The suspect line APPEARING is the Act 1 beat. Backfilling a flat
    // placeholder throws it away.
    const { result } = renderHook(() => useSampleBuffer(300));

    act(() => {
      result.current.push(0, 400, null);
      result.current.push(10, 405, null);
    });
    expect(result.current.suspect.length).toBe(0);

    act(() => {
      result.current.push(20, 410, 470);
    });
    expect(result.current.suspect.length).toBe(1);
  });

  it("clears without swapping the arrays out", () => {
    const { result } = renderHook(() => useSampleBuffer(300));
    const cohortRef = result.current.cohort;

    act(() => {
      result.current.push(0, 400, 450);
      result.current.clear();
    });

    expect(result.current.cohort).toBe(cohortRef);
    expect(result.current.cohort.length).toBe(0);
  });
});
