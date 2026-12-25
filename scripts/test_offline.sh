#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export TOPOJEV_PROJECT_ROOT="$PWD" PYTHONPATH="$PWD:$PWD/benchmarks${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TF_CPP_MIN_LOG_LEVEL=3
unset TOPOJEV_BASE_URL TOPOJEV_API_KEY TOPOJEV_MODEL
for suite in tests benchmarks/tests vln_harness/tests single_rgbd/tests gt_experience/tests; do
    python -m unittest discover -s "$suite"
done
python -m unittest vln_harness.rxr_tryout.test_tryout
python -m unittest v0_full.test_recovery
