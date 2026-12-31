#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run from the crate root. All trailing arguments go to cargo kani.
set -euo pipefail

tools=$(cd "$(dirname "$0")" && pwd)
engine=${CONTAINER_ENGINE:-podman}
package=$(python3 -I -c 'import tomllib; print(tomllib.load(open("Cargo.toml", "rb"))["package"]["name"])')
image=${KANI_IMAGE:-}
if [[ -z "$image" ]]; then
  revision=$(sed -n 's/^ARG KANI_REV=//p' "$tools/Dockerfile")
  [[ "$revision" =~ ^[[:xdigit:]]{40}$ ]] || { echo 'Invalid KANI_REV' >&2; exit 1; }
  image="localhost/kani:$revision"
  "$engine" build --tag "$image" "$tools"
fi

registry=${KANI_REGISTRY:-$package-cargo-registry}
cache=(-v "$registry:/usr/local/cargo/registry" -e CARGO_TARGET_DIR=/tmp/target)
if [[ -n "${CARGO_CACHE_VOLUME:-}" ]]; then
  cache=(-v "$CARGO_CACHE_VOLUME:/cargo" -e CARGO_HOME=/cargo -e "CARGO_TARGET_DIR=/cargo/target/kani/$package")
fi

run_container() {
  "$engine" run --rm --cap-drop=all --security-opt=no-new-privileges --security-opt label=disable \
    "${cache[@]}" -v "$PWD:/src:ro" -v "$tools:/checks:ro" -w /src "$@"
}

# Fetch with network access, then isolate the proof run from the network.
run_container "$image" cargo fetch --locked --quiet
limits=()
if [[ -n "${KANI_MEMORY_LIMIT:-}" ]]; then
  limits=(--memory="$KANI_MEMORY_LIMIT" --memory-swap="$KANI_MEMORY_LIMIT")
fi
run_container "${limits[@]}" --network=none -e CARGO_NET_OFFLINE=true \
  -e KANI_JOBS="${KANI_JOBS:-1}" "$image" sh /checks/verify.sh "$@"
