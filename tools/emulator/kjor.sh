#!/bin/bash
# kjor.sh <apk> <vanlig|liten> <prøve>...: kjører prøvene på emulatoren.
# «liten» er det trangeste vi vil støtte: liten skjerm (360 x 640 dp), større skrift og mørkt tema.
set -e
apk=$1 skjerm=$2
shift 2
if [ "$skjerm" = liten ]; then
  adb shell wm size 1080x1920
  adb shell wm density 480
  adb shell settings put system font_scale 1.3
  adb shell cmd uimode night yes
  sleep 5
fi
for p in "$@"; do python3 "tools/emulator/$p.py" "$apk"; done
