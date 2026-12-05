#!/usr/bin/env python3
"""new_repo.py: create or adopt a GitHub repository the house way.

Verbs (read-only until --apply):
  create OWNER/NAME [--kind app|site] [--dir PATH] [--public] [--apply]
      New repo from the secure template (NEW_REPO_TEMPLATE), private by default,
      cloned locally, with the settings a template cannot carry.
  adopt PATH [--name OWNER/NAME] [--public] [--apply]
      Put an existing local-only repository on GitHub: full-history gitleaks
      scan first, then create the private repo and push every branch and tag.
  check OWNER/NAME
      Read-only audit of the settings (agent-guide section 11, S1 to S3).

Exit codes: 0 done / nothing to do, 1 refused or failed, 10 dry run with work pending.
Stdlib + gh + git (+ gitleaks for adopt). No secret value is ever printed:
gitleaks runs with --redact.

Configuration (environment variables, all optional):
  NEW_REPO_TEMPLATE  template repository, OWNER/NAME
                     (default: Chameleon-Labs-LLC/secure-repo-template, a public one)
  NEW_REPO_TEMPLATE_SHA  the template commit you reviewed; create refuses on drift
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


def run(cmd, cwd=None, stdin=None):
    """Run a command; never raises on a non-zero exit.

    Returns (code, text): stdout alone on success, so a warning on stderr can never be
    read as a result; stdout and stderr together on failure, for the message.
    """
    if cwd is not None and not Path(cwd).is_dir():
        return 1, f"folder not found: {cwd}"
    try:
        r = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True,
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
    """Settings a template does not copy. Each line reports ok / NOT SET with the reason."""
    out = []

    def step(label, code, text, soft=""):
        if code == 0:
            out.append(f"  ok       {label}")
        else:
            last = text.splitlines()[-1][:160] if text else ""
            out.append(f"  NOT SET  {label}: {soft or last}")

    c, t = gh("api", "-X", "PUT", f"repos/{repo}/vulnerability-alerts")
    step("Dependabot alerts", c, t)
    c, t = gh("api", "-X", "PUT", f"repos/{repo}/automated-security-fixes")
    step("Dependabot security updates", c, t)
    c, t = gh("api", "-X", "PUT", f"repos/{repo}/private-vulnerability-reporting")
    step("private vulnerability reporting", c, t,
         soft="GitHub offers it on public repositories only" if "404" in t else "")
    c, t = gh("label", "create", "no-ai-review", "-R", repo, "-c", "ededed", "--force",
              "-d", "Skip all automated AI code review on this PR")
    step("label no-ai-review", c, t)
    if with_ruleset:
        c, t = gh("api", f"repos/{repo}/rulesets", "--jq", "length")
        if c == 0 and t.strip() not in ("", "0"):
            out.append("  kept     ruleset: one already exists, not adding a second")
        else:
            c, t = gh("api", "-X", "POST", f"repos/{repo}/rulesets", "--input", "-", stdin=ruleset_body())
            step("branch ruleset (PR + 7 checks, admin bypass)", c, t)
    return out


def ruleset_covers(rules_json: str):
    """(ok, detail) for the JSON of GET repos/{repo}/rules/branches/{branch}.

    ok only when a pull request is required and every required check is configured.
    """
    try:
        rules = json.loads(rules_json or "[]")
    except json.JSONDecodeError:
        return False, "could not read the branch rules"
    types = {r.get("type") for r in rules}
    have = {c.get("context") for r in rules if r.get("type") == "required_status_checks"
            for c in (r.get("parameters") or {}).get("required_status_checks", [])}
    missing = []
    if "pull_request" not in types:
        missing.append("no pull request rule")
    lacking = [c for c in CHECKS if c not in have]
    if lacking:
        missing.append("checks not required: " + ", ".join(lacking))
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
    else:
        print("  n/a      private vulnerability reporting (public repositories only)")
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
    # The template's files land on the default branch unreviewed, so pin what you trust.
    pinned = os.environ.get("NEW_REPO_TEMPLATE_SHA", "").strip().lower()
    if pinned and sha.strip().lower() != pinned:
        sys.exit(f"refused: {TEMPLATE} is at {sha[:12]}, not the pinned NEW_REPO_TEMPLATE_SHA "
                 f"{pinned[:12]}. Review the template's new commits, then update the pin.")
    print(f"create {repo} ({vis}) from {TEMPLATE}@{sha[:7]}"
          + ("" if pinned else " (unpinned: set NEW_REPO_TEMPLATE_SHA to pin it)"))
    print(f"  clone to {dest}")
    print("  then: Dependabot alerts + security updates, private vulnerability reporting,")
    print("        label no-ai-review, branch ruleset (PR + 7 checks, admin bypass)")
    if not a.apply:
        print("dry run. Add --apply to do it.")
        sys.exit(10)
    parent.mkdir(parents=True, exist_ok=True)  # e.g. Web/ under a fresh root
    c, t = run(["gh", "repo", "create", repo, f"--{vis}", "--template", TEMPLATE, "--clone"], cwd=str(parent))
    if c != 0:
        sys.exit(f"gh repo create failed:\n{t}")
    print("created and cloned.")
    for ln in apply_settings(repo, with_ruleset=True):
        print(ln)
    c, t = run(["git", "-C", str(dest), "config", "--get", "core.hooksPath"])
    print(f"  hook     core.hooksPath = {t or '(unset: the secret hook will NOT run here; run Scripts/githooks/install.sh)'}")
    print(f"\nNext (SKILL.md, 'After create'): branch in {dest}, do the setup PR, then the project's code as a PR.")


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
    c, remotes = run(["git", "-C", str(path), "remote"])
    if remotes.strip():
        sys.exit(f"refused: {path} already has a remote ({', '.join(remotes.split())}). Nothing to adopt.")
    repo = full_name(a.name or path.name)  # the folder's own name unless told otherwise
    vis = "public" if a.public else "private"
    if exists(repo):
        sys.exit(f"refused: {repo} already exists on GitHub. Pass --name OWNER/NAME for a different one.")
    c, n = run(["git", "-C", str(path), "rev-list", "--all", "--count"])
    print(f"adopt {path} as {repo} ({vis}): {n} commits, all branches and tags")
    exe = find_gitleaks()
    if not exe:
        sys.exit("refused: gitleaks not found on PATH or in ~/.local/bin. No scan, no push.")
    # A non-empty --log-opts replaces gitleaks' own defaults, so ask for merge patches and
    # text patches explicitly (same options as the security workflow): otherwise a secret
    # added while resolving a merge, or in a `-diff` path, is never scanned.
    c, t = run([exe, "git", "--no-banner", "--redact", "--exit-code", "3",
                "--log-opts=--all --diff-merges=first-parent --text", str(path)])
    if c == 3:
        sys.exit("refused: gitleaks found secrets in the history (values redacted):\n" + t[-3000:] +
                 "\nNothing was pushed. Rotation and any history rewrite are the user's call.")
    if c != 0:
        sys.exit(f"refused: the gitleaks scan errored (exit {c}), so it proves nothing:\n{t[-1500:]}")
    print("  gitleaks: full history clean")
    if not a.apply:
        print("dry run. Add --apply to create the repo and push.")
        sys.exit(10)
    c, t = run(["gh", "repo", "create", repo, f"--{vis}", "--source", str(path), "--remote", "origin"])
    if c != 0:
        sys.exit(f"gh repo create failed:\n{t}")
    for what in ("--all", "--tags"):
        c, t = run(["git", "-C", str(path), "push", "origin", what])
        if c != 0:
            # 'adopt' refuses a repo with a remote, so it cannot be re-run: say how to finish.
            sys.exit(f"git push {what} failed (the GitHub repo {repo} exists and is {vis}):\n{t}\n\n"
                     f"The history was scanned clean. To finish, once the cause is fixed:\n"
                     f"  git -C \"{path}\" push origin --all && git -C \"{path}\" push origin --tags\n"
                     f"then run 'check {repo}'.")
    c, branch = run(["git", "-C", str(path), "rev-parse", "--abbrev-ref", "HEAD"])
    run(["git", "-C", str(path), "branch", "--set-upstream-to", f"origin/{branch}"])
    print("pushed.")
    for ln in apply_settings(repo, with_ruleset=False):
        print(ln)
    print("\nNo ruleset yet: its required checks do not exist in this repo. Adopt the template's files")
    print("with agent-guide section 4 as a PR, then run 'check'.")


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
    d.add_argument("--apply", action="store_true")
    d.set_defaults(fn=cmd_adopt)
    k = sub.add_parser("check")
    k.add_argument("repo")
    k.set_defaults(fn=cmd_check)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
