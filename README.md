# GitHub Actions

Shared checks and build tools for GitHub-hosted Ubuntu runners.
Pin each action to a full commit SHA.

| Action | Purpose |
| --- | --- |
| [actionlint](actionlint) | Lint GitHub Actions workflows on x86-64. |
| [cla](cla) | Check contributor agreement acceptance on pull requests. |
| [cargo-cache](cargo-cache) | Reuse Cargo downloads and build artifacts by job, platform and compiler. |
| [cargo-deny](cargo-deny) | Check dependencies against the repository's cargo-deny policy on x86-64. |
| [nix-archive](nix-archive) | Check a Nix release archive on x86-64 or ARM64 and return its store path. |
| [rootless-podman](rootless-podman) | Require a non-root runner user and a rootless Podman engine. |
| [setup-pnpm](setup-pnpm) | Install pnpm on the runner's path on x86-64. |

## Contributor agreement

The action reads the agreement from the default branch. The document must
contain a single version line such as `Version 1.0` and a matching command
on its own line, such as `/cla accept v1.0`. Change both when the terms change.

Use a dedicated workflow. Keep checkout and build steps in separate jobs
without the permissions to post comments and commit statuses.

```yaml
name: Contributor agreement

on:
  pull_request_target:
    types: [opened, reopened, synchronize, ready_for_review]
  issue_comment:
    types: [created, edited, deleted]

permissions:
  contents: read
  pull-requests: write
  statuses: write

jobs:
  check:
    if: >-
      github.event_name != 'issue_comment' ||
      (github.event.issue.pull_request && github.event.issue.state == 'open')
    concurrency:
      group: cla-${{ github.event.number || github.event.issue.number }}
    runs-on: ubuntu-24.04
    steps:
      - uses: jg-byte/actions/cla@<commit-sha>
        with:
          agreement: CLA.md
          pull-request: ${{ github.event.number || github.event.issue.number }}
```

The **Contributor agreement** status lists PR authors, commit authors and
co-authors who still need to accept. The repository owner and Dependabot
on its own updates are exempt. A single prompt per PR and version links
to the exact agreement revision.

Each contributor accepts once per repository and version. The check
matches unedited comments by GitHub account ID. Earlier comments must
remain searchable. Editing or deleting the original comment requires
fresh acceptance on the next check.

## Rust projects

Run the Cargo steps after checkout.

```yaml
- uses: jg-byte/actions/cargo-cache@<commit-sha>
  with:
    target: target
- run: cargo test --locked
- uses: jg-byte/actions/cargo-deny@<commit-sha>
- uses: jg-byte/actions/setup-pnpm@<commit-sha>
- run: pnpm --version
```

Set `target` to the directory Cargo uses for build artifacts. The default
is `target`. The cargo-deny and pnpm actions verify the downloaded archives
against SHA-256 checksums before extraction.

## Development

Run `python3 -B -m unittest discover -s cla` and `actionlint` from the repository
root. CI checks a temporary Rust package and a [test flake](tests/flake.nix).

## License

[GPL-3.0-only](LICENSE)
