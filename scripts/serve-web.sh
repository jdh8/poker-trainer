#!/usr/bin/env bash
# Serve the web viewer locally against the FULL table store (design doc 08):
# the all-1755 / grounded-line exports are far too big for GitHub Pages, so
# "type any flop" breadth is local-only. Pages keeps the committed
# data/tables-web tier; this script stages $STORE/tables-web instead.
#
#   scripts/serve-web.sh              # stage + serve http://localhost:8000
#   scripts/serve-web.sh --export     # first re-export tables → the store (slow-ish)
#   scripts/serve-web.sh --build      # first rebuild the wasm pkg
#
# The export re-walks every table jsonl (no resume gate), so it's a flag, not
# a default — rerun it when new configs/flops land from the generation queue.
# ponytail: full re-export each time; add a per-file mtime gate if it drags.
set -euo pipefail
cd "$(dirname "$0")/.."

# Bulk store: $POKER_STORE, else wherever the data/tables symlink points.
STORE=${POKER_STORE:-$([[ -L data/tables ]] && dirname "$(readlink -f data/tables)" || true)}
: "${STORE:?set POKER_STORE, or make data/tables a symlink into the bulk store}"
EXPORT_DIR=$STORE/tables-web
for arg in "$@"; do
  case "$arg" in
    --export)
      cargo run -q --release --bin poker-trainer -- export-tables-web --tables data/tables --out "$EXPORT_DIR"
      find "$EXPORT_DIR" -name '*.bin' -exec gzip -9f {} +
      ;;
    --build)
      (cd web && wasm-pack build --release --target web)
      ;;
    *) echo "unknown flag $arg (known: --export --build)" >&2; exit 2 ;;
  esac
done

[ -d web/pkg ] || (cd web && wasm-pack build --release --target web)
[ -d "$EXPORT_DIR" ] || {
  echo "no full export at $EXPORT_DIR yet — run: scripts/serve-web.sh --export" >&2
  exit 2
}

# Local stages (all gitignored), same pattern as web/README.
ln -sfn "$EXPORT_DIR" web/tables
ln -sfn ../data/preflop-web web/preflop
if [ ! -d web/solutions ]; then
  mkdir -p web/solutions
  cp data/solutions/*.json web/solutions/
  (cd data/solutions && ls *.json | jq -R . | jq -s -c .) > web/solutions/index.json
fi

echo "serving http://localhost:8000 (Ctrl-C to stop)"
python3 -m http.server -d web 8000
