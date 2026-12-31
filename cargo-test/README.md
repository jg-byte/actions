# Cargo test reports

`cargo-test` sets `CARGO_TEST_REPORT` to the reporter executable for subsequent
steps in the job. The reporter runs Cargo with `--no-fail-fast` and
`--show-output`, preserves the exit status and writes a job summary.

```yaml
- uses: jg-byte/actions/cargo-test@<commit-sha>
- run: '"$CARGO_TEST_REPORT" cargo test --locked'
```

| Variable | Purpose |
| --- | --- |
| `TEST_REPORT_TITLE` | Summary heading. Defaults to `Tests`. |
| `TEST_REPORT_RERUN` | Rerun command template, such as `make test-root TEST={test}`. |

A test can print `skipped: REASON` to report a missing capability. The
summary counts these tests separately from passes. Failure annotations
use the innermost panic location.
