#!/usr/bin/env bash
set -eo pipefail
umask 077
cd "$(dirname "$0")/.."
export TOPOCOMPASS_PROJECT_ROOT="$PWD" PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TF_CPP_MIN_LOG_LEVEL=3 PYTHONUNBUFFERED=1
host=$("${VLN_PYTHON:-python}" - <<'PY'
from pathlib import Path
from urllib.parse import urlsplit
import re
cfg = Path('api.txt')
if cfg.exists():
    match = re.search(r'base_url\s*=\s*"([^"]+)"',cfg.read_text())
    if match:
        print(urlsplit(match.group(1)).hostname)
PY
)
export NO_PROXY="${NO_PROXY:-},$host" no_proxy="${no_proxy:-},$host"
exec "${VLN_PYTHON:-python}" -m single_rgbd.run "$@"
