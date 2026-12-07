#!/usr/bin/env python3
"""PR lander: drive every pull request to merged or closed.

    pr_tool.py status  [--repo OWNER/NAME] [--owner LOGIN ...] [--json]
    pr_tool.py land    OWNER/NAME#N | URL [--apply] [--level L] [--no-bump]
                       [--method squash|merge|rebase] [--clone PATH] [--wait MIN]
    pr_tool.py sweep   [--repo OWNER/NAME] [--owner LOGIN ...] [--apply]
                       [--max N] [--wait MIN]
    pr_tool.py threads OWNER/NAME#N [--resolve ID ...]
    pr_tool.py coderabbit [--repo OWNER/NAME] [--owner LOGIN ...] [--wait MIN]

Standard library plus the `gh` and `git` CLIs. Read-only until --apply (or
--resolve) is passed.

Exit codes: 0 done or nothing to do; 1 refused or error; 3 waiting on checks,
or on CodeRabbit's review limit (re-run the same command); 10 work is pending
(status, sweep dry run).

Run `coderabbit` before marking a draft PR ready and before every push to a
PR that is not a draft: each is a review attempt against an hourly allowance
shared by the whole account, and over it reviews pause (or bill, with usage
add-ons on). A draft costs nothing: open every PR as one.

`land` is resumable. It reads all of its state from the pull request, so a run
that stops while checks are pending is finished by running it again, from any
session on any machine.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from fnmatch import fnmatchcase
from pathlib import Path

# --------------------------------------------------------------------------
# POLICY. These constants are the judgment calls. Everything below them is
# mechanism. Tune them here; nothing else needs to change.
# --------------------------------------------------------------------------

# Who you are is per machine, not per copy of this file, so it is NOT set
# here: an installed copy (a plugin cache) cannot be edited. In order:
#   --owner, PR_TOOL_OWNERS=a,b, `owners` in the config file, OWNERS below,
#   and last the account `gh` is signed in as.
# The config file is JSON, ~/.claude/land-pr.json (PR_TOOL_CONFIG overrides):
#   {"owners": ["me", "my-org"], "code_roots": ["~/code"]}
# `coderabbit_credits_since` (account -> ISO 8601 time) is explained at
# "CodeRabbit review limit" below.
CONFIG_PATH = "~/.claude/land-pr.json"

# Accounts whose open PRs `status` and `sweep` look at, and whose repositories
# count as yours to merge in. PRs you authored elsewhere are always listed.
OWNERS: list[str] = []

# Bot accounts whose PRs count as the owner's own, matched without "[bot]"
# and ignoring case. A bot opens a PR for whoever set it going: Dependabot for
# the repository's own config, but Copilot or any other app for whoever
# assigned it, so only bots listed here skip the author gate. Every other PR
# is EXTERNAL: explained to the owner, never landed without their approval
# (`land --approved-head`). Per machine: `trusted_bots` in the config file
# replaces this list, and `trusted_authors` there adds human accounts (the
# owner's own agent accounts) to the signed-in one.
TRUSTED_BOTS: list[str] = ["dependabot"]

# A PR that is not READY and has not moved for this long is STALE: a decision
# for a person (close or revive), never something the tool settles.
STALE_DAYS = 14

# With no automated review on the CURRENT head, wait this long after it was
# pushed before treating the repo as having no automated reviewer.
REVIEW_GRACE_MIN = 15

# A head pushed less than this long ago is never READY: checks and reviewers
# register seconds to minutes after a push, and until they do an empty check
# list looks exactly like a green one.
SETTLE_MIN = 3

# A check still pending this long after the push is stuck, not slow: GitHub's
# own limit for a hosted job is six hours. It becomes FAILING (re-run it).
STALLED_CHECK_MIN = 360

# Two things must be in on the head before it can be READY: every workflow
# run GitHub has created for it has finished, and every reviewer check that
# ran on an earlier commit of the PR has reported on it. Until this long
# after the push a missing one is WAITING; after that it is FAILING (re-run
# it or push again), never READY.
MISSING_CHECK_MIN = 30

# The automated reviewers that post on GitHub. These four lists are DEFAULTS:
# per machine, the keys `reviewer_bots`, `reviewer_checks`, `advisory_bots`
# and `advisory_checks` in the config file each replace one of them (a list
# of names; bot logins without "[bot]"; check names may use * and ?).
REVIEWER_BOTS = ["coderabbitai", "greptile-apps",
                 "copilot-pull-request-reviewer", "claude"]
# Check names that ARE an automated review (matched case-insensitively).
REVIEWER_CHECKS = ["coderabbit*", "greptile*"]
# Advisory reviewers: their review of the head still counts as evidence, and
# their findings are threads that block like any other, but they are never
# OWED a review. GrepTile on the free plan reviews a PR once when it opens,
# does not re-review a push, and runs out of credits until the 1st of the
# month (Leland, 2026-12-02), so waiting for it on a new head never ends.
ADVISORY_BOTS = ["greptile-apps"]
ADVISORY_CHECKS = ["greptile*"]
# How to ask a reviewer for a review of the head it owes, by bot login or
# check name pattern. Only for a review that is MISSING on the head (failed,
# cancelled, never started): after an ordinary push CodeRabbit's incremental
# review already covers the head, and a full review is billed per file.
RETRIGGER = {"coderabbit*": "comment `@coderabbitai full review` on the PR "
                            "once (a missing review only, never after "
                            "an ordinary push)"}

# A reviewer check whose output title matches this did NOT review the head:
# the account was over its review allowance. CodeRabbit reports it as a
# neutral check ("Review rate limited"), the same shape as a review it chose
# to skip, so only the title tells "wait and ask again" from "no reviewer
# here". Never waived: the review is owed once the allowance refills.
# "Review paused" is the same debt by another road: CodeRabbit stops
# reviewing a PR on its own after several reviewed pushes, and a head pushed
# after that gets no review until it is asked for.
LIMITED_TITLE = re.compile(r"rate.?limit|review paused", re.I)
# What to do about one, by check name pattern.
LIMITED_HINT = {"coderabbit*": "run `pr_tool.py coderabbit --repo OWNER/NAME` "
                               "and, once a review is available, comment "
                               "`@coderabbitai review` on the PR once"}

# CodeRabbit's hourly allowance is a rolling window: a review stops counting
# this long after it ran.
CR_WINDOW_MIN = 60
# How far back `coderabbit` reads the account's pull requests, in ANY state:
# a limit note or a review on a PR since merged or closed still counts
# against the hour, and the last limit note in this span is the only public
# statement of the account's current allowance.
CR_LOOKBACK_HOURS = 24
# The most pull requests one `coderabbit` run reads (one page of search
# results). At that many it refuses instead of answering from a part.
CR_MAX_PRS = 100

# Commits the lander itself adds. They carry no new code to review, so review
# evidence on the last commit before them still counts for the head.
MECHANICAL_COMMIT = re.compile(
    r"^chore\(release\): (v\d|drop pre-landing bump)"
    r"|^Merge remote-tracking branch 'origin/[^']+' into HEAD$")

# A PR whose every changed path matches one of these changes nothing the
# product ships, so it lands with no version bump (`Release: none`).
SHIPS_NOTHING = [
    ".github/*", ".greptile/*", ".coderabbit.yaml", ".coderabbit.yml",
    ".snyk", ".gitleaks*", ".gitignore", ".gitattributes", ".editorconfig",
    ".pre-commit-config.yaml", "osv-scanner.toml", ".osv-scanner.toml",
    "tests/*", "test/*", "*/tests/*", "*/test/*", "*/__tests__/*",
    "*.test.*", "*.spec.*", "*_test.py", "test_*.py", "*/test_*.py",
    "Docs/*", "docs/*", "Plans/*", "Notes/*", "Discord/*",
    "README*", "CHANGELOG*", "LICENSE*", "SECURITY*", "CONTRIBUTING*",
    "AGENTS.md", "CLAUDE.md", "GEMINI.md",
]

# Paths that put a PR in the auth / billing / data-migration class. `sweep`
# will not land one unless the PR body records the adversarial review.
SENSITIVE = [
    "*auth*", "*billing*", "*stripe*", "*payment*", "*license*", "*licens*",
    "*/migrations/*", "migrations/*", "*.sql", "*schema.prisma",
]
# Prose is never auth / billing / migration code, whatever its name says: a
# docs vault's `auth-and-sessions.md` was once treated as auth code (2026-12-02).
# Not `*.txt`: `requirements*.txt` and friends are dependency manifests.
PROSE = ["*.md", "*.mdx", "*.markdown", "*.rst"]
# The record is a line of its own with a result after the colon, naming the
# commit it reviewed:
#     Adversarial review: clean (codex, gpt-6-astra high, 2026-11-11) (1e29f0a)
# The word alone proves nothing ("no adversarial review was run" has it too),
# and neither does the line with an empty or negative result. The line counts
# only while a commit it names (7 to 40 hex digits) is the head, or the last
# commit before the lander's own: a review of an earlier head says nothing
# about the commits pushed since. A line that names no commit never counts.
SENSITIVE_EVIDENCE = re.compile(
    r"^[ \t>*-]*\**Adversarial(?:[ \t]+\w+)?[ \t]+review\**[ \t]*:"
    r"[ \t]*\**[ \t]*(\S.*)$", re.I | re.M)
EVIDENCE_NEGATION = re.compile(
    # "no findings" is a result. "no", "No.", "no, not run" are not: any "no"
    # that is not directly followed by what was looked for is a negative.
    r"^(none\b"
    r"|no\b(?!\s+(?:findings?|issues?|problems?|defects?|bugs?|concerns?)\b)"
    r"|not\b|n/?a\b|skipped|pending|todo|tbd|to do|later"
    # How the council records a member that did not review: never a result.
    r"|owed\b|fail(?:ed|ure|s)?\b|incomplete\b|error\b|timed? ?out\b)", re.I)
EVIDENCE_FORMAT = "Adversarial review: <result and where it ran> (<head sha>)"
# The review council's record, one line per member (model-delegation.md):
#     Council review: astra clean, 0 findings (1e29f0a)
#     Council review: astra owed: auth
# Read the same head-bound way, but only ever REPORTED: a council member that
# could not run is never a gate, and a commit that only fixes review findings
# needs no re-run, which the tool cannot tell from one that does.
COUNCIL_LINE = re.compile(
    r"^[ \t>*-]*\**Council[ \t]+review\**[ \t]*:[ \t]*\**[ \t]*(\S.*)$",
    re.I | re.M)
SHA_TOKEN = re.compile(r"\b[0-9a-f]{7,40}\b", re.I)


def named_commits(text: str) -> list[str]:
    """The commit ids a review line names, lower case, in order."""
    return [t.lower() for t in SHA_TOKEN.findall(text or "")]


def names_any(text: str, oids: list[str]) -> bool:
    """Does `text` name one of these commits (a 7+ digit prefix counts)?"""
    full = [o.lower() for o in oids if o]
    return any(o.startswith(t) for t in named_commits(text) for o in full)


def _lf(body: str) -> str:
    """The body with LF line ends: on a CRLF body `(\\S.*)$` keeps the "\\r"."""
    return (body or "").replace("\r\n", "\n").replace("\r", "\n")


def _plain(text: str, limit: int | None = 80) -> str:
    """Body text fit to print: no control characters, one line, and no
    longer than `limit` (None: any length)."""
    flat = " ".join("".join(ch if ch.isprintable() else " " for ch in text).split())
    return flat if limit is None or len(flat) <= limit \
        else flat[:limit - 1] + "…"


def _result(raw: str) -> str:
    """A record's result, or '' when it is empty or a negative. The commits
    it names are not a result: `(ccccccc)` alone records no review, and
    `(ccccccc) not run` is as negative as `not run`."""
    text = raw.strip(" \t*`_-")
    words = SHA_TOKEN.sub(" ", text).strip(" \t*`_-()[]{},.:;")
    return "" if not words or _negative(words) else text


# A label before the status: "Neon:", "astra-x (xhigh):".
_LABEL = re.compile(r"^[^\s:()]+(?:\s+\([^)]*\))?\s*:\s*")


def _negative(words: str) -> bool:
    """Is this result a negative? The status may open it ("failed"), follow
    a label or two ("Neon: failed"), or follow a name ("astra not run"). A
    negative word later on ("... astra-x failed on Windows") is a detail of
    a result, not its status, and does not make it one."""
    candidates, rest = [words], words
    for _ in range(2):
        m = _LABEL.match(rest)
        if not m:
            break
        rest = rest[m.end():]
        candidates.append(rest)
    first = words.split(None, 1)
    # "astra not run": a name, then the status. "clean, no blocking issues":
    # the status itself, then its detail, which is not a status.
    if len(first) == 2 and not first[0].endswith(","):
        candidates.append(first[1].lstrip(" :,-"))
    return any(c and EVIDENCE_NEGATION.match(c) for c in candidates)


def adversarial_review(body: str, heads: list[str]) -> tuple[str, list[str]]:
    """How the PR body records the adversarial review of the head.

    ("head", [])        a line with a result names the head: it counts
    ("earlier", shas)   lines with a result name only other commits
    ("unbound", [])     lines with a result name no commit at all
    ("absent", [])      no line with a result
    """
    results = [r for m in SENSITIVE_EVIDENCE.finditer(_lf(body))
               if (r := _result(m.group(1)))]
    if not results:
        return "absent", []
    if any(names_any(r, heads) for r in results):
        return "head", []
    named = [s for r in results for s in named_commits(r)]
    return ("earlier", list(dict.fromkeys(named))) if named else ("unbound", [])


def adversarial_review_recorded(body: str, heads: list[str]) -> bool:
    return adversarial_review(body, heads)[0] == "head"


@dataclass
class CouncilRecord:
    member: str
    text: str            # everything after the member's name
    owed: bool           # the member did not review (owed: <reason>, not run)
    commits: list[str]   # commit ids the line names


def council_records(body: str) -> list[CouncilRecord]:
    out = []
    for m in COUNCIL_LINE.finditer(_lf(body)):
        # A record still being written (`Council review: **`) is not one:
        # skip it rather than fail the whole survey on it.
        tokens = m.group(1).strip(" \t*`_-").split(None, 1)
        if not tokens:
            continue
        member, *rest = tokens
        # Parse the whole line; it is shortened only when printed.
        member = _plain(member.strip(" *`_:,"), None)
        text = _plain(rest[0].strip(), None) if rest else ""
        if not member:
            continue
        out.append(CouncilRecord(member, text, not _result(text),
                                 named_commits(text)))
    return out

# Folders that hold local clones, searched as <root>/<repo> and
# <root>/Web/<repo>: PR_TOOL_CODE_ROOT=a;b, then `code_roots` in the config
# file, then these, then the current directory and its parent. With no clone
# found the tool works in a temporary one.
CODE_ROOTS: list[str] = []

# --------------------------------------------------------------------------
# plumbing
# --------------------------------------------------------------------------


class ToolError(RuntimeError):
    pass


_CACHE: dict[str, object] = {}


def config() -> dict:
    """The per-machine config file, or {} when there is none. A file that is
    there but unreadable is an error: silently ignoring it would quietly
    change whose PRs get merged."""
    path = Path(os.environ.get("PR_TOOL_CONFIG") or CONFIG_PATH).expanduser()
    key = f"config:{path}"
    if key not in _CACHE:
        if not path.is_file():
            _CACHE[key] = {}
        else:
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as exc:
                raise ToolError(f"cannot read {path}: {exc}") from exc
            if not isinstance(data, dict):
                raise ToolError(f"{path} must hold a JSON object")
            _CACHE[key] = data
    return _CACHE[key]  # type: ignore[return-value]


def _names(value: object) -> list[str]:
    return [str(x) for x in value if x] if isinstance(value, list) else []


def _name_list(key: str) -> list[str] | None:
    """A config key that must be a list of names: None when absent, an error
    when malformed (a typo must not quietly change whose PRs land)."""
    cfg = config()
    if key not in cfg:
        return None
    value = cfg[key]
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise ToolError(f"{key} in the land-pr config must be a list of names")
    return [x for x in value if x]


def run(cmd: list[str], cwd: str | Path | None = None, check: bool = True
        ) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise ToolError(f"{' '.join(cmd[:5])}: {detail}")
    return proc


def gh(*args: str, check: bool = True) -> str:
    # cwd is a neutral directory so gh never picks up a repo by accident
    return run(["gh", *args], cwd=tempfile.gettempdir(), check=check).stdout


def git(repo: Path, *args: str, check: bool = True) -> str:
    return run(["git", "-C", str(repo), *args], check=check).stdout


def gql(query: str, **variables: object) -> dict:
    args = ["api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        args += ["-F" if isinstance(value, int) else "-f", f"{key}={value}"]
    data = json.loads(gh(*args))
    if data.get("errors"):
        raise ToolError(f"graphql: {data['errors'][0].get('message')}")
    return data["data"]


def load_version_tool():
    """Import the sibling version-manager tool; it owns every version write."""
    path = Path(os.environ.get("VERSION_TOOL") or
                Path(__file__).resolve().parent.parent
                / "version-manager" / "version_tool.py")
    if not path.exists():
        raise ToolError(f"version tool not found at {path}")
    spec = importlib.util.spec_from_file_location("version_tool", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["version_tool"] = mod   # dataclasses resolve via sys.modules
    spec.loader.exec_module(mod)
    return mod, path


REF_RE = re.compile(
    r"^(?:https?://github\.com/)?(?P<owner>[\w.-]+)/(?P<name>[\w.-]+)"
    r"(?:#|/pull/)(?P<n>\d+)")


def parse_ref(text: str) -> tuple[str, int]:
    m = REF_RE.match(text.strip())
    if not m:
        raise ToolError(f"not a pull request reference: {text!r} "
                        "(want OWNER/NAME#N or a PR URL)")
    return f"{m['owner']}/{m['name']}", int(m["n"])


def _when(text: str | None) -> datetime:
    if not text:
        return datetime.now(timezone.utc)
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# --------------------------------------------------------------------------
# reading a pull request
# --------------------------------------------------------------------------

PR_QUERY = """
query($owner:String!,$name:String!,$number:Int!){
  repository(owner:$owner,name:$name){
    squashMergeAllowed mergeCommitAllowed rebaseMergeAllowed
    defaultBranchRef{name}
    pullRequest(number:$number){
      number title body state isDraft url createdAt updatedAt
      isCrossRepository mergeable mergeStateStatus
      author{login __typename}
      baseRefName headRefName headRefOid
      mergeCommit{oid}
      files(first:100){totalCount nodes{path}}
      commits(last:100){nodes{commit{oid messageHeadline committedDate
        parents(first:3){nodes{oid}}}}}
      tail:commits(last:20){nodes{commit{oid
        checkSuites(first:100){totalCount nodes{createdAt status conclusion
          workflowRun{event workflow{databaseId name}}}}
        statusCheckRollup{contexts(first:100){nodes{__typename
          ... on CheckRun{name status conclusion title}
          ... on StatusContext{context state}}}}}}}
      statusCheckRollup{contexts(first:100){totalCount nodes{__typename
        ... on CheckRun{name status conclusion title}
        ... on StatusContext{context state}}}}
      reviewThreads(first:100){totalCount nodes{id isResolved isOutdated path line
        comments(first:1){nodes{author{login} body url}}}}
      reviews(last:50){totalCount nodes{author{login} commit{oid} body}}
      readied:timelineItems(last:1,itemTypes:[READY_FOR_REVIEW_EVENT]){
        nodes{... on ReadyForReviewEvent{createdAt}}}
    }}}
"""


@dataclass
class PR:
    repo: str
    number: int
    title: str = ""
    body: str = ""
    state: str = "OPEN"            # OPEN | MERGED | CLOSED
    draft: bool = False
    url: str = ""
    author: str = ""
    author_is_bot: bool = False
    cross_repo: bool = False
    base: str = "main"
    head: str = ""
    head_oid: str = ""
    code_oid: str = ""             # last commit not the lander's own ("": head)
    mech_oids: list[str] = field(default_factory=list)  # proven lander commits after it
    commits_lagging: bool = False  # commit list not yet at headRefOid
    mergeable: str = "MERGEABLE"   # MERGEABLE | CONFLICTING | UNKNOWN
    merge_state: str = "CLEAN"
    created: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    head_committed: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc))
    files: list[str] = field(default_factory=list)
    files_total: int = 0
    subjects: list[str] = field(default_factory=list)
    commit_oids: list[str] = field(default_factory=list)   # parallel to subjects
    checks: list[tuple[str, str]] = field(default_factory=list)  # (name, bucket)
    threads: list[dict] = field(default_factory=list)            # unresolved
    # Everything below is about the CURRENT head, never the PR as a whole: a
    # verdict about an earlier commit says nothing about what would merge.
    head_pushed: datetime | None = None    # None: same as head_committed
    review_clock: datetime | None = None   # None: same as head_pushed
    reviewed_head: bool = False            # automated review covers the head
    reviewer_active: bool = False          # a reviewer has acted on this PR
    active_reviewers: list[str] = field(default_factory=list)  # who, owed only
    expected_checks: list[str] = field(default_factory=list)  # ran earlier
    limited_reviewers: list[str] = field(default_factory=list)  # rate limited
    running_workflows: list[str] = field(default_factory=list)  # unfinished
    unverifiable: list[str] = field(default_factory=list)  # truncated reads
    merge_commit: str | None = None
    methods: list[str] = field(default_factory=lambda: ["squash", "merge"])
    autofix_source_state: str | None = None
    default_branch: str = ""               # '' when not known

    def __post_init__(self) -> None:
        if self.head_pushed is None:
            self.head_pushed = self.head_committed
        if self.review_clock is None:
            self.review_clock = self.head_pushed

    @property
    def ref(self) -> str:
        return f"{self.repo}#{self.number}"


def check_bucket(node: dict) -> tuple[str, str]:
    """(name, pass|fail|pending|skip) for one status-check rollup entry."""
    if node.get("__typename") == "CheckRun":
        name = node.get("name") or "check"
        conclusion = node.get("conclusion")
        # A conclusion is the verdict. GitHub can leave status IN_PROGRESS on
        # a run that already has one (seen for a day on Heimdallr#6 and
        # AppTemplateWPF#3, 2026-11-11), so status only decides when there is
        # no conclusion yet.
        if not conclusion and node.get("status") != "COMPLETED":
            return name, "pending"
        if conclusion == "SUCCESS":
            return name, "pass"
        if conclusion in ("SKIPPED", "NEUTRAL"):
            return name, "skip"
        return name, "fail"
    name = node.get("context") or "status"
    state = node.get("state")
    if state == "SUCCESS":
        return name, "pass"
    if state in ("PENDING", "EXPECTED"):
        return name, "pending"
    return name, "fail"


def _configured(key: str, default: list[str]) -> list[str]:
    """A reviewer list: the config file's `key` when set, else the default."""
    names = _name_list(key)
    return list(default) if names is None else names


def reviewer_bots() -> set[str]:
    return {_bot_name(b) for b in _configured("reviewer_bots", REVIEWER_BOTS)}


def advisory_bots() -> set[str]:
    return {_bot_name(b) for b in _configured("advisory_bots", ADVISORY_BOTS)}


def reviewer_checks() -> list[str]:
    return [p.lower() for p in _configured("reviewer_checks", REVIEWER_CHECKS)]


def advisory_checks() -> list[str]:
    return [p.lower() for p in _configured("advisory_checks", ADVISORY_CHECKS)]


def is_reviewer_check(name: str) -> bool:
    return any(fnmatchcase(name.lower(), p) for p in reviewer_checks())


def is_owed_check(name: str) -> bool:
    """A reviewer check that, once it has run on a PR, the head must have."""
    return is_reviewer_check(name) and not any(
        fnmatchcase(name.lower(), p) for p in advisory_checks())


def limited_checks(rollup: list[dict]) -> list[str]:
    """Reviewer checks on the head that report a rate limit instead of a
    review (see LIMITED_TITLE). Advisory reviewers are never owed one."""
    return list(dict.fromkeys(
        c.get("name") or "check" for c in rollup
        if c.get("__typename") == "CheckRun"
        and is_owed_check(c.get("name") or "")
        and check_bucket(c)[1] != "pass"
        and LIMITED_TITLE.search(c.get("title") or "")))


def same_reviewer(check: str, other: str) -> bool:
    """Is the bot login ``other`` the reviewer behind the check ``check``?
    (A check is compared with another check by exact name, not here.) Compared on letters and digits only: one whole name is
    the start of the other, or they share the check's first word (the check
    "CodeRabbit Review" and the bot "coderabbitai"). A first word under four
    characters is too short to name a vendor and never matches on its own."""
    a, b = (re.sub(r"[^a-z0-9]", "", x.lower()) for x in (check, other))
    if not (a and b):
        return False
    words = re.findall(r"[a-z0-9]+", check.lower())
    first = words[0] if words else ""
    return a.startswith(b) or b.startswith(a) or (
        len(first) >= 4 and b.startswith(first))


def limited_hint(reviewers: list[str]) -> str:
    hints = [h for p, h in LIMITED_HINT.items()
             if any(fnmatchcase(r.lower(), p) for r in reviewers)]
    return "; ".join(hints) or "ask it again once its allowance refills"


def retrigger_hint(reviewers: list[str]) -> str:
    """How to ask these reviewers (bot logins or check names) for the review
    of the head they owe. With none known, every hint there is."""
    hints = [h for p, h in RETRIGGER.items()
             if not reviewers or any(fnmatchcase(r.lower(), p) for r in reviewers)]
    return "re-trigger it" + (f" ({'; '.join(hints)})" if hints else "")


SEMVER = re.compile(r"\d+\.\d+\.\d+(?:\.\d+)?")

# The project's OWN version declaration, as a whole line, per file. These
# mirror what version_tool.py writes and nothing wider: "a line with the word
# version in it" also describes a dependency called compare-versions, and a
# lockfile is nothing but "version" lines for other people's packages.
_V = r"\d+\.\d+\.\d+"
VERSION_LINES: list[tuple[str, re.Pattern[str]]] = [
    ("package.json", re.compile(rf'^\s*"version"\s*:\s*"{_V}"\s*,?\s*$')),
    ("marketplace.json", re.compile(rf'^\s*"version"\s*:\s*"{_V}"\s*,?\s*$')),
    ("plugin.json", re.compile(rf'^\s*"version"\s*:\s*"{_V}"\s*,?\s*$')),
    ("pyproject.toml", re.compile(rf'^version\s*=\s*["\']{_V}["\']\s*$')),
    ("*.py", re.compile(rf'^(?:__version__|VERSION)\s*=\s*["\']{_V}["\']\s*$')),
    ("VERSION", re.compile(rf"^\s*{_V}\s*$")),
    ("README.md", re.compile(rf"^.*\*\*Version\s+{_V}\*\*.*$")),
    ("*.csproj", re.compile(
        rf"^\s*<(Version|AssemblyVersion|FileVersion)>\s*{_V}(?:\.\d+)?\s*</\1>\s*$")),
]
VERSION_PY_FILES = {"version.py", "constants.py", "__init__.py", "main.py",
                    "setup.py"}


# The changelog, by exact path: the three places version_tool.py keeps it.
# Not "any name starting with CHANGELOG": src/changelog.py and CHANGELOG.js
# are code, and an exemption by prefix would let code ride in a commit that
# is titled like a release.
CHANGELOG_PATHS = {"CHANGELOG.md", "Docs/CHANGELOG.md", "docs/CHANGELOG.md"}

# Characters str.splitlines() treats as line breaks besides "\n" and "\r".
HIDDEN_SEPARATORS = "\x0b\x0c\x1c\x1d\x1e\x85  "


def is_changelog(path: str) -> bool:
    return path in CHANGELOG_PATHS


def _version_line(base: str, line: str) -> bool:
    line = line.rstrip("\r")
    # One physical line must be one logical line: a bare carriage return or
    # any other separator in the middle starts a new line for an interpreter
    # (and `\s` in the patterns below would wave it through as whitespace).
    if "\r" in line or "\n" in line or any(ch in line for ch in HIDDEN_SEPARATORS):
        return False
    for name, pattern in VERSION_LINES:
        if name == "*.py":
            hit = base in VERSION_PY_FILES
        else:
            hit = fnmatchcase(base, name)
        if hit and pattern.match(line.rstrip("\r")):
            return True
    return False


def release_diff_is_mechanical(files: list[dict]) -> bool:
    """True when a commit changes nothing but version numbers and a changelog.

    `files` is the GitHub commit API's list. A commit titled like a release
    can hold anything, so the title is never trusted. A changelog may be
    added or edited freely. Everywhere else, the file must be one that holds
    the project's version, and every removed line must come back as the same
    line with only its version number changed, where that line is the
    project's own version declaration (VERSION_LINES). Anything the patch
    does not show (binary, too large, renamed, copied, added) fails.
    """
    if not files or len(files) > 20:
        return False
    for f in files:
        base = (f.get("filename") or "").rsplit("/", 1)[-1]
        status = f.get("status")
        if is_changelog(f.get("filename") or ""):
            # Added or edited in place only: a product file RENAMED to
            # CHANGELOG.md is a product file leaving, not a changelog.
            if status not in ("modified", "added"):
                return False
            continue
        patch = f.get("patch")
        if not patch or status != "modified":
            return False
        # Split on "\n" ONLY. str.splitlines() also breaks on form feed,
        # vertical tab, the file/group/record separators, NEL and the Unicode
        # line and paragraph separators, and every one of those is plain
        # whitespace inside a line of Python. `__version__ = "1.0.1"\x0c;
        # import os` would be judged as an innocent first half with the
        # second half thrown away. A line carrying any of them is refused
        # outright: no version declaration needs one.
        if any(ch in patch for ch in HIDDEN_SEPARATORS):
            return False
        # ("+", "-"), not "+-": the empty string is `in` any string, and an
        # empty line would then be indexed below.
        lines = [x.rstrip("\r") for x in patch.split("\n")
                 if x[:1] in ("+", "-")]
        minus = [x[1:] for x in lines if x[0] == "-"]
        plus = [x[1:] for x in lines if x[0] == "+"]
        if not plus or len(minus) != len(plus):
            return False
        if base.endswith(".json") and len(plus) != 1:
            return False    # a bump moves one line; more is something else
        for old, new in zip(minus, plus):
            if SEMVER.sub("V", old) != SEMVER.sub("V", new):
                return False
            if not (_version_line(base, old) and _version_line(base, new)):
                return False
    return True


def merge_is_clean(repo: str, base: str, oid: str, parents: list[str]) -> bool:
    """True when `oid` is a merge of the base branch with no hand edits.

    Checked two ways, both required: the merged-in parent is already on the
    base branch (so it brought in nothing unreviewed), and the commit's tree
    is exactly what `git merge-tree` produces for its two parents (so no
    conflict was resolved and nothing was slipped in). Needs a local clone;
    without one the answer is no.
    """
    if len(parents) != 2:
        return False
    on_base = gh("api", f"repos/{repo}/compare/{base}...{parents[1]}",
                 "--jq", ".status", check=False).strip()
    if on_base not in ("behind", "identical"):
        return False
    # The clone this run was told to use (--clone) counts too, not only the
    # ones the search finds.
    clone = find_clone(repo, _CACHE.get("clone_hint"))  # type: ignore[arg-type]
    if clone is None:
        return False
    for sha in (oid, *parents):
        if run(["git", "-C", str(clone), "cat-file", "-e", f"{sha}^{{commit}}"],
               check=False).returncode != 0:
            run(["git", "-C", str(clone), "fetch", "--quiet", "origin", sha],
                check=False)
    made = run(["git", "-C", str(clone), "merge-tree", "--write-tree",
                parents[0], parents[1]], check=False)
    want = (made.stdout.split() or [""])[0] if made.returncode == 0 else ""
    have = run(["git", "-C", str(clone), "rev-parse", f"{oid}^{{tree}}"],
               check=False).stdout.strip()
    return bool(want) and want == have


def verified_mechanical(repo: str, base: str, commits: list[dict]) -> set[str]:
    """The trailing commits that are provably the lander's own.

    Walks back from the head while a commit both LOOKS mechanical (its title)
    and IS (its content), and stops at the first that is not. Never includes
    the PR's first commit.
    """
    proven: set[str] = set()
    # Commits this very run created and pushed need no proof: the lander made
    # them, in a clone that may be temporary and gone from every search path.
    own = own_commits()
    for c in reversed(commits[1:]):
        title = c.get("messageHeadline") or ""
        if not MECHANICAL_COMMIT.match(title):
            break
        if (c.get("oid") or "").lower() in own:
            proven.add(c["oid"])
            continue
        parents =[p["oid"] for p in (c.get("parents") or {}).get("nodes", [])]
        if title.startswith("Merge "):
            good = merge_is_clean(repo, base, c["oid"], parents)
        else:
            good = len(parents) == 1 and release_diff_is_mechanical(
                commit_files(repo, c["oid"]))
        if not good:
            break
        proven.add(c["oid"])
    return proven


def head_facts(n: dict, commits: list[dict],
               head_checks: list[tuple[str, str]],
               mechanical: set[str] | None = None) -> dict:
    """What is known about the PR's CURRENT head, as opposed to the PR.

    pushed        when the head reached GitHub: its first check suite's
                  creation time (suites appear seconds after a push), else
                  the commit date.
    running       workflows GitHub has created a run for on the head that
                  have not finished. The run exists (queued) before any of
                  its jobs do, so this catches the gap right after a push
                  when the check list is still empty.
    expected      reviewer checks (reviewer_checks(), less advisory_checks()) that
                  ran on an earlier commit of this PR and so must report on
                  the head too. Only
                  reviewer checks: other apps' checks can be conditional on
                  the paths a commit touches (Dependabot's config check).
    reviewed      an automated review covers the head: a reviewer bot's
                  review OF THAT COMMIT with a body, or a reviewer check that
                  PASSED on it. Not evidence: a comment (it has no commit), a
                  body-less "review" (a thread reply), a skipped or neutral
                  reviewer check (the reviewer declined or paused).
    active        a reviewer has actually reviewed something on this PR (a
                  written review, or a reviewer check that passed on a
                  recent commit). Once one has, the head needs its review;
                  waiting it out is not an option. A reviewer that only ever
                  skipped the PR is not active.
    review_clock  when the wait for a review starts.

    The lander's own commits (release bump, clean merge of the base) carry no
    new code, so a review of the last commit before them still covers the
    head. `mechanical` is the set of commits PROVEN to be such by their
    content (verified_mechanical); a title alone proves nothing, and with no
    set given nothing is treated as mechanical.
    """
    mechanical = mechanical or set()
    # Read all four reviewer lists now, so a malformed one is an error on
    # every PR, not only on one whose data happens to reach it.
    reviewer_bots(), advisory_bots(), reviewer_checks(), advisory_checks()
    tail = [c["commit"] for c in (n.get("tail") or {}).get("nodes", [])]

    def buckets(commit: dict) -> list[tuple[str, str]]:
        nodes = (commit.get("statusCheckRollup") or {}) \
            .get("contexts", {}).get("nodes", [])
        return [check_bucket(x) for x in nodes]

    committed = _when(commits[-1]["committedDate"]) if commits \
        else _when(n.get("updatedAt"))
    suite_nodes = ((tail[-1] if tail else {}).get("checkSuites") or {}) \
        .get("nodes", [])
    suites = [_when(s["createdAt"]) for s in suite_nodes if s.get("createdAt")]
    if suites:
        pushed = max(committed, min(suites))
    else:
        # No suite on the head yet, so the push time is unknown. The commit
        # date is NOT it: a commit can be hours old when it is pushed. The
        # PR's last update is at or after the push, so it errs toward "just
        # pushed" and toward waiting, never the other way.
        pushed = max(committed, _when(n.get("updatedAt")))
    def unfinished(s: dict) -> bool:
        # A conclusion wins over a stale status, as in check_bucket.
        return not (s.get("status") == "COMPLETED" or s.get("conclusion"))

    # Only the NEWEST run of each workflow, per triggering event, speaks for
    # the head. A run can be left queued for good (seen 2026-11-11: runs
    # created during an Actions outage could not start or be cancelled), and
    # a later run of the same workflow for the same event on the same commit
    # replaces it. At equal times the unfinished one is kept.
    # "The same workflow" is its identity, not its display name: two workflow
    # files may share a `name:`, and a finished run of one must never stand in
    # for an unfinished run of the other.
    newest: dict[tuple[str, str], dict] = {}
    for s in suite_nodes:
        wf = s.get("workflowRun")
        if not wf:
            continue    # other apps leave a suite queued forever; ignore
        flow = wf.get("workflow") or {}
        name = flow.get("name") or "workflow"
        key = (str(flow.get("databaseId") or f"name:{name}"),
               wf.get("event") or "")
        rank = (s.get("createdAt") or "", unfinished(s))
        if key not in newest or rank > (newest[key].get("createdAt") or "",
                                        unfinished(newest[key])):
            newest[key] = s
    running: list[str] = []
    for s in newest.values():
        name = ((s["workflowRun"].get("workflow") or {}).get("name")
                or "workflow")
        if unfinished(s) and name not in running:
            running.append(name)

    # Walk back over the lander's own commits to the last one with real code.
    i = len(commits) - 1
    while i > 0 and commits[i].get("oid") in mechanical:
        i -= 1
    mechanical_head = bool(commits) and i < len(commits) - 1
    covered = {c.get("oid") for c in commits[i:]} if commits else set()

    def bot(x: dict) -> bool:
        return _bot_name((x.get("author") or {}).get("login") or "") \
            in reviewer_bots()

    reviews = n.get("reviews") or {}
    bot_reviews = [r for r in reviews.get("nodes", []) if bot(r)]
    # A review is one the bot WROTE: it has a body ("Actionable comments
    # posted: N", a summary). GitHub also files every reply in a review
    # thread as a "review" of the head with an empty body, so a bot answering
    # threads leaves a row of those on a commit it never reviewed.
    written = [r for r in bot_reviews if (r.get("body") or "").strip()]
    by_review = any((r.get("commit") or {}).get("oid") in covered
                    for r in written)
    # Only a reviewer check that PASSED is a review. A skipped or neutral
    # one is the reviewer saying it did not review this commit (CodeRabbit
    # reports "Review paused" that way): the opposite of evidence.
    by_check = any(is_reviewer_check(name) and b == "pass"
                   for name, b in head_checks) or any(
        is_reviewer_check(name) and b == "pass"
        for c in tail if c.get("oid") in covered for name, b in buckets(c))
    reviewed = by_review or by_check
    # The commit list can lag a fresh push. Then a review of the last listed
    # commit says nothing about the real head: wait for the list to catch up.
    if commits and commits[-1].get("oid") != (n.get("headRefOid") or ""):
        reviewed = False

    # "Active" means a reviewer has actually REVIEWED something on this PR: a
    # written review of any commit, or a reviewer check that passed on one.
    # A check that only ever skipped does not count: that is the reviewer
    # declining the whole PR (CodeRabbit on a bot's PR reports "Review
    # skipped: author ignored by configuration"), which is "no reviewer
    # here", not "the reviewer owes a review".
    # Advisory reviewers (advisory_bots() / advisory_checks()) never make a
    # PR "active": their silence on a new head is not a review owed.
    advisory = advisory_bots()

    def owed_bot(x: dict) -> bool:
        return _bot_name((x.get("author") or {}).get("login") or "") \
            not in advisory
    owed_written = [r for r in written if owed_bot(r)]
    passed_names = [name for c in tail for name, b in buckets(c)
                    if is_owed_check(name) and b == "pass"] + [
        name for name, b in head_checks if is_owed_check(name) and b == "pass"]
    passed = bool(passed_names)
    # Who is owed the review, for the re-trigger hint.
    reviewers = list(dict.fromkeys(
        [_bot_name((r.get("author") or {}).get("login") or "")
         for r in owed_written] + passed_names))
    active = bool(owed_written or passed
                  # More reviews than were read: assume one was a reviewer's.
                  or reviews.get("totalCount", 0) > len(reviews.get("nodes", [])))
    # An advisory review of the head (GrepTile) is evidence only where no
    # owed reviewer has acted. Once one has, ITS review of the head is owed,
    # and an advisory one never stands in for it.
    if active and reviewed:
        reviewed = any((r.get("commit") or {}).get("oid") in covered
                       for r in owed_written) or any(
            is_owed_check(name) and b == "pass" for name, b in head_checks) or any(
            is_owed_check(name) and b == "pass"
            for c in tail if c.get("oid") in covered for name, b in buckets(c))

    # Has a reviewer that is OWED a review (not an advisory one) reviewed the
    # head? `reviewed` above can be an advisory reviewer standing in where no
    # owed one has acted; a rate-limited owed reviewer is not "has not acted".
    # WHICH owed reviewers: one reviewer's review never answers for another
    # that was rate limited on the same head.
    head_bots = [
        _bot_name((r.get("author") or {}).get("login") or "")
        for r in owed_written if (r.get("commit") or {}).get("oid") in covered]
    head_passed = [
        name for name, b in head_checks if is_owed_check(name) and b == "pass"] + [
        name for c in tail if c.get("oid") in covered
        for name, b in buckets(c) if is_owed_check(name) and b == "pass"]
    if commits and commits[-1].get("oid") != (n.get("headRefOid") or ""):
        head_bots, head_passed = [], []

    expected: list[str] = []
    if not (mechanical_head and reviewed):
        for c in tail[:-1]:
            for name, _ in buckets(c):
                if is_owed_check(name) and name not in expected:
                    expected.append(name)

    return {"pushed": pushed, "expected": expected, "reviewed": reviewed,
            "head_bots": list(dict.fromkeys(head_bots)),
            "head_passed": list(dict.fromkeys(head_passed)),
            "running": running, "active": active, "reviewers": reviewers,
            "review_clock": _when(commits[i]["committedDate"])
            if mechanical_head else pushed,
            "code_oid": (commits[i].get("oid") or "") if commits else "",
            "mech_oids": [c.get("oid") or "" for c in commits[i + 1:]]}


def pr_from_node(repo: str, repo_node: dict,
                 mechanical: set[str] | None = None) -> PR:
    n = repo_node["pullRequest"]
    if n is None:
        raise ToolError(f"{repo}: pull request not found")
    author = n.get("author") or {}
    commits = [c["commit"] for c in (n.get("commits") or {}).get("nodes", [])]
    rollup = (n.get("statusCheckRollup") or {}).get("contexts", {}).get("nodes", [])
    threads = []
    for t in (n.get("reviewThreads") or {}).get("nodes", []):
        if t.get("isResolved"):
            continue
        first = (t.get("comments", {}).get("nodes") or [{}])[0]
        threads.append({
            "id": t["id"], "path": t.get("path"), "line": t.get("line"),
            "outdated": bool(t.get("isOutdated")),
            "author": (first.get("author") or {}).get("login", ""),
            "body": (first.get("body") or "").strip(),
            "url": first.get("url", ""),
        })
    head = head_facts(n, commits, [check_bucket(c) for c in rollup], mechanical)
    # One page of each list is read. A PR too big for a page must not pass a
    # gate on the part that was read: say so and let classify refuse it.
    unverifiable = []
    seen_threads = (n.get("reviewThreads") or {})
    if seen_threads.get("totalCount", 0) > len(seen_threads.get("nodes", [])):
        unverifiable.append(f"{seen_threads['totalCount']} review threads; only "
                            "the first 100 were read, so not all are known resolved")
    seen_checks = (n.get("statusCheckRollup") or {}).get("contexts", {})
    if seen_checks.get("totalCount", 0) > len(rollup):
        unverifiable.append(f"{seen_checks['totalCount']} checks; only the "
                            "first 100 were read")
    # An unfinished workflow run past the page that was read is invisible to
    # the "has every run finished" gate, so more than one page is a refusal.
    tail_nodes = (n.get("tail") or {}).get("nodes", [])
    head_suites = ((tail_nodes[-1].get("commit") or {}).get("checkSuites") or {}) \
        if tail_nodes else {}
    if head_suites.get("totalCount", 0) > len(head_suites.get("nodes", [])):
        unverifiable.append(f"{head_suites['totalCount']} check suites on the "
                            "head; only the first 100 were read, so not every "
                            "workflow run is known finished")
    commits_current = bool(commits) and \
        commits[-1].get("oid") == (n.get("headRefOid") or "")
    # A reviewer skips a draft and starts when it is marked ready, so the wait
    # for a review starts then, not when the head was pushed: a draft whose
    # head is hours old must not be past the no-reviewer grace the moment it
    # is marked ready, before the reviewer's first check exists.
    readied = [_when(e.get("createdAt")) for e in
               (n.get("readied") or {}).get("nodes", []) if e.get("createdAt")]
    review_clock = max([head["review_clock"]] + readied)
    methods =[m for m, ok in (("squash", repo_node.get("squashMergeAllowed")),
                               ("merge", repo_node.get("mergeCommitAllowed")),
                               ("rebase", repo_node.get("rebaseMergeAllowed")))
               if ok]
    return PR(
        repo=repo, number=n["number"], title=n.get("title") or "",
        body=n.get("body") or "", state=n.get("state") or "OPEN",
        draft=bool(n.get("isDraft")), url=n.get("url") or "",
        author=author.get("login") or "",
        author_is_bot=author.get("__typename") == "Bot",
        cross_repo=bool(n.get("isCrossRepository")),
        base=n.get("baseRefName") or "main", head=n.get("headRefName") or "",
        head_oid=n.get("headRefOid") or "",
        # The commit list can lag a fresh push; then nothing in it speaks for
        # the head, so an approval has to name the head itself.
        code_oid=(head.get("code_oid") or "") if commits_current else "",
        mech_oids=list(head.get("mech_oids") or []) if commits_current else [],
        commits_lagging=bool(n.get("headRefOid")) and not commits_current,
        mergeable=n.get("mergeable") or "UNKNOWN",
        merge_state=n.get("mergeStateStatus") or "UNKNOWN",
        created=_when(n.get("createdAt")), updated=_when(n.get("updatedAt")),
        head_committed=_when(commits[-1]["committedDate"]) if commits
        else _when(n.get("updatedAt")),
        files=[f["path"] for f in (n.get("files") or {}).get("nodes", [])],
        files_total=(n.get("files") or {}).get("totalCount", 0),
        subjects=[c["messageHeadline"] for c in commits],
        commit_oids=[c.get("oid") or "" for c in commits],
        checks=[check_bucket(c) for c in rollup],
        threads=threads,
        head_pushed=head["pushed"], review_clock=review_clock,
        reviewed_head=head["reviewed"], reviewer_active=head["active"],
        active_reviewers=list(head.get("reviewers") or []),
        expected_checks=head["expected"],
        # Rate limited AND still owed: once THAT reviewer's own review covers
        # the head, a stale "rate limited" title means nothing. Another
        # reviewer's review of the head does not clear it.
        # A check is answered by the SAME check passing (exact name), or by
        # a written review from the bot behind it; a different check that
        # merely shares a vendor word is not it.
        limited_reviewers=[c for c in limited_checks(rollup)
                           if c.lower() not in
                           {p.lower() for p in head["head_passed"]}
                           and not any(same_reviewer(c, b)
                                       for b in head["head_bots"])],
        running_workflows=head["running"], unverifiable=unverifiable,
        merge_commit=(n.get("mergeCommit") or {}).get("oid"),
        methods=methods or ["merge"],
        default_branch=(repo_node.get("defaultBranchRef") or {}).get("name") or "",
    )


def all_files(repo: str, number: int) -> list[str]:
    """Every changed path, for a PR with more than one GraphQL page of them.

    The path gates (SENSITIVE, SHIPS_NOTHING) must see the whole list: a
    licensing file at position 101 is still a licensing file. REST serves up
    to 3000; past that `files_total` still exceeds the list and the gates
    fail closed.
    """
    out = gh("api", "--paginate", f"repos/{repo}/pulls/{number}/files?per_page=100",
             "--jq", ".[].filename", check=False)
    return [line for line in out.splitlines() if line]


def _parse(repo: str, repo_node: dict) -> PR:
    """pr_from_node, after proving which trailing commits are the lander's own
    (only asked when the head's title claims to be one; it costs API calls)."""
    n = repo_node.get("pullRequest") or {}
    commits = [c["commit"] for c in (n.get("commits") or {}).get("nodes", [])]
    proven: set[str] = set()
    # MERGED too: a land resumed after its merge (tag refused, process
    # killed) must still see the approved commit behind the lander's own.
    if n.get("state") in ("OPEN", "MERGED") and commits and MECHANICAL_COMMIT.match(
            commits[-1].get("messageHeadline") or ""):
        proven = verified_mechanical(repo, n.get("baseRefName") or "main",
                                     commits)
    return pr_from_node(repo, repo_node, proven)


def fetch_pr(repo: str, number: int) -> PR:
    owner, name = repo.split("/", 1)
    data = gql(PR_QUERY, owner=owner, name=name, number=number)
    pr = _parse(repo, data["repository"])
    if pr.state == "OPEN" and pr.mergeable == "UNKNOWN":
        time.sleep(2)   # GitHub computes mergeability lazily; ask once more
        data = gql(PR_QUERY, owner=owner, name=name, number=number)
        pr = _parse(repo, data["repository"])
    if pr.state == "OPEN" and pr.files_total > len(pr.files):
        pr.files = all_files(repo, number) or pr.files
    src = autofix_source(pr)
    if pr.state == "OPEN" and src:
        pr.autofix_source_state = gh(
            "pr", "view", str(src), "-R", repo, "--json", "state",
            "--jq", ".state", check=False).strip() or None
    return pr


# --------------------------------------------------------------------------
# classification (pure: no network, no clock of its own)
# --------------------------------------------------------------------------

AUTOFIX_HEAD = re.compile(r"^autofix/pr-(\d+)$")


def autofix_source(pr: PR) -> int | None:
    m = AUTOFIX_HEAD.match(pr.head)
    return int(m.group(1)) if m else None


def is_autofix(pr: PR) -> bool:
    return autofix_source(pr) is not None or pr.title.startswith("[autofix]")


def _matches(path: str, patterns: list[str]) -> bool:
    return any(fnmatchcase(path, p) for p in patterns)


def ships_nothing(pr: PR) -> bool:
    """True only when every changed path is provably outside the product."""
    if not pr.files or pr.files_total > len(pr.files):
        return False
    return all(_matches(p, SHIPS_NOTHING) for p in pr.files)


def is_sensitive(pr: PR) -> bool:
    if pr.files_total > len(pr.files):
        return True     # some paths were never seen: assume the worst
    return any(_matches(p.lower(), SENSITIVE) for p in pr.files
               if not _matches(p, SHIPS_NOTHING)
               and not _matches(p.lower(), PROSE))


def review_heads(pr: PR) -> list[str]:
    """The commits a review record may name to cover the head: the last
    commit with code, every proven lander commit after it (they add no code;
    see head_facts), and the head itself."""
    return list(dict.fromkeys(
        o for o in (pr.code_oid, *pr.mech_oids, pr.head_oid) if o))


def commits_behind(pr: PR, named: list[str]) -> tuple[int, str] | None:
    """(how many of the PR's commits came after the newest one `named`, up to
    the last commit with code; that commit), or None when none is in the PR."""
    oids = [o.lower() for o in pr.commit_oids]
    hits = [i for i, o in enumerate(oids) for t in named if o.startswith(t)]
    if not hits:
        return None
    code = pr.code_oid.lower() if pr.code_oid else (oids[-1] if oids else "")
    last = oids.index(code) if code in oids else len(oids) - 1
    return max(0, last - max(hits)), oids[max(hits)]


def council_note(pr: PR) -> str:
    """One line on what the council's records in the PR body cover, or ''
    when it has none. Information only: never a gate (see COUNCIL_LINE)."""
    records = council_records(pr.body)
    if not records:
        return ""
    heads = review_heads(pr)
    members: dict[str, list[CouncilRecord]] = {}
    for r in records:
        members.setdefault(r.member.lower(), []).append(r)
    on_head, rest = [], []
    for recs in members.values():
        if any(not r.owed and names_any(r.text, heads) for r in recs):
            on_head.append(_plain(recs[0].member, 40))
        else:
            reviewed = [r for r in recs if not r.owed]
            rest.append((reviewed or recs)[-1])
    parts = [f"{', '.join(on_head)} reviewed this head"] if on_head else []
    stale = False
    for r in rest:
        name = _plain(r.member, 40)    # the body's text, shortened to print
        if r.owed:
            parts.append(f"{name} {_plain(r.text, 120) or 'did not review'}")
        elif not r.commits:
            parts.append(f"{name} names no commit")
        else:
            found = commits_behind(pr, r.commits)
            stale = True
            if found is None:
                parts.append(f"{name} reviewed {r.commits[-1][:9]}, "
                             "not a commit of this PR")
            else:
                behind, oid = found
                parts.append(f"{name} reviewed {oid[:9]}, {behind} "
                             f"commit{'s' if behind != 1 else ''} before "
                             "this head")
    note = "council: " + "; ".join(parts)
    if stale:
        note += (" (re-run the council unless the commits since only fix "
                 "review findings)")
    return note


@dataclass
class Verdict:
    state: str
    reasons: list[str] = field(default_factory=list)
    stale: bool = False
    notes: list[str] = field(default_factory=list)   # information, not gates

    @property
    def label(self) -> str:
        return f"STALE({self.state})" if self.stale else self.state


NEXT_STEP = {
    "READY": "land it",
    "WAITING": "nothing yet; checks or review are still running",
    "THREADS": "fix or answer each thread, resolve it, then land",
    "FAILING": "fix the failing check, push, then land",
    "CONFLICT": "merge the base branch in, resolve, push, then land",
    "BLOCKED": "a branch rule blocks the merge; read `gh pr merge` output",
    "REVIEW": "run the adversarial review on this head, add a line naming "
              f"it to the PR body (`{EVIDENCE_FORMAT}`), land",
    "SUPERSEDED": "close it (sweep --apply does)",
    "AUTOFIX": "fold the fix into its source PR, or close it",
    "DRAFT": "finish it or close it",
    "STACKED": "land the PR it is based on first; GitHub then retargets this "
               "one to the default branch and it can land",
    "EXTERNAL": "someone else opened it: explain it to the owner (what it "
                "changes, who opened it, checks, review, a recommendation); "
                "land only after they approve, with --approved-head <sha>",
    "ELSEWHERE": "your PR in someone else's repo: its owner merges",
}
STALE_STEP = "no movement: the owner decides, close or revive"


def classify(pr: PR, now: datetime, trusted: set[str],
             owners: list[str] | None = None,
             accept_missing: bool = False,
             ignore_conflict: bool = False) -> Verdict:
    if pr.state != "OPEN":
        return Verdict(pr.state)
    idle_days = (now - pr.updated).days

    def verdict(state: str, *reasons: str) -> Verdict:
        # A READY PR nobody has touched for weeks was parked on purpose or
        # forgotten; either way a person decides. `land` still takes it when
        # asked by name; `sweep` does not.
        stale = state not in ("WAITING", "SUPERSEDED", "EXTERNAL", "ELSEWHERE") \
            and idle_days >= STALE_DAYS
        # The council note quotes the PR body, so it is shown only for a PR
        # the owner lands: anyone can edit an outsider's PR body.
        notes = [] if state in ("EXTERNAL", "ELSEWHERE") else [
            n for n in (council_note(pr),) if n]
        return Verdict(state, list(reasons), stale, notes)

    # A bot's autofix draft never lands (it is folded into its source or
    # closed), so the author gate does not hide it from that cleanup.
    bot_autofix = pr.author_is_bot and not pr.cross_repo and is_autofix(pr)
    if not author_trusted(pr, trusted) and not bot_autofix:
        return verdict("EXTERNAL", f"author {pr.author or 'unknown'}"
                       + (" (bot)" if pr.author_is_bot else ""))
    # No explicit list means "whatever this run is configured for", so the
    # PR_TOOL_OWNERS override reaches every caller, not just the survey query.
    home = {o.lower() for o in (owners if owners is not None else _owners(None))}
    if pr.repo.split("/", 1)[0].lower() not in home:
        return verdict("ELSEWHERE", "someone else's repository")
    if is_autofix(pr):
        src = autofix_source(pr)
        if pr.autofix_source_state in ("MERGED", "CLOSED"):
            return verdict("SUPERSEDED",
                           f"source #{src} is {pr.autofix_source_state.lower()}")
        return verdict("AUTOFIX", f"source #{src} still open" if src
                       else "autofix PR with no source in its branch name")
    if pr.draft:
        return verdict("DRAFT")
    if pr.commits_lagging:
        # Every head fact (push time, checks, workflows, reviews, even what
        # could not be verified) was read from an older commit: nothing
        # about the real head is known yet.
        return verdict("WAITING", "GitHub's commit list has not caught up "
                       "with the head yet")
    if pr.unverifiable:
        return verdict("BLOCKED", *(f"cannot verify: {u}" for u in pr.unverifiable))
    if pr.default_branch and pr.base != pr.default_branch:
        # Landing means reaching the default branch. Merging this one would
        # only fold it into another PR's branch, behind that PR's back, and
        # version or tag nothing real. It waits for the PR underneath it.
        return verdict("STACKED", f"based on {pr.base}, not {pr.default_branch}")
    if pr.mergeable == "CONFLICTING" and not ignore_conflict:
        return verdict("CONFLICT", f"conflicts with {pr.base}")
    failing = [n for n, b in pr.checks if b == "fail"]
    if failing:
        return verdict("FAILING", *failing)
    # From here on a missing signal must never read as a good one. Right after
    # a push the head's check list is empty or partial, and "nothing failed,
    # nothing pending" is true of an empty list.
    since_push = (now - pr.head_pushed).total_seconds() / 60
    if since_push < SETTLE_MIN:
        return verdict("WAITING", f"head pushed {max(0, int(since_push * 60))}s "
                       "ago; checks and review may not have registered yet")
    pending = [n for n, b in pr.checks if b == "pending"]
    if pending:
        if since_push >= STALLED_CHECK_MIN:
            return verdict("FAILING", *(f"{n} still running "
                                        f"{int(since_push // 60)} h after the "
                                        "push: stuck, re-run it" for n in pending))
        return verdict("WAITING", *(f"{n} running" for n in pending))
    have = {n for n, _ in pr.checks}
    missing = [n for n in pr.expected_checks if n not in have]
    # A workflow run that exists and has not finished always blocks. No flag
    # skips it: these are the scans, and a run that will not start is fixed
    # by re-running it, not by merging without it.
    if pr.running_workflows:
        late = since_push >= MISSING_CHECK_MIN
        return verdict("FAILING" if late else "WAITING",
                       *(f"workflow {w} "
                         f"{'never finished' if late else 'has not finished'} "
                         "on this head" for w in pr.running_workflows))
    if missing and not accept_missing:
        if since_push < MISSING_CHECK_MIN:
            return verdict("WAITING", *(f"{n} has not started on this head"
                                        for n in missing))
        return verdict("FAILING", *(f"{n} ran on an earlier commit but never "
                                    f"started on this head: {retrigger_hint([n])}"
                                    for n in missing))
    if pr.threads:
        return verdict("THREADS", f"{len(pr.threads)} unresolved review "
                       f"thread{'s' if len(pr.threads) != 1 else ''}")
    if pr.mergeable == "UNKNOWN":
        return verdict("WAITING", "GitHub is still computing mergeability")
    if pr.merge_state == "BLOCKED":
        return verdict("BLOCKED", "mergeStateStatus BLOCKED")
    if is_sensitive(pr):
        heads = review_heads(pr)
        found, named = adversarial_review(pr.body, heads)
        what = (f"{pr.files_total - len(pr.files)} changed files could not be "
                "read, so they count as sensitive"
                if pr.files_total > len(pr.files)
                else "auth/billing/migration paths")
        head = (heads[0] if heads else "")[:9]
        if found == "absent":
            return verdict("REVIEW", f"{what}, and the PR body has no "
                           f"`{EVIDENCE_FORMAT}` line")
        if found == "unbound":
            return verdict("REVIEW", f"{what}, and the `Adversarial review:` "
                           f"line names no commit: add the head it reviewed "
                           f"({head}) if it did, else review this head")
        if found == "earlier":
            return verdict("REVIEW", f"{what}, and the `Adversarial review:` "
                           f"line names {', '.join(n[:9] for n in named)}, not "
                           f"this head ({head}): review the commits since")
    since_review = (now - pr.review_clock).total_seconds() / 60
    if pr.limited_reviewers:
        # The reviewer was over its allowance when this head arrived. That is
        # not "this repo has no reviewer" (the grace below) and not a reviewer
        # that is gone (--accept-missing-review): the review is owed, and it
        # is available again within the hour. Never READY by waiting alone,
        # and an advisory reviewer's review of the head does not stand in.
        names = ", ".join(pr.limited_reviewers)
        return verdict("WAITING" if since_review < MISSING_CHECK_MIN else "FAILING",
                       f"{names} was rate limited or paused on this head and "
                       f"has not reviewed it: {limited_hint(pr.limited_reviewers)} "
                       "(--accept-missing-review does not cover a rate limit "
                       "or a paused review)")
    if not pr.reviewed_head:
        # Bot authors (Dependabot) skip only the wait for a reviewer that has
        # never shown up; one that HAS acted on the PR is owed for them too.
        if pr.reviewer_active and not accept_missing:
            # A reviewer works on this PR, so its silence on the head is not
            # "this repo has no reviewer": it never becomes READY by waiting.
            if since_review < MISSING_CHECK_MIN:
                return verdict("WAITING", "no automated review of this head "
                               "yet (a reviewer acted on this PR earlier)")
            return verdict("FAILING", "a reviewer acted on this PR earlier but "
                           "has not reviewed this head: "
                           + retrigger_hint(pr.active_reviewers))
        if not pr.reviewer_active and not pr.author_is_bot \
                and since_review < REVIEW_GRACE_MIN:
            return verdict("WAITING", "no automated review of this head yet")
    return verdict("READY")


# --------------------------------------------------------------------------
# release plan: what the PR says about its own version bump
# --------------------------------------------------------------------------

RELEASE_LINE = re.compile(
    r"^[ \t>*-]*\**Release\**[ \t]*:[ \t]*\**[ \t]*`?"
    r"(major|minor|patch|none)\b", re.I | re.M)
NOTES_HEADING = re.compile(r"^(#{2,4})[ \t]*Release notes[ \t]*$", re.I | re.M)
# the section also ends at a heading of its own level or higher (built per PR,
# so `### Added` inside `## Release notes` stays part of the notes)
NOTES_END = r"<!--|---[ \t]*$|\U0001F916"
BREAKING = re.compile(r"^\w+(\([^)]*\))?!:|BREAKING[ -]CHANGE", re.M)
FEAT = re.compile(r"^feat(\(|!|:)")


@dataclass
class ReleasePlan:
    level: str           # major | minor | patch | none
    notes: str | None    # curated changelog body, when the PR supplies one
    source: str          # where the level came from, for the printed plan


def release_notes(body: str) -> str | None:
    # Normalize first: on a CRLF body `[ \t]*$` cannot step over the "\r", so
    # the heading itself would never match.
    body = body.replace("\r\n", "\n")
    m = NOTES_HEADING.search(body)
    if not m:
        return None
    rest = body[m.end():]
    depth = len(m.group(1))
    end = re.search(rf"^(?:#{{1,{depth}}}[ \t]|{NOTES_END})", rest, re.M)
    text = rest[:end.start()] if end else rest
    lines = [ln.rstrip() for ln in text.split("\n")
             if not RELEASE_LINE.match(ln)]
    return "\n".join(lines).strip() or None


def release_plan(pr: PR, override: str | None = None,
                 no_bump: bool = False) -> ReleasePlan:
    notes = release_notes(pr.body)
    if no_bump:
        return ReleasePlan("none", None, "--no-bump")
    if override:
        return ReleasePlan(override, notes, "--level")
    m = RELEASE_LINE.search(pr.body)
    if m:
        return ReleasePlan(m.group(1).lower(), notes, "PR body `Release:` line")
    if pr.author_is_bot:
        return ReleasePlan("none", None, "bot PR: lands without a bump")
    if ships_nothing(pr):
        return ReleasePlan("none", None, "every changed path ships nothing")
    blob = "\n".join(pr.subjects)
    if BREAKING.search(blob):
        return ReleasePlan("major", notes, "commit subjects (breaking)")
    if any(FEAT.match(s) for s in pr.subjects):
        return ReleasePlan("minor", notes, "commit subjects (feat)")
    return ReleasePlan("patch", notes, "commit subjects")


TITLE_VERSION = re.compile(r"\s*\(v?\d+\.\d+\.\d+\)|\s+[\u2014-]\s+v\d+\.\d+\.\d+\s*$")


def squash_subject(title: str, number: int, version: str | None) -> str:
    """`title (vX.Y.Z) (#N)`: the version comes from the landing, not the title."""
    clean = TITLE_VERSION.sub("", title).strip()
    return f"{clean} (v{version}) (#{number})" if version else f"{clean} (#{number})"


# --------------------------------------------------------------------------
# git mechanics for the bump (operate on a working tree; no network but push)
# --------------------------------------------------------------------------

ANY_H2 = re.compile(r"^##\s", re.M)


def strip_sections(text: str, known: set[str], heading_re: re.Pattern[str]
                   ) -> tuple[str, list[str]]:
    """Remove changelog sections whose version is not in `known`.

    Returns the new text and the bodies removed, oldest heading last, so a
    hand-written section survives as the notes for the re-cut release.
    """
    out, removed = text, []
    for m in reversed(list(heading_re.finditer(text))):
        if m.group("v") in known:
            continue
        nxt = ANY_H2.search(text, m.end())
        end = nxt.start() if nxt else len(text)
        tail = text[m.end():end]
        body = tail.split("\n", 1)[1] if "\n" in tail else ""
        if body.strip():
            removed.insert(0, body.strip())
        out = out[:m.start()] + out[end:]
    return out, removed


def _show(wt: Path, rev: str, rel: Path) -> str | None:
    proc = run(["git", "-C", str(wt), "show", f"{rev}:{rel.as_posix()}"],
               check=False)
    return proc.stdout if proc.returncode == 0 else None


def version_at(vt, wt: Path, rev: str, loc) -> str | None:
    text = _show(wt, rev, loc.path)
    return vt._extract(text, loc.kind) if text else None


def remote_tag_exists(repo: str, tag: str) -> bool:
    proc = run(["gh", "api", f"repos/{repo}/git/ref/tags/{tag}"],
               cwd=tempfile.gettempdir(), check=False)
    return proc.returncode == 0


def bump_state(vt, wt: Path, base_ref: str, tag_taken) -> tuple[str, str | None]:
    """How the branch stands against the base: (state, branch version).

    noversion  the repo has no version location: land without a bump
    absent     the branch carries no bump: cut one
    current    the branch's bump is still the next version: merge as it is
    stale      the base moved past it, or its tag is taken: drop and re-cut
    """
    canonical, _, _ = vt.detect(wt)
    if canonical is None or vt.parse_version(canonical.value or "") is None:
        return "noversion", None
    head_v = canonical.value
    mb = git(wt, "merge-base", "HEAD", base_ref).strip()
    mb_v = version_at(vt, wt, mb, canonical)
    if mb_v is None or head_v == mb_v:
        return "absent", head_v
    base_v = version_at(vt, wt, base_ref, canonical) or "0.0.0"
    if vt.parse_version(head_v) > (vt.parse_version(base_v) or (0, 0, 0)) \
            and not tag_taken(f"v{head_v}"):
        return "current", head_v
    return "stale", head_v


def drop_stale_bump(vt, wt: Path, base_ref: str) -> str | None:
    """Undo a bump cut before landing, surgically, and return its notes.

    Version fields go back to their merge-base values and the changelog
    sections the branch added come out. Nothing else in those files moves,
    so dependency edits sharing package.json with the version are untouched.
    """
    canonical, mirrors, _ = vt.detect(wt)
    if canonical is None:
        return None
    mb = git(wt, "merge-base", "HEAD", base_ref).strip()
    mb_v = version_at(vt, wt, mb, canonical)
    if mb_v is None or mb_v == canonical.value:
        return None
    for loc in [canonical, *mirrors]:
        old = version_at(vt, wt, mb, loc)
        if old and old != loc.value:
            vt.write_version(wt, loc, old)
    removed: list[str] = []
    rel = vt.changelog_path(wt)
    mb_changelog = _show(wt, mb, rel)
    if mb_changelog is not None and (wt / rel).exists():
        known = {m.group("v") for m in vt.CHANGELOG_HEADING.finditer(mb_changelog)}
        with open(wt / rel, encoding="utf-8", newline="") as fh:
            text = fh.read()
        updated, removed = strip_sections(text, known, vt.CHANGELOG_HEADING)
        if updated != text:
            with open(wt / rel, "w", encoding="utf-8", newline="") as fh:
                fh.write(updated)
    git(wt, "add", "-A")
    if run(["git", "-C", str(wt), "diff", "--cached", "--quiet"],
           check=False).returncode != 0:
        git(wt, "commit", "-m",
            "chore(release): drop pre-landing bump (re-cut at landing)")
    return "\n\n".join(removed).strip() or None


def prepare_branch(vt, vt_path: Path, wt: Path, base_ref: str, level: str,
                   notes: str | None, tag_taken, scratch: Path) -> str:
    """Bring the branch to 'base + one fresh bump commit'. Returns the version."""
    carried = drop_stale_bump(vt, wt, base_ref)
    if int(git(wt, "rev-list", "--count", f"HEAD..{base_ref}").strip() or 0):
        merge = run(["git", "-C", str(wt), "merge", "--no-edit", base_ref],
                    check=False)
        if merge.returncode != 0:
            conflicted = git(wt, "diff", "--name-only", "--diff-filter=U",
                             check=False).split()
            run(["git", "-C", str(wt), "merge", "--abort"], check=False)
            raise ToolError("merging the base branch conflicts in: "
                            + (", ".join(conflicted) or "unknown paths"))
    canonical, _, _ = vt.detect(wt)
    current = vt.parse_version((canonical.value if canonical else "") or "")
    if current is None:
        raise ToolError("no parseable version after merging the base branch")
    target = vt.fmt_version(vt.bump(current, level))
    tag = f"v{target}"
    if tag_taken(tag):
        raise ToolError(f"tag {tag} already exists on the remote but the base "
                        f"branch is still at {canonical.value}; run "
                        "version_tool.py check on the base branch")
    if tag in git(wt, "tag", "--list", tag).split():
        # a local-only draft from an earlier cut: move it aside, never delete
        sha = git(wt, "rev-parse", "--short", f"{tag}^{{commit}}").strip()
        git(wt, "tag", f"{tag}-draft-{sha}", f"{tag}^{{commit}}", check=False)
        git(wt, "tag", "-d", tag)
    cmd = [sys.executable, str(vt_path), "--repo", str(wt),
           "release", level, "--apply", "--no-tag"]
    body = notes or carried
    if body:
        notes_file = scratch / "release-notes.md"
        notes_file.write_text(body.rstrip() + "\n", encoding="utf-8")
        cmd += ["--notes", str(notes_file)]
    out = run(cmd, check=False)
    if out.returncode != 0:
        raise ToolError("version tool refused the release:\n"
                        + (out.stdout + out.stderr).strip())
    canonical, _, _ = vt.detect(wt)
    if canonical is None or canonical.value != target:
        raise ToolError(f"expected version {target} after the release, found "
                        f"{canonical.value if canonical else 'none'}")
    return target


# --------------------------------------------------------------------------
# workspace: a detached worktree off a local clone, or a throwaway clone
# --------------------------------------------------------------------------

def find_clone(repo: str, hint: str | None = None) -> Path | None:
    name = repo.split("/", 1)[1]
    here = Path.cwd()
    roots = [r for r in os.environ.get("PR_TOOL_CODE_ROOT", "").split(os.pathsep)
             if r] + _names(config().get("code_roots")) + list(CODE_ROOTS) \
        + [str(here), str(here.parent)]
    # The current directory may itself be the clone. Every candidate is still
    # checked below: only a clone whose origin is this repository is used.
    candidates = ([Path(hint)] if hint else []) + [here]
    for root in roots:
        base = Path(root).expanduser()
        candidates += [base / name, base / "Web" / name]
    want = repo.lower()
    for cand in candidates:
        if not (cand / ".git").exists():
            continue
        url = run(["git", "-C", str(cand), "remote", "get-url", "origin"],
                  check=False).stdout.strip().lower()
        url = url[:-4] if url.endswith(".git") else url
        if url.endswith("/" + want) or url.endswith(":" + want):
            return cand
    if hint:
        raise ToolError(f"--clone {hint} is not a clone of {repo}")
    return None


class Workspace:
    def __init__(self, pr: PR, hint: str | None = None):
        self.clone = find_clone(pr.repo, hint)
        self.tmp = Path(tempfile.mkdtemp(prefix="land-pr-"))
        self.wt = self.tmp / "wt"
        try:
            if self.clone is None:
                self.clone = self.tmp / "clone"
                gh("repo", "clone", pr.repo, str(self.clone))
            git(self.clone, "fetch", "origin",
                f"+refs/heads/{pr.head}:refs/remotes/origin/{pr.head}",
                f"+refs/heads/{pr.base}:refs/remotes/origin/{pr.base}")
            git(self.clone, "worktree", "add", "--detach", str(self.wt),
                f"origin/{pr.head}")
            if git(self.wt, "rev-parse", "HEAD").strip() != pr.head_oid:
                raise ToolError("the branch moved while landing started; "
                                "run again")
        except ToolError:
            self.close()
            raise

    def close(self) -> None:
        run(["git", "-C", str(self.clone), "worktree", "remove", "--force",
             str(self.wt)], check=False)
        shutil.rmtree(self.tmp, ignore_errors=True)
        run(["git", "-C", str(self.clone), "worktree", "prune"], check=False)


class Lock:
    """One landing per repo per machine; the remote check covers the rest."""

    def __init__(self, repo: str):
        root = Path.home() / ".claude" / "state" / "land-pr"
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / (repo.replace("/", "__") + ".lock")

    def __enter__(self) -> "Lock":
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {datetime.now(timezone.utc)}".encode())
                os.close(fd)
                return self
            except FileExistsError:
                if time.time() - self.path.stat().st_mtime > 45 * 60:
                    self.path.unlink(missing_ok=True)   # abandoned
                    continue
                raise ToolError(f"another landing holds {self.path}; "
                                "wait for it or delete the file if it died")
        raise ToolError(f"could not take {self.path}")

    def __exit__(self, *_: object) -> None:
        self.path.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# GitHub actions
# --------------------------------------------------------------------------

def signed_in() -> str:
    """The login `gh` is signed in as ('' when it is not), asked once."""
    if "me" not in _CACHE:
        _CACHE["me"] = gh("api", "user", "--jq", ".login", check=False).strip()
    return str(_CACHE["me"])


def trusted_authors() -> set[str]:
    """Human accounts whose PRs are the owner's own: the signed-in account
    plus `trusted_authors` in the config file (the owner's agent accounts)."""
    me = signed_in().lower()
    extra = {a.lower() for a in (_name_list("trusted_authors") or [])}
    return ({me} if me else set()) | extra


def _bot_name(login: str) -> str:
    login = login.strip().lower()
    login = login[4:] if login.startswith("app/") else login
    return login[:-5] if login.endswith("[bot]") else login


def trusted_bots() -> set[str]:
    """Bot accounts whose PRs are the owner's own (see TRUSTED_BOTS)."""
    names = _name_list("trusted_bots")
    chosen = list(TRUSTED_BOTS) if names is None else names
    return {_bot_name(b) for b in chosen}


def author_key(pr: PR) -> str:
    """How an author appears in a trusted set: bots as `bot:<name>`, so a
    person who happens to share a bot's name is never taken for it."""
    return f"bot:{_bot_name(pr.author)}" if pr.author_is_bot \
        else pr.author.lower()


def author_trusted(pr: PR, trusted: set[str]) -> bool:
    """Did the owner, or automation acting for them, open this PR?"""
    if not pr.author:
        return False
    if pr.author_is_bot and _bot_name(pr.author) in trusted_bots():
        return True
    return author_key(pr) in trusted


OWN_COMMITS_PATH = "~/.claude/land-pr-own-commits.json"
OWN_COMMITS_KEEP = 2000


def _own_path() -> Path:
    return Path(os.environ.get("PR_TOOL_OWN_COMMITS")
                or OWN_COMMITS_PATH).expanduser()


def own_commits() -> set[str]:
    """Commits this machine's lander created and pushed: this run's, plus
    the ones recorded by earlier runs (a land resumed after a failure)."""
    seen = {str(x).lower() for x in _CACHE.get("own_commits", set())}  # type: ignore[union-attr]
    try:
        data = json.loads(_own_path().read_text(encoding="utf-8"))
        if isinstance(data, list):
            seen |= {x.lower() for x in data if isinstance(x, str)}
    except (OSError, ValueError):
        pass
    return seen


def record_own_commits(oids: list[str]) -> None:
    """Remember commits the lander pushed, so an approval survives them.

    The record is shared by every landing on this machine, in any repo, so
    the read-merge-write runs under its own lock and lands by an atomic
    replace. A failure here only costs a later re-approval (fail closed)."""
    _CACHE.setdefault("own_commits", set()).update(oids)  # type: ignore[union-attr]
    path = _own_path()
    lock = path.with_name(path.name + ".lock")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + 30
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                if time.time() - lock.stat().st_mtime > 120:
                    lock.unlink(missing_ok=True)        # abandoned
                elif time.time() > deadline:
                    raise OSError(f"{lock} is held")
                else:
                    time.sleep(0.2)
        try:
            try:
                old = json.loads(path.read_text(encoding="utf-8"))
                old = [x for x in old if isinstance(x, str)] \
                    if isinstance(old, list) else []
            except (OSError, ValueError):
                old = []
            keep = (old + [o for o in oids if o not in old])[-OWN_COMMITS_KEEP:]
            tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(keep), encoding="utf-8")
            os.replace(tmp, path)
        finally:
            lock.unlink(missing_ok=True)
    except OSError as exc:
        print(f"  note: could not record the lander's commits in {path}: {exc}")


def approval_matches(pr: PR, approved: str) -> tuple[bool, str]:
    """Is `approved` the commit the owner reviewed, and still the PR's code?

    The approval names one commit by its full SHA (a short prefix can be
    ground). It covers the head, or a commit followed only by commits this
    machine's lander pushed itself (a version bump, a merge of the base).
    A commit's title or content proves nothing: the PR's author can write
    a "chore(release)" commit too. A merged PR can no longer change, so
    there any commit of its proven tail counts. Anything else voids it."""
    sha = approved.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        return False, (f"--approved-head {approved!r} is not a full 40-character "
                       "commit SHA")
    head = pr.head_oid.lower()
    if sha == head:
        return True, f"owner approved the head {sha[:9]}"
    chain = [o.lower() for o in [pr.code_oid] + pr.mech_oids if o]
    if sha in chain:
        after = chain[chain.index(sha) + 1:]
        if pr.state == "MERGED":
            return True, f"owner approved {sha[:9]}; the PR is merged"
        mine = own_commits()
        foreign = [o for o in after if o not in mine]
        if not foreign:
            return True, (f"owner approved {sha[:9]}; only the lander's own "
                          "commits follow it")
        return False, (f"the approval is for {sha[:9]}, but {foreign[0][:9]} "
                       "after it was not pushed by this lander, so the owner "
                       "must look again")
    return False, (f"the approval is for {sha[:9]}, but the PR's head is now "
                   f"{head[:9]}: commits were pushed after it was approved, "
                   "so the owner must look again")


def detect_method(pr: PR) -> str:
    """The repo's merge style, read from how its last merges actually landed."""
    out = gh("api", f"repos/{pr.repo}/commits?sha={pr.base}&per_page=20",
             "--jq", '.[] | "\\(.parents|length)\\t\\(.commit.message|split("\\n")[0])"',
             check=False)
    squash = merge = 0
    for line in out.splitlines():
        parents, _, subject = line.partition("\t")
        if parents == "2" and subject.startswith("Merge pull request"):
            merge += 1
        elif parents == "1" and re.search(r"\(#\d+\)$", subject):
            squash += 1
    want = "merge" if merge > squash else "squash"
    return want if want in pr.methods else pr.methods[0]


def tag_commit(repo: str, tag: str) -> str | None:
    """The commit a remote tag points at (annotated tags peeled), or None."""
    out = gh("api", f"repos/{repo}/git/ref/tags/{tag}",
             "--jq", '"\\(.object.type) \\(.object.sha)"', check=False).split()
    if len(out) != 2 or not re.fullmatch(r"[0-9a-f]{40}", out[1]):
        return None
    kind, sha = out
    if kind == "tag":
        sha = gh("api", f"repos/{repo}/git/tags/{sha}", "--jq", ".object.sha",
                 check=False).strip()
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None


def create_tag(repo: str, version: str, oid: str) -> str:
    tag = f"v{version}"
    if remote_tag_exists(repo, tag):
        # Someone got there first (another machine: the lock is per machine).
        # That is only fine if it is this very release.
        at = tag_commit(repo, tag)
        if at != oid:
            raise ToolError(f"tag {tag} already exists at "
                            f"{(at or 'an unreadable ref')[:9]}, not at the "
                            f"merge commit {oid[:9]}; it is protected, so "
                            "this needs a person")
        return f"tag {tag} already on the merge commit"
    sha = gh("api", f"repos/{repo}/git/tags", "-f", f"tag={tag}",
             "-f", f"message=Version {version}", "-f", f"object={oid}",
             "-f", "type=commit", "--jq", ".sha").strip()
    gh("api", f"repos/{repo}/git/refs", "-f", f"ref=refs/tags/{tag}",
       "-f", f"sha={sha}")
    return f"tagged {tag} at {oid[:9]}"


def close_superseded(repo: str, number: int, why: str) -> None:
    gh("pr", "close", str(number), "-R", repo, "--delete-branch",
       "--comment", why)


def wait_ready(repo: str, number: int, oid: str, minutes: float,
               trusted: set[str], had_checks: bool,
               owners: list[str] | None = None,
               accept_missing: bool = False) -> tuple[bool, PR]:
    """Poll until the PR is READY at `oid` twice running, or time runs out."""
    deadline = time.time() + minutes * 60
    streak = 0
    time.sleep(min(20, max(0, minutes * 60)))   # let the push register
    while True:
        pr = fetch_pr(repo, number)
        if pr.state != "OPEN":
            raise ToolError(f"{pr.ref} is {pr.state.lower()} now")
        if pr.head_oid != oid:
            raise ToolError("someone else pushed to the branch; run again")
        v = classify(pr, datetime.now(timezone.utc), trusted, owners,
                     accept_missing)
        settled = v.state == "READY" and (pr.checks or not had_checks)
        if v.state not in ("READY", "WAITING"):
            raise ToolError(f"{pr.ref} is {v.label}: {'; '.join(v.reasons)}")
        streak = streak + 1 if settled else 0
        if streak >= 2:
            return True, pr
        if time.time() >= deadline:
            return False, pr
        time.sleep(20)


# --------------------------------------------------------------------------
# verbs
# --------------------------------------------------------------------------

def print_threads(pr: PR) -> None:
    for t in pr.threads:
        where = f"{t['path']}:{t['line']}" if t.get("line") else (t.get("path") or "")
        mark = " (outdated)" if t["outdated"] else ""
        text = re.sub(r"<!--.*?-->|<[^>]+>", " ", t["body"], flags=re.S)
        first = " ".join(text.split())[:160]
        print(f"    {t['id']}  {where}{mark}  @{t['author']}")
        print(f"      {first}")
        if t["url"]:
            print(f"      {t['url']}")


def cmd_land(ref: str, apply: bool = False, level: str | None = None,
             no_bump: bool = False, method: str | None = None,
             clone: str | None = None, wait: float = 8.0,
             trusted: set[str] | None = None,
             owners: list[str] | None = None,
             accept_missing: bool = False, approved: str | None = None,
             **_: object) -> int:
    repo, number = parse_ref(ref)
    trusted = trusted if trusted is not None else trusted_authors()
    owners = owners if owners is not None else _owners(None)
    _CACHE["clone_hint"] = clone      # so proofs can use the same clone
    pr = fetch_pr(repo, number)
    print(f"{pr.ref}  {pr.title}")
    if approved and not author_trusted(pr, trusted):
        # Someone else's PR, approved by the owner at one commit. Trust its
        # author for this run only; every other gate still applies.
        ok, why = approval_matches(pr, approved)
        print(f"  author {pr.author}: {why}")
        if not ok:
            return 1
        trusted = set(trusted) | {author_key(pr)}
    if pr.state == "MERGED":
        return finish_merged(pr, apply, trusted, owners)
    if pr.state != "OPEN":
        print(f"  already {pr.state.lower()}; nothing to land")
        return 0

    v = classify(pr, datetime.now(timezone.utc), trusted, owners, accept_missing)
    if v.state == "WAITING" and apply and wait > 0:
        print(f"  waiting up to {wait:g} min: {'; '.join(v.reasons)}")
        ok, pr = wait_ready(repo, number, pr.head_oid, wait, trusted,
                            bool(pr.checks), owners, accept_missing)
        if not ok:
            print("  WAITING: still running. Run the same command again.")
            return 3
        v = classify(pr, datetime.now(timezone.utc), trusted, owners,
                     accept_missing)
    plan = release_plan(pr, level, no_bump)
    if pr.cross_repo and plan.level != "none":
        plan = ReleasePlan("none", None, "fork PR: its branch cannot take a bump")
    # A CONFLICT can be nothing more than a pre-landing bump gone stale: each
    # merge to the base moves the version and changelog lines it touched.
    # That one the lander repairs itself, so it gets as far as looking.
    repair = v.state == "CONFLICT" and plan.level != "none" and not pr.cross_repo
    if v.state != "READY" and not repair:
        return refuse(pr, v)
    if repair:
        # Every other gate first. The repair pushes to the branch, and nothing
        # is pushed to a PR that would be refused anyway (open threads, no
        # review of the head, a failing check).
        rest = classify(pr, datetime.now(timezone.utc), trusted, owners,
                        accept_missing, ignore_conflict=True)
        if rest.state != "READY":
            print(f"  CONFLICT with {pr.base}; and apart from the conflict:")
            return refuse(pr, rest)
    method = method or detect_method(pr)
    print(f"  release: {plan.level}  ({plan.source})")
    if plan.level != "none":
        print("  notes:   " + ("from the PR body" if plan.notes
                               else "none in the PR body; drafted from commits"))
    print(f"  merge:   {method}, delete branch, tag after merge")
    for note in v.notes:
        print(f"  {note}")
    if repair:
        print(f"  CONFLICT with {pr.base}: --apply checks whether a version "
              "bump already on the branch is the cause, drops it, merges the "
              "base and re-cuts. Any other conflict is refused, nothing pushed.")
    if not apply:
        print("  (dry run: pass --apply to land)")
        return 1 if repair else 0

    version: str | None = None
    with Lock(repo):
        if plan.level != "none":
            vt, vt_path = load_version_tool()
            ws = Workspace(pr, clone)
            try:
                base_ref = f"origin/{pr.base}"
                taken = lambda tag: remote_tag_exists(repo, tag)  # noqa: E731
                state, head_v = bump_state(vt, ws.wt, base_ref, taken)
                # A bump on the branch can conflict with the base even while
                # its number is still the right next one (branch 1.0.0->1.1.0,
                # base moved to 1.0.1): the version line and the changelog
                # were both touched on each side. So in a repair any bump on
                # the branch is dropped and re-cut, "current" included.
                if repair and state not in ("stale", "current"):
                    return refuse(pr, v)    # a real conflict: not ours to fix
                if state == "noversion":
                    print("  NOTE: no version location in this repo; landing "
                          "without a bump. Run version_tool.py backfill here.")
                elif state == "current" and not repair:
                    version = head_v
                    print(f"  bump v{version} on the branch is current")
                else:
                    if state in ("stale", "current"):
                        print(f"  bump v{head_v} on the branch "
                              f"{'conflicts with' if repair else 'is stale against'}"
                              f" {pr.base}; re-cutting")
                    version = prepare_branch(vt, vt_path, ws.wt, base_ref,
                                             plan.level, plan.notes, taken,
                                             ws.tmp)
                    # First parent only: a merge of the base brings the base's
                    # own commits along, and those are not the lander's.
                    made = git(ws.wt, "rev-list", "--first-parent", "--reverse",
                               f"{pr.head_oid}..HEAD").split()
                    git(ws.wt, "push", "origin", f"HEAD:refs/heads/{pr.head}")
                    record_own_commits(made)
                    oid = git(ws.wt, "rev-parse", "HEAD").strip()
                    print(f"  pushed bump v{version} ({oid[:9]}); waiting on checks")
                    ok, pr = wait_ready(repo, number, oid, wait, trusted,
                                        bool(pr.checks), owners, accept_missing)
                    if not ok:
                        print("  WAITING: checks on the bump commit are still "
                              "running. Run the same command again.")
                        return 3
            finally:
                ws.close()

        # No --delete-branch here: the branch is deleted in after_merge, and
        # only once any PR stacked on it has been moved off it.
        args = ["pr", "merge", str(number), "-R", repo, f"--{method}",
                "--match-head-commit", pr.head_oid]
        if method == "squash":
            args += ["--subject", squash_subject(pr.title, number, version)]
        gh(*args)
        # `gh pr merge` succeeding is not the PR being merged: with a merge
        # queue it only enqueues. Tag and clean up only once GitHub says so.
        merged = fetch_pr(repo, number)
        for _ in range(MERGE_POLLS):
            if merged.state == "MERGED":
                break
            time.sleep(MERGE_POLL_SECONDS)
            merged = fetch_pr(repo, number)
        if merged.state != "MERGED":
            print(f"  NOT MERGED YET: GitHub took the request but the PR is still "
                  f"{merged.state.lower()} (a merge queue, or a rule still "
                  "pending). Nothing was tagged or closed. Run the same "
                  "command again once it merges.")
            return 3
        print(f"  merged ({method}) as {(merged.merge_commit or '?')[:9]}")
        return after_merge(merged, version)


DEPENDENT_PASSES = 4
MERGE_POLLS = 5
MERGE_POLL_SECONDS = 4
RELEASE_COMMIT = re.compile(r"^chore\(release\): v(\d+\.\d+\.\d+[\w.+-]*)$")


def refuse(pr: PR, v: Verdict) -> int:
    print(f"  {v.label}: {'; '.join(v.reasons) or 'not ready'}")
    for note in v.notes:
        print(f"  {note}")
    print(f"  next: {STALE_STEP if v.stale else NEXT_STEP.get(v.state, '')}")
    if v.state == "THREADS":
        print_threads(pr)
    return 3 if v.state == "WAITING" else 1


def landed_version(pr: PR) -> str | None:
    """The version a PR carries: its last release commit, unless dropped."""
    for subject in reversed(pr.subjects):
        if subject.startswith("chore(release): drop pre-landing bump"):
            return None
        m = RELEASE_COMMIT.match(subject)
        if m:
            return m.group(1)
    return None


def _branch_worktrees(clone: Path, branch: str) -> list[Path]:
    """Worktrees of `clone` that have `branch` checked out, main one first."""
    found, path = [], None
    for line in git(clone, "worktree", "list", "--porcelain",
                    check=False).splitlines():
        if line.startswith("worktree "):
            path = Path(line[len("worktree "):])
        elif line == f"branch refs/heads/{branch}" and path is not None:
            found.append(path)
    return found


def _branch_in_operation(clone: Path, branch: str) -> str | None:
    """'rebase', 'bisect', or 'unreadable state' when a worktree of `clone` is
    mid-operation on `branch` (or may be). Its HEAD is detached then, so
    _branch_worktrees misses it; `branch -D` used to refuse and update-ref
    does not check, so we do. The metadata is read from the common git dir
    (`<common>` and `<common>/worktrees/*`), never through a worktree, so an
    unreachable worktree cannot hide it."""
    ref = f"refs/heads/{branch}"
    common = git(clone, "rev-parse", "--path-format=absolute",
                 "--git-common-dir", check=False).strip()
    if not common:
        return "unreadable state"
    dirs = [Path(common)]
    try:
        dirs += [d for d in (Path(common) / "worktrees").iterdir() if d.is_dir()]
    except FileNotFoundError:
        pass  # no linked worktrees
    except OSError:
        return "unreadable state"  # cannot see them, so cannot rule them out
    for gd in dirs:
        for sub in ("rebase-merge", "rebase-apply"):
            op = gd / sub
            if not op.is_dir():
                continue
            try:
                if (op / "head-name").read_text(encoding="utf-8").strip() == ref:
                    return "rebase"
                upd = op / "update-refs"  # refs a --update-refs rebase will move
                if upd.exists() and ref in upd.read_text(encoding="utf-8").split():
                    return "rebase"
            except OSError:
                return "unreadable state"
        bisect = gd / "BISECT_START"
        if bisect.exists():
            try:
                if bisect.read_text(encoding="utf-8").strip() in (branch, ref):
                    return "bisect"
            except OSError:
                return "unreadable state"
    return None


def _inside(path: Path) -> bool:
    try:
        Path.cwd().resolve().relative_to(path.resolve())
        return True
    except ValueError:
        return False


def clean_local_branch(pr: PR, clone: Path | None) -> None:
    """After the merge, remove the PR branch's local worktrees and the local
    branch from the clone on this machine. Never forced: a worktree with
    uncommitted or untracked files, a branch holding commits that were not
    merged, the clone's main checkout, and a worktree this process is running
    inside are all kept and named. Safe to repeat."""
    if clone is None or not pr.head or not pr.head_oid:
        return
    ref = f"refs/heads/{pr.head}"
    tip = git(clone, "rev-parse", "--verify", "--quiet", ref,
              check=False).strip()
    if not tip:
        return
    # A symbolic branch resolves to its target, so every check below would
    # vet (and update-ref would delete) the target, e.g. main. Leave it.
    if run(["git", "-C", str(clone), "symbolic-ref", "-q", ref],
           check=False).returncode == 0:
        print(f"  kept local branch {pr.head}: it is a symbolic ref")
        return
    # The merged head may only exist on the server now; pull/N/head keeps it.
    if run(["git", "-C", str(clone), "cat-file", "-e", pr.head_oid],
           check=False).returncode != 0:
        run(["git", "-C", str(clone), "fetch", "-q", "origin",
             f"pull/{pr.number}/head"], check=False)
    if tip != pr.head_oid and run(
            ["git", "-C", str(clone), "merge-base", "--is-ancestor", tip,
             pr.head_oid], check=False).returncode != 0:
        print(f"  kept local branch {pr.head}: it has commits that were not "
              "merged")
        return
    main = Path(git(clone, "rev-parse", "--show-toplevel").strip()).resolve()
    kept = []
    for wt in _branch_worktrees(clone, pr.head):
        if wt.resolve() == main:
            kept.append(f"{wt} (the clone's main checkout)")
        elif _inside(wt):
            kept.append(f"{wt} (this process is running inside it; run "
                        "`land` again from elsewhere to remove it)")
        # --untracked-files=all: status.showUntrackedFiles=no would otherwise
        # hide them, and the non-forced `worktree remove` honours it too.
        elif git(wt, "status", "--porcelain", "--untracked-files=all",
                 check=False).strip():
            kept.append(f"{wt} (uncommitted or untracked files)")
        else:
            proc = run(["git", "-C", str(clone), "worktree", "remove", str(wt)],
                       check=False)
            if proc.returncode == 0:
                print(f"  removed local worktree {wt}")
            else:
                kept.append(f"{wt} ({(proc.stderr or proc.stdout).strip()})")
    if kept:
        for item in kept:
            print(f"  kept local worktree {item}")
        print(f"  kept local branch {pr.head}: still checked out")
        return
    if _branch_worktrees(clone, pr.head):  # checked out again meanwhile
        print(f"  kept local branch {pr.head}: still checked out")
        return
    busy = _branch_in_operation(clone, pr.head)
    if busy:
        print(f"  kept local branch {pr.head}: "
              + ("its operation state could not be read" if busy == "unreadable state"
                 else f"a {busy} in progress uses it"))
        return
    # Delete only the tip validated above: update-ref with the expected old
    # value fails if anything moved the branch since, where `branch -D`
    # would drop the new commits (and the reflog) unchecked.
    proc = run(["git", "-C", str(clone), "update-ref", "--no-deref", "-d",
                ref, tip], check=False)
    if proc.returncode != 0:
        print(f"  kept local branch {pr.head}: it moved after it was checked "
              f"({(proc.stderr or proc.stdout).strip()})")
        return
    # update-ref leaves branch.<name>.* behind (`branch -D` removed it); a
    # branch recreated under the same name would inherit the old upstream.
    cfg = run(["git", "-C", str(clone), "config", "--remove-section",
               f"branch.{pr.head}"], check=False)
    print(f"  deleted local branch {pr.head}")
    leftover = run(["git", "-C", str(clone), "config", "--get-regexp",
                    rf"^branch\.{re.escape(pr.head)}\."], check=False)
    if cfg.returncode != 0 and leftover.returncode == 0:  # absent = nothing to do
        print(f"  WARNING: branch.{pr.head} config was not removed "
              f"({(cfg.stderr or cfg.stdout).strip()}); run: git -C "
              f"\"{clone}\" config --remove-section branch.{pr.head}")


def after_merge(pr: PR, version: str | None) -> int:
    """Everything that follows the merge. Every step is safe to repeat, so a
    run that died here is finished by running `land` on the merged PR again."""
    tag_failed = False
    if version and pr.merge_commit:
        try:
            print("  " + create_tag(pr.repo, version, pr.merge_commit))
        except ToolError as exc:
            tag_failed = True
            print(f"  TAG FAILED: merged, but v{version} is not tagged: {exc}")
    if pr.head and pr.head != pr.base and not pr.cross_repo:
        def tip() -> str:
            return gh("api", f"repos/{pr.repo}/git/ref/heads/{pr.head}",
                      "--jq", ".object.sha", check=False).strip()

        # Only the branch as it was merged; one that has moved since is in use.
        if tip() == pr.head_oid:
            # GitHub retargets PRs stacked on a branch only when IT deletes
            # the branch (the merge button). A deletion through the API
            # CLOSES them instead (plugins#10, 2026-11-11). So move every
            # dependent to this PR's base first, and keep the branch unless
            # every one of them is known to have moved.
            keep = ""
            # List, move, then list AGAIN: a PR opened on the branch while
            # the first batch was being moved must be moved too. The branch
            # goes only after a listing that comes back empty.
            for _ in range(DEPENDENT_PASSES):
                try:
                    # check=True: a FAILED listing must not read as "none".
                    dependents = gh(
                        "pr", "list", "-R", pr.repo, "--state", "open",
                        "--base", pr.head, "--limit", "1000",
                        "--json", "number", "--jq", ".[].number").split()
                except ToolError as exc:
                    keep = f"could not list the PRs based on it ({exc})"
                    break
                if not dependents:
                    break
                stranded = []
                for n in dependents:
                    try:
                        gh("pr", "edit", n, "-R", pr.repo, "--base", pr.base)
                        print(f"  retargeted #{n} from {pr.head} to {pr.base}")
                    except ToolError as exc:
                        stranded.append(n)
                        print(f"  could not retarget #{n} to {pr.base}: {exc}")
                if stranded:
                    keep = (f"#{', #'.join(stranded)} still based on it; "
                            "deleting it would close them")
                    break
            else:
                keep = "PRs based on it keep appearing"
            # Look again right before deleting: someone may have pushed to
            # the branch while the dependents were being moved.
            if not keep and tip() != pr.head_oid:
                keep = "it has moved since the merge"
            if keep:
                print(f"  kept branch {pr.head}: {keep}")
            else:
                try:
                    gh("api", "-X", "DELETE",
                       f"repos/{pr.repo}/git/refs/heads/{pr.head}")
                    print(f"  deleted branch {pr.head}")
                except ToolError as exc:
                    print(f"  could not delete branch {pr.head}: {exc}")
    try:
        clean_local_branch(pr, find_clone(pr.repo, _CACHE.get("clone_hint")))
    except ToolError as exc:
        print(f"  local cleanup skipped: {exc}")
    leftovers = gh("pr", "list", "-R", pr.repo, "--state", "open", "--head",
                   f"autofix/pr-{pr.number}", "--json", "number",
                   "--jq", ".[].number", check=False).split()
    for n in leftovers:
        try:
            close_superseded(pr.repo, int(n), f"Closing: source PR #{pr.number} "
                             "merged, so this autofix draft is superseded.")
            print(f"  closed superseded autofix #{n}")
        except ToolError as exc:
            print(f"  could not close autofix #{n}: {exc}")
    if tag_failed:
        print("  Run the same command again to retry the tag.")
        return 1
    print(f"  LANDED {pr.ref}" + (f" as v{version}" if version else ""))
    return 0


def commit_files(repo: str, oid: str) -> list[dict]:
    raw = gh("api", f"repos/{repo}/commits/{oid}", "--jq", ".files", check=False)
    try:
        files = json.loads(raw) if raw.strip() else []
    except json.JSONDecodeError:
        return []
    return files if isinstance(files, list) else []


def confirmed_version(pr: PR) -> tuple[str | None, str]:
    """(version, why not) for a merged PR whose commits name a release.

    A commit subject is only a claim, and a tag cannot be taken back, so the
    claim is checked twice before anything is tagged: the release commit must
    be a pure version bump, and a file it bumped must declare that version
    at the merge commit.
    """
    version = landed_version(pr)
    if not version or not pr.merge_commit:
        return None, ""
    wanted = f"chore(release): v{version}"
    at = max((i for i, s in enumerate(pr.subjects) if s == wanted), default=-1)
    oid = pr.commit_oids[at] if 0 <= at < len(pr.commit_oids) else ""
    files = commit_files(pr.repo, oid) if oid else []
    if not release_diff_is_mechanical(files):
        return None, "its release commit changes more than version lines"
    for f in files:
        name = f.get("filename") or ""
        base = name.rsplit("/", 1)[-1]
        if is_changelog(name):
            continue
        text = gh("api", f"repos/{pr.repo}/contents/{name}?ref={pr.merge_commit}",
                  "-H", "Accept: application/vnd.github.raw", check=False)
        if any(_version_line(base, line) and version in SEMVER.findall(line)
               for line in text.split("\n")):     # "\n" only; see above
            return version, ""
    return None, f"no version file declares {version} at the merge commit"


def finish_merged(pr: PR, apply: bool, trusted: set[str],
                  owners: list[str]) -> int:
    """`land` on a PR that is already merged: finish a landing that stopped
    after the merge (tag refused, process killed) instead of calling it done."""
    # The same trust an open PR needs: your PR, in a repository that is yours.
    home = {o.lower() for o in owners}
    if not author_trusted(pr, trusted) \
            or pr.repo.split("/", 1)[0].lower() not in home:
        print("  already merged; not your PR or not your repository, so "
              "nothing is tagged or cleaned up from here")
        return 0
    claimed = landed_version(pr)
    version: str | None = None
    untagged = bool(claimed and pr.merge_commit
                    and not remote_tag_exists(pr.repo, f"v{claimed}"))
    if untagged:
        version, why = confirmed_version(pr)
        if version is None:
            print(f"  already merged. A commit names v{claimed} and it is not "
                  f"tagged, but that could not be confirmed: {why}. Nothing "
                  "is tagged; if the version is right, tag it by hand.")
            return 1
    elif claimed and pr.merge_commit:
        # Tagged, but is it THIS release? A run that failed because the tag
        # sits on another commit must not be reported as finished by the
        # next run just because "a tag of that name exists".
        at = tag_commit(pr.repo, f"v{claimed}")
        if at != pr.merge_commit:
            print(f"  already merged, and v{claimed} is tagged, but at "
                  f"{(at or 'an unreadable ref')[:9]}, not at this PR's merge "
                  f"commit {pr.merge_commit[:9]}. Tags are protected, so "
                  "this needs a person.")
            return 1
    if not apply:
        if untagged:
            print(f"  already merged, but v{version} is not tagged: --apply "
                  f"tags {pr.merge_commit[:9]}")
            return 10
        print("  already merged; nothing to land")
        return 0
    print("  already merged; finishing what is left")
    return after_merge(pr, version)


def collect(owners: list[str], repo: str | None) -> list[tuple[str, int]]:
    refs: set[tuple[str, int]] = set()
    queries = [["--owner", o] for o in owners] + [["--author", "@me"]]
    if repo:
        queries = [["--repo", repo]]
    for q in queries:
        out = gh("search", "prs", "--state", "open", "--archived=false",
                 "--limit", "300", *q, "--json", "repository,number",
                 "--jq", '.[] | "\\(.repository.nameWithOwner)\\t\\(.number)"')
        for line in out.splitlines():
            name, _, num = line.partition("\t")
            if name and num:
                refs.add((name, int(num)))
    return sorted(refs)


ORDER = ["READY", "SUPERSEDED", "THREADS", "FAILING", "CONFLICT", "REVIEW",
         "BLOCKED", "WAITING", "STACKED", "AUTOFIX", "DRAFT", "EXTERNAL",
         "ELSEWHERE"]


def survey(owners: list[str], repo: str | None, trusted: set[str]
           ) -> list[tuple[PR, Verdict]]:
    refs = collect(owners, repo)
    with ThreadPoolExecutor(max_workers=6) as pool:
        prs = list(pool.map(lambda r: fetch_pr(*r), refs))
    now = datetime.now(timezone.utc)
    rows = [(pr, classify(pr, now, trusted, owners)) for pr in prs]
    rows.sort(key=lambda row: (row[1].stale, ORDER.index(row[1].state)
                               if row[1].state in ORDER else 99,
                               row[0].repo.lower(), row[0].number))
    return rows


def print_survey(rows: list[tuple[PR, Verdict]]) -> None:
    now = datetime.now(timezone.utc)
    last = None
    for pr, v in rows:
        if v.label != last:
            step = STALE_STEP if v.stale else NEXT_STEP.get(v.state, "")
            print(f"\n{v.label}  ({step})")
            last = v.label
        idle = (now - pr.updated).days
        why = f"  [{'; '.join(v.reasons)}]" if v.reasons else ""
        print(f"  {pr.ref:<46} {idle:>3}d  {pr.title[:60]}{why}")
        for note in v.notes:
            print(f"      {note}")
    counts: dict[str, int] = {}
    for _, v in rows:
        counts[v.label] = counts.get(v.label, 0) + 1
    print(f"\n{len(rows)} open: "
          + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())))


def _configured_owners(args_owner: list[str] | None) -> list[str]:
    env = [o for o in os.environ.get("PR_TOOL_OWNERS", "").split(",") if o]
    return args_owner or env or _names(config().get("owners")) or list(OWNERS)


def _owners(args_owner: list[str] | None) -> list[str]:
    """Whose repositories count as yours; see the POLICY note on OWNERS."""
    chosen = _configured_owners(args_owner)
    if chosen:
        return chosen
    me = signed_in()
    return [me] if me else []


def _owner_hint(args_owner: list[str] | None, repo: str | None) -> None:
    """Say so when only the signed-in account is being surveyed: PRs in an
    organization's repositories are then missing, not absent."""
    if repo or _configured_owners(args_owner):
        return
    print(f"note: surveying {signed_in() or 'no account (gh is not signed in)'} "
          f"only. To add organizations set \"owners\" in {CONFIG_PATH} or "
          "PR_TOOL_OWNERS=a,b.", file=sys.stderr)


def check_summary(pr: PR) -> dict:
    """Counts of the head's checks by outcome, and the names of failing ones."""
    out: dict = {"pass": 0, "fail": 0, "pending": 0, "other": 0, "failing": []}
    for name, bucket in pr.checks:
        key = bucket if bucket in ("pass", "fail", "pending") else "other"
        out[key] += 1
        if key == "fail":
            out["failing"].append(name)
    return out


def cmd_status(owner: list[str] | None = None, repo: str | None = None,
               as_json: bool = False, **_: object) -> int:
    trusted = trusted_authors()
    _owner_hint(owner, repo)
    rows = survey(_owners(owner), repo, trusted)
    if as_json:
        print(json.dumps([{"ref": pr.ref, "state": v.state, "stale": v.stale,
                           "reasons": v.reasons, "notes": v.notes,
                           "title": pr.title,
                           "url": pr.url, "author": pr.author,
                           "author_is_bot": pr.author_is_bot,
                           "fork": pr.cross_repo, "base": pr.base,
                           "head_oid": pr.head_oid,
                           "code_oid": pr.code_oid or pr.head_oid,
                           "files_total": pr.files_total,
                           "checks": check_summary(pr),
                           "reviewed_head": pr.reviewed_head,
                           "open_threads": len(pr.threads),
                           "updated": pr.updated.isoformat()}
                          for pr, v in rows], indent=2))
    else:
        print_survey(rows)
    actionable = any(v.state == "SUPERSEDED" or (v.state == "READY" and not v.stale)
                     for _, v in rows)
    return 10 if actionable else 0


def cmd_sweep(owner: list[str] | None = None, repo: str | None = None,
              apply: bool = False, limit: int = 25, wait: float = 8.0,
              **_: object) -> int:
    trusted = trusted_authors()
    _owner_hint(owner, repo)
    owners = _owners(owner)
    rows = survey(owners, repo, trusted)
    print_survey(rows)
    ready = [pr for pr, v in rows if v.state == "READY" and not v.stale]
    dead = [pr for pr, v in rows if v.state == "SUPERSEDED"]
    if not apply:
        print(f"\nsweep would close {len(dead)} superseded and land "
              f"{min(len(ready), limit)} ready (dry run: pass --apply)")
        return 10 if (ready or dead) else 0

    failures = waiting = 0
    for pr in dead:
        src = autofix_source(pr)
        try:
            close_superseded(pr.repo, pr.number, f"Closing: source PR #{src} is "
                             f"{(pr.autofix_source_state or 'done').lower()}, "
                             "so this autofix draft is superseded.")
            print(f"closed superseded {pr.ref}")
        except ToolError as exc:
            failures += 1
            print(f"FAILED to close {pr.ref}: {exc}")
    for pr in ready[:limit]:
        print()
        try:
            code = cmd_land(pr.ref, apply=True, wait=wait, trusted=trusted,
                            owners=owners)
        except ToolError as exc:
            code = 1
            print(f"  FAILED: {exc}")
        failures += code == 1
        waiting += code == 3
    print(f"\nsweep done: {failures} failed, {waiting} still waiting on checks")
    return 1 if failures else (3 if waiting else 0)


RESOLVE = ("mutation($id:ID!){resolveReviewThread(input:{threadId:$id})"
           "{thread{isResolved}}}")


def cmd_threads(ref: str, resolve: list[str] | None = None, **_: object) -> int:
    repo, number = parse_ref(ref)
    for thread_id in resolve or []:
        gql(RESOLVE, id=thread_id)
        print(f"resolved {thread_id}")
    pr = fetch_pr(repo, number)
    print(f"{pr.ref}: {len(pr.threads)} unresolved thread(s)")
    print_threads(pr)
    return 0


# --------------------------------------------------------------------------
# CodeRabbit review limit
#
# CodeRabbit grants each developer an hourly allowance of reviews in an
# account (organization or user), sized from the past seven days of review
# attempts; opening a PR and every push to an open one are attempts. Over it,
# CodeRabbit edits its walkthrough comment to "Review limit reached ... Next
# included review available in N minutes".
#
# Two signals, both read from CodeRabbit's own comments on the account's pull
# requests of the last CR_LOOKBACK_HOURS, in any state:
#   1. a limit note whose "available in N minutes" has not passed yet;
#   2. with the allowance the latest note states, the reviews CodeRabbit ran
#      in the last CR_WINDOW_MIN: once they fill the allowance, the next
#      attempt is refused although no note says so yet. That is the case a
#      note cannot show (seen 2026-12-06: the hour's one review had
#      gone to another PR, and every limited PR had since merged).
# Usage credits. Over the allowance CodeRabbit does not refuse a review while
# the account's monthly usage spending cap has room: it runs the review and
# bills it per reviewed file. It posts a limit note only for a review it
# refused, and the note then names the cap ("reached its usage spending
# cap"). Nothing public states the money left, so the owner states it: the
# config key `coderabbit_credits_since` maps an account to the time its cap
# was last raised (ISO 8601 with a zone):
#   {"coderabbit_credits_since": {"my-org": "2026-12-07T12:34:00Z"}}
# From then until a limit note newer than it appears, an attempt over the
# allowance is billed, not refused, and there is nothing to wait for. The
# first refusal after that time ends it by itself, and stays ended: a run
# that reads the note writes the refusal to the state file (CR_STATE_PATH),
# because CodeRabbit overwrites its note at the PR's next review and the note
# leaves the lookback after a day. Only a newer time in the config turns
# credits on again. With credits ended the check is what it was without the
# key: exit 3 while the allowance is used, exit 0 when an included review is
# free. A refusal no run read while its note was there is not remembered;
# the next attempt over the allowance is then refused once more, which
# CodeRabbit does not count or bill, and that note is read instead.
# Known gap: notes are read on the signed-in developer's own pull requests
# (the allowance is per developer), while the cap belongs to the account. A
# cap spent by someone else's review is seen only at this developer's first
# refused attempt, which CodeRabbit does not count or bill.
# Signal 2 is an estimate. A review is counted from the reviews CodeRabbit
# submitted on the PR, and from its one walkthrough comment per PR (edited on
# every review, so it shows a review that posted no findings, but only the
# latest one). With no note in the lookback the allowance is unknown and
# nothing is estimated.
# --------------------------------------------------------------------------

CODERABBIT_LOGIN = "coderabbitai[bot]"
_CR_NEXT = re.compile(r"Next included review available in (\d+) minutes?", re.I)
_CR_ALLOWANCE = re.compile(r"allowance at (\d+) reviews? per hour", re.I)
# CodeRabbit's one walkthrough comment per PR, edited on every review.
_CR_WALKTHROUGH = "summarize by coderabbit.ai"


@dataclass
class ReviewLimit:
    account: str
    free_at: datetime | None = None   # None: nothing says the account is limited
    allowance: int | None = None      # per hour, from the latest limit note
    source: str = ""                  # OWNER/NAME#N that set free_at
    estimated: bool = False           # free_at from counted reviews, not a note
    recent: int = 0                   # reviews seen in the last CR_WINDOW_MIN
    credits: bool = False             # usage credits pay for a review over it
    credits_since: datetime | None = None  # the cap raise the config states
    last_refusal: datetime | None = None   # newest limit note in the lookback

    def over(self, now: datetime) -> bool:
        """The included allowance is used up for now."""
        return self.free_at is not None and self.free_at > now

    def waiting(self, now: datetime) -> bool:
        """The next attempt would be refused: over the allowance, and no
        usage credits to bill it to."""
        return self.over(now) and not self.credits


def _cr_stamp(c: dict) -> datetime | None:
    try:
        at = datetime.fromisoformat(
            str(c.get("updated_at") or c.get("created_at")).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


# Where `coderabbit` remembers, per account, the last review CodeRabbit
# refused after the cap raise the config states (PR_TOOL_STATE overrides).
CR_STATE_PATH = "~/.claude/land-pr-state.json"


def coderabbit_credits_since(account: str,
                             now: datetime | None = None) -> datetime | None:
    """When the owner last raised ``account``'s usage spending cap, from the
    config key `coderabbit_credits_since` (account -> ISO 8601 time with a
    zone); None when the account is not listed. Malformed is an error: a
    typo must not quietly start or stop spending."""
    table = config().get("coderabbit_credits_since")
    if table is None:
        return None
    bad = ToolError("coderabbit_credits_since in the land-pr config must map "
                    "an account to an ISO 8601 time with a zone, like "
                    '{"my-org": "2026-12-07T12:34:00Z"}')
    if not isinstance(table, dict):
        raise bad
    absent = object()
    value = next((v for k, v in table.items()
                  if str(k).lower() == account.lower()), absent)
    if value is absent:
        return None
    if not isinstance(value, str):      # a listed account with null is a typo
        raise bad
    try:
        at = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise bad from exc
    if at.tzinfo is None:
        raise bad
    now = now or datetime.now(timezone.utc)
    if at > now:
        raise ToolError(f"coderabbit_credits_since for {account} is in the "
                        f"future ({value}): it is the time the cap WAS raised")
    return at


def _cr_state_path() -> Path:
    return Path(os.environ.get("PR_TOOL_STATE") or CR_STATE_PATH).expanduser()


def _cr_state() -> dict:
    path = _cr_state_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        # Unreadable is not "no refusal remembered": that would bill.
        raise ToolError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ToolError(f"{path} must hold a JSON object")
    return data


def coderabbit_refused_at(account: str) -> datetime | None:
    """The remembered time CodeRabbit last refused ``account`` a review."""
    value = (_cr_state().get("coderabbit_refused") or {}).get(account.lower())
    if value is None:
        return None
    try:
        at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ToolError(f"{_cr_state_path()}: unreadable time {value!r}") from exc
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def coderabbit_remember_refusal(account: str, at: datetime) -> None:
    """Record ``at`` as ``account``'s last refusal, keeping a newer one
    already there. Sessions run this at the same time, so the read, the
    merge and the replacement happen under one lock: without it the second
    writer drops the first one's account."""
    path = _cr_state_path()
    lock = path.with_name(path.name + ".lock")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + 10
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                # A lock left by a run that died is not held by anyone.
                try:
                    if time.time() - lock.stat().st_mtime > 60:
                        lock.unlink()
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > deadline:
                    raise ToolError(f"{lock} is held by another run; the "
                                    "refusal was not recorded, run again")
                time.sleep(0.1)
        try:
            data = _cr_state()
            known = coderabbit_refused_at(account)
            if known is None or at > known:
                data.setdefault("coderabbit_refused", {})[account.lower()] = (
                    at.isoformat())
                tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
                tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
                tmp.replace(path)
        finally:
            lock.unlink(missing_ok=True)
    except OSError as exc:
        # Not remembered means credits could come back on by themselves.
        raise ToolError(f"cannot write {path}: {exc}") from exc


def coderabbit_limit(account: str, notes: list[tuple[str, dict]],
                     now: datetime | None = None,
                     credits_since: datetime | None = None,
                     refused_at: datetime | None = None) -> ReviewLimit:
    """The account's limit, from ``notes``: ``(pr_ref, comment)`` pairs where
    a comment is GitHub's issue-comment JSON. Pure, for testing. Without
    ``now`` only limit notes are read (signal 1). ``credits_since``: usage
    credits have paid for reviews over the allowance since then, unless a
    limit note newer than it shows a review that was refused anyway, or
    ``refused_at`` (such a refusal, remembered from an earlier run) does."""
    limit = ReviewLimit(account)
    newest_note: datetime | None = None
    last_refusal: datetime | None = None
    window = timedelta(minutes=CR_WINDOW_MIN)
    oldest = now - timedelta(hours=CR_LOOKBACK_HOURS) if now else None
    submitted: dict[str, list[datetime]] = {}   # reviews CodeRabbit submitted
    walkthrough: dict[str, datetime] = {}       # its walkthrough's last edit
    for ref, c in notes:
        if (c.get("user") or {}).get("login") != CODERABBIT_LOGIN:
            continue
        body = c.get("body") or ""
        at = _cr_stamp(c)
        # The PR search is bounded by when a PR was last touched, not by when
        # each comment on it was written: an old note on a busy PR is stale.
        if at is None or (oldest and at < oldest):
            continue
        if c.get("kind") == "review":
            submitted.setdefault(ref, []).append(at)
            continue
        m = _CR_NEXT.search(body)
        if not m:
            if _CR_WALKTHROUGH in body:
                walkthrough[ref] = max(at, walkthrough.get(ref, at))
            continue
        last_refusal = at if last_refusal is None else max(last_refusal, at)
        free_at = at + timedelta(minutes=int(m.group(1)))
        if limit.free_at is None or free_at > limit.free_at:
            limit.free_at, limit.source = free_at, ref
        a = _CR_ALLOWANCE.search(body)
        if a and (newest_note is None or at >= newest_note):
            newest_note, limit.allowance = at, int(a.group(1))
    # A note is a review CodeRabbit refused. One at or after `credits_since`
    # means the cap is spent again (or the review was too large for what is
    # left of it), so the credits are over until the owner raises it.
    limit.last_refusal, limit.credits_since = last_refusal, credits_since
    refusals = [at for at in (last_refusal, refused_at) if at is not None]
    limit.credits = credits_since is not None and all(
        at < credits_since for at in refusals)
    if now is None:
        return limit
    # No upper bound: a review stamped after `now` (it finished while the
    # comments were being read, or the clocks differ) has spent a slot too.
    reviews: list[tuple[datetime, str]] = []
    for ref in set(submitted) | set(walkthrough):
        stamps = [at for at in submitted.get(ref, []) if at > now - window]
        # A walkthrough edited in the window with no submitted review there is
        # a review that posted nothing inline: one event.
        if not stamps and ref in walkthrough and walkthrough[ref] > now - window:
            stamps = [walkthrough[ref]]
        reviews += [(at, ref) for at in stamps]
    recent = sorted(reviews)
    limit.recent = len(recent)
    if limit.allowance and len(recent) >= limit.allowance and not limit.over(now):
        # The oldest review still inside the allowance frees the next slot.
        at, ref = recent[-limit.allowance]
        limit.free_at, limit.source, limit.estimated = at + window, ref, True
    return limit


def _coderabbit_notes(account: str, repo: str | None) -> list[tuple[str, dict]]:
    """CodeRabbit's comments on the pull requests of ``repo`` (or of every
    repository of ``account``) updated in the last CR_LOOKBACK_HOURS, whatever
    their state: a merged PR's limit note still holds for its hour."""
    since = (datetime.now(timezone.utc) - timedelta(hours=CR_LOOKBACK_HOURS)
             ).strftime("%Y-%m-%dT%H:%M:%SZ")
    scope = ["--repo", repo] if repo else ["--owner", account]
    # The allowance is per developer: only the signed-in account's own pull
    # requests spend it, and a limit note on someone else's PR is theirs.
    scope += ["--author", "@me"]
    found = json.loads(gh("search", "prs", *scope, "--updated", f">={since}",
                          "--json", "repository,number",
                          "--limit", str(CR_MAX_PRS)) or "[]")
    if len(found) >= CR_MAX_PRS:
        # More than one page: a limit note or a review past it would be
        # missed, and "available" would be a guess. Refuse instead.
        raise ToolError(f"{account}: {CR_MAX_PRS} or more pull requests updated "
                        f"in the last {CR_LOOKBACK_HOURS} h; cannot see them "
                        "all, so the review limit is unknown. Treat it as "
                        "limited and check CodeRabbit's usage page")
    refs = [(r["repository"]["nameWithOwner"], int(r["number"])) for r in found]

    def read(ref: tuple[str, int]) -> list[tuple[str, dict]]:
        # A read that fails must not look like "no limit note here": gh
        # raises, the command exits 1, and the caller does not spend an
        # attempt on a guess.
        name, number = ref
        out = gh("api", "--paginate", f"repos/{name}/issues/{number}/comments",
                 "--jq", f'.[] | select(.user.login == "{CODERABBIT_LOGIN}")'
                         ' | {user, body, updated_at, created_at}')
        got = []
        for line in out.splitlines():
            line = line.strip()
            if line:
                try:
                    got.append((f"{name}#{number}", json.loads(line)))
                except json.JSONDecodeError as exc:
                    raise ToolError(f"{name}#{number}: unreadable comment "
                                    f"data from gh ({exc})") from exc
        # Each review CodeRabbit WROTE is one review event; the single
        # walkthrough comment shows only the latest. GitHub also files every
        # reply the bot makes in a review thread as a "review" with an empty
        # body: those spend no slot and are left out.
        out = gh("api", "--paginate", f"repos/{name}/pulls/{number}/reviews",
                 "--jq", f'.[] | select(.user.login == "{CODERABBIT_LOGIN}")'
                         ' | select((.body // "") | test("[^[:space:]]"))'
                         ' | {user, kind: "review", created_at: .submitted_at}')
        for line in out.splitlines():
            line = line.strip()
            if line:
                try:
                    got.append((f"{name}#{number}", json.loads(line)))
                except json.JSONDecodeError as exc:
                    raise ToolError(f"{name}#{number}: unreadable review "
                                    f"data from gh ({exc})") from exc
        return got

    with ThreadPoolExecutor(max_workers=8) as pool:
        return [note for notes in pool.map(read, refs) for note in notes]


def cmd_coderabbit(owner: list[str] | None = None, repo: str | None = None,
                   wait: float = 0.0, **_: object) -> int:
    """Is a CodeRabbit review available now, per account in scope, for the
    signed-in developer (the allowance is per developer, per account)?

    The allowance belongs to the account, so even with --repo every
    repository of that account is read. Exit 0 also when the allowance is
    used up but usage credits pay for the review (`coderabbit_credits_since`
    in the config): the line printed says it will be billed."""
    accounts = [repo.split("/")[0]] if repo else _owners(owner)
    if not accounts:
        raise ToolError("no account to check: pass --owner or --repo, or sign in to gh")
    deadline = time.monotonic() + max(wait, 0.0) * 60
    while True:
        now = datetime.now(timezone.utc)
        limits = []
        for a in accounts:
            since = coderabbit_credits_since(a, now)
            known = coderabbit_refused_at(a) if since else None
            lim = coderabbit_limit(a, _coderabbit_notes(a, None), now, since, known)
            if (since and lim.last_refusal and lim.last_refusal >= since
                    and (known is None or lim.last_refusal > known)):
                # Keep it: the note is overwritten by the PR's next review.
                coderabbit_remember_refusal(a, lim.last_refusal)
            limits.append(lim)
        blocked = [lim for lim in limits if lim.waiting(now)]
        for lim in limits:
            per = f"{lim.allowance}/hour" if lim.allowance else "allowance unknown"
            if lim.over(now):
                mins = int((lim.free_at - now).total_seconds() // 60) + 1
                why = (f"estimated: {lim.recent} review"
                       f"{'s' if lim.recent != 1 else ''} in the last "
                       f"{CR_WINDOW_MIN} min, oldest counted on {lim.source}"
                       if lim.estimated else f"note on {lim.source}")
                nxt = (f"next included review ~{lim.free_at.astimezone():%H:%M} "
                       f"local, in ~{mins} min")
                if lim.credits:
                    print(f"{lim.account}: CodeRabbit review available on usage "
                          f"credits, BILLED per reviewed file ({per}; {why}); "
                          f"{nxt}; no refusal since the cap was raised "
                          f"{lim.credits_since.astimezone():%Y-%m-%d %H:%M} local")
                else:
                    print(f"{lim.account}: CodeRabbit limited ({per}; {why}); {nxt}")
            else:
                print(f"{lim.account}: CodeRabbit review available ({per}; "
                      f"{lim.recent} review{'s' if lim.recent != 1 else ''} "
                      f"seen in the last {CR_WINDOW_MIN} min)")
        if not blocked:
            return 0
        latest = max(lim.free_at for lim in blocked)
        sleep_for = (latest - now).total_seconds() + 30
        if time.monotonic() + sleep_for > deadline:
            return 3
        print(f"waiting ~{int(sleep_for // 60) + 1} min ...", flush=True)
        time.sleep(sleep_for)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="pr_tool.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="verb", required=True)

    def scope(p: argparse.ArgumentParser) -> None:
        p.add_argument("--owner", action="append", help="account to survey (repeatable)")
        p.add_argument("--repo", help="limit to one OWNER/NAME")

    s = sub.add_parser("status", help="classify every open PR; never writes")
    scope(s)
    s.add_argument("--json", dest="as_json", action="store_true")

    la = sub.add_parser("land", help="bump, wait for checks, merge, tag")
    la.add_argument("ref", help="OWNER/NAME#N or a PR URL")
    la.add_argument("--apply", action="store_true")
    la.add_argument("--level", choices=["major", "minor", "patch"])
    la.add_argument("--no-bump", action="store_true")
    la.add_argument("--method", choices=["squash", "merge", "rebase"])
    la.add_argument("--clone", help="local clone to work from")
    la.add_argument("--wait", type=float, default=8.0,
                    help="minutes to wait on checks before exiting 3 (default 8)")
    la.add_argument("--accept-missing-review", dest="accept_missing",
                    action="store_true",
                    help="land although an automated reviewer that acted on "
                         "this PR earlier has not reviewed the head (it is "
                         "gone, or will not re-review). Waives every such "
                         "missing review on the PR. Never skips a check "
                         "or a running workflow; never implied; never in sweep")
    la.add_argument("--approved-head", dest="approved", metavar="SHA",
                    help="the owner approved this PR, opened by someone else, "
                         "at commit SHA. Lands it only if nothing but the "
                         "lander's own commits came after SHA, and only past "
                         "every other gate. The owner's call alone; never "
                         "implied; never in sweep")

    sw = sub.add_parser("sweep", help="close superseded, land everything READY")
    scope(sw)
    sw.add_argument("--apply", action="store_true")
    sw.add_argument("--max", dest="limit", type=int, default=25)
    sw.add_argument("--wait", type=float, default=8.0)

    th = sub.add_parser("threads", help="list (and resolve) review threads")
    th.add_argument("ref")
    th.add_argument("--resolve", nargs="+", metavar="ID")

    cr = sub.add_parser("coderabbit",
                        help="is a CodeRabbit review available now? run before "
                             "opening a PR and before each push; never writes "
                             "to GitHub")
    scope(cr)
    cr.add_argument("--wait", type=float, default=0.0, metavar="MIN",
                    help="sleep until the limit lifts, at most MIN minutes "
                         "(default 0: report and exit 3 if limited); no wait "
                         "while usage credits pay for the review")

    args = ap.parse_args(argv)
    verbs = {"status": cmd_status, "land": cmd_land, "sweep": cmd_sweep,
             "threads": cmd_threads, "coderabbit": cmd_coderabbit}
    try:
        return verbs[args.verb](**{k: v for k, v in vars(args).items()
                                   if k != "verb"})
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
