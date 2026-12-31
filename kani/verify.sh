#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Runs inside the verifier container.
set -eu
CARGO_BUILD_TARGET="$(uname -m)-unknown-linux-gnu"
export CARGO_BUILD_TARGET
cargo kani --output-format terse -j "$KANI_JOBS" \
  -Z export-json --export-json /tmp/results.json "$@"
exec python3 -I /checks/results.py /tmp/results.json
