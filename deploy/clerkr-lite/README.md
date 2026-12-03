# deploy/clerkr-lite — Clerkr's meeting bot image

`vexaai/vexa-lite:v0.12.29` (pinned by digest) plus the six hotfixes Clerkr applied by hand inside
the Railway container on 14–19 Nov 2026. Until this image runs, **every redeploy or variable change
of the `vexa-lite` service restores the stock image and silently undoes them**: Meet guest joins
stall, Teams 16-digit links fail in 11 s, and the logo camera is gone.

| # | File(s) | What it does | Upstream? |
|---|---|---|---|
| 1 | `googlemeet/join.js` | Clicks Meet's "Continue as guest" interstitial before the name box | not upstream |
| 2 | `googlemeet/refusal.js` | 10 knocks instead of 3 when Meet refuses the bot | upstream main default |
| 3 | `googlemeet/refusal.js`, `join.js` | Fresh guest (cookies wiped) and a 5/10/20/30 s wait between knocks; the guest loop stops at once on "You can't join" | upstream later added env levers |
| 4 | `browser-args.js`, remote-browser `args.js`, `googlemeet/join.js` | The Clerkr logo (`/app/storage/clerkr-camera.y4m`) as the bot's camera; Meet leaves the camera on | not upstream |
| 5 | `bot_spawn/service.py` (both copies; `/app/meeting-api/src` is the one that runs) | Teams ids of 16–17 digits join on `/meet/<id>?p=<passcode>` | upstream main 089bdd613, in no stable image |
| 6 | `browser-args.js`, remote-browser `args.js`, `msteams/join.js` | `--use-fake-device-for-media-stream` (without it Chromium has no camera at all) + a silent fake mic; Teams leaves the camera on | not upstream |

The scripts in `hotfixes/` are the exact files that were run in the container. `assets/clerkr-camera.png`
is the logo frame (`clerkr-camera.html` is its source); the build turns it into the `.y4m`.

## Proof (3 Dec 2026, no Docker on the build machine)

1. Copied out of the running container (read only): the stock originals (the `.orig*` backups the
   scripts left), the patched files now running, and the two media files.
2. Ran `apply.py` … `apply6.py` in order against the stock originals in a local copy: all exit 0.
3. The seven patched files are **byte-identical** to the ones running in the container today.
4. The generated logo has the identical brightness plane (PSNR y = inf, colour planes 59/73 dB:
   a different ffmpeg build). The generated silence decodes to the identical samples.
5. `verify.sh` passes on the live files and on the rebuilt copy, and fails with 15 misses on the
   stock files.

Not done: the image itself has not been built (no Docker here; the first build is Railway's).

## Switch the Railway service (Niels; dev only)

Project `clerkr-meeting-bot`, environment `development`, service `vexa-lite`. Do it when no bot is in a
meeting: the switch redeploys the service.

1. Settings › Source: **Connect repo** `ClerkrDev/vexa`, branch `clerkr`.
2. Settings › **Root Directory**: `deploy/clerkr-lite` (Railway then builds this `Dockerfile`).
3. Keep every variable as it is (`PORT=8056` stays).
4. Deploy. The build log must end with `verify.sh: all six Clerkr hotfixes in place`. A failed build
   leaves the running deployment untouched.
5. Check: `railway ssh -s vexa-lite -e development -- sh /opt/clerkr/verify.sh`, and `/health` answers.

**Rollback:** Settings › Source › image `vexaai/vexa-lite:v0.12.29`. That restores the stock image
without the hotfixes; re-apply them by hand from `hotfixes/` over `railway ssh` as before.

## Moving to a newer Vexa

Change the `FROM` line (tag and digest). If upstream changed a file a hotfix touches, the script finds its
anchor 0 or 2 times, exits 1, and the build fails with the file named. Drop hotfixes upstream now carries
(2, 3 and 5 are in upstream main) rather than forcing them.
