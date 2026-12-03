"""Clerkr hotfix 2 (14 Nov 2026, not upstream).

1. refusal.js: GOOGLE_JOIN_MAX_KNOCKS 3 -> 10 (upstream main's default; Meet refused
   5 of 7 knocks from Railway on 14 Nov, ~1-3% of 10-knock joins fail at that rate).
2. join.js: the guest-interstitial loop from hotfix 1 also stops as soon as Meet's
   "You can't join this video call" shows, so a refused knock is handed to the
   re-knock logic at once instead of after the loop's 45 s.
Idempotent; keeps .orig2 backups.
"""
import shutil
import sys

BASE = "/app/core/meetings/modules/join/dist/googlemeet/"
ok = True

ref = BASE + "refusal.js"
src = open(ref, encoding="utf-8").read()
old, new = "exports.GOOGLE_JOIN_MAX_KNOCKS = 3;", "exports.GOOGLE_JOIN_MAX_KNOCKS = 10; // CLERKR HOTFIX 2026-11-14 (was 3)"
if new in src:
    print("refusal.js already patched")
elif src.count(old) == 1:
    shutil.copy2(ref, ref + ".orig2")
    open(ref, "w", encoding="utf-8").write(src.replace(old, new))
    print("refusal.js patched: 10 knocks")
else:
    print("refusal.js anchor not found"); ok = False

join = BASE + "join.js"
src = open(join, encoding="utf-8").read()
anchor = "                if (clerkrNameVisible) break;\n"
add = '''                let clerkrRefused = false;
                for (const s of selectors_1.googleJoinRefusedIndicators) {
                    if (await page.locator(s).first().isVisible().catch(() => false)) { clerkrRefused = true; break; }
                }
                if (clerkrRefused) break; // CLERKR HOTFIX 2: let the refusal path re-knock now
'''
if "CLERKR HOTFIX 2" in src:
    print("join.js already patched")
elif src.count(anchor) == 1:
    shutil.copy2(join, join + ".orig2")
    open(join, "w", encoding="utf-8").write(src.replace(anchor, anchor + add))
    print("join.js patched: loop stops on refusal")
else:
    print("join.js anchor not found"); ok = False

sys.exit(0 if ok else 1)
