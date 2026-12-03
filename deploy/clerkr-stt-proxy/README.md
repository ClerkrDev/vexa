# deploy/clerkr-stt-proxy — the pass-through in front of the transcription service

The source of the Railway service `stt-proxy` (project `clerkr-meeting-bot`, environment
`development`), deployed on 14 Nov 2026 with `railway up` from a scratch folder. Until 3 Dec 2026 this
code existed only as untracked files on one Mac; it is here so the service can be rebuilt.

`transcription.vexa.ai` answers 400 unless a request carries an `Idempotency-Key`, and the Vexa bot sends
none. The proxy forwards every request unchanged and adds `Idempotency-Key: sha256-<body hash>` when it is
missing. It logs method, path, status, sizes and time, never headers or audio.

- `UPSTREAM` (default `https://transcription.vexa.ai`), `PORT` (8080), `UPSTREAM_TIMEOUT_S` (60).
- vexa-lite reaches it as `TRANSCRIPTION_SERVICE_URL=http://stt-proxy.railway.internal:8080`.

**EU note (3 Dec 2026):** `transcription.vexa.ai` resolves to Akamai/Linode in Tukwila, US. Pointing
`UPSTREAM` (or vexa-lite's `TRANSCRIPTION_SERVICE_URL`) at Clerkr's own EU transcription server is the
change that keeps meeting audio in the EU. A self-hosted Vexa transcription service needs no
`Idempotency-Key`, so this proxy is then not needed.
