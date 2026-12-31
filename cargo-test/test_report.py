#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check report.py on a fixed test run."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

RUN = """\
   Compiling example v0.0.0
     Running unittests src/lib.rs (target/debug/deps/example-1)

running 3 tests
test tests::adds ... ok
test tests::mounts ... ok
test tests::parses ... FAILED

successes:

---- tests::adds stdout ----

running 1 test
test tests::fixture ... ok

successes:

successes:
    tests::fixture

test result: ok. 1 passed; 0 failed; 9 ignored; 0 measured; 0 filtered out; finished in 0.00s

---- tests::mounts stdout ----
skipped: needs root


successes:
    tests::adds
    tests::mounts

failures:

---- tests::parses stdout ----

thread 'tests::parses' (7) panicked at src/lib.rs:12:5:
50% done: exit status: 1
  stdout: empty
  stderr:
    failures:
---- tests::parses stdout ----
thread 'tests::parses' (9) panicked at src/inner.rs:34:9:
100% wrong
failures:
    tests::parses
test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 9 filtered out; finished in 0.00s


failures:
    tests::parses

test result: FAILED. 2 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s

     Running tests/crash.rs (target/debug/deps/crash-1)

running 1 test
error: test failed, to rerun pass `--test crash`
"""

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory, "run")
    path.write_text(RUN)
    page = Path(directory, "summary")
    env = dict(os.environ, GITHUB_ACTIONS="true", GITHUB_STEP_SUMMARY=str(page))
    script = Path(__file__).with_name("report.py")
    cargo = Path(directory, "cargo")
    cargo.write_text('#!/bin/sh\ncat "$RUN"\nexit "$STATUS"\n')
    cargo.chmod(0o755)
    env.update(PATH=directory + os.pathsep + env["PATH"], RUN=str(path), STATUS="101")
    command = [sys.executable, script, "cargo", "test", "--locked"]
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    markdown = page.read_text()
    custom = subprocess.run(
        command,
        env=dict(env, TEST_REPORT_TITLE="Network", TEST_REPORT_RERUN="make test-net TEST={test}"),
        capture_output=True,
        text=True,
    )
    assert "make test-net TEST=tests::parses" in custom.stdout
    assert "Network: 1 passed" in custom.stdout
    path.write_text(
        "     Running unittests src/lib.rs (target/test)\ntest result: ok. 2 passed; 0 failed; 0 ignored;\n"
    )
    success = subprocess.run(
        command, env=dict(env, STATUS="0"), capture_output=True, text=True, check=True
    )
    assert success.stdout == "Tests: 2 passed, 0 skipped, 0 failed\n", success.stdout

assert result.returncode == 101, result.returncode
for expected in (
    "    1  needs root",
    "FAILED src/lib.rs: tests::parses",
    "Run it again: cargo test --locked --lib tests::parses -- --exact",
    "FAILED tests/crash.rs: stopped before finishing.",
    "Tests: 1 passed, 1 skipped, 1 failed",
    "::error file=src/inner.rs,line=34,title=tests%3A%3Aparses failed::100%25 wrong%0A",
):
    assert expected in result.stdout, f"missing {expected!r} in:\n{result.stdout}"
for expected in (
    "## \u274c Tests: 1 failed, 1 passed, 1 skipped",
    "### `tests::parses`",
    "| \u274c | `src/lib.rs` | **1** | 1 | 1 |",
    "| \u274c | `tests/crash.rs` | **did not finish** | 0 | 0 |",
    "**needs root** (1)\n\n- `src/lib.rs: tests::mounts`",
):
    assert expected in markdown, f"missing {expected!r} in:\n{markdown}"
print("report.py: ok")
