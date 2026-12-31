# SPDX-License-Identifier: GPL-3.0-only
"""Check the JSON export from the pinned Kani verifier."""

import json
from pathlib import Path
import sys


def verify(report):
    state = report["run_state"]
    if state != "COMPLETE":
        raise ValueError(f"Incomplete Kani run ({state})")

    selection = report["harness_selection"]
    if selection["unmatched_filters"]:
        raise ValueError(f"Unmatched harness filters {selection['unmatched_filters']}")

    summary = report["summary"]
    count = selection["matched_count"]
    harnesses = report["harnesses"]
    if count <= 0 or count != len(harnesses) or count != summary["total"]:
        raise ValueError("Kani harness totals disagree with the selection")
    if summary["successful"] != count:
        raise ValueError(f"Expected {count} verified harnesses, got {summary['successful']}")

    cover_count = 0
    failures = []
    for harness in harnesses:
        outcome = harness["outcome"]
        if outcome["kind"] != "COMPLETED" or outcome.get("verdict") != "SUCCESS":
            failures.append(f"Unverified harness {harness['name']}")
        covers = harness["covers"]
        cover_count += covers["total"]
        if len(covers["satisfied"]) != covers["total"]:
            failures.append(f"Unsatisfied cover goals in {harness['name']}")
    if failures:
        raise ValueError("\n".join(failures))
    if cover_count != summary["covers_total"] or cover_count != summary["covers_satisfied"]:
        raise ValueError("Kani cover totals disagree with the harness results")

    return f"Verified {count} harnesses and reached all {cover_count} cover goals."


if __name__ == "__main__":
    try:
        print(verify(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))))
    except (OSError, KeyError, TypeError, ValueError) as error:
        sys.exit(f"Kani verification failed: {error}")
