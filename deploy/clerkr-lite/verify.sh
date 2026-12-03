#!/bin/sh
# Fails the image build unless all six Clerkr hotfixes are in place.
# ROOT is empty in the image; a test run on a copied tree sets it.
set -eu
ROOT="${ROOT:-}"
J="$ROOT/app/core/meetings/modules/join/dist"
RB="$ROOT/app/core/meetings/modules/remote-browser/dist/args.js"
S1="$ROOT/app/meeting-api/src/meeting_api/bot_spawn/service.py"
S2="$ROOT/app/core/meetings/services/meeting-api/src/meeting_api/bot_spawn/service.py"
fail=0

need() { # file, fixed string, what it proves
  if grep -qF -- "$2" "$1"; then
    echo "ok   $3"
  else
    echo "FAIL $3 ($1 lacks: $2)"; fail=1
  fi
}

need "$J/googlemeet/join.js"    "CLERKR HOTFIX 2026-11-14"            "1 Meet: click Continue as guest"
need "$J/googlemeet/refusal.js" "GOOGLE_JOIN_MAX_KNOCKS = 10"         "2 Meet: 10 knocks"
need "$J/googlemeet/refusal.js" "CLERKR_HOTFIX_3_FRESH_GUEST"         "3 Meet: fresh guest and a wait between knocks"
need "$J/googlemeet/join.js"    "CLERKR_HOTFIX_2B_STOP_ON_REFUSAL"    "3 Meet: guest loop stops on refusal"
need "$J/browser-args.js"       "CLERKR_HOTFIX_4"                     "4 logo camera file (join browser)"
need "$RB"                      "/app/storage/clerkr-camera.y4m"      "4 logo camera file (remote browser)"
need "$J/googlemeet/join.js"    "CLERKR_HOTFIX_4_CAMERA_ON"           "4 Meet: camera left on"
need "$S1"                      '^\d{10,17}$'                         "5 Teams 16-17 digit ids (running meeting-api)"
need "$S2"                      '^\d{10,17}$'                         "5 Teams 16-17 digit ids (source copy)"
need "$J/browser-args.js"       "--use-fake-device-for-media-stream"  "6 fake camera device (join browser)"
need "$RB"                      "--use-fake-device-for-media-stream"  "6 fake camera device (remote browser)"
need "$J/msteams/join.js"       "CLERKR_HOTFIX_6"                     "6 Teams: camera left on"

for f in "$ROOT/app/storage/clerkr-camera.y4m" "$ROOT/app/storage/clerkr-silence.wav"; do
  if [ -s "$f" ]; then echo "ok   $(basename "$f") present"; else echo "FAIL $f missing"; fail=1; fi
done

# The patched scripts must still parse.
for f in "$J/googlemeet/join.js" "$J/googlemeet/refusal.js" "$J/browser-args.js" "$J/msteams/join.js" "$RB"; do
  if node --check "$f"; then echo "ok   parses: ${f#"$ROOT"}"; else echo "FAIL syntax: $f"; fail=1; fi
done
for f in "$S1" "$S2"; do
  if python3 -c "import ast, sys; ast.parse(open(sys.argv[1]).read())" "$f"; then
    echo "ok   parses: ${f#"$ROOT"}"
  else
    echo "FAIL syntax: $f"; fail=1
  fi
done

[ "$fail" -eq 0 ] && echo "verify.sh: all six Clerkr hotfixes in place" || { echo "verify.sh: FAILED"; exit 1; }
