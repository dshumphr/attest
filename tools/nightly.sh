#!/bin/sh
# attest nightly: gate + vendored-delta check + corpus snapshot + site rebuild.
# Run by attest-nightly.timer; log at ~/.local/state/attest-nightly.log
cd "$HOME/src/attest" || exit 1
echo "== nightly $(date -Is) =="
python3 harness/run.py || { echo "GATE RED"; exit 1; }
python3 tools/check_deltas.py || echo "(delta drift above)"
python3 tools/corpus.py --snapshot || echo "(corpus snapshot failed)"
python3 tools/build_site.py || exit 1
echo "== done =="