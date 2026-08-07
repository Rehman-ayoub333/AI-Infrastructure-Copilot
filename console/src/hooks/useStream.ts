/**
 * Wires api.ts -> store + buffer. The only place the WebSocket touches React.
 *
 * THE SPLIT THIS HOOK EXISTS TO ENFORCE:
 *
 *   sample     -> useSampleBuffer (the chart) + ingestSample (the 10 Hz grid)
 *   everything -> store.applyEvent
 *
 * `SAMPLE` never enters the zustand store. That is the whole performance
 * strategy and it is enforced here, at the one place envelopes are routed,
 * rather than trusted to every future caller.
 */

import { useEffect, useRef } from "react";
import { connectStream, type StreamRequest } from "../api";
import { useStore } from "../store";
import { ingestSample, resetTelemetry } from "./useTelemetry";
import type { SampleBatch } from "../types";
import type { SampleBuffer } from "./useSampleBuffer";

export function useStream(request: StreamRequest, buffer: SampleBuffer): void {
  const applyEvent = useStore((s) => s.applyEvent);
  const setConnection = useStore((s) => s.setConnection);
  const reset = useStore((s) => s.reset);

  // The buffer identity changes on every push (version bump). Reading it from a
  // ref keeps this effect from tearing down and reopening the socket ten times
  // a second, which would be a spectacular way to fail on stage.
  const bufferRef = useRef(buffer);
  bufferRef.current = buffer;

  const key = `${request.job}|${request.speed ?? ""}|${request.diagnosis ?? ""}`;

  useEffect(() => {
    reset();
    resetTelemetry();
    bufferRef.current.clear();

    return connectStream(
      request,
      (envelope) => {
        if (envelope.type === "sample") {
          const batch = envelope.payload as unknown as SampleBatch;
          bufferRef.current.push(batch.tick_ts, batch.cohort_median, batch.suspect_value);
          ingestSample(batch);
          return;
        }
        applyEvent(envelope);
      },
      setConnection,
    );
    // `request` is rebuilt each render by the caller; `key` is its identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, applyEvent, setConnection, reset]);
}
