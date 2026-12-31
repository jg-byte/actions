# SPDX-License-Identifier: GPL-3.0-only
"""Check acceptance of the versioned agreement on the repository's default branch."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import quote

CONTEXT = "Contributor agreement"
STATUS_LIMIT = 140  # GitHub commit status description limit.

PULL_REQUEST = Path(__file__).with_name("pull_request.graphql").read_text()
AUTHORS = Path(__file__).with_name("authors.graphql").read_text()
COMMENTS = Path(__file__).with_name("comments.graphql").read_text()


def github(*args):
    return json.loads(subprocess.check_output(["gh", *args]))


class Repository:
    """GitHub operations scoped to the caller's repository."""

    def __init__(self, name):
        self.name = name
        owner, repo = name.split("/")
        self.graphql = ["api", "graphql", "-f", f"owner={owner}", "-f", f"repo={repo}"]

    def context(self, number, path):
        result = github(
            *self.graphql, "-f", f"query={PULL_REQUEST}", "-F", f"pr={number}", "-f", f"path={path}"
        )
        return result["data"]["repository"]

    def pages(self, query, number, head=None):
        results = github(
            *self.graphql, "-f", f"query={query}", "-F", f"pr={number}", "--paginate", "--slurp"
        )
        if not results:
            raise RuntimeError("GitHub returned no pages.")
        for page in results:
            project = page["data"]["repository"]
            if head is not None and project["pullRequest"]["headRefOid"] != head:
                raise RuntimeError("Pull request changed during the check.")
            yield project

    def comments(self, number, head=None):
        for page in self.pages(COMMENTS, number, head):
            yield from page["pullRequest"]["comments"]["nodes"]

    def candidates(self, login, command):
        results = github(
            "search",
            "prs",
            f'"{command}"',
            f"--repo={self.name}",
            f"--commenter={login}",
            "--match=comments",
            "--sort=created",
            "--order=asc",
            "--limit=1000",
            "--json=number",
        )
        return [match["number"] for match in results]

    def post(self, path, **fields):
        subprocess.run(
            ["gh", "api", "--silent", "-X", "POST", f"repos/{self.name}/{path}", "--input", "-"],
            input=json.dumps(fields),
            text=True,
            check=True,
        )


@dataclass(frozen=True)
class Agreement:
    version: str
    url: str

    @classmethod
    def from_commit(cls, repo, commit, path):
        file = commit["file"]
        text = file["object"].get("text") if file else None
        if not text:
            raise ValueError("Missing agreement on the default branch.")
        versions = re.findall(r"^Version ([0-9]+\.[0-9]+)$", text, re.MULTILINE)
        if len(versions) != 1:
            raise ValueError("Expected one agreement version.")
        agreement = cls(
            versions[0], f"https://github.com/{repo}/blob/{commit['oid']}/{quote(path)}"
        )
        if agreement.command not in text.splitlines():
            raise ValueError("The acceptance command must match the agreement version.")
        return agreement

    @property
    def command(self):
        return f"/cla accept v{self.version}"

    @property
    def marker(self):
        return f"<!-- cla-prompt v{self.version} -->"

    def prompt(self):
        return (
            "Thanks for contributing! Please review the [Contributor License Agreement "
            f"v{self.version}]({self.url}).\n\n"
            "If you agree, post this command as a new comment on this pull request.\n\n"
            f"```\n{self.command}\n```\n\n"
            "Each author accepts once per version in this repository.\n\n"
            f"{self.marker}"
        )

    def prompted(self, comments):
        for comment in comments:
            author = comment["author"]
            if (
                author
                and author["__typename"] == "Bot"
                and author["login"] == "github-actions"
                and comment["body"].endswith(self.marker)
            ):
                return True
        return False

    def accepted(self, comments):
        for comment in comments:
            author = comment["author"]
            # A maintainer can edit someone else's comment.
            if (
                author
                and author["__typename"] == "User"
                and comment["lastEditedAt"] is None
                and comment["body"].rstrip() == self.command
            ):
                yield author["id"]


def required_authors(projects):
    authors = {}
    exempt = set()
    for project in projects:
        pr = project["pullRequest"]
        author = pr["author"]
        if not author:
            raise ValueError("GitHub could not identify the pull request author.")
        exempt.add(project["owner"]["id"])
        if author["__typename"] == "Bot" and author["login"] == "dependabot":
            exempt.add(author["id"])
        authors[author["id"]] = author["login"]
        if not pr["commits"]["nodes"]:
            raise ValueError("No commits found on the pull request.")
        for node in pr["commits"]["nodes"]:
            # GitHub includes the primary author and Co-authored-by trailers.
            entries = node["commit"]["authors"]
            if not entries["nodes"] or len(entries["nodes"]) != entries["totalCount"]:
                raise ValueError("GitHub did not return all commit authors.")
            for entry in entries["nodes"]:
                user = entry["user"]
                if not user:
                    raise ValueError("Link each commit author's email to a GitHub account.")
                authors[user["id"]] = user["login"]
    if not authors:
        raise ValueError("GitHub returned no authors.")
    return {account: login for account, login in authors.items() if account not in exempt}


def outstanding(repo, number, agreement, authors, comments):
    accepted = set(agreement.accepted(comments))
    checked = {number}
    for account, login in authors.items():
        if account in accepted:
            continue
        # A search hit can match someone else's comment on the same PR.
        # Verify the original comment against the author's stable account ID.
        for previous in repo.candidates(login, agreement.command):
            if previous in checked:
                continue
            checked.add(previous)
            accepted.update(agreement.accepted(repo.comments(previous)))
            if account in accepted:
                break
    return sorted(authors[account] for account in authors.keys() - accepted)


def check(repo, number, path):
    # Events can arrive out of order. Always read the current head.
    project = repo.context(number, path)
    pr = project["pullRequest"]
    if pr["state"] != "OPEN":
        return
    head = pr["headRefOid"]

    def report(state, description, **fields):
        repo.post(
            f"statuses/{head}", context=CONTEXT, state=state, description=description, **fields
        )

    report("pending", "Checking contributor acceptance")
    try:
        agreement = Agreement.from_commit(repo.name, project["defaultBranchRef"]["target"], path)
        authors = required_authors(repo.pages(AUTHORS, number, head))
    except ValueError as error:
        report("failure", str(error))
        return

    if authors:
        comments = list(repo.comments(number, head))
        missing = outstanding(repo, number, agreement, authors, comments)
        if missing:
            if not agreement.prompted(comments):
                repo.post(f"issues/{number}/comments", body=agreement.prompt())
            message = "Awaiting acceptance from " + ", ".join(missing)
            if len(message) > STATUS_LIMIT:
                message = f"Awaiting acceptance from {len(missing)} authors"
            report("failure", message, target_url=agreement.url)
            return

    report("success", "No outstanding contributor agreements", target_url=agreement.url)


if __name__ == "__main__":
    check(
        Repository(os.environ["GITHUB_REPOSITORY"]),
        int(os.environ["PR_NUMBER"]),
        os.environ["AGREEMENT_PATH"],
    )
