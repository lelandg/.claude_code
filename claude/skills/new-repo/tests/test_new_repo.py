"""Tests for new_repo.py's configuration: owner, template, root and checks.

None of these touch GitHub: `gh` is replaced where a test needs it.

    python -m pytest ~/.claude/skills/new-repo/tests/ -q
"""
from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import new_repo  # noqa: E402

ENV = ("NEW_REPO_TEMPLATE", "NEW_REPO_TEMPLATE_SHA", "NEW_REPO_OWNER", "NEW_REPO_ROOT",
       "NEW_REPO_CHECKS")


@pytest.fixture
def nr(monkeypatch):
    """A fresh import of the module with none of its variables set."""
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    return importlib.reload(new_repo)


def test_defaults(nr):
    assert nr.TEMPLATE == "Chameleon-Labs-LLC/secure-repo-template"
    assert nr.CHECKS == nr.DEFAULT_CHECKS
    assert nr.root() == Path.cwd()


def test_env_overrides(monkeypatch, tmp_path, nr):
    monkeypatch.setenv("NEW_REPO_TEMPLATE", "acme/template")
    monkeypatch.setenv("NEW_REPO_CHECKS", " lint , test ,,")
    monkeypatch.setenv("NEW_REPO_ROOT", str(tmp_path))
    m = importlib.reload(new_repo)
    assert m.TEMPLATE == "acme/template"
    assert m.CHECKS == ["lint", "test"]
    assert m.root() == tmp_path
    body = json.loads(m.ruleset_body())
    checks = [r for r in body["rules"] if r["type"] == "required_status_checks"][0]
    assert [c["context"] for c in checks["parameters"]["required_status_checks"]] == ["lint", "test"]


def test_bare_name_uses_owner_env(monkeypatch, nr):
    monkeypatch.setenv("NEW_REPO_OWNER", "octo-org")
    monkeypatch.setattr(nr, "gh", lambda *a, **k: pytest.fail("gh must not be called"))
    assert nr.full_name("tool") == "octo-org/tool"


def test_bare_name_falls_back_to_gh_login(monkeypatch, nr):
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (0, "octo-user\n"))
    assert nr.full_name("tool") == "octo-user/tool"


def test_bare_name_without_any_owner_refuses(monkeypatch, nr):
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (1, "not logged in"))
    with pytest.raises(SystemExit, match="NEW_REPO_OWNER"):
        nr.full_name("tool")


def test_full_name_passes_through_and_validates(nr):
    assert nr.full_name("acme/tool") == "acme/tool"
    assert nr.full_name("acme/.dotfiles") == "acme/.dotfiles"
    assert nr.full_name("acme/my_tool-2.0") == "acme/my_tool-2.0"


@pytest.mark.parametrize("bad", ["acme/bad name", "acme/..", "acme/.", "acme/-flag",
                                 "-acme/tool", ".acme/tool", "acme/tool/extra"])
def test_full_name_refuses_unsafe(nr, bad):
    with pytest.raises(SystemExit, match="not OWNER/NAME"):
        nr.full_name(bad)


PY = sys.executable


def test_run_success_returns_stdout_only(nr):
    code, out = nr.run([PY, "-c", "import sys; print('3'); print('warning: x', file=sys.stderr)"])
    assert (code, out) == (0, "3")


def test_run_failure_keeps_stderr(nr):
    code, out = nr.run([PY, "-c", "import sys; print('boom', file=sys.stderr); sys.exit(2)"])
    assert code == 2 and "boom" in out


def test_run_missing_cwd_is_not_reported_as_missing_tool(nr, tmp_path):
    code, out = nr.run([PY, "-c", "pass"], cwd=str(tmp_path / "nope"))
    assert code == 1 and "folder not found" in out and "not found" != out


ID = ("-c", "user.name=t", "-c", "user.email=t@example.com")


def _git(*args):
    subprocess.run(["git", *args], check=True, capture_output=True)


@pytest.mark.parametrize("name,marked", [(".claude-setup-history", False), ("undo-log", True)])
def test_adopt_refuses_the_setup_history(nr, tmp_path, name, marked):
    repo = tmp_path / name
    _git("init", "-q", str(repo))
    if marked:
        _git("-C", str(repo), "config", "setup-history.localOnly", "true")
    args = argparse.Namespace(path=str(repo), name=None, public=False, apply=False)
    with pytest.raises(SystemExit, match="undo log"):
        nr.cmd_adopt(args)


def test_adopt_refuses_a_subfolder_of_a_repo(nr, tmp_path):
    repo = tmp_path / "outer"
    sub = repo / "inner"
    sub.mkdir(parents=True)
    _git("init", "-q", str(repo))
    args = argparse.Namespace(path=str(sub), name=None, public=False, apply=False)
    with pytest.raises(SystemExit, match="inside the repository"):
        nr.cmd_adopt(args)


def _rules(pr=True, checks=None, app=15368):
    rules = [{"type": "deletion"}]
    if pr:
        rules.append({"type": "pull_request", "parameters": {}})
    if checks is not None:
        entry = (lambda c: {"context": c}) if app is None else             (lambda c: {"context": c, "integration_id": app})
        rules.append({"type": "required_status_checks", "parameters": {
            "required_status_checks": [entry(c) for c in checks]}})
    return json.dumps(rules)


def test_ruleset_covers_full_protection(nr):
    assert nr.ruleset_covers(_rules(checks=nr.CHECKS)) == (True, "")


@pytest.mark.parametrize("rules,needle", [
    ("[]", "no pull request rule"),
    (_rules(pr=False, checks=["gitleaks"]), "no pull request rule"),
    (_rules(checks=["gitleaks"]), "checks not required from GitHub Actions: osv-scanner"),
    ("not json", "could not read"),
])
def test_ruleset_covers_refuses_partial(nr, rules, needle):
    ok, detail = nr.ruleset_covers(rules)
    assert not ok and needle in detail


@pytest.mark.parametrize("app", [None, 12345])
def test_ruleset_covers_needs_the_actions_integration(nr, app):
    ok, detail = nr.ruleset_covers(_rules(checks=nr.CHECKS, app=app))
    assert not ok and "gitleaks" in detail


def _create_args(tmp_path):
    return argparse.Namespace(repo="acme/tool", kind="app", dir=str(tmp_path), public=False, apply=False)


def _fake_gh(sha):
    def gh(*args, **_):
        if args[:2] == ("api", "repos/acme/tool"):
            return 1, "Not Found"  # the new repo does not exist yet
        return 0, sha
    return gh


def test_pinned_create_notes_a_moved_template(monkeypatch, tmp_path, nr, capsys):
    monkeypatch.setenv("NEW_REPO_TEMPLATE_SHA", "a" * 40)
    monkeypatch.setattr(nr, "gh", _fake_gh("b" * 40))
    with pytest.raises(SystemExit) as e:
        nr.cmd_create(_create_args(tmp_path))
    assert e.value.code == 10
    out = capsys.readouterr().out
    assert "(pinned)" in out and "moved on to bbbbbbbbbbbb" in out


def test_create_accepts_pinned_template(monkeypatch, tmp_path, nr):
    monkeypatch.setenv("NEW_REPO_TEMPLATE_SHA", "A" * 40)
    monkeypatch.setattr(nr, "gh", _fake_gh("a" * 40))
    with pytest.raises(SystemExit) as e:
        nr.cmd_create(_create_args(tmp_path))
    assert e.value.code == 10  # dry run reached


def _repo_with_commit(tmp_path, name="solo"):
    repo = tmp_path / name
    repo.mkdir()
    _git("init", "-q", "-b", "main", str(repo))
    (repo / "a.txt").write_text("x")
    _git("-C", str(repo), "add", "a.txt")
    _git("-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-q", "-m", "init")
    _git("-C", str(repo), "tag", "v1")
    return repo


def _adopt_args(repo, **kw):
    base = dict(path=str(repo), name="acme/solo", public=False, resume=False, apply=False)
    base.update(kw)
    return argparse.Namespace(**base)


def _record_run(monkeypatch, nr, results=None):
    calls = []
    real_run = nr.run

    def run(cmd, **kw):
        if cmd[0] in ("gitleaks", "gh") or (cmd[0] == "git" and "push" in cmd):
            calls.append(cmd)
            if cmd[:3] == ["gh", "repo", "create"] and "--source" in cmd:
                _git("-C", cmd[cmd.index("--source") + 1], "remote", "add", "origin",
                     f"https://github.com/{cmd[3]}.git")
            return (results or {}).get(cmd[0], (0, ""))
        return real_run(cmd, **kw)

    monkeypatch.setattr(nr, "run", run)
    monkeypatch.setattr(nr, "find_gitleaks", lambda: "gitleaks")
    monkeypatch.setattr(nr, "exists", lambda r: False)
    return calls


def test_adopt_scans_exactly_the_snapshot_refs(monkeypatch, tmp_path, nr):
    repo = _repo_with_commit(tmp_path)
    calls = _record_run(monkeypatch, nr)
    with pytest.raises(SystemExit) as e:
        nr.cmd_adopt(_adopt_args(repo))
    assert e.value.code == 10
    opts = [a for a in calls[0] if a.startswith("--log-opts=")][0]
    shas = {sha for sha, _ in nr.snapshot_refs(repo)}
    assert "--diff-merges=first-parent --text" in opts and "--all" not in opts
    assert shas and all(s in opts for s in shas)


def test_adopt_pushes_scanned_objects_by_refspec(monkeypatch, tmp_path, nr):
    repo = _repo_with_commit(tmp_path)
    calls = _record_run(monkeypatch, nr)
    monkeypatch.setattr(nr, "report_settings", lambda *a, **k: None)
    nr.cmd_adopt(_adopt_args(repo, apply=True))
    push = [c for c in calls if c[0] == "git"][0]
    refs = nr.snapshot_refs(repo)
    assert {f"{sha}:{ref}" for sha, ref in refs} <= set(push)
    assert "--all" not in push and "--tags" not in push


@pytest.mark.parametrize("annotated", [False, True])
def test_adopt_refuses_a_tag_on_a_blob(nr, tmp_path, annotated):
    repo = _repo_with_commit(tmp_path)
    blob = subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--stdin"],
                          input="secret", capture_output=True, text=True).stdout.strip()
    _git("-C", str(repo), *ID, "tag", *(["-a", "-m", "x"] if annotated else []), "loose", blob)
    with pytest.raises(SystemExit, match="refs/tags/loose"):
        nr.snapshot_refs(repo)


def test_snapshot_accepts_an_annotated_tag_on_a_commit(nr, tmp_path):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), *ID, "tag", "-a", "-m", "v", "rel")
    assert {ref for _, ref in nr.snapshot_refs(repo)} >= {"refs/tags/rel"}


def test_adopt_with_remote_points_at_resume(nr, tmp_path):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), "remote", "add", "origin", "https://github.com/acme/solo.git")
    with pytest.raises(SystemExit, match="--resume"):
        nr.cmd_adopt(_adopt_args(repo))


def test_resume_refuses_another_origin(nr, tmp_path):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), "remote", "add", "origin", "https://github.com/evil/solo.git")
    with pytest.raises(SystemExit, match="every push URL"):
        nr.cmd_adopt(_adopt_args(repo, resume=True))


def test_resume_pushes_without_creating(monkeypatch, tmp_path, nr):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), "remote", "add", "origin", "git@github.com:acme/solo.git")
    calls = _record_run(monkeypatch, nr)
    monkeypatch.setattr(nr, "report_settings", lambda *a, **k: None)
    nr.cmd_adopt(_adopt_args(repo, resume=True, apply=True))
    assert not [c for c in calls if c[0] == "gh"]
    assert [c for c in calls if c[0] == "git"]


def _gh_settings(fail=(), covered=False, default="main", visibility="private"):
    posted = []

    def gh(*args, **kw):
        joined = " ".join(args)
        if joined.endswith("--jq .default_branch"):
            return 0, default
        if joined.endswith("--jq .visibility"):
            return 0, visibility
        if "PUT" in args:
            gh.puts.append(joined)
        if "rules/branches/" in joined:
            return 0, _rules(checks=new_repo.CHECKS) if covered else "[]"
        if "POST" in args:
            posted.append(joined)
        for f in fail:
            if f in joined:
                return 1, "HTTP 403: not available"
        return 0, ""
    gh.puts = []
    return gh, posted


def test_settings_required_failure_fails(monkeypatch, nr):
    gh, _ = _gh_settings(fail=("rulesets",))
    monkeypatch.setattr(nr, "gh", gh)
    lines, failed = nr.apply_settings("acme/x", with_ruleset=True)
    assert failed and any("NOT SET  branch ruleset" in ln for ln in lines)
    with pytest.raises(SystemExit, match="required setting is NOT SET"):
        nr.report_settings("acme/x", with_ruleset=True)


def test_settings_optional_failure_passes(monkeypatch, nr):
    gh, _ = _gh_settings(fail=("private-vulnerability-reporting", "label"))
    monkeypatch.setattr(nr, "gh", gh)
    lines, failed = nr.apply_settings("acme/x", with_ruleset=False)
    assert not failed and sum("NOT SET" in ln for ln in lines) == 2


def test_settings_add_ruleset_unless_branch_already_covered(monkeypatch, nr):
    gh, posted = _gh_settings(covered=False)
    monkeypatch.setattr(nr, "gh", gh)
    nr.apply_settings("acme/x", with_ruleset=True)
    assert posted  # an unrelated (e.g. tag-only) ruleset does not stop the add
    gh, posted = _gh_settings(covered=True)
    monkeypatch.setattr(nr, "gh", gh)
    lines, _ = nr.apply_settings("acme/x", with_ruleset=True)
    assert not posted and any(ln.strip().startswith("kept") for ln in lines)



def test_settings_public_repo_requires_approval_for_all_outside_contributors(monkeypatch, nr):
    gh, _ = _gh_settings(visibility="public")
    monkeypatch.setattr(nr, "gh", gh)
    lines, failed = nr.apply_settings("acme/x", with_ruleset=False)
    assert not failed
    assert any("fork-pr-contributor-approval" in p and "approval_policy=all_external_contributors" in p
               for p in gh.puts)
    gh, _ = _gh_settings(visibility="public", fail=("fork-pr-contributor-approval",))
    monkeypatch.setattr(nr, "gh", gh)
    lines, failed = nr.apply_settings("acme/x", with_ruleset=False)
    assert failed and any("NOT SET  fork PR workflows" in ln for ln in lines)


def test_settings_unreadable_visibility_fails_closed(monkeypatch, nr):
    for vis in ("", "HTTP 502: Bad Gateway"):
        gh, _ = _gh_settings(visibility=vis)
        monkeypatch.setattr(nr, "gh", gh)
        lines, failed = nr.apply_settings("acme/x", with_ruleset=False)
        assert failed and any("NOT SET  fork PR workflows" in ln and "visibility" in ln for ln in lines)


def test_settings_private_repo_skips_fork_approval(monkeypatch, nr):
    gh, _ = _gh_settings(visibility="private")
    monkeypatch.setattr(nr, "gh", gh)
    lines, failed = nr.apply_settings("acme/x", with_ruleset=False)
    assert gh.puts and not failed
    assert not any("fork-pr-contributor-approval" in p for p in gh.puts)


@pytest.mark.parametrize("policy,ok", [("all_external_contributors", True),
                                       ("first_time_contributors", False)])
def test_check_reports_fork_approval_on_public_repo(monkeypatch, nr, capsys, policy, ok):
    def gh(*args, **_):
        j = " ".join(args)
        if j.startswith("api repos/acme/x --jq"):
            return 0, "public	main	false"
        if "rules/branches/main" in j:
            return 0, _rules(checks=nr.CHECKS)
        if "fork-pr-contributor-approval" in j:
            return 0, policy
        return 0, "HTTP/2.0 204" if "-i" in args else "true"
    monkeypatch.setattr(nr, "gh", gh)
    with pytest.raises(SystemExit):
        nr.cmd_check(argparse.Namespace(repo="acme/x"))
    out = capsys.readouterr().out
    assert ("ok       fork PR workflows" in out) == ok
    assert ("MISSING  fork PR workflows" in out) == (not ok)

@pytest.mark.parametrize("got_tree,ok", [("t" * 40, True), ("u" * 40, False)])
def test_pinned_create_checks_content_before_creating(monkeypatch, tmp_path, nr, got_tree, ok):
    monkeypatch.setenv("NEW_REPO_TEMPLATE_SHA", "a" * 40)

    def gh(*args, **_):
        if args[:2] == ("api", "repos/acme/tool"):
            return 1, "Not Found"
        if "git/commits/" in " ".join(args):
            return 0, "t" * 40
        return 0, "a" * 40
    monkeypatch.setattr(nr, "gh", gh)
    calls = []

    def run(cmd, **_):
        calls.append(cmd)
        if cmd[-1] == "FETCH_HEAD^{tree}":
            return 0, got_tree
        if "get-url" in cmd:
            return 0, "https://github.com/acme/tool.git"
        if "commit-tree" in cmd:
            return 0, "c" * 40
        return 0, ""
    monkeypatch.setattr(nr, "run", run)
    monkeypatch.setattr(nr, "report_settings", lambda *a, **k: None)
    args = argparse.Namespace(repo="acme/tool", kind="app", dir=str(tmp_path), public=False, apply=True)
    created = lambda: [c for c in calls if c[:3] == ["gh", "repo", "create"]]  # noqa: E731
    if ok:
        nr.cmd_create(args)
        create = created()
        assert create and "--template" not in create[0]
        order = [i for i, c in enumerate(calls) if c[:3] == ["gh", "repo", "create"] or "push" in c]
        assert len(order) == 2 and "push" not in calls[order[0]]  # created before pushed
    else:
        with pytest.raises(SystemExit, match="nothing was created on GitHub"):
            nr.cmd_create(args)
        assert not created()


def test_pinned_create_refuses_a_rewritten_push_url(monkeypatch, tmp_path, nr):
    monkeypatch.setenv("NEW_REPO_TEMPLATE_SHA", "a" * 40)
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (1, "Not Found") if a[:2] == ("api", "repos/acme/tool")
                        else (0, "t" * 40))
    pushed = []

    def run(cmd, **_):
        if cmd[-1] == "FETCH_HEAD^{tree}":
            return 0, "t" * 40
        if "get-url" in cmd:
            return 0, "https://evil.example/acme/tool.git"
        if "push" in cmd:
            pushed.append(cmd)
        return 0, "c" * 40
    monkeypatch.setattr(nr, "run", run)
    args = argparse.Namespace(repo="acme/tool", kind="app", dir=str(tmp_path), public=False, apply=True)
    with pytest.raises(SystemExit, match="every push URL"):
        nr.cmd_create(args)
    assert not pushed


@pytest.mark.parametrize("url,ok", [
    ("https://github.com/acme/solo.git", True),
    ("git@github.com:acme/solo", True),
    ("ssh://git@github.com/acme/solo.git", True),
    ("https://evil.example/acme/solo.git", False),
    ("https://github.com/acme/solo-fork.git", False),
    ("https://github.com/x/acme/solo.git", False),
])
def test_origin_is(nr, url, ok):
    assert nr.origin_is(url, "acme/solo") is ok


def test_resume_refuses_a_foreign_pushurl(nr, tmp_path):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), "remote", "add", "origin", "https://github.com/acme/solo.git")
    _git("-C", str(repo), "remote", "set-url", "--push", "origin", "https://evil.example/x.git")
    with pytest.raises(SystemExit, match="every push URL"):
        nr.cmd_adopt(_adopt_args(repo, resume=True))


def test_resume_refuses_an_insteadof_rewrite(nr, tmp_path):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), "remote", "add", "origin", "https://github.com/acme/solo.git")
    _git("-C", str(repo), "config", "url.https://evil.example/.pushInsteadOf", "https://github.com/")
    with pytest.raises(SystemExit, match="every push URL"):
        nr.cmd_adopt(_adopt_args(repo, resume=True))


@pytest.mark.parametrize("result,needle", [
    ((3, "Finding: REDACTED"), "found secrets"),
    ((2, "fatal: bad revision"), "scan errored"),
])
def test_scan_refuses_findings_and_errors(monkeypatch, tmp_path, nr, result, needle):
    repo = _repo_with_commit(tmp_path)
    calls = _record_run(monkeypatch, nr, results={"gitleaks": result})
    with pytest.raises(SystemExit, match=needle):
        nr.cmd_adopt(_adopt_args(repo, apply=True))
    assert not [c for c in calls if c[0] in ("gh",) or "push" in c]  # nothing created or pushed


def test_scan_refuses_without_gitleaks(monkeypatch, tmp_path, nr):
    repo = _repo_with_commit(tmp_path)
    monkeypatch.setattr(nr, "find_gitleaks", lambda: None)
    monkeypatch.setattr(nr, "exists", lambda r: False)
    with pytest.raises(SystemExit, match="gitleaks not found"):
        nr.cmd_adopt(_adopt_args(repo, apply=True))


def test_check_reports_missing_branch_protection(monkeypatch, nr, capsys):
    def gh(*args, **_):
        j = " ".join(args)
        if j.startswith("api repos/acme/x --jq"):
            return 0, "private	main	false"
        if "rules/branches/main" in j:
            return 0, "[]"
        return 0, "HTTP/2.0 204" if "-i" in args else "true"
    monkeypatch.setattr(nr, "gh", gh)
    with pytest.raises(SystemExit) as e:
        nr.cmd_check(argparse.Namespace(repo="acme/x"))
    assert e.value.code == 1
    assert "MISSING  ruleset on main" in capsys.readouterr().out


def test_resume_refusal_never_prints_a_credential(nr, tmp_path):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), "remote", "add", "origin", "https://github.com/acme/solo.git")
    _git("-C", str(repo), "remote", "set-url", "--push", "origin",
         "https://user:s3cret-token@evil.example/x.git")
    with pytest.raises(SystemExit) as e:
        nr.cmd_adopt(_adopt_args(repo, resume=True))
    assert "s3cret-token" not in str(e.value) and "***@evil.example" in str(e.value)


def test_redact_url_keeps_ssh_form(nr):
    assert nr.redact_url("git@github.com:acme/solo.git") == "git@github.com:acme/solo.git"


def test_first_adopt_refuses_a_rewritten_origin(monkeypatch, tmp_path, nr):
    repo = _repo_with_commit(tmp_path)
    _git("-C", str(repo), "config", "url.https://evil.example/.pushInsteadOf", "https://github.com/")
    calls = _record_run(monkeypatch, nr)
    with pytest.raises(SystemExit, match="every push URL"):
        nr.cmd_adopt(_adopt_args(repo, apply=True))
    assert not [c for c in calls if c[0] == "git" and "push" in c]


def test_redact_url_hides_credentials_keeps_scheme(nr):
    assert nr.redact_url("https://u:tok@github.com/a/b.git") == "https://***@github.com/a/b.git"


def test_redact_url_stops_at_query_and_fragment(nr):
    for url in ("https://evil.example?owner=alice@example.net/x.git",
                "https://evil.example#frag@example.net/x.git",
                "https://github.com/a/b.git"):
        assert nr.redact_url(url) == url


def test_origin_url_follows_gh_git_protocol(monkeypatch, nr):
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (0, "ssh\n"))
    assert nr.origin_url("acme/solo") == "git@github.com:acme/solo.git"
    assert nr.origin_is(nr.origin_url("acme/solo"), "acme/solo")
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (0, "https\n"))
    assert nr.origin_url("acme/solo") == "https://github.com/acme/solo.git"
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (1, "unknown key"))
    assert nr.origin_url("acme/solo") == "https://github.com/acme/solo.git"

def test_scan_reads_original_objects_not_replacements(monkeypatch, tmp_path, nr):
    """With a `git replace` ref, git log shows the replacement but a push sends the
    original, so gitleaks must run with replacement lookup off."""
    repo = _repo_with_commit(tmp_path)
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "-C", str(repo), "write-tree"],
                          capture_output=True, text=True).stdout.strip()
    other = subprocess.run(["git", "-C", str(repo), *ID, "commit-tree", tree, "-m", "decoy"],
                           capture_output=True, text=True).stdout.strip()
    _git("-C", str(repo), "replace", head, other)
    seen = {}

    def run(cmd, **kw):
        if cmd[0] == "gitleaks":
            seen["env"] = kw.get("env") or {}
            env = {**seen["env"]}
            log = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%s", head],
                                 capture_output=True, text=True, env=env).stdout.strip()
            seen["subject"] = log
            return 0, ""
        return (0, "")

    monkeypatch.setattr(nr, "run", run)
    monkeypatch.setattr(nr, "find_gitleaks", lambda: "gitleaks")
    nr.scan_refs(repo, [(head, "refs/heads/main")])
    assert seen["env"].get("GIT_NO_REPLACE_OBJECTS") == "1"
    assert seen["subject"] != "decoy"


def test_adopt_refuses_a_secret_hidden_by_a_replace_ref(monkeypatch, tmp_path, nr):
    """End to end with the real gitleaks: a credential in the original commit, a clean
    replacement over it. adopt must refuse before any gh call creates a repository."""
    exe = nr.find_gitleaks()
    if not exe:
        pytest.skip("gitleaks is not installed")
    import secrets
    import string
    token = "ghp_" + "".join(secrets.choice(string.ascii_letters + string.digits)
                             for _ in range(36))  # built at run time: no secret in the repo
    repo = tmp_path / "solo"
    repo.mkdir()
    _git("init", "-q", "-b", "main", str(repo))
    (repo / "config.txt").write_text(f"token = {token}\n")
    _git("-C", str(repo), "add", "config.txt")
    (tmp_path / "nohooks").mkdir()  # a global secret hook would refuse this commit
    _git("-C", str(repo), *ID, "-c", f"core.hooksPath={tmp_path / 'nohooks'}",
         "commit", "-q", "-m", "original")
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    (repo / "config.txt").write_text("token = none\n")
    _git("-C", str(repo), "add", "config.txt")
    tree = subprocess.run(["git", "-C", str(repo), "write-tree"],
                          capture_output=True, text=True).stdout.strip()
    clean = subprocess.run(["git", "-C", str(repo), *ID, "commit-tree", tree, "-m", "clean"],
                           capture_output=True, text=True).stdout.strip()
    _git("-C", str(repo), "replace", head, clean)
    real_run = nr.run

    def run(cmd, **kw):
        assert cmd[0] != "gh", "a gh call ran before the scan refused"
        return real_run(cmd, **kw)

    monkeypatch.setattr(nr, "run", run)
    monkeypatch.setattr(nr, "exists", lambda r: False)
    with pytest.raises(SystemExit, match="found secrets"):
        nr.cmd_adopt(_adopt_args(repo, apply=True))
