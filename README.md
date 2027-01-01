# Free Documentary Studio

A local-first, zero-cost documentary production system built around FastAPI, SQLite, StepFun Studio, and FFmpeg. Enter one topic and it can write the documentary, source free footage, narrate and render locally, create the thumbnail/description/chapters, and publish to YouTube through the official free API quota.

Repository: <https://github.com/samsonmusyoka/free-documentary-studio>

## Windows desktop release

The project is also available as a free portable Windows desktop application with an original launcher and packaging workflow.

- Download the latest ZIP or the standalone `FreeDocumentaryStudio.exe` from GitHub Releases.
- The standalone executable is self-contained; no `_internal` folder is required.
- If using the ZIP, extract the entire `FreeDocumentaryStudio` folder and run `FreeDocumentaryStudio.exe`.
- The app opens in its own desktop window and stores projects, logs, StepFun Studio sessions, and YouTube tokens under `Documents\FreeDocumentaryStudio\storage`.
- The standalone executable embeds Python dependencies, FFmpeg, and ffprobe. The ZIP also includes the Microsoft VC runtime DLLs and license files.
- No payment, subscription, or paid service is required.

The desktop release is unsigned, so Windows SmartScreen may show a publisher warning on first launch. Verify the download against `SHA256SUMS.txt` before running it.

## Zero-cost policy

The application has no billing, subscription, paid API, cloud-render, stock-library, or paid-voice integration.

- Estimated software/media cost is always `$0.00`.
- Paid requests are refused with: `PAID SERVICE REQUIRED — FREE ALTERNATIVE UNAVAILABLE`.
- There is no automatic paid fallback.
- StepFun is browser-assisted through an existing free account; the application never stores account credentials or bypasses quotas.
- External paid services are never substituted for local processing.

## What is implemented

### Automatic topic-to-YouTube factory

The dashboard now includes a one-topic automatic pipeline:

1. **StepFun Studio planning** — the signed-in free Studio session writes an original script, 20–30 scenes, footage search queries, YouTube title, description, tags, chapters, and thumbnail concept.
2. **Project generation** — the plan becomes a 3840×2160, 30 FPS documentary project with timed scenes.
3. **Free media sourcing** — each scene is researched across the free providers. Only individually verified reusable assets are selected and downloaded.
4. **Local production** — Piper creates narration, Whisper synchronizes subtitles when available, and FFmpeg renders the UHD documentary with transitions, motion, color grading, titles, audio mixing, and loudness normalization.
5. **Packaging** — the system generates a 1280×720 thumbnail, chapter timestamps, description, tags, and asset credits.
6. **YouTube publishing** — the official YouTube Data API uploads the video and thumbnail with the selected privacy setting. Local quota accounting stops before the free daily allowance is exceeded.

The pipeline runs in a single local worker and persists every stage, progress value, error, output path, and YouTube URL in SQLite.

### How it works

The application is split into four local services:

1. **Discovery** — scene queries are expanded locally and sent to free providers. Results are deduplicated, filtered through the license allowlist, and ranked by native resolution.
2. **Asset ledger** — every accepted download/import is probed with `ffprobe` and stored with its source, creator, license, attribution, resolution, and local path.
3. **Production** — selected scene assets are prepared into an FFmpeg filter graph with aspect-preserving scaling, transitions, motion, titles, subtitles, audio mixing, and loudness normalization.
4. **Queue and dashboard** — one local worker renders jobs sequentially while the dashboard reports status, hardware capability, storage, provider usage, and zero-cost accounting.

The database is SQLite, so the whole system runs on one machine without a cloud database or paid automation service.

### Media discovery

Automated adapters:

- Pixabay — free API key required
- Pexels — free API key required
- Wikimedia Commons — public MediaWiki API
- Internet Archive — public search/metadata APIs
- Openverse — public API for openly licensed images/audio
- Mixkit — free search handoff; no supported public media API
- Videvo — free search handoff; no supported public media API

Mixkit and Videvo are intentionally not scraped against site terms. Use the provided search handoff, then import a verified download through the local-asset workflow.

Search is scene-driven and includes conservative local semantic expansion. For example, a South Sudan scene can expand to landscape, Juba aerial, East African landscape, historical, refugee, and independence-related queries.

### Licensing and provenance

Every downloaded or imported asset stores:

- Source website and source page
- Original media URL when available
- Creator
- License name and URL
- Attribution text
- Download/import date
- Original resolution and duration
- Local path
- Verification status

Downloads require explicit per-asset license confirmation. Unverified, editorial-only, non-commercial, no-derivatives, premium, restricted, or watermarked assets are rejected. A Markdown and JSON credits report is generated for every project.

### UHD production

Defaults:

- YouTube documentary: `3840×2160`, 16:9
- TikTok/Shorts: `2160×3840`, 9:16
- 30 FPS by default; 24 and 60 FPS are available
- H.264 or H.265
- AAC audio, up to 320 kb/s
- EBU R128 loudness normalization targeting `-16 LUFS` and `-1.5 dBTP`

The renderer:

- Searches and ranks native 4K first
- Accepts important HD sources instead of rejecting them
- Uses aspect-preserving Lanczos scaling and crop/pad
- Optionally applies restrained dynamic camera movement
- Adds cinematic transitions, color grading, animated titles, lower thirds, and subtitles
- Mixes narration, source sound, background music, and sound effects
- Queues one local render at a time
- Uses hardware encoding when available and software rendering otherwise
- Reports native UHD and upscaled source counts separately

An upscaled 1080p source is never described as native 4K.

### Narration and subtitles

- Piper for local TTS
- Whisper for local transcription
- SRT parsing and ASS subtitle generation
- Scripted timing fallback when Whisper is unavailable
- Multiple Piper voices/speakers when the selected local model supports them

### Dashboard

The browser dashboard shows:

- Projects and UHD targets
- Scene scripts and search queries
- Provider status and ranked candidates
- Downloaded assets and quality tiers
- Local render queue and quality reports
- StepFun free-quota observations
- CPU, memory, encoder, and local-tool availability
- Storage, API usage, downloaded footage, render time, and `$0.00` cost

## Setup

### 1. Python environment

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

### 2. FFmpeg

Install a free FFmpeg build that includes `ffmpeg` and `ffprobe`, then ensure both are on `PATH`.

The application uses FFmpeg as the primary automated renderer. Kdenlive, Shotcut, Blender, GIMP, ImageMagick, and Audacity are optionally detected for manual/interoperable workflows, but no paid software is required.

### 3. Optional local narration and transcription

Install Piper and download a free local voice model. Set:

```env
PIPER_MODEL_PATH=C:\Models\piper\en_US-lessac-medium.onnx
```

Install OpenAI Whisper for local transcription:

```env
WHISPER_MODEL=base
WHISPER_LANGUAGE=
```

Whisper may download its selected free model on first use. If Whisper is unavailable, the renderer uses clearly labeled scripted subtitle timing.

### 4. Free stock API keys

Optional free credentials:

```env
PIXABAY_API_KEY=
PEXELS_API_KEY=
```

Missing keys disable only those providers. Wikimedia Commons, Internet Archive, and Openverse do not require an application API key.

### 5. StepFun existing free access

StepFun Studio uses a persistent local browser session rather than a potentially billed generation API.

```env
STEPFUN_BROWSER_COMMAND="C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
STEPFUN_STUDIO_URL=https://studio.stepfun.ai/
STEPFUN_PROFILE_DIR=./data/stepfun-profile
STEPFUN_HEADLESS=true
```

Sign in once and save the local Studio session:

```powershell
.venv\Scripts\python.exe -m app stepfun-login
```

Sign in through the opened browser, then press Enter in the terminal. The session is stored only in the local browser profile. Use only the free quota visible in your existing account; the application never infers, bypasses, or extends quota.

### 6. YouTube Data API authorization

The YouTube Data API is free within Google's daily quota. An upload plus thumbnail costs 150 quota units; the default daily allowance is 10,000 units.

1. Create a free project in Google Cloud Console.
2. Enable **YouTube Data API v3**.
3. Configure the OAuth consent screen and add your Google account as a test user while the app is in testing mode.
4. Create an OAuth client ID of type **Desktop app**.
5. Download the client JSON and configure its path:

```env
YOUTUBE_CLIENT_SECRETS_FILE=C:\Secrets\youtube-client.json
YOUTUBE_TOKEN_FILE=./data/youtube-token.json
YOUTUBE_DEFAULT_PRIVACY=public
YOUTUBE_CATEGORY_ID=27
YOUTUBE_DAILY_QUOTA_UNITS=10000
```

Authorize the upload scope once:

```powershell
.venv\Scripts\python.exe -m app youtube-auth
```

The OAuth token is stored locally in `data/youtube-token.json`. The application requests only the YouTube upload scope, does not notify subscribers automatically, and never upgrades to paid quota.

## Run

```powershell
.venv\Scripts\python.exe -m app serve
```

Open:

```text
http://127.0.0.1:8000/
```

Interactive API documentation is available at:

```text
http://127.0.0.1:8000/docs
```

Other commands:

```powershell
.venv\Scripts\python.exe -m app init-db
.venv\Scripts\python.exe -m app doctor
```

Run the complete pipeline from the command line:

```powershell
.venv\Scripts\python.exe -m app automate "The history and future of South Sudan" --minutes 10 --privacy public
```

Render without publishing:

```powershell
.venv\Scripts\python.exe -m app automate "The history and future of South Sudan" --minutes 10 --privacy private --no-publish
```

## Production workflow

1. Create a 16:9 or 9:16 UHD project.
2. Add scenes with narration, duration, transition, and meaningful search queries.
3. Run free-media research or a targeted search.
4. Review each candidate’s source and individual license.
5. Confirm the license and download the asset.
6. Assign downloaded assets to scenes.
7. Optionally import a local StepFun, Mixkit, Videvo, or other verified asset.
8. Configure local Piper/background audio if desired.
9. Queue the render.
10. Review the native-versus-upscaled quality report.
11. Generate the asset credits report before publication.

## Local asset import

Local import is available for browser-downloaded media and existing local files. It requires:

- A real local file path
- Source website
- Individual license name and URL
- Explicit license confirmation

The file is probed locally and receives the same provenance and quality record as a downloaded asset.

## API overview

Key endpoints:

- `GET /api/policy`
- `POST /api/paid/request?service=...`
- `POST /api/projects`
- `GET /api/projects`
- `POST /api/projects/{id}/scenes`
- `POST /api/projects/{id}/search`
- `POST /api/projects/{id}/research`
- `POST /api/projects/{id}/assets/download`
- `POST /api/projects/{id}/assets/import-local`
- `POST /api/projects/{id}/select-asset`
- `POST /api/projects/{id}/render`
- `GET /api/projects/{id}/renders`
- `GET /api/projects/{id}/credits`
- `GET /api/dashboard`
- `GET /api/stepfun/status`
- `POST /api/stepfun/open`
- `POST /api/stepfun/quota`
- `POST /api/automation`
- `GET /api/automation`
- `GET /api/automation/{id}`
- `GET /api/youtube/status`

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check app tests
.venv\Scripts\python.exe -m compileall -q app
```

The test suite covers paid-service refusal, licensing gates, discovery ranking/filtering, semantic expansion, native/upscaled reporting, SRT/ASS generation, FFmpeg render-plan construction, still-image timelines, API workflows, local imports, quota validation, SSRF loopback blocking, and zero-cost accounting.

Automation tests also cover StepFun JSON-plan extraction, exact-duration normalization, chapter/description generation, YouTube request construction, quota refusal, API job creation, and the complete mocked topic-to-publish state machine.

## Current boundaries

- A real 4K render is not claimed until FFmpeg is installed and a render completes on the target hardware.
- Mixkit and Videvo use transparent browser-assisted search plus local import rather than brittle or non-compliant scraping.
- Openverse currently returns openly licensed images/audio, not a dedicated stock-video collection.
- StepFun generation remains a manual browser workflow using the existing free account; quota observations are user-recorded.
- Provider APIs may rate-limit requests. The dashboard records usage and provider status; the application never upgrades to a paid plan to avoid a limit.
- Broadcast-quality results still require editorial review of source footage, pacing, narration, licensing, and final output.
- StepFun Studio browser automation depends on the current Studio page structure. If Studio changes its composer, the selectors may need an update.
- A real publish is not claimed until StepFun Studio sign-in, YouTube OAuth, FFmpeg, Piper, and the required local media workflow have all completed successfully.

## Contributors

- **Samson Musyoka** — [@samsonmusyoka](https://github.com/samsonmusyoka), project owner and maintainer.
- **StepCode** — AI coding agent by [@stepfun-ai](https://github.com/stepfun-ai); implementation, desktop packaging, testing, and release engineering.
- **StepFun** — [@stepfun-ai](https://github.com/stepfun-ai), AI development contributor and provider of the StepCode development environment.

See [CONTRIBUTORS.md](CONTRIBUTORS.md) for the contributor list.
