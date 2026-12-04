"""
Pure checks of the meeting pass (no models, no audio files):

    python3 deploy/clerkr-stt/pass/test_meeting_pass.py

Needs numpy only. The end-to-end proof on real dev meetings is in README.md.
"""
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import meeting_pass as mp  # noqa: E402

failures = 0


def ok(cond, msg):
    global failures
    print(("  ok  " if cond else "FAIL ") + msg)
    failures += 0 if cond else 1


# 1. Alignment finds a known offset (live time + 12.4 s = recording time).
turns = mp.parse_turns([
    {"speakerKey": "a", "speaker": "A", "startMs": 0, "endMs": 4000},
    {"speakerKey": "b", "speaker": "B", "startMs": 6000, "endMs": 9000},
    {"speakerKey": "a", "speaker": "A", "startMs": 15000, "endMs": 22000},
    {"speakerKey": "b", "speaker": "B", "startMs": 30000, "endMs": 31500},
    {"speakerKey": "a", "speaker": "A", "startMs": 40000, "endMs": 52000},
])
OFF = 12.4
spans = [(t.start + OFF, t.end + OFF) for t in turns]
off, score = mp.align(turns, spans, 120.0)
ok(abs(off - OFF) <= 0.1, f"alignment finds the offset ({off:.1f} s for {OFF} s)")
ok(score > 0.9, f"with a high score ({score:.2f})")
_, bad = mp.align(turns, [(100.0, 101.0)], 120.0)
ok(bad < mp.MIN_ALIGN_SCORE, f"speech that does not fit the turns near zero scores low ({bad:.2f})")
far, _ = mp.align(turns, [(t.start + 80.0, t.end + 80.0) for t in turns], 200.0)
ok(abs(far) <= mp.ALIGN_SEARCH_S, f"an offset beyond 30 s is never chosen ({far:.1f} s)")

# 2. A missing end time becomes the next start (at most 15 s).
t2 = mp.parse_turns([{"speakerKey": "a", "startMs": 0, "endMs": None},
                     {"speakerKey": "b", "startMs": 5000, "endMs": 7000}])
ok(abs(t2[0].end - 5.0) < 1e-6, "an open turn ends where the next begins")

# 3. Speaker timeline: overlapping turns go to the one that started last.
tl = mp.speaker_timeline(mp.parse_turns([
    {"speakerKey": "a", "speaker": "A", "startMs": 0, "endMs": 10000},
    {"speakerKey": "b", "speaker": "B", "startMs": 8000, "endMs": 12000},
]), 0.0)
ok([(round(a, 1), round(b, 1), t.speaker) for a, b, t in tl] == [(0.0, 8.0, "A"), (8.0, 12.0, "B")],
   "overlap: B from the moment B starts")

# 4. Pieces: never longer than 12 s, never two speakers, speech outside turns gets the nearest speaker.
pieces = mp.build_pieces(turns, OFF, spans + [(OFF + 24.0, OFF + 25.0)], 120.0)
ok(all(p.end - p.start <= mp.MAX_PIECE_S + 1e-6 for p in pieces), "every piece is at most 12 s")
ok(any(p.speaker == "A" and abs(p.start - (OFF + 24.0)) < 0.2 for p in pieces),
   "speech the live text missed gets the nearest speaker (within 3 s)")
long_turn = [p for p in pieces if p.start >= OFF + 40.0 - 0.01]
ok(len(long_turn) == 1 and abs(long_turn[0].end - long_turn[0].start - 12.0) < 1e-6,
   "a 12 s turn stays one piece")
p2 = mp.build_pieces(mp.parse_turns([{"speakerKey": "a", "speaker": "A", "startMs": 0, "endMs": 30000}]),
                     0.0, [(0.0, 30.0)], 40.0)
ok([round(p.end - p.start, 1) for p in p2] == [12.0, 12.0, 6.0], "a 30 s stretch without a pause: 12 + 12 + 6")

# 5. Loop detection (the re-decode trigger).
ok(mp.loops("ryddet af ryddet af ryddet af ryddet af ryddet af ryddet af"), "a repeated phrase is a loop")
ok(not mp.loops("vi sender det på fredag og så ser vi på det"), "ordinary speech is not")

if failures:
    print(f"\n{failures} check(s) failed")
    sys.exit(1)
print("\ntest_meeting_pass.py: all passed")
