"""Clerkr hotfix 6 (19 Nov 2026, not upstream): the Clerkr logo camera actually works.

Hotfix 4 pointed Chromium's fake camera at /app/storage/clerkr-camera.y4m, but without
--use-fake-device-for-media-stream Chromium has no camera at all (getUserMedia ->
NotFoundError), so the logo never showed anywhere. This adds that flag. The flag also swaps
the PulseAudio VirtualMicrophone for Chromium's fake mic, so the fake mic plays a silent WAV.
Capture and recording are unaffected: they tap the remote WebRTC tracks, not the mic (proven
in-container 19 Nov: a loopback remote track peaks at 0.5093 with and without the flags). The
PulseAudio mic only fed Vexa's voice-agent speak path, which Clerkr does not use.

1. browser-args.js (join module, shared by Meet, Teams and Zoom) and remote-browser
   args.js: + --use-fake-device-for-media-stream
            + --use-file-for-fake-audio-capture=/app/storage/clerkr-silence.wav
2. /app/storage/clerkr-silence.wav: 10 s of silence (Chromium loops it).
3. msteams/join.js Step 3: no longer turns the camera off; turns it on if Teams starts it off.
   Meet already leaves the camera on (hotfix 4).

Bots are spawned per meeting, so the next bot picks this up; no restart.
Idempotent via markers; keeps .orig6 backups. `python3 apply6.py --revert` restores them.
"""
import os
import shutil
import subprocess
import sys

Y4M = "/app/storage/clerkr-camera.y4m"
WAV = "/app/storage/clerkr-silence.wav"
MARK = "CLERKR_HOTFIX_6"
JOIN = "/app/core/meetings/modules/join/dist/"
ARGS = "/app/core/meetings/modules/remote-browser/dist/args.js"
BROWSER_ARGS = JOIN + "browser-args.js"
TEAMS = JOIN + "msteams/join.js"
FILES = [BROWSER_ARGS, ARGS, TEAMS]
ok = True

if "--revert" in sys.argv:
    for path in FILES:
        if os.path.exists(path + ".orig6"):
            shutil.copy2(path + ".orig6", path)
            print(f"{os.path.basename(path)}: restored from .orig6")
        else:
            print(f"{os.path.basename(path)}: no .orig6 backup, left as is")
    sys.exit(0)

if not os.path.exists(Y4M):
    print("camera file missing (hotfix 4 not applied?), not patching"); sys.exit(1)

if not os.path.exists(WAV):
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "anullsrc=r=48000:cl=mono", "-t", "10", "-c:a", "pcm_s16le", WAV],
        check=True,
    )
    print(f"{WAV}: created")
else:
    print(f"{WAV}: already there")


def patch(path, pairs):
    global ok
    src = open(path, encoding="utf-8").read()
    if MARK in src:
        print(f"{os.path.basename(path)}: already has hotfix 6"); return
    out = src
    for old, new, expect in pairs:
        n = out.count(old)
        if n != expect:
            print(f"{path}: expected {expect} x {old[:60]!r}, found {n}; not patching"); ok = False; return
        out = out.replace(old, new)
    shutil.copy2(path, path + ".orig6")
    open(path, "w", encoding="utf-8").write(out)
    print(f"{os.path.basename(path)}: patched")


# 1. Launch flags. Both files carry hotfix 4's camera file line exactly once.
cam_dq = f'"--use-file-for-fake-video-capture={Y4M}", // CLERKR_HOTFIX_4 logo camera\n'
patch(BROWSER_ARGS, [(
    cam_dq,
    cam_dq
    + f'    "--use-fake-device-for-media-stream", // {MARK}: without it Chromium has no camera\n'
    + f'    "--use-file-for-fake-audio-capture={WAV}", // {MARK}: the fake mic stays silent\n',
    1,
)])
cam_sq = f"        '--use-file-for-fake-video-capture={Y4M}',\n"
patch(ARGS, [(
    cam_sq,
    cam_sq
    + f"        '--use-fake-device-for-media-stream', // {MARK}\n"
    + f"        '--use-file-for-fake-audio-capture={WAV}', // {MARK}\n",
    1,
)])

# 3. Teams pre-join: leave the camera on, turn it on when Teams starts it off.
teams_old = '''    // Turn camera off to be unobtrusive
    try {
        const cameraButton = page.locator(selectors_1.teamsCameraButtonSelectors[0]);
        await cameraButton.waitFor({ timeout: 5000 });
        await cameraButton.click();
        (0, _host_1.log)("✅ Camera turned off");
    }
    catch (error) {
        (0, _host_1.log)("ℹ️ Camera button not found or already off");
    }
'''
teams_new = '''    // CLERKR_HOTFIX_6: the camera stays on so the meeting sees the Clerkr logo.
    try {
        const clerkrCamOn = page.locator('button[aria-label*="Turn on camera"], button[aria-label*="Turn camera on"]').first();
        const clerkrCamOff = page.locator('button[aria-label*="Turn off camera"], button[aria-label*="Turn camera off"]').first();
        await page.locator('button[aria-label*="Turn on camera"], button[aria-label*="Turn camera on"], button[aria-label*="Turn off camera"], button[aria-label*="Turn camera off"]')
            .first().waitFor({ timeout: 5000 }).catch(() => { });
        if (await clerkrCamOn.isVisible().catch(() => false)) {
            await clerkrCamOn.click({ timeout: 5000 });
            (0, _host_1.log)("Clerkr hotfix: camera turned on to show the Clerkr logo.");
        }
        else if (await clerkrCamOff.isVisible().catch(() => false)) {
            (0, _host_1.log)("Clerkr hotfix: camera already on, left on to show the Clerkr logo.");
        }
        else {
            (0, _host_1.log)("Clerkr hotfix: no camera button found; camera left as Teams set it.");
        }
    }
    catch (error) {
        (0, _host_1.log)("Clerkr hotfix: could not turn the camera on.");
    }
'''
patch(TEAMS, [(teams_old, teams_new, 1)])

sys.exit(0 if ok else 1)
