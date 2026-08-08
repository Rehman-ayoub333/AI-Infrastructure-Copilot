/**
 * `prefers-reduced-motion` support.
 *
 * REDUCE TO OPACITY-ONLY. NEVER REMOVE THE STATE CHANGE ITSELF.
 *
 * The motion in this console is diegetic — evidence appearing means a tool call
 * happened, the emerald badge means ground truth arrived. Deleting those
 * transitions for a reduced-motion viewer would delete information, not
 * decoration. So transforms and stagger go away; the appearance does not.
 */

import { useEffect, useState } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.(QUERY).matches === true,
  );

  useEffect(() => {
    const mq = window.matchMedia?.(QUERY);
    if (!mq) return;
    const onChange = () => setReduced(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  return reduced;
}

/**
 * Entrance transition for a staggered list item.
 *
 * Reduced motion keeps the fade and the ordering — so the chain still reads as
 * a sequence of steps — but drops the translate and the per-item delay.
 */
export function entrance(reduced: boolean, index: number, stagger: number, duration: number) {
  return {
    initial: { opacity: 0, transform: reduced ? "none" : "translateY(6px)" },
    animate: { opacity: 1, transform: "none" },
    transition: {
      duration: reduced ? 0.12 : duration,
      delay: reduced ? 0 : index * stagger,
    },
  };
}
