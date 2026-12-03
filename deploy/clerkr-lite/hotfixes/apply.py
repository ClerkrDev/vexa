"""Clerkr hotfix (14 Nov 2026, not upstream): click Meet's guest interstitial.

Google Meet can show a signed-out guest "Continue as guest" / "Sign in with Google"
before the name input. Vexa's anonymous join (v0.12.29 and upstream main of 4 Nov)
waits for the name input only, so the bot never knocks. This inserts a short loop
before the name-input wait: for up to 45 s, click "Continue as guest" when shown,
click "Continue without microphone and camera" when shown, and stop as soon as a
name input is visible. Idempotent; keeps join.js.orig as the backup.
"""
import shutil
import sys

PATH = "/app/core/meetings/modules/join/dist/googlemeet/join.js"
MARK = "CLERKR HOTFIX 2026-11-14"
ANCHOR = '        (0, _host_1.log)("Attempting to find name input field...");\n'

PATCH = '''        // CLERKR HOTFIX 2026-11-14 (not upstream): Meet may show a guest interstitial
        // ("Continue as guest" / "Sign in with Google") or a camera/mic prompt before
        // the name input. Click through them; stop once a name input is visible.
        try {
            const clerkrGuest = page.getByRole("button", { name: /continue as guest/i }).first();
            const clerkrNoMedia = page.getByRole("button", { name: /continue without microphone and camera/i }).first();
            const clerkrDeadline = Date.now() + 45000;
            let clerkrClickedGuest = false;
            while (Date.now() < clerkrDeadline) {
                let clerkrNameVisible = false;
                for (const s of selectors_1.googleNameInputSelectors) {
                    if (await page.locator(s).first().isVisible().catch(() => false)) { clerkrNameVisible = true; break; }
                }
                if (clerkrNameVisible) break;
                if (!clerkrClickedGuest && await clerkrGuest.isVisible().catch(() => false)) {
                    (0, _host_1.log)("Clerkr hotfix: guest interstitial shown, clicking Continue as guest.");
                    await clerkrGuest.click({ timeout: 10000 });
                    clerkrClickedGuest = true;
                    await page.waitForTimeout(1500);
                    continue;
                }
                if (await clerkrNoMedia.isVisible().catch(() => false)) {
                    (0, _host_1.log)("Clerkr hotfix: camera/mic prompt shown, continuing without them.");
                    await clerkrNoMedia.click({ timeout: 10000 }).catch(() => {});
                    await page.waitForTimeout(1000);
                    continue;
                }
                await page.waitForTimeout(500);
            }
        }
        catch (e) {
            (0, _host_1.log)(`Clerkr hotfix: guest interstitial check failed: ${e && e.message ? e.message : e}`);
        }
'''

src = open(PATH, encoding="utf-8").read()
if MARK in src:
    print("already patched")
    sys.exit(0)
if src.count(ANCHOR) != 1:
    print(f"anchor found {src.count(ANCHOR)} times, not patching")
    sys.exit(1)
shutil.copy2(PATH, PATH + ".orig")
open(PATH, "w", encoding="utf-8").write(src.replace(ANCHOR, PATCH + ANCHOR))
print("patched")
