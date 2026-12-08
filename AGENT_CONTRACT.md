# Agent input and result contract

When AgentOps runs your agent's bash command, it measures **duration** itself
(wall clock) and captures all output. Everything else comes from **one line
your script prints** — the last `@@AGENT_RESULT` JSON line on stdout:

```text
@@AGENT_RESULT {"success":true,"model":"my-model","tokens_input":1200,"tokens_output":340,"message":"Created summary","result":{"type":"file","path":"reports/summary.pdf"}}
```

**Report token consumption and the deliverable together in the same JSON
object, on a single physical stdout line.** Keep `model`, `tokens_input`, and
`tokens_output` at the top level; put only the deliverable inside `result`.
Do not print separate `@@AGENT_RESULT` lines for usage and files: only the last
one is read, so earlier metadata would be lost.

Use actual model and token usage from your agent/provider; the numbers above
are examples. Create any returned files before printing the result line.
Return local file paths; AgentOps generates the download links.
When there is no deliverable, omit `result` and still report usage in that line.

## Fields

| Field | Required | Meaning |
|---|---|---|
| `success` | recommended | `true` / `false`. If absent, the process exit code decides (0 = success). |
| `model` | recommended | Free text, e.g. `muse-spark`, `gpt-5-mini`. Stats are grouped per model. |
| `tokens_input` | recommended | Prompt-side tokens (integer). |
| `tokens_output` | recommended | Completion-side tokens (integer). |
| `tokens_total` | optional | Computed as input + output when omitted. |
| `message` | optional | One-line summary shown in the runs table. |
| `result` | optional | Deliverable: text, file paths, or nothing. See below. |

Accepted aliases: `ok` (= success), `status` (`"success"`/`"failed"`),
`input_tokens` / `prompt_tokens`, `output_tokens` / `completion_tokens`,
`total_tokens`, `summary` / `note`.

## Optional deliverables

Usage and success metadata are separate fields in the same result object. Existing agents
need no changes: omitting `result`, setting it to `null`, or using
`{"type":"none"}` means there is no deliverable. Usage-only runs still complete
normally. Unrecognized or malformed deliverables are ignored without changing
the run's success or token counts.

Text is shown as plain text in the run details, preserving line breaks:

```text
@@AGENT_RESULT {"success":true,"model":"my-model","tokens_input":1200,"tokens_output":340,"message":"Finished analysis","result":{"type":"text","text":"First finding.\nSecond finding."}}
```

Return a file path for a downloadable file:

```text
@@AGENT_RESULT {"success":true,"model":"my-model","tokens_input":1200,"tokens_output":340,"message":"Created summary","result":{"type":"file","path":"reports/summary.pdf"}}
```

For multiple files, use `paths` instead of `path`:

```text
@@AGENT_RESULT {"success":true,"model":"my-model","tokens_input":100,"tokens_output":50,"message":"Created report and data","result":{"type":"file","paths":["reports/summary.pdf","/tmp/data.csv"]}}
```

No deliverable (usage only):

```text
@@AGENT_RESULT {"success":true,"model":"my-model","tokens_input":100,"tokens_output":50,"message":"Checked feeds; no action needed"}
```

Generate the JSON with a JSON serializer so quotes and line breaks in text are
escaped correctly. For example, a newline in a text deliverable must appear as
`\n` within the JSON string, keeping the entire result on one stdout line.

Paths may be absolute, relative to the agent's working directory (AgentOps'
folder by default), or begin with `~`. AgentOps resolves them when the run ends
and stores them with the run, so editing the agent's working directory later
does not change the download targets. Only regular files are downloadable.
Files are served from their original locations, not copied: keep them there and
use unique filenames per run if you need historical outputs. Missing, deleted,
or unreadable files return HTTP 404 without changing the run's status.

The runs API returns `result: null`, a text result, or a file result with resolved
`paths` and a `files` array of `{path, name, url}` objects. Each URL is a download
endpoint of the form `/api/runs/:id/files/:index` (zero-based). Download endpoints
serve only paths registered in that run's result.

## Rules

- The result line **must be the last thing on stdout**. Print progress logs
  freely before it — only the *last* `@@AGENT_RESULT` line counts.
- If the script prints no result line, AgentOps records exit-code success
  with zero tokens and an empty model.
- If the script times out (per-agent timeout, default 600 s), the run is
  marked failed with exit code 124.
- Full stdout/stderr (up to ~50 KB) is stored per run and viewable in
  the dashboard; the JSON line itself is included in the stored output.

## Environment

The runner injects three variables into your script:

- `AGENT_RUN_ID` — numeric id of this run
- `AGENT_ID` — numeric id of the agent
- `AGENT_NAME` — agent name

## Named input parameters

An agent can declare up to 20 parameters on its create/edit screen. Each has a
user-chosen **name**, **type** (`text` or `image`), and **required** flag. Names
are case-sensitive, unique after trimming, and can contain spaces and Unicode
(up to 120 characters, no control characters). An empty parameter list preserves
the existing one-tap command behavior. Adding parameters does not rewrite your
command: update your script or wrapper to read the inputs it needs.

Before a manual run, AgentOps collects the declared inputs. Required text must
contain non-whitespace characters; required images must be supplied. Missing
optional inputs are omitted, so scripts should use `.get()` or provide their own
defaults. Unknown inputs, incorrect types and incomplete required inputs are
rejected before a run is created. **Run again** opens a fresh input form.

The runner also sets **`AGENT_INPUTS_FILE`**, the absolute PC path of a UTF-8 JSON
file. Read this file with a JSON parser. It maps your exact parameter names to
strings: text values remain text, and image values are **absolute paths to files
on the PC**, ready for your image API or command. Example manifest:

```json
{
  "Instructions": "Describe this photo in Turkish.",
  "Photo": "/path/to/agentops.db.inputs/42/1.jpg"
}
```

Minimal Python reader, usable inside any existing command:

```python
import json
import os
from pathlib import Path

inputs = json.loads(Path(os.environ["AGENT_INPUTS_FILE"]).read_text(encoding="utf-8"))
instructions = inputs["Instructions"]
image_path = Path(inputs["Photo"])
image_bytes = image_path.read_bytes()
notes = inputs.get("Notes", "")
# Pass instructions and image_bytes/image_path to your agent or model.
```

See `examples/input-agent.py` for a runnable example with a result line. Never
interpolate input text into shell code; read it as data or pass it as a quoted
subprocess argument. The configured command and working directory stay as-is.

### Phone photos and retention

The Android run form has separate **Camera** and **Choose image** buttons, an
image preview and a remove action. Camera opens the phone's camera app and uses
the full-resolution output, rather than a thumbnail. Photo selection uses the
system document picker; no broad camera or photo-library permission is needed.
The photo is uploaded over the app's existing PC connection, including private
Tailscale connections. A phone-local `content://` URI or filesystem path is never
passed to a PC command.

Images are limited to **15 MB each / 30 MB per run**. Supported formats are JPEG,
PNG, WebP, GIF, HEIC/HEIF and AVIF; file signatures determine their stored type
and extension. Text inputs total at most **32 KB UTF-8**. Input values are stored
per run under `<database-path>.inputs/<run-id>/`, with an `inputs.json` manifest.
Keep this folder alongside the database when moving or backing up AgentOps.
Inputs remain readable after execution and server restarts; deleting a run or
its agent removes its input files. Active runs must be stopped before deletion.
Run details retain the submitted text and offer image downloads independently
of later changes to agent parameters.

### API

Agent create/update requests accept a `parameters` array:

```json
{"parameters":[
  {"name":"Instructions","type":"text","required":true},
  {"name":"Photo","type":"image","required":true},
  {"name":"Notes","type":"text","required":false}
]}
```

An omitted array defaults to `[]` on creation and preserves the existing
parameters on update. Existing database rows migrate to `[]` automatically.

`POST /api/agents/:id/run` accepts a JSON object with `inputs` keyed by name.
An image is `{ "name": "photo.jpg", "data": "<base64 bytes>" }`; `data` is plain
base64 without a data-URL prefix. Client-provided paths are not accepted. The
request body is limited to 42 MB (including base64 overhead).

```json
{"inputs":{
  "Instructions":"Describe the photo.",
  "Photo":{"name":"photo.jpg","data":"<base64 bytes>"}
}}
```

A valid submission returns HTTP 201 with `{ "run_id": 42 }`. Validation failures
return HTTP 400 with `{ "error": "..." }` and create no run or uploaded files.
Parameter-free runs still accept an empty body. Run responses include `inputs`:
text is a string; an image is `{type:"image", path, name, mime, size, url}`. Its
URL is `/api/runs/:id/inputs/:index`, restricted to that run's registered image.
The index follows declaration order for supplied inputs and can skip text entries.

Schedules supply no inputs. Agents with only optional parameters may still be
scheduled; omitted values use script defaults. Agents with required parameters
must run manually. Adding a required parameter pauses that agent's existing
schedules, and the API rejects enabling a schedule for such an agent.

## Minimal examples

Success:

```bash
#!/usr/bin/env bash
echo "working..."
echo '@@AGENT_RESULT {"success": true, "model": "demo", "tokens_input": 10, "tokens_output": 5, "message": "ok"}'
```

Failure (explicit beats exit code, but non-zero exit alone also works):

```bash
#!/usr/bin/env bash
echo "something broke" >&2
echo '@@AGENT_RESULT {"success": false, "message": "upstream API 500"}'
exit 1
```
