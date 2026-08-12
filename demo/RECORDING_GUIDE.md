# Recording the backup video — D-02

**This is the one Phase 8 task that cannot be automated.** Screen capture needs a
screen, a human, and a voice. Everything else here is set up so the recording is
one sitting rather than an afternoon.

**This is insurance, not polish. Nobody has ever lost points for playing a
recording.** If anything is uncertain on the day — the projector, the network,
the machine, your voice — play the file.

---

## Two artefacts, both required

| File | Length | What it is |
|---|---|---|
| `demo/backup.mp4` | ~3:00 | The full demo, narrated, exactly as you would give it live |
| `demo/reveal.mp4` | ~0:20 | The reveal on its own, no narration needed |

`preflight.sh` checks for both by name and reports HUMAN until they exist.
Neither is committed — see the note at the bottom.

---

## Before you hit record

```bash
bash scripts/preflight.sh     # must be green, 0 FAIL, 0 WARN
make metrics                  # regenerate the slide from a fresh bench run
```

Then, in order:

1. **Disable the network adapter.** Not airplane mode, not "unset the key" — the
   adapter. This is also the human check preflight asks for, so do both at once.
   `Settings → Network → Wi-Fi → Disable`, or as admin:
   `Disable-NetAdapter -Name "Wi-Fi" -Confirm:$false`.
2. **Close everything else.** Notifications off. One browser window.
3. **1920×1080, exactly.** The console's known limitation is measured at that
   size: 7 of 8 explanation lines fit before scrolling (3 of 11 at 1440×900).
   Recording at anything else re-opens a question that has already been decided.
4. **Browser at 100% zoom, no bookmarks bar.** The console is a single dense
   screen; every pixel of chrome costs you a row of `BaselinePanel`.
5. `make dev`, open <http://localhost:5173>, pick **job_1**, and let one run go
   through completely before recording. The first run of the day warms DuckDB
   and pyarrow; a cold first window looks like a stalled detector on camera.

---

## The 20-second reveal clip — record this one FIRST

Record it first because it is the artefact you will actually use, and because
doing it first means you have already seen the run once when you record the
long one.

**Start the recording during the BASELINE phase**, around window 3 of 5. Stop
about five seconds after the ground-truth badge lands.

The three things that must be in frame, in this order:

1. **r0's cell lighting** in the cohort grid — the only cell that changes.
2. **The orange divergence line separating** from the grey cohort median, with
   the onset→detection band drawn behind it.
3. **`GROUND TRUTH: MATCH`** — arriving *after* the diagnosis, never before.

No narration needed. If you want one line over it, it is:

> "It found the worker no threshold can see, named it, and the ground truth
> agreed — six minutes after onset."

**Do not say "worker 0 clearly degraded."** Not in the clip, not anywhere. It is
a marginal detection; see `demo/DECK.md`.

---

## The 3-minute demo

Follow `docs/DEMO_PLAN.md` for the beats and `demo/DECK.md` for the exact
wording. The four things that must be said out loud, because they are the
difference between a demo that survives questions and one that does not:

1. **"The agent call is pre-recorded so this runs with no network."** In the
   narration, at the agent segment. Not a footnote.
2. **"This is a marginal detection — it clears our threshold by 0.66
   percentage points and holds for exactly the three windows we require."**
   Say it before anyone finds it.
3. **"The meter is in GPU-hours, not dollars"** — and why: no price for this
   hardware is cited anywhere in the project.
4. **"Minutes instead of never."** Never quote a TTD other than 360 s.

If the console misbehaves mid-take, **do not restart the take from the top**.
Record the headless run as a fallback B-roll instead — it produces the same
verdicts and takes 105 seconds:

```bash
make demo | tee demo/slides/headless-run.txt
```

---

## Capture settings

| | |
|---|---|
| Resolution | 1920×1080, no scaling |
| Frame rate | 30 fps is enough; the console's motion is diegetic and slow |
| Audio | Headset mic, not the laptop's. Record a 5-second test and listen back. |
| Tool | OBS, or Xbox Game Bar (`Win+G`) if you want zero setup |
| Format | H.264 MP4. Not MKV — some submission portals reject it. |

Check the file plays **on a machine that is not this one** before you rely on it.

---

## Why these files are not committed

`.gitignore` does not exclude them, but they should not be committed anyway: a
3-minute 1080p capture is tens of megabytes, and this repository is read as a
portfolio artefact. Keep them beside the repo and upload them to the submission
portal directly. If you do want them tracked, add them to `.gitignore` first and
upload separately — do not let a video be the reason a clone is slow.
