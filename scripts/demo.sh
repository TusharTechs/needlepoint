#!/usr/bin/env bash
# Offline end-to-end demo (no API keys needed). Usage: scripts/demo.sh [SEED] [OUT]
set -euo pipefail
SEED="${1:-$RANDOM}"; OUT="${2:-runs/demo-$SEED}"
echo "== NEEDLEPOINT demo, seed $SEED -> $OUT"
needlepoint generate --out "$OUT/instruments" --n 120 --seed "$SEED"
needlepoint generate --out "$OUT/wiring" --family wiring --n 3 --seed "$SEED"
needlepoint faults --out "$OUT/instruments" --per-class 20 --clean 60 --seed "$SEED"
needlepoint harbor --out "$OUT/instruments" --limit 10
needlepoint harbor --out "$OUT/wiring" --limit 6
echo "== done. Certified tasks: $OUT/*/tasks ; Harbor packages: $OUT/*/harbor ; fault report: $OUT/instruments/faults_report.json"
