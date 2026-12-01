#!/bin/sh
# Run the app inside a containerised desktop session, shown in a nested X server on this screen.
#   scripts/containers/desktop-test.sh <image> <session command> <home folder> [<steps script>]
#   e.g.  scripts/containers/desktop-test.sh awt-test/debian-xfce startxfce4 /tmp/xfce-home steps.sh
# The checkout is mounted read-only at /app, the home folder at /home/tester (keep it between runs: the
# app's drawing environment is set up there once).  The steps script runs inside the session once it
# has started; the display stays up for 5 seconds after it.  Screenshots: run
#   ffmpeg -f x11grab -video_size 1280x800 -i :$DISPLAY_NO -frames:v 1 shot.png   on this computer.
set -e
IMAGE=$1 SESSION=$2 HOME_DIR=$3 STEPS=${4:-}
DISPLAY_NO=${DISPLAY_NO:-58}
APP=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
mkdir -p "$HOME_DIR"
Xephyr :$DISPLAY_NO -ac -br -noreset -screen ${SCREEN:-1280x800} >/dev/null 2>&1 &
XPID=$!
trap 'kill $XPID 2>/dev/null' EXIT
sleep 2
docker run --rm --name awt-desktop-$DISPLAY_NO --ipc=host -e DISPLAY=:$DISPLAY_NO -e STEPS=/steps.sh \
    -v /tmp/.X11-unix:/tmp/.X11-unix -v "$APP":/app:ro -v "$HOME_DIR":/home/tester \
    ${STEPS:+-v "$(readlink -f "$STEPS")":/steps.sh:ro} ${EXTRA_MOUNTS:-} \
    "$IMAGE" dbus-run-session -- sh -c "$SESSION >/home/tester/session.log 2>&1 & sleep ${SETTLE:-8}; \
        if [ -f /steps.sh ]; then sh /steps.sh; fi; sleep 5"
