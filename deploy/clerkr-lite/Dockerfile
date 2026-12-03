# Clerkr's meeting bot: upstream vexa-lite v0.12.29 plus Clerkr's six hotfixes.
#
# Until 3 Dec 2026 the hotfixes lived only inside the running Railway container
# (applied by hand over `railway ssh`, 14-19 Nov), so any redeploy or variable
# change silently undid them. Built from this file they are part of the image.
# README.md says what each one does and how to switch the Railway service.
#
# The build fails if a hotfix does not apply or a marker is missing afterwards
# (verify.sh), so a new base image can never ship with a patch quietly skipped.

FROM vexaai/vexa-lite:v0.12.29@sha256:baaac073a129fa60bf71263985e702ee00863fd178fe78134b02902917c0ef55

COPY hotfixes/ /opt/clerkr/hotfixes/
COPY verify.sh /opt/clerkr/verify.sh
COPY assets/clerkr-camera.png /app/storage/clerkr-camera.png

# 1. The logo the bot shows as its camera: 1 s of the PNG at 5 fps, 1280x720
#    (the same shape as the hand-made file, 14 Nov). Hotfix 4 needs it to exist.
# 2. Hotfixes 1-6 in order. Each is idempotent and keeps .orig backups.
#    Hotfix 6 makes /app/storage/clerkr-silence.wav itself.
# 3. verify.sh: every marker present, every patched script still parses.
RUN set -eux; \
    ffmpeg -hide_banner -loglevel error -y -loop 1 -framerate 5 \
        -i /app/storage/clerkr-camera.png -t 1 -vf scale=1280:720 -pix_fmt yuv420p \
        -f yuv4mpegpipe /app/storage/clerkr-camera.y4m; \
    cd /opt/clerkr/hotfixes; \
    for f in apply.py apply2.py apply3.py apply4.py apply5.py apply6.py; do python3 "$f"; done; \
    sh /opt/clerkr/verify.sh

# ENTRYPOINT, CMD, HEALTHCHECK and the exposed ports are the base image's.
