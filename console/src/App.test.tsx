/**
 * Renders the real console against REAL envelope sequences.
 *
 * The fixtures in `__fixtures__/` are dumped verbatim from the orchestrator
 * (`scripts/dump_envelopes.py`), so this exercises the actual wire payloads
 * rather than hand-written approximations of them. A payload-shape drift
 * between backend and console is the most expensive bug available in this
 * project — both sides look correct in isolation, and you find out at 2am when
 * nothing renders.
 *
 * ══════════════════════════════════════════════════════════════════════════
 * THE THREE NON-EVENTS ARE ASSERTED HERE.
 * ══════════════════════════════════════════════════════════════════════════
 * They are the hardest things to notice and the easiest to under-build,
 * precisely because nothing happens. A test is the only way they stay working:
 * a regression that starts flagging worker 1 would look perfectly fine on
 * screen unless you knew it should not be lit.
 */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import App from "./App";
import { useStore } from "./store";
import { resetTelemetry } from "./hooks/useTelemetry";
import type { Envelope } from "./types";

import job1 from "./__fixtures__/job_1.json";
import job2 from "./__fixtures__/job_2.json";

/** Captures the socket the app opens so a test can drive it. */
class FakeSocket {
  static last: FakeSocket | null = null;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  sent: string[] = [];

  constructor(public url: string) {
    FakeSocket.last = this;
    // Open on a microtask, as a real socket would.
    queueMicrotask(() => this.onopen?.());
  }
  send(data: string) {
    this.sent.push(data);
  }
  close() {
    this.onclose?.();
  }
}

function playAll(envelopes: Envelope[]) {
  const socket = FakeSocket.last;
  if (!socket) throw new Error("app never opened a socket");
  act(() => {
    for (const envelope of envelopes) {
      socket.onmessage?.({ data: JSON.stringify(envelope) });
    }
  });
}

async function mount() {
  render(<App />);
  // Let the queueMicrotask'd onopen land.
  await act(async () => {
    await Promise.resolve();
  });
}

beforeEach(() => {
  cleanup();
  useStore.getState().reset();
  resetTelemetry();
  FakeSocket.last = null;
  vi.stubGlobal("WebSocket", FakeSocket);
  // jsdom has no ResizeObserver; Recharts' ResponsiveContainer needs one.
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
});

describe("job_1 — the hero case", () => {
  it("renders the full beat sequence from the real stream", async () => {
    await mount();
    playAll(job1 as unknown as Envelope[]);

    expect(screen.getByText(/SILENT STRAGGLER/i)).toBeDefined();
    expect(screen.getByText(/ground truth · match/i)).toBeDefined();
    expect(screen.getByText(/run complete · 1 detection/i)).toBeDefined();
  });

  it("NON-EVENT 1: worker 1 spikes and its cell never lights", async () => {
    // job_1 worker 1 peaks HIGHER than worker 0 (17.1% vs 14.4%) and is still
    // not a detection, because its excursion is not sustained. A magnitude
    // detector would rank it above the real straggler. This is persistence
    // doing its job, and it must be visible AS a non-event.
    await mount();
    playAll(job1 as unknown as Envelope[]);

    const cell = screen.getByLabelText(/worker rank 1,/);
    expect(cell.getAttribute("aria-label")).toContain("nominal");

    // ...while rank 0 IS lit. Otherwise this test would pass on a console that
    // renders nothing at all.
    const suspect = screen.getByLabelText(/worker rank 0,/);
    expect(suspect.getAttribute("aria-label")).toMatch(/warn|confirmed/);
  });

  it("spends emerald exactly once — never on connection or on a healthy worker", async () => {
    await mount();
    playAll(job1 as unknown as Envelope[]);

    const confirmed = Object.values(useStore.getState().workers).filter(
      (w) => w.status === "confirmed",
    );
    expect(confirmed).toHaveLength(1);
    // The connection indicator reports state as text; it is never "confirmed".
    expect(screen.getByText("open")).toBeDefined();
  });

  it("renders the estimated chip rather than hiding it", async () => {
    // Contract violation to hide (FT-11). Everything derived from the assumed
    // checkpoint interval is an estimate and must say so.
    await mount();
    playAll(job1 as unknown as Envelope[]);

    expect(screen.getByText(/estimated/i)).toBeDefined();
  });

  it("reads the meter in GPU-hours and states why there is no dollar figure", async () => {
    await mount();
    playAll(job1 as unknown as Envelope[]);

    expect(screen.getByText(/GPU-hours wasted/i)).toBeDefined();
    expect(screen.getByText(/no gpu-hour price is cited/i)).toBeDefined();
  });

  it("shows the recorded-run provenance instead of implying it was live", async () => {
    await mount();
    playAll(job1 as unknown as Envelope[]);

    expect(screen.getByText("recorded")).toBeDefined();
  });

  it("does not render a fallback banner for a real model diagnosis", async () => {
    await mount();
    playAll(job1 as unknown as Envelope[]);

    expect(screen.queryByText(/deterministic fallback/i)).toBeNull();
  });
});

describe("job_2 — the negative control", () => {
  it("NON-EVENT 3: streams a whole run and flags nothing, and SAYS so", async () => {
    await mount();
    playAll(job2 as unknown as Envelope[]);

    expect(screen.getByText(/run complete · 0 detections/i)).toBeDefined();
    expect(screen.getByText(/negative control passed/i)).toBeDefined();
    expect(screen.queryByText(/ground truth/i)).toBeNull();

    const workers = Object.values(useStore.getState().workers);
    expect(workers).toHaveLength(10);
    expect(workers.every((w) => w.status === "nominal")).toBe(true);
  });

  it("NON-EVENT 2: worker 5 is the most divergent on screen and is flagged nowhere", async () => {
    // It sits ~8.5% above the cohort for the ENTIRE run. Level does not
    // separate it from a real straggler; CHANGE does. BaselinePanel is where
    // that becomes visible instead of spoken.
    await mount();
    playAll(job2 as unknown as Envelope[]);

    const baselines = useStore.getState().baselines;
    const ranks = Object.keys(baselines).map(Number);
    const mostDivergent = ranks.reduce((a, b) => (baselines[b] > baselines[a] ? b : a));

    expect(mostDivergent).toBe(5);
    expect(baselines[5]).toBeGreaterThan(8);
    expect(useStore.getState().workers[5].status).toBe("nominal");
  });

  it("renders a baseline row for EVERY worker, not just flagged ones", async () => {
    // The un-flagged rows ARE the point. A panel that filtered to flagged
    // workers would render the whole D-22 argument invisible.
    await mount();
    playAll(job2 as unknown as Envelope[]);

    const panel = screen.getByText(/baseline vs current/i).closest("section");
    expect(panel).not.toBeNull();
    for (let rank = 0; rank < 10; rank++) {
      expect(within(panel as HTMLElement).getByText(`r${rank}`)).toBeDefined();
    }
  });
});
