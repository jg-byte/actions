# Kani verification

The action runs from a Rust package with a committed `Cargo.lock`. It
requires Linux, rootless Podman and Python 3.11 or later. The verifier
fetches locked dependencies before running the proofs offline with the
source tree mounted read-only.

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
  with:
    persist-credentials: false
- uses: jg-byte/actions/kani@<commit-sha>
  with:
    jobs: 2
    timeout: 10m
```

| Input | Default | Scope |
| --- | --- | --- |
| `jobs` | `1` | Concurrent solver jobs |
| `timeout` | `10m` | Time limit per harness |

A successful run requires a complete report, at least one selected harness,
a successful verdict for every selection and a witness for each cover goal.
The verifier image cache is keyed by runner architecture and Dockerfile
digest. Only the default branch saves images.

## Local use

Run the launcher from the package root with a local checkout of this repository.

```sh
/path/to/actions/kani/run.sh --harness NAME
```

`CONTAINER_ENGINE` defaults to Podman. `KANI_IMAGE` selects a prebuilt image.
`KANI_JOBS` and `KANI_MEMORY_LIMIT` control parallelism and container memory.
`KANI_REGISTRY` overrides the registry volume. `CARGO_CACHE_VOLUME` selects
a shared Cargo home with separate build directories per package.
