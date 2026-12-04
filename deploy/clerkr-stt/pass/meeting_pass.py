"""
Clerkr's after-meeting pass: the whole recording of a meeting, transcribed again
with the models the Danish speech-to-text comparison picked (3 Dec 2026), keeping
the speaker names the meeting platform gave the live transcript.

    POST /v1/meeting-pass   (Authorization: Bearer <API_TOKEN> or X-API-Key)
      file   the recording, any format ffmpeg reads (Vexa stores WebM/Opus)
      turns  JSON list of the live transcript's turns, in order:
             [{"speakerKey": "...", "speaker": "Name", "startMs": 0, "endMs": 4200}, ...]
             (times in the live transcript's own time base; no text is sent)
    -> {"offsetMs", "alignScore", "utterances": [...], "stats": {...}, "models": {...}}

How it works:
  1. Decode to 16 kHz mono in memory (ffmpeg over pipes, nothing on disk).
  2. Align. Clerkr's live times should start where the recording starts; the pass
     checks it. The offset is where the live turns correlate best with recorded speech
     (Silero VAD), searched within 30 s either way: Vexa starts the recording with the
     transcript, and three dev meetings gave 0.7-1.0 s. A wider search found false peaks
     20 s and more away on a meeting with long monologues (0.56 against the true 0.68),
     so a recording that does not fit near zero is refused (422) and Clerkr keeps the
     live text, rather than moving every speaker.
  3. Cut. One speaker timeline from the live turns: at any moment the speaker is the one
     whose turn started last (Vexa's turns of different people overlap by their timing,
     rarely because two people talk at once). Recorded speech is cut at pauses and at
     speaker changes, joined per speaker while the gap is under 1 s, in pieces of at most
     12 s (Edda skips speech in longer pieces). Speech no live turn covers gets the
     nearest speaker within 3 s, else "unknown": the live text missed it, this pass does not.
  4. Route. Whisper turbo detects the language of each piece; only English with
     probability >= 0.7 goes to turbo, everything else (Danish, Norwegian, Swedish)
     to Edda v0.2. Edda decodes without timestamp tokens (it was trained without them);
     a decode that loops is redone with no_repeat_ngram_size=4.
  5. Answer with utterances in the recording's own time base (so a minute link plays
     the right second), each with the live speaker.

Logs carry counts and timings only, never text. Errors answer with a reason word.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field

import numpy as np

SR = 16000
MAX_PIECE_S = 12.0
JOIN_GAP_S = 1.0
NEAREST_SPEAKER_S = 3.0
MIN_SPEECH_S = 0.3
EN_MIN_PROB = 0.7
MIN_ALIGN_SCORE = float(os.getenv("MIN_ALIGN_SCORE", "0.2"))
ALIGN_SEARCH_S = 30.0
EPS = 1e-3
GRID_HZ = 10


# ── 1. Decode ────────────────────────────────────────────────────────────────

def decode_audio(data: bytes) -> np.ndarray:
    """Any format ffmpeg reads -> float32 mono 16 kHz, over pipes only."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"],
        input=data, capture_output=True, timeout=600,
    )
    if proc.returncode != 0:
        raise ValueError("decode_failed")
    audio = np.frombuffer(proc.stdout, dtype=np.float32)
    if audio.size < SR:
        raise ValueError("audio_too_short")
    return audio


def speech_spans(audio: np.ndarray) -> list[tuple[float, float]]:
    """Speech regions in seconds (Silero VAD, the one faster-whisper ships)."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    opts = VadOptions(threshold=0.5, min_silence_duration_ms=300, speech_pad_ms=150)
    return [(t["start"] / SR, t["end"] / SR) for t in get_speech_timestamps(audio, opts)]


# ── 2. Align ─────────────────────────────────────────────────────────────────

@dataclass
class Turn:
    speaker_key: str
    speaker: str
    start: float          # seconds, live time base
    end: float


def parse_turns(raw: list[dict]) -> list[Turn]:
    turns: list[Turn] = []
    for i, t in enumerate(raw):
        s = float(t["startMs"]) / 1000.0
        e = t.get("endMs")
        e = float(e) / 1000.0 if e is not None else None
        if e is None or e <= s:
            nxt = float(raw[i + 1]["startMs"]) / 1000.0 if i + 1 < len(raw) else s + 3.0
            e = min(max(nxt, s + 0.5), s + 15.0)
        turns.append(Turn(str(t.get("speakerKey") or t.get("speaker") or "?"),
                          str(t.get("speaker") or t.get("speakerKey") or "?"), s, e))
    turns.sort(key=lambda t: t.start)
    return turns


def align(turns: list[Turn], spans: list[tuple[float, float]], duration_s: float) -> tuple[float, float]:
    """(offset_s, score): recording_time = live_time + offset_s. Score = Pearson
    correlation between "a live turn is running" and "speech is recorded" on a 0.1 s
    grid, at the best offset within ALIGN_SEARCH_S either way."""
    if not turns or not spans:
        return 0.0, 0.0
    n = int(duration_s * GRID_HZ) + 1
    vm = np.zeros(n, dtype=np.float64)
    for a, b in spans:
        vm[int(a * GRID_HZ):int(b * GRID_HZ)] = 1
    m = int(max(t.end for t in turns) * GRID_HZ) + 1
    lm = np.zeros(m, dtype=np.float64)
    for t in turns:
        lm[max(0, int(t.start * GRID_HZ)):max(0, int(t.end * GRID_HZ))] = 1
    best_off, best = 0, -2.0
    lim = int(ALIGN_SEARCH_S * GRID_HZ)
    for off in range(-lim, lim + 1):                 # live grid index j sits at recording index j + off
        a0, a1 = max(0, off), min(n, off + m)
        if a1 - a0 < max(10, m // 2):
            continue
        v, l = vm[a0:a1], lm[a0 - off:a1 - off]
        if v.std() == 0 or l.std() == 0:
            continue
        r = float(np.corrcoef(v, l)[0, 1])
        if r > best:
            best, best_off = r, off
    return best_off / GRID_HZ, max(best, 0.0)


# ── 3. Cut ───────────────────────────────────────────────────────────────────

@dataclass
class Piece:
    speaker_key: str
    speaker: str
    start: float          # seconds, recording time base
    end: float


def speaker_timeline(turns: list[Turn], offset_s: float) -> list[tuple[float, float, Turn]]:
    """Non-overlapping (start, end, turn) in recording time: at any moment the turn
    that started last among those running."""
    shifted = sorted(((t.start + offset_s, t.end + offset_s, t) for t in turns), key=lambda x: x[0])
    cuts = sorted({x for s0, e0, _ in shifted for x in (s0, e0)})
    out: list[tuple[float, float, Turn]] = []
    for a, b in zip(cuts, cuts[1:]):
        mid = (a + b) / 2
        owner = None
        for s0, e0, t in shifted:
            if s0 > mid:
                break
            if e0 > mid:
                owner = t                              # later starts win
        if owner is None:
            continue
        prev = out[-1][2] if out else None
        if prev and (prev.speaker_key == owner.speaker_key or prev.speaker == owner.speaker) \
                and abs(out[-1][1] - a) < 1e-6:
            out[-1] = (out[-1][0], b, out[-1][2])
        else:
            out.append((a, b, owner))
    return out


def owner_near(timeline: list[tuple[float, float, Turn]], a: float, b: float) -> Turn | None:
    best, dist = None, NEAREST_SPEAKER_S
    for s0, e0, t in timeline:
        d = max(s0 - b, a - e0, 0.0)
        if d < dist:
            best, dist = t, d
    return best


def build_pieces(turns: list[Turn], offset_s: float, spans: list[tuple[float, float]],
                 duration_s: float) -> list[Piece]:
    timeline = speaker_timeline(turns, offset_s)
    spans = sorted(spans)
    # Recorded speech, cut at speaker changes.
    bits: list[Piece] = []
    for a, b in spans:
        a, b = max(0.0, a), min(duration_s, b)
        cur = a
        for s0, e0, t in timeline:
            if e0 <= cur or s0 >= b:
                continue
            if s0 > cur:                               # speech before this turn: nearest speaker
                o = owner_near(timeline, cur, s0)
                bits.append(Piece(o.speaker_key if o else "unknown", o.speaker if o else "unknown", cur, s0))
            lo, hi = max(cur, s0), min(b, e0)
            bits.append(Piece(t.speaker_key, t.speaker, lo, hi))
            cur = hi
        if cur < b:
            o = owner_near(timeline, cur, b)
            bits.append(Piece(o.speaker_key if o else "unknown", o.speaker if o else "unknown", cur, b))
    bits = [p for p in bits if p.end - p.start > 0.05]
    # Join per speaker while the gap is short and the piece stays within 12 s; hard-cut longer.
    pieces: list[Piece] = []
    for p in bits:
        while p.end - p.start > MAX_PIECE_S + EPS:
            pieces.append(Piece(p.speaker_key, p.speaker, p.start, p.start + MAX_PIECE_S))
            p = Piece(p.speaker_key, p.speaker, p.start + MAX_PIECE_S, p.end)
        last = pieces[-1] if pieces else None
        same = last and (last.speaker_key == p.speaker_key or last.speaker == p.speaker)
        if same and p.start - last.end < JOIN_GAP_S and p.end - last.start <= MAX_PIECE_S + EPS:
            last.end = p.end
        else:
            pieces.append(Piece(p.speaker_key, p.speaker, p.start, p.end))
    return pieces


def speech_in(p: Piece, spans: list[tuple[float, float]]) -> float:
    return sum(max(0.0, min(b, p.end) - max(a, p.start)) for a, b in spans)


# ── 4. Route and transcribe ──────────────────────────────────────────────────

_WORD = re.compile(r"\w+", re.UNICODE)


def loops(text: str) -> bool:
    """A phrase of 1-4 words repeated more than four times in a row."""
    w = [x.lower() for x in _WORD.findall(text)]
    for n in range(1, 5):
        run = 1
        for i in range(n, len(w) - n + 1, n):
            run = run + 1 if w[i:i + n] == w[i - n:i] else 1
            if run > 4:
                return True
    return False


class Engines:
    def __init__(self, device: str, compute_type: str, models_dir: str, edda_path: str):
        from faster_whisper import WhisperModel
        self.turbo = WhisperModel("large-v3-turbo", device=device, compute_type=compute_type,
                                  download_root=models_dir)
        self.edda = WhisperModel(edda_path, device=device, compute_type=compute_type)

    def language(self, audio: np.ndarray) -> tuple[str, float]:
        lang, prob, _ = self.turbo.detect_language(audio)
        return lang, float(prob)

    def edda_text(self, audio: np.ndarray, prompt: str | None) -> str:
        kw = dict(language="da", beam_size=5, without_timestamps=True, vad_filter=False,
                  condition_on_previous_text=False, initial_prompt=prompt or None)
        text = " ".join(s.text.strip() for s in self.edda.transcribe(audio, **kw)[0]).strip()
        if loops(text):
            text = " ".join(s.text.strip() for s in
                            self.edda.transcribe(audio, no_repeat_ngram_size=4, **kw)[0]).strip()
        return text

    def turbo_text(self, audio: np.ndarray, prompt: str | None) -> str:
        segs, _ = self.turbo.transcribe(audio, language="en", beam_size=5, vad_filter=False,
                                        condition_on_previous_text=False, initial_prompt=prompt or None)
        return " ".join(s.text.strip() for s in segs).strip()


def run_pass(engines: Engines, audio: np.ndarray, raw_turns: list[dict], prompt: str | None = None) -> dict:
    started = time.monotonic()
    duration = audio.size / SR
    spans = speech_spans(audio)
    turns = parse_turns(raw_turns)
    offset, score = align(turns, spans, duration)
    if score < MIN_ALIGN_SCORE:
        raise AlignmentError(offset, score)
    pieces = build_pieces(turns, offset, spans, duration)
    out, stats = [], {"pieces": 0, "edda": 0, "turbo": 0, "skipped": 0}
    for p in pieces:
        base = {"speakerKey": p.speaker_key, "speaker": p.speaker,
                "startMs": int(round(p.start * 1000)), "endMs": int(round(p.end * 1000))}
        if speech_in(p, spans) < MIN_SPEECH_S:
            stats["skipped"] += 1
            continue
        clip = audio[int(p.start * SR):int(p.end * SR)]
        lang, prob = engines.language(clip)
        if lang == "en" and prob >= EN_MIN_PROB:
            text, engine = engines.turbo_text(clip, prompt), "turbo"
        else:
            text, engine = engines.edda_text(clip, prompt), "edda"
        stats["pieces"] += 1
        stats[engine] += 1
        if text:
            out.append({**base, "engine": engine, "language": lang, "text": text})
    stats.update({"audioSeconds": round(duration, 1),
                  "speechSeconds": round(sum(b - a for a, b in spans), 1),
                  "elapsedSeconds": round(time.monotonic() - started, 1)})
    return {"offsetMs": int(round(offset * 1000)), "alignScore": round(score, 3),
            "utterances": out, "stats": stats,
            "models": {"edda": "danish-foundation-models/edda-v0.2@698f8d04",
                       "turbo": "openai/whisper-large-v3-turbo"}}


class AlignmentError(Exception):
    def __init__(self, offset: float, score: float):
        super().__init__("alignment_failed")
        self.offset, self.score = offset, score


# ── 5. HTTP ──────────────────────────────────────────────────────────────────

def create_app():
    from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
    app = FastAPI(title="clerkr-meeting-pass")
    token = os.getenv("API_TOKEN", "").strip()
    engines = Engines(os.getenv("DEVICE", "cuda"), os.getenv("COMPUTE_TYPE", "float16"),
                      os.getenv("MODELS_DIR", "/app/models"),
                      os.getenv("EDDA_PATH", "/app/models/edda-v0.2-ct2"))

    def authorised(request: Request) -> bool:
        if not token:
            return False                       # never run open
        auth = request.headers.get("authorization", "")
        return request.headers.get("x-api-key") == token or auth == f"Bearer {token}"

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "meeting-pass"}

    @app.post("/v1/meeting-pass")
    async def meeting_pass(request: Request, file: UploadFile = File(...), turns: str = Form(...),
                           prompt: str | None = Form(None)):
        if not authorised(request):
            raise HTTPException(status_code=401, detail="unauthorized")
        try:
            raw = json.loads(turns)
            assert isinstance(raw, list) and raw
        except Exception:
            raise HTTPException(status_code=400, detail="turns_invalid")
        try:
            audio = decode_audio(await file.read())
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        try:
            result = run_pass(engines, audio, raw, prompt)
        except AlignmentError as e:
            raise HTTPException(status_code=422, detail={"reason": "alignment_failed",
                                                         "alignScore": round(e.score, 3)})
        print(json.dumps({"event": "meeting_pass", **result["stats"], "offsetMs": result["offsetMs"],
                          "alignScore": result["alignScore"]}), flush=True)
        return result

    return app


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(create_app(), host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
