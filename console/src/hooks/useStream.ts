/**
 * Wires api.ts -> store. The only place the WebSocket touches React.
 *
 * TODO F-05: implement.
 */

/**
 * Notes:
 * - Mount once, at App level. Never in a panel.
 * - SAMPLE envelopes go through useSampleBuffer, NOT straight into the store.
 *   Everything else goes to store.applyEvent.
 * - On connection loss, keep the last rendered state on screen. A console that
 *   blanks itself when the socket hiccups looks broken on stage; a console that
 *   holds its last frame and shows a small "reconnecting" marker looks robust.
 */
export function useStream(): void {
  throw new Error("F-05");
}
