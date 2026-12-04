# deploy/clerkr-stt — Clerkr's EU transcription server

One GPU host in the EU (AWS `g6.xlarge`, NVIDIA L4 24 GB, `eu-north-1` Stockholm) that keeps
meeting audio in the EU. Plan: https://claude.ai/artifact/GNbjqJpwY5bJ8kw5iUVu3h (Niels's go,
4 Dec 2026, AWS Stockholm).

| Path on `https://$STT_DOMAIN` | Service | Model | Used by |
|---|---|---|---|
| `/v1/audio/transcriptions` | `turbo` (Vexa's transcription server) | Whisper large-v3-turbo, float16 | the bot's live text (vexa-lite `TRANSCRIPTION_SERVICE_URL`) |
| `/edda/v1/audio/transcriptions` | `edda` (Vexa's server) | Edda v0.2, float16, no timestamps | dictation, tests |
| `/pass/v1/meeting-pass` | `pass` (`pass/meeting_pass.py`) | Edda v0.2 + turbo | Clerkr's after-meeting pass (worker `MEETING_STT_URL`) |
| `/health`, `/edda/health`, `/pass/health` | | | checks, no token |

Every request needs the token (`Authorization: Bearer …` or `X-API-Key`). Caddy gets the TLS
certificate from Let's Encrypt. No audio reaches the disk (WAV in memory, `/tmp` is a RAM tmpfs) and
no service logs transcript text.

## Measured before the server existed (4 Dec 2026, on the Mac)

- **Edda converts.** `danish-foundation-models/edda-v0.2` is a Whisper large-v3-turbo fine-tune (32
  encoder / 4 decoder layers, 128 mel), so CTranslate2 converts it (`edda-convert.sh`, pinned
  revision, CTranslate2 4.8.0 = the server's). On 40 pieces of a 44-minute dev meeting, against the
  speech-to-text comparison's own Edda run: float32 differs on 4.7 % of words (28 of 40 pieces
  identical), int8 on 6.1 %. Hence float16 on the GPU.
- **Vexa's server defaults hurt Edda.** The same 40 pieces through Vexa's settings: 25.7 % of words
  differ with timestamps on (2 empty pieces), 10.7 % with timestamps off. So the `edda` worker runs
  with `WITHOUT_TIMESTAMPS=true` (a switch added to `main.py`, off by default),
  `REPETITION_PENALTY=1.0` and `NO_REPEAT_NGRAM_SIZE=0`, and the pass uses its own settings.
- **The pass works end to end** on 6 minutes of a three-speaker dev meeting (Danish and Norwegian):
  aligned at 0.8 s (correlation 0.76), 38 pieces, 32 to Edda and 6 to turbo, no empty piece, no loop.
  On three dev meetings the live turns align with the recording at 0.7–1.0 s; every piece ≤ 12 s.
- CPU is not enough for live text: Edda ran at 1.2–2.2× real time on 8 Mac cores, a Railway vCPU
  is slower. The pass on CPU: 0.5× real time.

`pass/test_meeting_pass.py` checks alignment, cutting and the loop guard without models.

## Set up (Niels, AWS; the agent cannot reach AWS)

1. **Quota:** Service Quotas › EC2 › *Running On-Demand G and VT instances*, region eu-north-1,
   at least 4 vCPU. Can take a day or two.
2. **Token:** Systems Manager › Parameter Store › `/clerkr/stt/token`, SecureString, a value of at
   least 32 characters (`openssl rand -hex 32`).
3. **Role:** an EC2 instance role that may `ssm:GetParameter` with decryption on that one parameter.
4. **Instance:** `g6.xlarge`, AMI *Deep Learning Base OSS Nvidia Driver GPU AMI (Ubuntu 24.04)*,
   100 GB gp3, the role, a security group with 80 and 443 open, an Elastic IP, and `user-data.sh`
   as user data (set `STT_DOMAIN` in it first).
5. **DNS:** `stt.clerkr.ai` A record → the Elastic IP, DNS only (no proxy).
6. **Schedule:** EventBridge Scheduler, two schedules on the instance (Europe/Copenhagen):
   `StartInstances` Mon–Fri 07:15, `StopInstances` Mon–Fri 18:45.

First boot builds the images and converts Edda (about 15 minutes). Then
`curl https://stt.clerkr.ai/health`, `/edda/health` and `/pass/health` answer `ok`.

## Point the bot and Clerkr at it (after the vexa-lite image switch, deploy/clerkr-lite)

- vexa-lite: `TRANSCRIPTION_SERVICE_URL=https://stt.clerkr.ai`, `TRANSCRIPTION_SERVICE_TOKEN` = the
  token (Niels pastes it). The stt-proxy service and transcription.vexa.ai are then no longer used.
- Clerkr worker: `MEETING_STT_URL=https://stt.clerkr.ai`, `MEETING_STT_TOKEN` = the token. Then the
  firm switch *Clean meeting transcript after the meeting* in Udrulning.

Outside the schedule the server is off: live text pauses and the recording goes on; the pass job
retries.
