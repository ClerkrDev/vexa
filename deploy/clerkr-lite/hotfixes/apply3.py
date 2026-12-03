"""Clerkr hotfix 3 (14 Nov 2026, not upstream).

refusal.js: between re-knocks, wipe the browser's cookies (a fresh Google guest
identity) and wait 5/10/20/30 s instead of re-knocking at once with the same state.
Upstream later added the same levers as VEXA_GOOGLE_REKNOCK_WIPE and
VEXA_GOOGLE_REKNOCK_BACKOFF_MS; v0.12.29 has neither.
join.js: the hotfix-1 guest loop also stops when Meet shows "You can't join this
video call" (hotfix 2's join.js half never applied: its marker check matched
hotfix 1's marker).
Idempotent via distinct markers; keeps .orig3 backups.
"""
import shutil
import sys

BASE = "/app/core/meetings/modules/join/dist/googlemeet/"
ok = True

ref = BASE + "refusal.js"
src = open(ref, encoding="utf-8").read()
anchor = "            (0, _host_1.log)(`🔁 Google Meet refused knock ${attempt} of ${exports.GOOGLE_JOIN_MAX_KNOCKS} (${e.evidence}); knocking again`);\n"
add = '''            { // CLERKR_HOTFIX_3_FRESH_GUEST
                const clerkrWaitMs = [5000, 10000, 20000][attempt - 1] ?? 30000;
                await page.context().clearCookies().catch(() => { });
                (0, _host_1.log)(`Clerkr hotfix: cleared browser cookies (fresh guest), waiting ${clerkrWaitMs / 1000} s before knock ${attempt + 1}`);
                await new Promise((r) => setTimeout(r, Math.min(clerkrWaitMs, Math.max(deadline - now() - 30000, 0))));
            }
'''
if "CLERKR_HOTFIX_3_FRESH_GUEST" in src:
    print("refusal.js already has hotfix 3")
elif src.count(anchor) == 1:
    shutil.copy2(ref, ref + ".orig3")
    open(ref, "w", encoding="utf-8").write(src.replace(anchor, anchor + add))
    print("refusal.js patched: fresh guest + growing wait between knocks")
else:
    print("refusal.js anchor not found"); ok = False

join = BASE + "join.js"
src = open(join, encoding="utf-8").read()
anchor = "                if (clerkrNameVisible) break;\n"
add = '''                let clerkrRefused = false; // CLERKR_HOTFIX_2B_STOP_ON_REFUSAL
                for (const s of selectors_1.googleJoinRefusedIndicators) {
                    if (await page.locator(s).first().isVisible().catch(() => false)) { clerkrRefused = true; break; }
                }
                if (clerkrRefused) break;
'''
if "CLERKR_HOTFIX_2B_STOP_ON_REFUSAL" in src:
    print("join.js already has hotfix 2b")
elif src.count(anchor) == 1:
    shutil.copy2(join, join + ".orig3")
    open(join, "w", encoding="utf-8").write(src.replace(anchor, anchor + add))
    print("join.js patched: guest loop stops on refusal")
else:
    print("join.js anchor not found"); ok = False

sys.exit(0 if ok else 1)
