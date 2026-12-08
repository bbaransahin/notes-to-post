# Delivery validation — 2026-12-08

## Passed

- **27 deterministic unittest checks**, executed with `.venv/bin/python -m unittest discover -v`.
  These cover manifests and case-sensitive fields; invalid/missing input; example
  discovery; JPEG/PNG/WebP and EXIF orientation; URL and redirect SSRF checks;
  webpage extraction; source/video failure fallback; relevance limits;
  structured JSON repair; usage aggregation and unavailable usage; final result
  serialization; Graphviz SVG and text fallback; slug collisions; two-post site
  generation; publication locking; failed push retry without another commit;
  failed commit rollback; repeated publication and content duplicate prevention;
  run-id collisions; local math SVG; and process-level failure contract parsing.
- Python compileall and JavaScript syntax checks.
- Static link, base-path, image-alt and landmark validation of the empty public
  site and a two-post **private synthetic** preview.
- Local Graphviz rendering and local Matplotlib mathtext rendering.
- `main.py --check-config`: local credentials/configuration present. This does
  **not** establish API authorization.
- Inspected the supplied original photograph directly. It visibly connects
  Agent to Model, Tools and Instructions, and contains orchestration, guardrails,
  concurrent checks and human-intervention notes. The photograph stays ignored.
- Authenticated GitHub connector identity: `bbaransahin`; repository
  `bbaransahin/notes-to-post` exists, was empty, and grants admin/push access.
- Imported the installed yt-dlp 2026.10.26 and faster-whisper 1.2.1 from another
  existing local Python environment for a dependency check. This does not install
  those packages in this application's environment or establish speech accuracy.

## Attempted but blocked

1. **SSH authentication and clone:** normal SSH fails on bad permissions in
   `/etc/ssh/ssh_config.d/20-systemd-ssh-proxy.conf`. With `ssh -F /dev/null`,
   GitHub DNS resolution fails under `CODEX_SANDBOX_NETWORK_DISABLED`.
   `git clone git@github.com:bbaransahin/notes-to-post.git app` failed. Work was
   performed in a separately initialized checkout at
   `/home/baran/Workspace/notes-to-post/app`, preserving the parent inputs.
   The GitHub connector also rejected its first content write with HTTP 403
   `Resource not accessible by integration`, despite the account having admin
   permissions. The remote remains empty. Only a local commit can be delivered
   in this session. Runtime publication still uses SSH.
2. **Actual Meta model access:** GET `/v1/models` could not resolve api.meta.ai.
   `main.py --example --dry-run` read the real image and source file and made
   three actual Meta request attempts; all failed with ConnectError. It emitted
   one valid failure result, nonzero exit, and no fabricated token counts.
   No successful model-backed article or actual model usage is available.
3. **Real source webpage:** retrieval of the URL read from examples/source.txt
   failed DNS and correctly reported notes-only fallback. Website extraction
   was tested deterministically, not against the live OpenAI response.
4. **Video:** actual yt-dlp metadata acquisition for the short public video
   `https://www.youtube.com/watch?v=jNQXAC9IVRw` failed YouTube DNS resolution.
   Audio acquisition and actual Whisper inference therefore were not completed.
   No Whisper model weights were cached, and downloading them is blocked.
5. **Setup:** core dependencies verified as installed; video dependency
   installation failed because pypi.org could not resolve. Setup exits nonzero
   and does not claim model preparation succeeded.
6. **Browser:** local HTTP listen was rejected with EPERM. An offline request
   interception attempt reached Playwright/Chromium launch, but full Chromium
   failed on `setsockopt: Operation not permitted`; headless shell failed on a
   sandbox socket shutdown operation. No browser assertions or screenshots
   passed. The supplied browser suite has 28 intended assertions across phone,
   tablet, desktop, light/dark, persistence, search, links, math and SVG loading.
7. **Pages:** the available connector exposes no Pages administration mutation,
   and terminal API access is blocked. Branch-based `/docs` content is prepared.
   Pages activation and public deployment have not been verified.

## Remaining acceptance work

In a session that allows terminal network and browser sockets, run setup, the
27 unit tests, the Playwright suite, and the real sample dry run. Inspect the
article against the original photograph before its first normal publishing run.
Run the sample with an inaccessible source and verify a valid notes-only article.
Run a short public video through local transcription and inspect its integration.
Then publish the real sample, enable Pages as documented, and verify the public
article. No synthetic educational post should be published.

The implementation is reviewable and locally tested, but the full definition of
done remains unmet until these live acceptance steps succeed.
