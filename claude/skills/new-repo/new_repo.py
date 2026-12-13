#!/usr/bin/env python3
"""new_repo.py: create or adopt a GitHub repository the house way.

Verbs (read-only until --apply):
  create OWNER/NAME [--kind app|site] [--dir PATH] [--public] [--apply]
      New repo from the secure template (NEW_REPO_TEMPLATE), private by default,
      cloned locally, with the settings a template cannot carry.
  adopt PATH [--name OWNER/NAME] [--public] [--resume] [--apply]
      Put an existing local-only repository on GitHub: full-history gitleaks
      scan first, then create the private repo and push exactly the scanned
      branches and tags. --resume finishes one whose push failed.
  check OWNER/NAME
      Read-only audit of the settings (agent-guide section 11, S1 to S3).

Exit codes: 0 done / nothing to do, 1 refused or failed, 10 dry run with work pending.
Stdlib + gh + git (+ gitleaks for adopt). No secret value is ever printed:
gitleaks runs with --redact.

Configuration (environment variables, all optional):
  NEW_REPO_TEMPLATE  template repository, OWNER/NAME
                     (default: Chameleon-Labs-LLC/secure-repo-template, a public one)
  NEW_REPO_TEMPLATE_SHA  the template commit you reviewed; create pushes exactly its content
  NEW_REPO_OWNER     owner for a bare NAME (default: the `gh` login)
  NEW_REPO_ROOT      folder new clones go under (default: the current directory);
                     --kind site clones under its Web/ subfolder
  NEW_REPO_CHECKS    comma-separated required check names for the ruleset
                     (default: the template's security workflow jobs)
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

TEMPLATE = os.environ.get("NEW_REPO_TEMPLATE") or "Chameleon-Labs-LLC/secure-repo-template"
ACTIONS_APP = 15368  # GitHub Actions: only Actions can satisfy the required checks
FORK_APPROVAL = "all_external_contributors"  # who must be approved before fork PR workflows run
# The job names of the template's security workflow; override for another template.
DEFAULT_CHECKS = ["gitleaks", "osv-scanner", "zizmor", "npm audit", "npm audit signatures",
                  "hook test suite", "shellcheck"]
CHECKS = [c.strip() for c in os.environ.get("NEW_REPO_CHECKS", "").split(",") if c.strip()] \
    or DEFAULT_CHECKS
# Owner: starts with a letter or digit. Repo: never starts with '-' (a gh flag) and is
# never '.' or '..' (a path segment in the API URL); full_name() rejects those two.
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.][A-Za-z0-9_.-]*$")


def root() -> Path:
    return Path(os.environ.get("NEW_REPO_ROOT") or os.getcwd())


def default_owner() -> str:
    owner = os.environ.get("NEW_REPO_OWNER", "").strip()
    if owner:
        return owner
    c, login = gh("api", "user", "--jq", ".login")
    if c != 0 or not login.strip():
        sys.exit("refused: no owner. Pass OWNER/NAME, or set NEW_REPO_OWNER.")
    return login.strip()


def run(cmd, cwd=None, stdin=None, env=None):
    """Run a command; never raises on a non-zero exit.

    Returns (code, text): stdout alone on success, so a warning on stderr can never be
    read as a result; stdout and stderr together on failure, for the message.
    """
    if cwd is not None and not Path(cwd).is_dir():
        return 1, f"folder not found: {cwd}"
    try:
        r = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True, env=env,
                           encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return 127, f"{cmd[0]}: not found"
    if r.returncode == 0:
        return 0, r.stdout.strip()
    return r.returncode, (r.stdout + r.stderr).strip()


def gh(*args, stdin=None):
    return run(["gh", *args], stdin=stdin)


def full_name(name: str) -> str:
    name = name if "/" in name else f"{default_owner()}/{name}"
    if not NAME_RE.match(name) or name.split("/")[1] in (".", ".."):
        sys.exit(f"refused: '{name}' is not OWNER/NAME")
    return name


def exists(repo: str) -> bool:
    return gh("api", f"repos/{repo}", "--jq", ".full_name")[0] == 0


def ruleset_body() -> str:
    # The admin bypass is the solo-maintainer choice in the template's agent-guide 7.4:
    # the local fail-closed hook is the preventive gate on an admin push.
    return json.dumps({
        "name": "default branch: PR + security checks",
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 0,
                "dismiss_stale_reviews_on_push": True,
                "require_code_owner_review": True,
                "require_last_push_approval": False,
                "required_review_thread_resolution": False}},
            {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": False,
                "required_status_checks": [
                    {"context": c, "integration_id": ACTIONS_APP} for c in CHECKS]}},
        ],
    })


def apply_settings(repo: str, with_ruleset: bool):
    """Settings a template does not copy.

    Returns (lines, failed): each line reports ok / NOT SET with the reason, and
    failed is True when a required setting (Dependabot alerts and security updates,
    and the ruleset when asked for) was not set. Private vulnerability reporting and
    the label are optional: their NOT SET lines do not fail the run.
    """
    out = []
    failed = False

    def step(label, code, text, soft="", required=True):
        nonlocal failed
        if code == 0:
            out.append(f"  ok       {label}")
        else:
            last = text.splitlines()[-1][:160] if text else ""
            out.append(f"  NOT SET  {label}: {soft or last}")
            failed = failed or required

    c, t = gh("api", "-X", "PUT", f"repos/{repo}/vulnerability-alerts")
    step("Dependabot alerts", c, t)
    c, t = gh("api", "-X", "PUT", f"repos/{repo}/automated-security-fixes")
    step("Dependabot security updates", c, t)
    c, t = gh("api", "-X", "PUT", f"repos/{repo}/private-vulnerability-reporting")
    step("private vulnerability reporting", c, t, required=False,
         soft="GitHub offers it on public repositories only" if "404" in t else "")
    # A fork pull request's workflows run only after someone with write access
    # approves them, for every outside contributor: "first-time contributors only"
    # (GitHub's default) trusts anyone who once landed a typo fix. Private
    # repositories refuse the setting (forks of them do not run workflows).
    # Fail closed: a visibility that cannot be read is NOT SET, never a silent skip.
    label = "fork PR workflows need approval (all outside contributors)"
    c, vis = gh("api", f"repos/{repo}", "--jq", ".visibility")
    if c != 0 or vis.strip() not in ("public", "private", "internal"):
        step(label, 1, vis, soft=f"could not read the repository's visibility ({vis.strip()[:80] or c})")
    elif vis.strip() == "public":
        c, t = gh("api", "-X", "PUT", f"repos/{repo}/actions/permissions/fork-pr-contributor-approval",
                  "-f", f"approval_policy={FORK_APPROVAL}")
        step(label, c, t)
    c, t = gh("label", "create", "no-ai-review", "-R", repo, "-c", "ededed", "--force",
              "-d", "Skip all automated AI code review on this PR")
    step("label no-ai-review", c, t, required=False)
    if with_ruleset:
        # Skip only when the rules that apply to the default branch already require a
        # PR and every check: an inherited ruleset may cover tags or another branch.
        c, branch = gh("api", f"repos/{repo}", "--jq", ".default_branch")
        c2, rules = gh("api", f"repos/{repo}/rules/branches/{branch.strip()}") if c == 0 else (1, "")
        if c2 == 0 and ruleset_covers(rules)[0]:
            out.append("  kept     ruleset: the default branch already requires a PR and the checks")
        else:
            c, t = gh("api", "-X", "POST", f"repos/{repo}/rulesets", "--input", "-", stdin=ruleset_body())
            step(f"branch ruleset (PR + {len(CHECKS)} checks, admin bypass)", c, t)
    return out, failed


def report_settings(repo: str, with_ruleset: bool):
    """Apply and print the settings; exit 1 when a required one was not set."""
    lines, failed = apply_settings(repo, with_ruleset)
    for ln in lines:
        print(ln)
    if failed:
        sys.exit(f"\nrefused to call {repo} done: a required setting is NOT SET (above). "
                 "Report it; the repository itself exists.")


def ruleset_covers(rules_json: str):
    """(ok, detail) for the JSON of GET repos/{repo}/rules/branches/{branch}.

    ok only when a pull request is required and every required check is configured to
    come from GitHub Actions: a rule with no integration_id, or another one, lets any
    source that posts a status of that name satisfy it, so it does not count.
    """
    try:
        rules = json.loads(rules_json or "[]")
    except json.JSONDecodeError:
        return False, "could not read the branch rules"
    types = {r.get("type") for r in rules}
    have = {c.get("context") for r in rules if r.get("type") == "required_status_checks"
            for c in (r.get("parameters") or {}).get("required_status_checks", [])
            if c.get("integration_id") == ACTIONS_APP}
    missing = []
    if "pull_request" not in types:
        missing.append("no pull request rule")
    lacking = [c for c in CHECKS if c not in have]
    if lacking:
        missing.append("checks not required from GitHub Actions: " + ", ".join(lacking))
    return not missing, "; ".join(missing)


def cmd_check(a):
    repo = full_name(a.repo)
    c, t = gh("api", f"repos/{repo}", "--jq", "[.visibility, .default_branch, (.archived|tostring)] | @tsv")
    if c != 0:
        sys.exit(f"cannot read {repo}: {t.splitlines()[-1] if t else c}")
    vis, branch, archived = t.split("\t")
    print(f"{repo}: {vis}, default branch {branch}, archived {archived}")
    bad = 0

    def line(ok, label, detail=""):
        nonlocal bad
        bad += 0 if ok else 1
        print(f"  {'ok     ' if ok else 'MISSING'}  {label}{(' (' + detail + ')') if detail else ''}")

    c, t = gh("api", "-i", f"repos/{repo}/vulnerability-alerts")
    status = t.splitlines()[0] if t else ""
    line(" 204" in status, "Dependabot alerts", "" if " 204" in status else status)
    c, t = gh("api", f"repos/{repo}/automated-security-fixes", "--jq", ".enabled")
    line(t.strip() == "true", "Dependabot security updates")
    c, t = gh("api", f"repos/{repo}/private-vulnerability-reporting", "--jq", ".enabled")
    if vis == "public":
        line(t.strip() == "true", "private vulnerability reporting")
        c, t = gh("api", f"repos/{repo}/actions/permissions/fork-pr-contributor-approval",
                  "--jq", ".approval_policy")
        line(t.strip() == FORK_APPROVAL, "fork PR workflows need approval (all outside contributors)",
             "" if t.strip() == FORK_APPROVAL else (t.strip() or "unreadable"))
    else:
        print("  n/a      private vulnerability reporting (public repositories only)")
        print("  n/a      fork PR workflow approval (public repositories only)")
    # The rules that actually apply to the default branch, from every active ruleset:
    # any active ruleset is not enough (it may cover tags or another branch).
    c, t = gh("api", f"repos/{repo}/rules/branches/{branch}")
    ok, detail = ruleset_covers(t if c == 0 else "[]")
    line(ok, f"ruleset on {branch}: PR + required checks", detail)
    for path in (".github/CODEOWNERS", ".github/workflows/security.yml", ".github/dependabot.yml",
                 "Scripts/githooks/pre-commit", "AGENTS.md"):
        c, _ = gh("api", f"repos/{repo}/contents/{path}", "--jq", ".path")
        line(c == 0, path)
    sys.exit(1 if bad else 0)


def cmd_create(a):
    repo = full_name(a.repo)
    name = repo.split("/")[1]
    parent = Path(a.dir) if a.dir else (root() / "Web" if a.kind == "site" else root())
    dest = parent / name
    vis = "public" if a.public else "private"
    if exists(repo):
        sys.exit(f"refused: {repo} already exists on GitHub. Use 'check {repo}' or 'adopt'.")
    if dest.exists():
        sys.exit(f"refused: {dest} already exists. Is this an existing project? Use 'adopt {dest}'.")
    c, sha = gh("api", f"repos/{TEMPLATE}/commits/HEAD", "--jq", ".sha")
    if c != 0:
        sys.exit(f"cannot read the template: {sha}")
    sha = sha.strip().lower()
    # The template's files land on the default branch unreviewed, so pin what you trust.
    # A pinned create never uses `gh repo create --template` (which copies whatever HEAD
    # is at that moment): it builds the pinned commit's content locally, checks it, and
    # only then creates an empty repository and pushes exactly that content.
    pinned = os.environ.get("NEW_REPO_TEMPLATE_SHA", "").strip().lower()
    if pinned:
        print(f"create {repo} ({vis}) from {TEMPLATE}@{pinned[:12]} (pinned)"
              + ("" if sha == pinned else f"; the template has moved on to {sha[:12]}: "
                 "review its new commits before updating the pin"))
    else:
        print(f"create {repo} ({vis}) from {TEMPLATE}@{sha[:7]} "
              "(unpinned: set NEW_REPO_TEMPLATE_SHA to pin it)")
    print(f"  clone to {dest}")
    print("  then: Dependabot alerts + security updates, private vulnerability reporting,")
    print("        fork PR workflow approval for all outside contributors (public only),")
    print(f"        label no-ai-review, branch ruleset (PR + {len(CHECKS)} checks, admin bypass)")
    if not a.apply:
        print("dry run. Add --apply to do it.")
        sys.exit(10)
    parent.mkdir(parents=True, exist_ok=True)  # e.g. Web/ under a fresh root
    if pinned:
        create_from_pin(repo, vis, dest, pinned)
    else:
        c, t = run(["gh", "repo", "create", repo, f"--{vis}", "--template", TEMPLATE, "--clone"],
                   cwd=str(parent))
        if c != 0:
            sys.exit(f"gh repo create failed:\n{t}")
        print("created and cloned.")
    c, t = run(["git", "-C", str(dest), "config", "--get", "core.hooksPath"])
    print(f"  hook     core.hooksPath = {t or '(unset: the secret hook will NOT run here; run Scripts/githooks/install.sh)'}")
    report_settings(repo, with_ruleset=True)
    print(f"\nNext (SKILL.md, 'After create'): branch in {dest}, do the setup PR, then the project's code as a PR.")


def create_from_pin(repo: str, vis: str, dest: Path, pinned: str):
    """Make dest hold exactly the pinned template content, then create and push.

    Nothing reaches GitHub until the fetched commit's tree matches the pin's tree:
    a fetch that brings anything else refuses before the repository exists.
    """
    g = ["git", "-C", str(dest)]
    c, want = gh("api", f"repos/{TEMPLATE}/git/commits/{pinned}", "--jq", ".tree.sha")
    if c != 0:
        sys.exit(f"refused: cannot read the pinned commit {pinned[:12]} of {TEMPLATE}: {want}")
    dest.mkdir(parents=True)
    for cmd in (["git", "init", "-q", "-b", "main", str(dest)],
                g + ["fetch", "-q", "--depth", "1", f"https://github.com/{TEMPLATE}.git", pinned]):
        c, t = run(cmd)
        if c != 0:
            sys.exit(f"refused: {' '.join(cmd[:4])} failed, nothing was created on GitHub:\n{t}")
    c, got = run(g + ["rev-parse", "FETCH_HEAD^{tree}"])
    if c != 0 or got.strip() != want.strip():
        sys.exit(f"refused: the fetched template content is not the pinned commit {pinned[:12]}; "
                 "nothing was created on GitHub.")
    # One fresh commit holding the pinned tree, like GitHub's own template copy.
    c, commit = run(g + ["commit-tree", got.strip(), "-m", f"Initial commit from {TEMPLATE}@{pinned[:12]}"])
    if c != 0:
        sys.exit(f"refused: could not commit the template content (is git user.name/email set?):\n{commit}")
    c, t = run(g + ["reset", "-q", "--hard", commit.strip()])
    if c != 0:
        sys.exit(f"refused: could not check out the template content:\n{t}")
    print(f"  content  pinned template {pinned[:12]} built locally")
    c, t = run(["gh", "repo", "create", repo, f"--{vis}"])
    if c != 0:
        sys.exit(f"gh repo create failed:\n{t}")
    run(g + ["remote", "add", "origin", origin_url(repo)])
    require_push_urls(dest, repo)
    # Push the recorded commit, not whatever `main` names by then.
    c, t = run(g + ["push", "-q", "origin", f"{commit.strip()}:refs/heads/main"])
    if c != 0:
        sys.exit(f"git push failed ({repo} exists and is empty; {dest} holds the content):\n{t}")
    run(g + ["branch", "-q", "--set-upstream-to=origin/main", "main"])
    print("created and pushed.")


def origin_url(repo: str) -> str:
    """The origin URL in the protocol gh is set to use (ssh or https), as `gh repo
    create --clone` would pick it, so a push uses the credential the user has."""
    c, proto = gh("config", "get", "git_protocol", "-h", "github.com")
    if c == 0 and proto.strip() == "ssh":
        return f"git@github.com:{repo}.git"
    return f"https://github.com/{repo}.git"


def require_push_urls(path: Path, repo: str):
    """Exit unless every URL a push to origin would use is github.com/<repo>.

    `get-url --push --all` applies pushurl and insteadOf / pushInsteadOf rewrites.
    A refused URL is shown with any credential redacted.
    """
    c, urls = run(["git", "-C", str(path), "remote", "get-url", "--push", "--all", "origin"])
    urls = [u.strip() for u in urls.splitlines() if u.strip()] if c == 0 else []
    if not urls or not all(origin_is(u, repo) for u in urls):
        shown = ", ".join(redact_url(u) for u in urls) or "missing"
        sys.exit(f"refused: every push URL of origin must be {repo}; they are {shown}. "
                 "Nothing was pushed.")


def find_gitleaks():
    exe = shutil.which("gitleaks")
    if exe:
        return exe
    for cand in (Path.home() / ".local/bin/gitleaks", Path.home() / ".local/bin/gitleaks.exe"):
        if cand.exists():
            return str(cand)
    return None


def cmd_adopt(a):
    path = Path(a.path).resolve()
    c, top = run(["git", "-C", str(path), "rev-parse", "--show-toplevel"])
    if c != 0:
        sys.exit(f"refused: {path} is not a git repository")
    if Path(top).resolve() != path:
        sys.exit(f"refused: {path} is inside the repository at {top}. Adopt that folder instead.")
    c, local_only = run(["git", "-C", str(path), "config", "--local", "--get", "setup-history.localOnly"])
    if path.name == ".claude-setup-history" or local_only.strip() == "true":
        sys.exit(f"refused: {path} is the private undo log of /getting-started apply. "
                 "It holds copies of config files and must stay on this machine.")
    repo = full_name(a.name or path.name)  # the folder's own name unless told otherwise
    vis = "public" if a.public else "private"
    c, remotes = run(["git", "-C", str(path), "remote"])
    if a.resume:
        # Finish an adopt whose push failed: origin exists and must be this repo.
        require_push_urls(path, repo)
    elif remotes.strip():
        sys.exit(f"refused: {path} already has a remote ({', '.join(remotes.split())}). "
                 "If an earlier adopt failed while pushing, run it again with --resume.")
    elif exists(repo):
        sys.exit(f"refused: {repo} already exists on GitHub. Pass --name OWNER/NAME for a different one.")
    refs = snapshot_refs(path)
    if not refs:
        sys.exit(f"refused: {path} has no branches or tags to push.")
    print(f"adopt {path} as {repo} ({vis}): {len(refs)} branches and tags"
          + (" (resume)" if a.resume else ""))
    scan_refs(path, refs)
    if not a.apply:
        print("dry run. Add --apply to " + ("push" if a.resume else "create the repo and push") + ".")
        sys.exit(10)
    if not a.resume:
        c, t = run(["gh", "repo", "create", repo, f"--{vis}", "--source", str(path), "--remote", "origin"])
        if c != 0:
            sys.exit(f"gh repo create failed:\n{t}")
        # The new origin can still be rewritten by insteadOf config: check where a push goes.
        require_push_urls(path, repo)
    # Push exactly the objects that were scanned, never refs re-resolved after the scan.
    c, t = run(["git", "-C", str(path), "push", "origin", *[f"{sha}:{ref}" for sha, ref in refs]])
    if c != 0:
        sys.exit(f"git push failed (the GitHub repo {repo} exists):\n{t}\n\n"
                 f"Once the cause is fixed, finish with the same command plus --resume; it scans "
                 f"again, pushes, and applies the settings.")
    c, branch = run(["git", "-C", str(path), "rev-parse", "--abbrev-ref", "HEAD"])
    run(["git", "-C", str(path), "branch", "--set-upstream-to", f"origin/{branch}"])
    print("pushed.")
    report_settings(repo, with_ruleset=False)
    print("\nNo ruleset yet: its required checks do not exist in this repo. Adopt the template's files")
    print("with agent-guide section 4 as a PR, then run 'check'.")


def redact_url(url: str) -> str:
    """url with any user:password@ part replaced, so an error never prints a credential."""
    return re.sub(r"^([a-z][a-z0-9+.-]*://)[^/@?#]*@", r"\g<1>***@", url.strip(), flags=re.IGNORECASE)


def origin_is(url: str, repo: str) -> bool:
    """True when url is a github.com URL for repo (https or ssh form)."""
    return bool(re.fullmatch(rf"(https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                             rf"{re.escape(repo)}(\.git)?/?", url.strip(), re.IGNORECASE))


def snapshot_refs(path: Path):
    """[(object id, ref name)] for every local branch and tag, read once.

    Refuses a ref that does not lead to a commit (a tag on a blob or tree): the history
    scan starts from commits only, so it would push an object nobody scanned.
    """
    c, t = run(["git", "-C", str(path), "for-each-ref",
                "--format=%(objectname) %(objecttype) %(*objecttype) %(refname)",
                "refs/heads", "refs/tags"])
    if c != 0:
        sys.exit(f"refused: cannot list the refs of {path}:\n{t}")
    refs, bad = [], []
    for ln in t.splitlines():
        if not ln.strip():
            continue
        oid, kind, peeled, name = ln.split(" ", 3)
        target = peeled or kind  # an annotated tag peels to its target's type
        if target != "commit":
            bad.append(f"{name} ({target})")
        refs.append((oid, name))
    if bad:
        sys.exit("refused: these refs do not point at a commit, so the history scan would "
                 "not cover what they publish: " + ", ".join(bad) + ". Remove them or "
                 "point them at a commit, then run adopt again.")
    return refs


def scan_refs(path: Path, refs):
    """gitleaks over the history reachable from exactly these objects; exit unless clean."""
    exe = find_gitleaks()
    if not exe:
        sys.exit("refused: gitleaks not found on PATH or in ~/.local/bin. No scan, no push.")
    shas = sorted({sha for sha, _ in refs})
    # A non-empty --log-opts replaces gitleaks' own defaults, so ask for merge patches and
    # text patches explicitly (same options as the security workflow): otherwise a secret
    # added while resolving a merge, or in a `-diff` path, is never scanned.
    # GIT_NO_REPLACE_OBJECTS: with `git replace` refs, git log would show the replacement
    # while the push sends the original commits, so the scan must read the originals.
    c, t = run([exe, "git", "--no-banner", "--redact", "--exit-code", "3",
                "--log-opts=" + " ".join(shas) + " --diff-merges=first-parent --text", str(path)],
               env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"})
    if c == 3:
        sys.exit("refused: gitleaks found secrets in the history (values redacted):\n" + t[-3000:] +
                 "\nNothing was pushed. Rotation and any history rewrite are the user's call.")
    if c != 0:
        sys.exit(f"refused: the gitleaks scan errored (exit {c}), so it proves nothing:\n{t[-1500:]}")
    print("  gitleaks: full history of these refs is clean")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="verb", required=True)
    c = sub.add_parser("create")
    c.add_argument("repo")
    c.add_argument("--kind", choices=["app", "site"], default="app")
    c.add_argument("--dir")
    c.add_argument("--public", action="store_true")
    c.add_argument("--apply", action="store_true")
    c.set_defaults(fn=cmd_create)
    d = sub.add_parser("adopt")
    d.add_argument("path")
    d.add_argument("--name")
    d.add_argument("--public", action="store_true")
    d.add_argument("--resume", action="store_true",
                   help="finish an adopt whose push failed (origin already set)")
    d.add_argument("--apply", action="store_true")
    d.set_defaults(fn=cmd_adopt)
    k = sub.add_parser("check")
    k.add_argument("repo")
    k.set_defaults(fn=cmd_check)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
