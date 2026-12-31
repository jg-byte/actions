#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Exercise the failure paths without starting containers.
set -euo pipefail

temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
export RUNNER_TEMP="$temp" GITHUB_OUTPUT="$temp/output" GITHUB_ACTION_PATH="$temp"
export PATH="$temp:$PATH"

cat > "$temp/podman" << 'SH'
#!/usr/bin/env bash
echo "$ROOTLESS"
exit "$RESULT"
SH
chmod +x "$temp/podman"

reject() {
  if bash "$1" > "$temp/log" 2>&1; then
    echo "Unexpected success for $1 ($2)" >&2
    exit 1
  fi
  test ! -s "$GITHUB_OUTPUT"
}

ROOTLESS=true RESULT=0 bash rootless-podman/check.sh
ROOTLESS=false RESULT=0 reject rootless-podman/check.sh rootful
ROOTLESS=true RESULT=1 reject rootless-podman/check.sh unavailable

cat > "$temp/nix.sh" << 'SH'
case "$*" in
  "flake check -L") exit "$RESULT" ;;
  "path-info .#checks.$(uname -m)-linux.archive") echo "$CHECKED" ;;
  "path-info .#archive") echo "$PACKAGE" ;;
  *) exit 1 ;;
esac
SH

export CHECKED=/nix/store/checked PACKAGE=/nix/store/checked RESULT=0
mkdir -p "$temp/nix/store"
archive="$temp$CHECKED"
check=nix-archive/check-archive.sh
reject "$check" missing
touch "$archive"
reject "$check" empty
echo content > "$archive"
RESULT=1 reject "$check" failed-check
cp "$archive" "$temp/nix/store/other"
PACKAGE=/nix/store/other reject "$check" unchecked
ln -s "$archive" "$temp/nix/store/link"
CHECKED=/nix/store/link PACKAGE=/nix/store/link reject "$check" symlink

bash "$check"
grep -Fxq "archive=$(realpath -e "$archive")" "$GITHUB_OUTPUT"
