/**
 * Button. RESTYLED FROM shadcn@canary ONTO OUR TOKENS — F-04.
 *
 * See badge.tsx for why the generated variants were replaced rather than
 * patched. Deliberately small: this console has exactly one interactive control
 * (the job picker) plus copy-to-clipboard on runbook commands. A full variant
 * matrix would be dead code carrying a second design vocabulary.
 */

import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

type Variant = "default" | "ghost" | "selected";

const VARIANT: Record<Variant, string> = {
  default: "border-hairline bg-elevated text-fg-secondary hover:text-fg hover:border-strong",
  ghost: "border-transparent text-fg-tertiary hover:text-fg-secondary",
  selected: "border-strong bg-elevated text-fg",
};

export function Button({
  variant = "default",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      {...props}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[4px] border px-2.5 py-1",
        "font-mono text-[12px] leading-none",
        "transition-colors duration-[--duration-micro] ease-[--ease-expo-out]",
        "outline-none focus-visible:border-strong disabled:opacity-40",
        VARIANT[variant],
        className,
      )}
    />
  );
}
