#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Run `cargo test` and report what failed, what was skipped and why.

Usage: report.py cargo test [ARGS...]

In GitHub Actions it also writes the job summary and marks each failing line.
"""

from collections import defaultdict
import os
import re
import shlex
import subprocess
import sys

SUITE = re.compile(r"^\s+(?:Running (?:unittests )?(\S+) \(.*\)|Doc-tests (\S+))$")
RESULT = re.compile(r"^test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored;")
BLOCK = re.compile(r"^---- (\S+)(?: - .*)? stdout ----$")
PANIC = re.compile(r"panicked at ([^\s:]+):(\d+):\d+:$", re.M)
SKIPPED = re.compile(r"^skipped: (.*)")
PARTLY = re.compile(r"^skipped (.*)")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


class Suite:
    """One test binary's output. Tests may print the output of nested test runs."""

    def __init__(self, name, command):
        self.command = command
        self.name = name
        self.lines = []

    def close(self):
        """Read the results once all output has arrived."""
        ends = [i for i, line in enumerate(self.lines) if RESULT.match(line)]
        self.finished = bool(ends)
        self.passed = self.failed = 0
        self.failures, self.notes = [], []
        if not ends:
            return
        # The last result line is this binary's own: nested ones come before it.
        end = ends[-1]
        found = RESULT.match(self.lines[end])
        self.passed, self.failed = int(found[1]), int(found[2])
        failed = set()
        if self.failed:
            # The names of the failed tests are listed just above the result.
            headings = [i for i in range(end) if self.lines[i] == "failures:"]
            if not headings:
                self.finished = False
                return
            end = headings[-1]
            failed = {line.strip() for line in self.lines[end + 1 : ends[-1]] if line.strip()}
        test, output, seen = None, [], set()
        for line in [*self.lines[:end], None]:
            header = line is not None and BLOCK.match(line)
            # Inside a failure, a header for any other name belongs to a nested run.
            if line is None or header and (test not in failed or header[1] in failed - seen):
                if test in failed:
                    self.failures.append((test, "\n".join(output).strip()))
                elif test:
                    self.notes.append((test, output))
                test, output = header[1] if header else None, []
                seen.add(test)
            else:
                output.append(line)

    def skips(self, pattern=SKIPPED):
        for test, lines in self.notes:
            if found := next(filter(None, map(pattern.match, lines)), None):
                yield test, found[1]


def run(command):
    """Run `command`, passing build output through, and return its suites."""
    suites = []
    env = {name: value for name, value in os.environ.items() if name != "RUST_TEST_NOCAPTURE"}
    child = subprocess.Popen(
        [*command, "--no-fail-fast", "--", "--show-output"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        env=env,
    )
    for raw in child.stdout:
        line = ANSI.sub("", raw.rstrip("\n"))
        if found := SUITE.match(line):
            suites.append(Suite(found[1] or f"doc tests of {found[2]}", command))
        elif suites:
            suites[-1].lines.append(line)
            if "has been running for over" in line:
                print(f"  {line}", flush=True)
        elif line:
            print(raw, end="", flush=True)
    for suite in suites:
        suite.close()
    return child.wait(), suites


def rerun(suite, test, template):
    if template:
        return template.replace("{test}", shlex.quote(test))
    command = suite.command
    if suite.name.startswith("doc tests"):
        return shlex.join([*command, "--doc"])
    if "--test" in command or "--lib" in command or "--bins" in command:
        target = []
    elif suite.name.endswith("src/lib.rs"):
        target = ["--lib"]
    elif suite.name.startswith("tests/"):
        target = ["--test", suite.name.split("/")[1].removesuffix(".rs")]
    else:
        target = ["--bins"]
    return shlex.join([*command, *target, test, "--", "--exact"])


def indent(text, by="    "):
    return "\n".join(by + line if line else line for line in text.splitlines())


def by_reason(suites, pattern=SKIPPED):
    reasons = defaultdict(list)
    for suite in suites:
        for test, reason in suite.skips(pattern):
            reasons[reason].append(f"{suite.name}: {test}")
    return sorted(reasons.items(), key=lambda item: (-len(item[1]), item[0]))


def table(suites):
    for suite in suites:
        skipped = len(list(suite.skips()))
        if suite.passed or suite.failed or not suite.finished:
            yield suite.name, suite.passed - skipped, skipped, suite.failed, suite.finished


def totals(rows):
    return (sum(row[i] for row in rows) for i in (1, 2, 3))


def report(suites, title, template):
    """The plain text report."""
    rows = list(table(suites))
    passed, skipped, failed = totals(rows)
    out = []
    for heading, pattern in (
        ("Skipped:", SKIPPED),
        ("Partly skipped:", PARTLY),
    ):
        if reasons := by_reason(suites, pattern):
            out += ["", heading] + [f"  {len(tests):3}  {reason}" for reason, tests in reasons]
    for suite in suites:
        for test, output in suite.failures:
            out += [
                "",
                f"FAILED {suite.name}: {test}",
                indent(output),
                f"  Run it again: {rerun(suite, test, template)}",
            ]
        if not suite.finished:
            out += [
                "",
                f"FAILED {suite.name}: stopped before finishing. Its output:",
                indent("\n".join(suite.lines)),
            ]
    out.append(f"{title}: {passed} passed, {skipped} skipped, {failed} failed")
    return "\n".join(out)


def fenced(text, language="text"):
    fence = "`" * max([3] + [len(run) + 1 for run in re.findall("`+", text)])
    return f"{fence}{language}\n{text}\n{fence}"


def mark(passed, failed, finished=True):
    """A cross for a failure, a check for a pass, a dash if nothing was tested."""
    if failed or not finished:
        return "\u274c"
    return "\u2705" if passed else "\u2796"


def summary(suites, title, status, template):
    """The Markdown job summary: failures first, then totals, then what was skipped."""
    rows = list(table(suites))
    icon = "\u2705" if status == 0 else "\u274c"
    if not rows:
        return f"## {icon} {title}\n\nThe tests did not start. See the log for the build error.\n"
    passed, skipped, failed = totals(rows)
    out = [f"## {icon} {title}: {failed} failed, {passed} passed, {skipped} skipped"]
    for suite in suites:
        for test, output in suite.failures:
            out += [
                "",
                f"### `{test}`",
                "",
                f"Failed in `{suite.name}`:",
                "",
                fenced(output),
                "",
                "Run it again:",
                "",
                fenced(rerun(suite, test, template), "sh"),
            ]
        if not suite.finished:
            out += [
                "",
                f"### `{suite.name}` stopped before finishing",
                "",
                "Its last lines:",
                "",
                fenced("\n".join(suite.lines[-60:])),
            ]
    out += ["", "| | Suite | Failed | Passed | Skipped |", "| :---: | :--- | ---: | ---: | ---: |"]
    for name, ok, skips, bad, finished in rows:
        symbol = mark(ok, bad, finished)
        bad = f"**{bad}**" if bad else bad
        out.append(
            f"| {symbol} | `{name}` | {bad if finished else '**did not finish**'} "
            f"| {ok} | {skips} |"
        )
    out.append(f"| {icon} | **Total** | **{failed}** | **{passed}** | **{skipped}** |")
    if reasons := by_reason(suites):
        out += [
            "",
            "<details>",
            f"<summary>Skipped tests ({skipped}), not checked by this run</summary>",
        ]
        for reason, tests in reasons:
            out += ["", f"**{reason}** ({len(tests)})", ""] + [f"- `{test}`" for test in tests]
        out += ["", "</details>"]
    return "\n".join(out) + "\n"


def annotations(suites):
    """Workflow commands that mark each failing line in the pull request."""

    def escape(text, extra=""):
        for char in "%\r\n" + extra:
            text = text.replace(char, f"%{ord(char):02X}")
        return text

    for suite in suites:
        for test, output in suite.failures:
            # The last panic is the cause when a nested run failed.
            where = next(reversed([*PANIC.finditer(output)]), None)
            place = f"file={escape(where[1], ',:')},line={where[2]}," if where else ""
            detail = output[where.end() :].strip() if where else output
            yield f"::error {place}title={escape(test, ',:')} failed::{escape(detail[:2000] or test)}"


def main():
    command = sys.argv[1:]
    if not command:
        sys.exit("Usage: report.py cargo test [ARGS...]")
    title = os.environ.get("TEST_REPORT_TITLE", "Tests")
    template = os.environ.get("TEST_REPORT_RERUN")
    status, suites = run(command)
    if suites:
        print(report(suites, title, template), flush=True)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as file:
            file.write(summary(suites, title, status, template))
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for line in annotations(suites):
            print(line)
    sys.exit(status)


if __name__ == "__main__":
    main()
