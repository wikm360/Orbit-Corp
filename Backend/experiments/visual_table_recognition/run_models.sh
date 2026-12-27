#!/usr/bin/env bash
# Run every structure model over the whole manifest, one after another (so timings stay comparable).
# A model that fails does not stop the others. Usage: ./run_models.sh
set -u
cd "$(dirname "$0")"
R="${VTR_CACHE:-$HOME/.cache/orbit-vtr}"
export HF_HOME="$R/hf" HF_HUB_DISABLE_TELEMETRY=1 PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True
run() { echo "== $* $(date +%T)"; "$@" 2>&1 | grep '^{"name"' || echo "FAILED: $*"; }
run "$R/tatr/bin/python" adapters/table_transformer_adapter.py structure all
run "$R/tatr/bin/python" adapters/table_transformer_adapter.py structure all_band
run "$R/tatr/bin/python" adapters/table_transformer_adapter.py structure fin
run "$R/paddle/bin/python" adapters/slanet_adapter.py slanet_plus
run "$R/paddle/bin/python" adapters/slanet_adapter.py slanet_plus_band
run "$R/paddle/bin/python" adapters/slanet_adapter.py cells_wired
run "$R/paddle/bin/python" adapters/slanet_adapter.py cells_wireless
run "$R/docling/bin/python" adapters/tableformer_adapter.py v1
run "$R/docling/bin/python" adapters/tableformer_adapter.py v1_match
run "$R/docling/bin/python" adapters/tableformer_adapter.py v2
echo ALL-DONE
