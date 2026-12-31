#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail

run_nix() {
  bash "$GITHUB_ACTION_PATH/nix.sh" "$@"
}

run_nix flake check -L
system="$(uname -m)-linux"
checked=$(run_nix path-info ".#checks.$system.archive")
package=$(run_nix path-info .#archive)
if [[ "$package" != "$checked" ]]; then
  echo "::error::packages.$system.archive must match checks.$system.archive"
  exit 1
fi

# Only export a single regular store file from inside the container.
archive="$(realpath -e "$RUNNER_TEMP")$package"
if [[ "$package" != /nix/store/* || "$package" == *$'\n'* ||
  ! -f "$archive" || ! -s "$archive" || "$(realpath -e "$archive")" != "$archive" ]]; then
  echo '::error::Expected a nonempty archive in the Nix store'
  exit 1
fi
echo "archive=$archive" >> "$GITHUB_OUTPUT"
