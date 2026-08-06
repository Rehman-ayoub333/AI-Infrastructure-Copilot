# Setup

Verified path from clean clone to a running demo, plus the failures you will actually hit.

---

## Prerequisites

| Tool | Version | Check |
|---|---|---|
| Python | 3.11+ | `python3 --version` |
| Node | 20+ | `node --version` |
| make | any | `make --version` |
| git | any | |

**Windows:** the Makefile needs a POSIX shell. Use **WSL2** (recommended) or Git Bash.
Everything else is cross-platform. Under WSL2, keep the repo on the **Linux** filesystem
(`~/projects/…`), not on `/mnt/f/…` — cross-filesystem I/O makes DuckDB and node_modules
several times slower, and you will feel it during 60× replay.

---

## First run

```bash
git clone <repo> && cd infra-copilot

make setup              # venv + pip install -e ".[dev]" + npm install
cp .env.example .env    # optionally add ANTHROPIC_API_KEY
make data-synthetic     # generate traces, no download
make check              # lint + typecheck + fast tests -- should be green
make replay SCENARIO=silent_straggler   # Milestone A
```

Then:

```bash
make dev                # API :8000 + console :5173
```

**No API key?** Set `COPILOT_AGENT_ENABLED=false` in `.env`. Everything runs; diagnosis uses
the deterministic fallback. This path must always work — it is the offline guarantee.

---

## Verify your environment

```bash
make check              # must be green before you write code
make replay SCENARIO=healthy    # must produce ZERO anomalies
```

The `healthy` run producing zero anomalies is the single best smoke test in the project. If
it fires, a detector is miscalibrated and every downstream number is suspect.

---

## Known failures

| Symptom | Cause | Fix |
|---|---|---|
| `make: *** No rule to make target` | Windows `cmd`/PowerShell | Use WSL2 or Git Bash |
| `pip install` fails on `duckdb` | Python < 3.11 | Upgrade |
| `ModuleNotFoundError: copilot` | Not installed editable | `make setup`, or `pip install -e .` |
| `npm install` fails on `geist` | Node < 20 | Upgrade |
| Fonts fall back to system sans | `geist` imports missing in `main.tsx` | Check both `geist/font/sans` and `geist/font/mono` |
| Console blank, no errors | API not running | `make api` in a second terminal, or use `make dev` |
| WebSocket won't connect | Vite proxy | Confirm `/ws` proxy in `vite.config.ts` and that the API is on 8000 |
| `mypy` errors on `duckdb` | Missing stubs | Already handled by the override in `pyproject.toml` |
| Replay is very slow | Repo on `/mnt/…` under WSL | Move to the Linux filesystem |
| Demo stutters during reveal | Samples not batched | Fix `api/ws.py` batching first, then `useSampleBuffer` |
| Tests hang | A test doing real I/O or a live LLM call | Should be marked `@pytest.mark.llm` or `integration` |
| `pytest` collection error: `No module named 'tests'` | Running a pytest that does not put the CWD on `sys.path` | Already fixed — `pythonpath = ["."]` in `pyproject.toml`. If you removed it, put it back |

---

## Known vulnerabilities we are deliberately NOT fixing

`npm audit` reports **2 vulnerabilities (1 high, 1 moderate)** in the console's
**dev** tree. Both are the same root cause:

```
esbuild <=0.24.2 — GHSA-67mh-4wv8-2f99
  "esbuild enables any website to send any requests to the development server
   and read the response"
  └─ vite <=6.4.2 depends on a vulnerable esbuild
```

**Status: left in place, deliberately.** `npm audit fix` (non-breaking) resolves
neither. The only remedy is `npm audit fix --force`, which installs **vite 8.2.1
over our vite 5.4.21** — three major versions, taking the Tailwind v4 plugin and
the whole build config with it. That is not a change to make on a hackathon
deadline for the reason below.

**Why the risk is acceptable here:**

- It affects the **dev server only** (`npm run dev`). Built static output is not
  affected.
- The exposure is a malicious website reading dev-server responses **while you
  have the dev server running**. The dev server binds localhost, the repo
  contains no secrets (`.env` is gitignored), and the served content is a trace
  visualiser.
- Nothing is deployed. There is no public origin for a malicious page to attack
  from during normal use.

**Note:** `npm run build` does not currently pass — `console/src/` is still
scaffolding from repo init (`lib/format.ts`, `lib/utils.ts`, `store.ts` and
`App` are unimplemented stubs, so `tsc` reports TS6133/TS2786). That is the
console phase not being started yet, not a regression, and it is tracked by the
console tasks in `IMPLEMENTATION_ROADMAP.md`. Re-check the audit decision above
once the console actually builds.

**If you are evaluating this repo:** this is a judgement call, not an oversight.
Upgrade with `npm audit fix --force` and re-run `npm run build` if you would
rather have it patched — expect Tailwind v4 plugin churn.

---

## Offline verification — do this twice before the event

The demo must survive a dead conference network.

```bash
# 1. disable your network adapter (actually disable it -- don't just trust yourself)
# 2.
make demo
```

Expected: completes end to end, diagnosis via fallback, console renders normally, `OFFLINE`
chip visible in the diagnosis panel.

If anything fetches from a CDN, this is where you find out. Cheapest insurance in the
project.

---

## Daily loop

```bash
make check          # before you start -- confirm green
# ... work ...
make test-fast      # after every meaningful change (<10s)
make check          # before calling a task done
```

Tick the task in `docs/TASKS.md` in the same change that completes it.

---

## Where to read what

| Question | File |
|---|---|
| What are the rules? | `CLAUDE.md` |
| What am I building next? | `docs/TASKS.md` |
| What does this feature have to do? | `docs/FEATURES.md` |
| How do the pieces fit? | `docs/ARCHITECTURE.md` |
| What's the wire format? | `docs/API.md` |
| What should it look like? | `docs/DESIGN.md` |
| How is the console built? | `docs/FRONTEND.md` |
| What does this word mean? | `docs/GLOSSARY.md` |
| Why was this decided? | `docs/DECISIONS.md` |
| Where's the data? | `docs/DATA_SOURCES.md` |
| What do I say on stage? | `docs/DEMO_SCRIPT.md` |
