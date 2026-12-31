# Nix release archives

`nix-archive` runs `nix flake check -L` in rootless Podman on Linux x86-64
or ARM64. The runner needs Podman. The action supplies Nix from a pinned
container image and mounts the checkout read-only.

| Flake output | Requirement |
| --- | --- |
| `checks.<system>.archive` | Builds and tests the release archive |
| `packages.<system>.archive` | Resolves to the same nonempty store file |

The `archive` output contains the absolute path on the runner. A mismatched
store path, a directory or a symlink fails the check.

The store cache key includes the runner architecture, Nix runner script,
`flake.lock`, `Cargo.lock` and `rust-toolchain.toml`. Only the default branch
saves the cache.

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
  with:
    persist-credentials: false
- uses: jg-byte/actions/nix-archive@<commit-sha>
  id: package
- name: Stage the archive
  env:
    ARCHIVE: ${{ steps.package.outputs.archive }}
  run: cp "$ARCHIVE" dist.tar.gz
```
