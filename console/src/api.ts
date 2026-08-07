import type { Envelope } from "./types";

export interface JobSummary {
  job_id: string;
  note: string;
  is_control: boolean;
}

export interface StreamRequest {
  job: string;
  speed?: number;
  /** "auto" | "live" | "recorded". The demo passes "recorded" explicitly. */
  diagnosis?: string;
}

/**
 * WebSocket client with reconnect.
 *
 * One socket, one envelope shape. Do not add a second of either.
 *
 * The socket is request/response-ish: the server waits for a JSON request
 * naming the job, then streams the run. So the request is re-sent on every
 * reconnect, not just the first open.
 */
export function connectStream(
  request: StreamRequest,
  onEvent: (e: Envelope) => void,
  onStatus: (status: "connecting" | "open" | "closed") => void,
): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let retry = 0;

  const open = () => {
    if (closed) return;
    onStatus("connecting");
    // Same origin: Vite proxies /ws to the API in dev, and in production the
    // API serves the built console itself. No hardcoded host, ever -- a
    // localhost literal is how a demo dies on a different machine.
    const scheme = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${scheme}//${location.host}/ws/stream`);

    ws.onopen = () => {
      retry = 0;
      onStatus("open");
      ws?.send(JSON.stringify(request));
    };

    ws.onmessage = (msg) => {
      try {
        onEvent(JSON.parse(msg.data) as Envelope);
      } catch {
        // Never let a malformed frame kill the stream mid-demo.
      }
    };

    ws.onerror = () => {
      // onclose always follows; reconnect is handled there so we do not
      // schedule two retries for one failure.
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

export async function getJobs(): Promise<JobSummary[]> {
  const r = await fetch("/api/jobs");
  if (!r.ok) throw new Error(`/api/jobs -> ${r.status}`);
  return r.json();
}

export async function getLatestBenchmark(): Promise<unknown> {
  const r = await fetch("/api/bench/latest");
  if (!r.ok) throw new Error(`/api/bench/latest -> ${r.status}`);
  return r.json();
}
