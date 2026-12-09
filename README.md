# Notes to Post

A notes-led Python publishing agent for AgentOps. It interprets one handwritten
JPEG/PNG/WebP, uses relevant context from a public webpage or YouTube lecture,
reconstructs supported diagrams, and publishes a static personal study journal.
The notes determine the scope; the original material clarifies them.

**Live retest:** terminal network and SSH access now work. The implementation is
pushed to GitHub. Setup downloaded the local Whisper model; a real short YouTube
video passed audio download, FFmpeg conversion, CPU transcription and relevance
selection. All 29 unit tests and all 28 Playwright assertions pass, and rendered
screenshots were inspected. The real handwritten sample passed live
Muse Spark generation and review, and a normal AgentOps manifest run automatically
committed and pushed the first post. Duplicate replay caused no model call or new
commit. GitHub Pages still needs its one-time activation. See [VALIDATION.md](VALIDATION.md) for evidence.

## Architecture

`main.py` → AgentOps inputs → EXIF-aware image preparation → structured Meta
vision → independent source acquisition → local relevance ranking → structured
writing and review → Graphviz SVG / textual fallback → static Jinja site → Git.

Structured JSON in `content/posts/` is the public source of truth. `docs/` is the
complete generated site, including `.nojekyll`, search data and local assets.
The site needs no backend, external diagram service or custom Actions workflow.
Light/dark theme follows the system until a reader chooses a saved override.
Search filters post titles, summaries and tags locally without a network request.

`data/runs/` stores private recovery journals and generated previews. Temporary
audio and timestamped transcripts are removed when source processing finishes.
Original photos, raw extraction, full transcripts, model responses, caches and
credentials never belong in the published directory or Git index.

Each post renders a compact accessible **Attachments** section below and outside
the article prose with **Open original notes image** and **Open study source**.
Both links come from structured per-post metadata (`attachments.notes_image` and
the validated `source.url`), never from model-written Markdown, and unsafe
source URLs are rejected before rendering. Public notes images are an explicit
opt-in: set `PUBLISH_NOTES_IMAGE=1` for future runs to publish an EXIF-stripped
JPEG copy under the site base path (`/notes-to-post/assets/notes/<slug>.jpg`).
The default (`0`/unset) publishes no photo, keeps original uploads private, and
requires no new AgentOps inputs; posts without attachments still render.

## Installation

On Arch Linux, install missing system tools:

```sh
sudo pacman -S --needed python git openssh ffmpeg graphviz
```

Run `./setup.sh` from this directory. It creates `.venv`, installs core/video
packages, downloads the configured multilingual Whisper model, and checks local
configuration. It is repeatable and never installs system packages itself.
`PYTHON_BIN=/path/to/python ./setup.sh` selects an interpreter (Python 3.10+).
The provided offline core environment uses system packages; a fresh installation
should use the isolated environment created by setup.

Keep the existing `.env`, or copy `.env.example` and fill in `MODEL_API_KEY`.
Existing `META_API` and `META_API_KEY` names are accepted. Do not put the key in
AgentOps parameters. Environment variables override `.env`.

For browser acceptance only, install Node/npm, then:

```sh
npm install
npx playwright install chromium
.venv/bin/python -m tests.preview
npm run test:browser
```

Preview fixtures are generated under ignored `data/`, never the published site.

## Model configuration

Default text and vision model: **`muse-spark-1.3-contributor`**. Both are
configurable with `TEXT_MODEL` and `VISION_MODEL`. This uses the supplied Meta
provider only. No second paid provider or transcription service is introduced.

The implementation follows Meta's [quickstart](https://dev.meta.ai/docs/quickstart),
[media input documentation](https://dev.meta.ai/docs/media-understanding), and
[structured output documentation](https://dev.meta.ai/docs/structured-output):

- Base: `https://api.meta.ai/v1` (`META_API_BASE` override, HTTPS required).
- Endpoint: `/chat/completions`, Bearer API-key authentication.
- Images: base64 JPEG data URLs in `image_url` blocks. JPEG, PNG and WebP inputs
  are validated locally and converted to oriented, compressed JPEG.
- Output: JSON Schema via `response_format`, followed by local schema checks.
- Usage: actual response `model`, `usage.prompt_tokens`, `usage.completion_tokens`.
  All responses, including rejected/retried answers, contribute to usage.
  If any response lacks a usage dimension, that aggregate field is omitted.
  Calls that fail without a response cannot supply usage and are logged as such.

These interfaces were checked against documentation. The authenticated `/models` endpoint returned HTTP 200 and includes the
configured model; live image and article requests have also returned HTTP 200. A local config check is not an API access check.

Limits in `.env.example` cover request timeouts/retries, output/context/image
size, source download duration/size, and transcription. JSON repair and article
review have bounded retries. There is one optional detail pass with overlapping
image crops when extraction reports ambiguous handwriting.

## Local transcription

YouTube is the supported initial video source. `yt-dlp` obtains public metadata
through a restricted HTTPS proxy; audio is downloaded with public-IP validation
and DNS pinning, then FFmpeg creates mono 16 kHz audio. A separate process runs
`faster-whisper` with CPU INT8, one worker, multilingual automatic language
detection, VAD and timestamped segments. The subprocess deadline releases model
memory after each source. No paid transcription API is used.

Defaults: `WHISPER_MODEL=base`, `WHISPER_THREADS=3`,
`MAX_VIDEO_MINUTES=90`, `TRANSCRIPTION_TIMEOUT=1800`, `SOURCE_TIMEOUT=900`.
The overall source deadline also bounds transcription; increase both deadlines
for longer lectures. Use `tiny` for lower latency or `small` for improved accuracy
at greater CPU/memory cost. Setup prepares the model under `data/cache/whisper/`.
Unknown-duration/live/private videos and excessive downloads fall back to notes.

## Execution

```sh
.venv/bin/python main.py --image examples/sample-notes.jpg --source "$(cat examples/source.txt)"
.venv/bin/python main.py --example --dry-run
.venv/bin/python main.py --example
.venv/bin/python main.py --check-config
```

Example mode discovers exactly one supported photo in `examples/` and reads
`examples/source.txt`. The original `sample-link.txt` was copied to that file;
original inputs remain in the parent directory. Photos stay ignored.

Dry runs render into `data/runs/<key>/preview/site/` without changing published
content, staging files or pushing. For a local preview with the project base path,
link or copy that site's directory to a local server's `/notes-to-post/` folder.
Normal execution publishes by default.

All progress goes to stderr. The final stdout line is exactly one
`@@AGENT_RESULT` followed by serialized JSON with a text deliverable. Failures
emit the same contract and exit nonzero. Usage is top-level, never fabricated.
The result distinguishes a Git push from verified public deployment.

## AgentOps setup

- **Name:** Notes to Post
- **Command:** `.venv/bin/python main.py`
- **Working directory:** `/home/baran/Workspace/notes-to-post/app`
- **Timeout:** `3600` seconds initially; increase for long CPU transcriptions.
- **Parameters:** `Notes` — image — required; `Source` — text — required.

The application parses `AGENT_INPUTS_FILE` as JSON, requiring exact keys `Notes`
and `Source`. Image paths from AgentOps must be absolute. `AGENT_RUN_ID`,
`AGENT_ID`, and `AGENT_NAME` are recorded for traceability. Reused run ids with
different inputs are rejected. A content digest also prevents duplicate posts
across new run ids. `NOTES_TO_POST_DRY_RUN=1` enables manifest-based testing.

## Publication and recovery

The repository must be on `main`, clean, and have an SSH `origin` pointing to the
existing `notes-to-post` repository. Runtime fetches and accepts only a fast
forward, uses an exclusive publication lock, validates the entire site, stages
only the new structured post and `docs/`, commits, and pushes without force.
The GitHub owner in public URLs is derived from `origin`.

The supplied environment's default SSH config failed on permissions in
`/etc/ssh/ssh_config.d/20-systemd-ssh-proxy.conf`. Git commands use
`ssh -F /dev/null -o BatchMode=yes`, with standard SSH keys/agent/known hosts,
to avoid the broken system config. If your connection requires a custom SSH
config, fix that system configuration and adapt the command in `publisher.py`.

On a push failure, the post, site and usage survive locally. The error prints:

```sh
.venv/bin/python main.py --retry-publication <24-character-run-key>
```

Retry uses saved content, never model generation, and checks that HEAD has not
changed after a committed failed push. A failed staging/commit rolls back only
the intended generated files. Resolve unrelated changes or divergent history
locally, then retry. No automatic rebase or overwrite of user work occurs.
Dry-run journals cannot be published through the retry command.

## GitHub Pages

The repository is pushed and prepared for branch-based publishing. The connected GitHub
plugin can write code but does not expose Pages administration. Terminal API
access was blocked, so enable Pages once:

**Repository → Settings → Pages → Source: Deploy from a branch → Branch: main
→ Folder: /docs → Save.**

Expected URL: https://bbaransahin.github.io/notes-to-post/

A successful push is not proof of deployment. Runtime checks the public article
for its content identifier. Otherwise it reports deployment unverified. All
internal assets and links include `/notes-to-post/`.

## Testing and troubleshooting

```sh
.venv/bin/python -m unittest discover -v
.venv/bin/python -m compileall -q main.py notes_to_post tests
```

Missing credentials or unreadable images fail before publication. Source
retrieval/transcription failure is recoverable when notes are readable. A
webpage without usable public article text falls back to notes; the result and
article disclose this. Unsupported video hosts do not silently invoke another
service. Network/DNS, invalid credentials, API access errors, invalid structured
content and Git push failures return nonzero status.

## Limits

- See VALIDATION.md for the current live sample/publication acceptance results.
- One image; JPEG/PNG/WebP only. No PDF/Word ingestion or authenticated sources.
- Public static HTML extraction only; no browser extraction of JavaScript-only
  articles, paywall bypass or automatic linked-PDF ingestion.
- Node-edge diagrams use local Graphviz. Nonrepresentable geometric sketches,
  plots and unreliable diagrams are explicitly described in text. No automatic
  Mermaid or arbitrary custom SVG/code execution. Diagram overlap is delegated
  to Graphviz; automated visual overlap detection is not implemented.
- Mathematics uses local Matplotlib mathtext SVG, without executing TeX. Its
  supported TeX subset is smaller than full LaTeX/KaTeX. Unsupported expressions
  trigger bounded article repair or a failure. No runtime CDN is used.
- Privacy checks combine constrained extraction, model review and a local secret
  pattern scan; they cannot guarantee perfect detection of all private content.
- CPU base-model speech recognition can mishear words; source context is
  subordinate to the notes. Video downloads may fail as YouTube policies change.
- Pin PyAV below 19 with faster-whisper 1.2.1; its audio decoder still uses the
  metadata_errors argument removed in PyAV 19.
