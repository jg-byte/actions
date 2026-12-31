#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail

if ((EUID == 0)); then
  echo '::error::Podman requires a non-root runner user'
  exit 1
fi

rootless=$(podman info --format '{{.Host.Security.Rootless}}')
if [[ "$rootless" != true ]]; then
  echo '::error::The Podman engine must run rootless'
  exit 1
fi
