"""Clerkr hotfix 4 (14 Nov 2026, not upstream): the Clerkr logo as the bot's camera.

1. browser-args.js (join module, shared by Meet, Teams and Zoom) and remote-browser
   args.js: Chromium's fake camera plays /app/storage/clerkr-camera.y4m instead of
   /dev/null (which gave no working camera at all).
2. googlemeet/join.js: the lobby step that turned the camera off now leaves it on,
   and turns it on when Meet starts it off.
3. googlemeet/join.js, hotfix-1 loop: Meet's camera/mic prompt is answered with
   Use microphone and camera (the mic is muted right after by the existing step).
Idempotent via markers; keeps .orig4 backups.
"""
import os
import shutil
import sys

Y4M = "/app/storage/clerkr-camera.y4m"
JOIN = "/app/core/meetings/modules/join/dist/"
ok = True

if not os.path.exists(Y4M):
    print("camera file missing, not patching"); sys.exit(1)


def patch(path, pairs, marker):
    global ok
    src = open(path, encoding="utf-8").read()
    if marker in src:
        print(f"{os.path.basename(path)}: already has hotfix 4"); return
    out = src
    for old, new, expect in pairs:
        n = out.count(old)
        if n != expect:
            print(f"{path}: expected {expect} x {old[:50]!r}, found {n}; not patching"); ok = False; return
        out = out.replace(old, new)
    shutil.copy2(path, path + ".orig4")
    open(path, "w", encoding="utf-8").write(out)
    print(f"{os.path.basename(path)}: patched")


arg_old = "--use-file-for-fake-video-capture=/dev/null"
arg_new = f"--use-file-for-fake-video-capture={Y4M}"  # CLERKR_HOTFIX_4
patch(JOIN + "browser-args.js", [(f'"{arg_old}",', f'"{arg_new}", // CLERKR_HOTFIX_4 logo camera', 1)], "CLERKR_HOTFIX_4")
ra = "/app/core/meetings/modules/remote-browser/dist/args.js"
src = open(ra, encoding="utf-8").read()
if Y4M in src:
    print("args.js: already has hotfix 4")
elif src.count(arg_old) == 1:
    shutil.copy2(ra, ra + ".orig4")
    open(ra, "w", encoding="utf-8").write(src.replace(arg_old, arg_new))
    print("args.js: patched")
else:
    print("args.js: anchor not found"); ok = False

cam_on = '''            try { // CLERKR_HOTFIX_4_CAMERA_ON
                const clerkrCamOn = page.locator('[aria-label*="Turn on camera"]').first();
                if (await clerkrCamOn.isVisible().catch(() => false)) {
                    await clerkrCamOn.click({ timeout: 5000 });
                    (0, _host_1.log)("Clerkr hotfix: camera turned on to show the Clerkr logo.");
                }
                else {
                    (0, _host_1.log)("Clerkr hotfix: no camera button to turn on.");
                }
            }
            catch (e2) {
                (0, _host_1.log)("Clerkr hotfix: could not turn the camera on.");
            }
'''
patch(JOIN + "googlemeet/join.js", [
    ('                await clickHandle(cameraHandle, "camera");\n',
     '                (0, _host_1.log)("Clerkr hotfix: camera left on to show the Clerkr logo."); // CLERKR_HOTFIX_4\n', 2),
    ('                (0, _host_1.log)("Camera turned off.");\n', '', 1),
    ('            (0, _host_1.log)("Camera already off or not found.");\n', cam_on, 2),
    ('name: /continue without microphone and camera/i',
     'name: /use microphone and camera|continue without microphone and camera/i', 1),
], "CLERKR_HOTFIX_4")

sys.exit(0 if ok else 1)
