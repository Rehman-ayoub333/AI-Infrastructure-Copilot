#!/usr/bin/env bash
# Record the backup demo video.
#
# NON-NEGOTIABLE, and do it the moment Milestone D lands -- not on the last day.
# Nobody has ever lost points for playing a recording. People lose every time a
# live demo hangs.
#
# TODO S-02: implement.

set -euo pipefail

# Implementation notes:
#
# - Start the API and console, wait for readiness, run the demo scenario at a
#   fixed seed, capture the browser window.
# - 1920x1080, 60fps, no cursor unless you are actually pointing at something.
# - Record TWICE: the full 5 minutes, and the 20-second reveal clip on its own.
#   The short clip is what goes in the submission and on social.
# - No system notifications. No visible clock. Full screen, no browser chrome.
# - Output: demo/backup.mp4 and demo/reveal-clip.mp4
#
# ffmpeg on X11:
#   ffmpeg -f x11grab -framerate 60 -video_size 1920x1080 -i :0.0 demo/backup.mp4
# On Windows/WSL, OBS is simpler and more reliable.

echo "S-02: not implemented"
exit 1
