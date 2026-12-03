"""Clerkr hotfix 5 (19 Nov 2026, upstream main 089bdd613, in no stable image yet):
Teams meeting ids of 16-17 digits join on /meet/<id>?p=<passcode>.

v0.12.29's meeting-api only treats a 10-15 digit Teams id as a short id. Teams now
hands out 16-digit ids, so such an id fell back to /l/meetup-join/<id> with the
passcode dropped, a link Teams cannot open: the bot failed at Step 2.5 in 11 s
(first Teams try, 19 Nov 07:04 UTC, Vexa meeting 8). Upstream widened the rule to
10-17 digits on 3 Nov; this does the same.

The image holds TWO copies of meeting-api. The one that runs is /app/meeting-api/src
(supervisord: directory=/app/meeting-api, PYTHONPATH=/app/meeting-api/src); the
/app/core/... copy is the source tree. Both are patched so they agree.

After running: supervisorctl restart vexa:meeting-api (only when no bot is running).
Idempotent via the pattern itself; keeps a .orig5 backup of each file.
"""
import shutil
import sys

PATHS = [
    "/app/meeting-api/src/meeting_api/bot_spawn/service.py",  # the one that runs
    "/app/core/meetings/services/meeting-api/src/meeting_api/bot_spawn/service.py",
]
OLD = '_TEAMS_SHORT_ID = re.compile(r"^\\d{10,15}$")'
NEW = '_TEAMS_SHORT_ID = re.compile(r"^\\d{10,17}$")'

ok = True
for path in PATHS:
    src = open(path).read()
    if NEW in src:
        print("already patched", path)
        continue
    if src.count(OLD) != 1:
        print("pattern not found exactly once, not patching", path)
        ok = False
        continue
    shutil.copy2(path, path + ".orig5")
    open(path, "w").write(src.replace(OLD, NEW))
    print("patched", path)
sys.exit(0 if ok else 1)
