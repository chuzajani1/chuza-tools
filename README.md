# CHUZA TOOLS — All-in-One Toolkit

Single-file Flask app (`app.py`), Royal Navy + Gold style, dark/light mode.

## Run locally
```bash
pip install -r requirements.txt
PORT=8080 python app.py        # http://127.0.0.1:8080
```

## Run with Docker
```bash
docker build -t chuza-tools .
docker run -p 8080:8080 -v chuza-data:/data chuza-tools
```

## Railway
Deploy the Dockerfile (or use the Procfile). Set a volume mounted at `/data`
(`CHUZATOOLS_DATA_DIR=/data` is already the Docker default) so accounts,
bonus timers, tools and settings survive redeploys. Set `CHUZATOOLS_SECRET`
to a long random value in production. `$PORT` is honoured.

## Notes
- Owner account: the first sign-up with **chuzajani1@gmail.com** is
  auto-approved and becomes owner/admin (Admin Panel inside Profile).
- All other @gmail.com sign-ups need owner approval before sign-in.
- Daily Bonus: 24h timer stored in the JSON DB (`data/db.json`) — restart-safe.
- Downloader: yt-dlp; MP3 = real MP3 via ffmpeg. YouTube may bot-block
  datacenter IPs (same as Playza) — the app returns a friendly error, never a 500.
- TTS: browser speechSynthesis playback only; no fake MP3 button.
