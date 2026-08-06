# shadcn/ui primitives

Generated, not hand-written. Add only what a component actually needs.

**Use `@canary`, not `@latest`.** Tailwind v4 support (the `@theme` directive, which
`index.css` depends on) lives in the canary CLI. `@latest` will generate v3-style
components that do not match our theme.

```bash
cd console
npx shadcn@canary init          # once
npx shadcn@canary add badge button separator tooltip scroll-area
```

If canary causes trouble, the fallback is to downgrade the whole console to Tailwind v3 —
but that means rewriting `index.css` from `@theme` to a `tailwind.config.js`. Decide early;
do not discover this on day 5.

**Expected set for this project — nothing more:**

| Primitive | Used by |
|---|---|
| `badge` | risk chips, `ESTIMATED`, `OFFLINE`, `MATCH` |
| `button` | copy, execute, scenario select |
| `separator` | panel internals |
| `tooltip` | `NodeCell` hover |
| `scroll-area` | `EvidenceChain` (the only scrolling element) |

## After generating

Restyle to the instrument aesthetic — the shadcn defaults are rounded and soft,
which is not this:

- Radius → `--radius-inner` (4px), not the default 6–8px
- Remove drop shadows entirely. Hairline borders only.
- Map colours onto our tokens (`--color-panel`, `--color-hairline`, …), not
  shadcn's default zinc scale.
- No `backdrop-blur` anywhere. See `docs/DESIGN.md` §9.

## Do not add

Anything that renders a gradient, a glow, a blur, or a spotlight. If a primitive
needs one of those to look right, it is the wrong primitive for this console.
