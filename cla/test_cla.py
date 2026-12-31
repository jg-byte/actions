# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the contributor check without a network or write token."""

from collections import defaultdict
import unittest
from unittest.mock import patch

import cla

COMMAND = "/cla accept v1.0"
DOCUMENT = f"Version 1.0\n\n{COMMAND}\n"


def account(login, kind="User"):
    return {"id": f"id-{login}", "login": login, "__typename": kind}


def comment(login, body=COMMAND, *, edited=None, kind="User"):
    author = account(login, kind) if login else None
    return {"author": author, "body": body, "lastEditedAt": edited}


def authors(*logins, opener="alice", kind="User"):
    nodes = [{"user": account(login) if login else None} for login in logins]
    entries = {"nodes": nodes, "totalCount": len(nodes)}
    return {
        "owner": account("owner"),
        "pullRequest": {
            "author": account(opener, kind),
            "commits": {"nodes": [{"commit": {"authors": entries}}]},
        },
    }


class TestRepository:
    name = "org/project"

    def __init__(self):
        self.pr = {"state": "OPEN", "headRefOid": "head"}
        self.commit = {"oid": "base", "file": {"object": {"text": DOCUMENT}}}
        self.contributors = [authors("alice")]
        self.threads = defaultdict(list)
        self.hits = {}
        self.statuses = []

    def context(self, number, path):
        return {"pullRequest": self.pr, "defaultBranchRef": {"target": self.commit}}

    def pages(self, query, number, head):
        return self.contributors

    def comments(self, number, head=None):
        return self.threads[number]

    def candidates(self, login, command):
        return self.hits.get(login, [])

    def post(self, path, **fields):
        if path == "issues/42/comments":
            self.threads[42].append(comment("github-actions", fields["body"], kind="Bot"))
        elif path == "statuses/head":
            self.statuses.append(fields)
        else:
            raise AssertionError(f"Unexpected GitHub write to {path}")


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.repo = TestRepository()
        self.thread = self.repo.threads[42]

    def check(self, expected):
        self.repo.statuses.clear()
        cla.check(self.repo, 42, "docs/CLA.md")
        self.assertEqual([s["state"] for s in self.repo.statuses], ["pending", expected])
        self.assertTrue(all(s["context"] == "Contributor agreement" for s in self.repo.statuses))

    def test_prompt_once_then_accept_from_original_account(self):
        self.check("failure")
        self.check("failure")
        self.assertEqual(len(self.thread), 1)
        prompt = self.thread[0]["body"]
        self.assertIn("https://github.com/org/project/blob/base/docs/CLA.md", prompt)
        self.assertIn(COMMAND, prompt.splitlines())
        self.thread.append(comment("alice", COMMAND + "\n"))
        self.check("success")
        self.thread.pop()
        self.check("failure")
        self.assertEqual(len(self.thread), 1)

    def test_copied_prompt_cannot_suppress_the_bot(self):
        prompt = cla.Agreement("1.0", "url").prompt()
        self.thread.append(comment("github-actions", prompt))
        self.thread.append(comment("another-bot", prompt, kind="Bot"))
        self.check("failure")
        self.assertEqual(len(self.thread), 3)

    def test_only_an_unedited_command_from_the_author_counts(self):
        self.thread.extend(
            [
                comment("alice", edited="2026-12-01T00:00:00Z"),
                comment("alice", "> " + COMMAND),
                comment("alice", "    " + COMMAND),
                comment("alice", COMMAND + " please"),
                comment("alice", "/cla accept v0.9"),
                comment("alice", kind="Bot"),
                comment("other"),
                comment(None),
            ]
        )
        self.check("failure")

    def test_new_terms_require_a_new_command(self):
        self.check("failure")
        self.thread.append(comment("alice"))
        self.repo.commit["file"]["object"]["text"] = DOCUMENT.replace("1.0", "1.1")
        self.check("failure")
        self.assertIn("/cla accept v1.1", self.thread[-1]["body"])
        self.thread.append(comment("alice", "/cla accept v1.1"))
        self.check("success")

    def test_previous_acceptance_matches_stable_id_across_a_rename(self):
        self.repo.contributors = [authors("bob"), authors("carol")]
        self.thread.append(comment("bob"))
        self.repo.hits["alice"] = [42, 7, 8]
        old = comment("alice")
        old["author"]["login"] = "previous-login"
        self.repo.threads[7] = [comment("other")]
        self.repo.threads[8] = [old, comment("carol")]
        self.check("success")
        self.assertEqual(len(self.thread), 1)

    def test_search_hit_does_not_prove_acceptance(self):
        self.repo.contributors = [authors("alice", "bob")]
        self.repo.hits["alice"] = [7]
        self.repo.threads[7] = [comment("alice", edited="2026-12-01"), comment("bob")]
        self.check("failure")
        self.assertEqual(self.repo.statuses[-1]["description"], "Awaiting acceptance from alice")

    def test_exemptions_apply_to_accounts_only(self):
        for opener, kind in [("owner", "User"), ("dependabot", "Bot")]:
            self.repo.contributors = [authors(opener, opener=opener, kind=kind)]
            self.check("success")
            self.assertFalse(self.thread)
        self.repo.contributors = [authors("dependabot", "bob", opener="dependabot", kind="Bot")]
        self.check("failure")
        self.assertIn("bob", self.repo.statuses[-1]["description"])

    def test_missing_or_incomplete_authors_fail_closed(self):
        incomplete = authors("alice")
        incomplete["pullRequest"]["commits"]["nodes"][0]["commit"]["authors"]["totalCount"] = 2
        for page in (incomplete, authors(None), authors()):
            self.repo.contributors = [page]
            self.check("failure")
            self.assertFalse(self.thread)

    def test_invalid_agreement_never_prompts(self):
        for text in ["", DOCUMENT + DOCUMENT, DOCUMENT.replace("v1.0", "v2.0")]:
            self.repo.commit["file"]["object"]["text"] = text
            self.check("failure")
            self.assertFalse(self.thread)

    def test_closed_pull_request_does_not_write(self):
        self.repo.pr["state"] = "CLOSED"
        cla.check(self.repo, 42, "docs/CLA.md")
        self.assertFalse(self.repo.statuses)
        self.assertFalse(self.thread)


class RepositoryTests(unittest.TestCase):
    @patch("cla.github", return_value=[{"number": 7}])
    def test_search_is_scoped_to_pull_requests_in_this_project(self, github):
        self.assertEqual(cla.Repository("org/project").candidates("alice", COMMAND), [7])
        args = github.call_args.args
        self.assertEqual(args[:2], ("search", "prs"))
        self.assertIn("--repo=org/project", args)
        self.assertIn("--commenter=alice", args)
        self.assertIn("--match=comments", args)

    @patch("cla.github")
    def test_every_page_must_match_the_current_head(self, github):
        def page(head, user):
            pr = {"headRefOid": head, "comments": {"nodes": [comment(user)]}}
            return {"data": {"repository": {"pullRequest": pr}}}

        repo = cla.Repository("org/project")
        github.return_value = [page("a", "alice"), page("a", "bob")]
        self.assertEqual(list(repo.comments(42, "a")), [comment("alice"), comment("bob")])
        github.return_value.append(page("b", "carol"))
        with self.assertRaises(RuntimeError):
            list(repo.comments(42, "a"))


if __name__ == "__main__":
    unittest.main()
