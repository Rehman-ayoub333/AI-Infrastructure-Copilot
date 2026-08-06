import type { Envelope } from "./types";

/**
 * WebSocket client with reconnect.
 *
 * One socket, one envelope shape. Do not add a second of either -- see
 * docs/ARCHITECTURE.md.
 *
 * TODO T-29: implement reconnect with backoff. A socket that dies silently
 * mid-demo is the frontend equivalent of a crash.
 */
export function connectStream(
  onEvent: (e: Envelope) => void,
  onStatus: (status: "connecting" | "open" | "closed") => void,
): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let retry = 0;

  const open = () => {
    if (closed) return;
    onStatus("connecting");
    ws = new WebSocket(`ws://${location.host}/ws/stream`);

    ws.onopen = () => {
      retry = 0;
      onStatus("open");
    };

    ws.onmessage = (msg) => {
      try {
        onEvent(JSON.parse(msg.data) as Envelope);
      } catch {
        // Never let a malformed frame kill the stream mid-demo.
      }
    };

    ws.onclose = () => {
      onStatus("closed");
      if (closed) return;
      retry += 1;
      setTimeout(open, Math.min(1000 * 2 ** retry, 10_000));
    };
  };

  open();

  return () => {
    closed = true;
    ws?.close();
  };
}

export async function getScenarios(): Promise<{ name: string; description: string }[]> {
  const r = await fetch("/api/scenarios");
  return r.json();
}

export async function getLatestBenchmark(): Promise<unknown> {
  const r = await fetch("/api/bench/latest");
  return r.json();
}
