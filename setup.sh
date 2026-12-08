#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
PYTHON_BIN=${PYTHON_BIN:-python3}
for dependency in "$PYTHON_BIN" git ssh ffmpeg dot; do
  if ! command -v "$dependency" >/dev/null; then
    echo "Missing $dependency. On Arch Linux: sudo pacman -S --needed python git openssh ffmpeg graphviz" >&2
    exit 1
  fi
done
"$PYTHON_BIN" -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
if [ ! -d .venv ]; then "$PYTHON_BIN" -m venv .venv; fi
.venv/bin/python -m pip install --retries 1 --timeout 20 -r requirements.txt -r requirements-video.txt
mkdir -p data/cache/whisper data/runs content/posts docs examples
chmod 700 data data/runs
.venv/bin/python - <<'PY'
from notes_to_post.config import Config
from faster_whisper import WhisperModel
c=Config.load()
WhisperModel(c.whisper_model,device='cpu',compute_type='int8',cpu_threads=c.whisper_threads,download_root=str(c.root/'data/cache/whisper'))
print('Local INT8 transcription model prepared')
PY
.venv/bin/python main.py --check-config
