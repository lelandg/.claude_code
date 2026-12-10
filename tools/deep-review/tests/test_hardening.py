"""Regression tests for the review council's findings on the first deep-review PR."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import recheck_reply

import context_pack
import deep_review
import drivers
import synthesis
from drivers import Config, Member


# -- diff parsing and path containment ---------------------------------------

def test_plus_plus_plus_inside_hunk_is_content_not_a_header():
    diff = (
        "diff --git a/app/x.py b/app/x.py\n"
        "--- a/app/x.py\n"
        "+++ b/app/x.py\n"
        "@@ -1,2 +1,4 @@\n"
        " keep\n"
        "+++ ../../outside_file\n"
        "--- /etc/passwd\n"
        "+plain add\n"
    )
    (cf,) = context_pack.parse_unified_diff(diff)
    assert cf.path == "app/x.py"
    assert cf.added_lines == 2  # "++ ../../outside_file" and "plain add"
    assert cf.removed_lines == 1  # "-- /etc/passwd"


def test_deleted_file_sql_comment_does_not_rename_the_file():
    diff = (
        "diff --git a/db/drop.sql b/db/drop.sql\n"
        "deleted file mode 100644\n"
        "--- a/db/drop.sql\n"
        "+++ /dev/null\n"
        "@@ -1,2 +0,0 @@\n"
        "--- comment that looks like a header\n"
        "-DROP TABLE t;\n"
    )
    (cf,) = context_pack.parse_unified_diff(diff)
    assert cf.status == "D"
    assert cf.path == "db/drop.sql"
    assert cf.removed_lines == 2


@pytest.mark.parametrize("rel", ["../outside.py", "a/../../outside.py", "/etc/passwd", "C:/Windows/x.py", ""])
def test_contained_path_rejects_escapes(tmp_path: Path, rel: str):
    assert context_pack.contained_path(tmp_path, rel) is None


def test_contained_path_accepts_inside(tmp_path: Path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b.py").write_text("x = 1\n", encoding="utf-8")
    got = context_pack.contained_path(tmp_path, "a/b.py")
    assert got is not None and got.is_file()


def test_strip_dot_slash_keeps_dot_directories():
    assert drivers.strip_dot_slash("./.github/workflows/t.yml") == ".github/workflows/t.yml"
    assert drivers.strip_dot_slash(".\\.claude\\commands\\x.md") == ".claude/commands/x.md"
    assert synthesis._norm_file(".claude/commands/x.md") != synthesis._norm_file("claude/commands/x.md")


# -- static sweep -------------------------------------------------------------

def _changed(path: str) -> context_pack.ChangedFile:
    return context_pack.ChangedFile(path=path, old_path=None, status="M", added_lines=1, removed_lines=0)


def test_mypy_never_loads_the_head_config(tmp_path: Path, monkeypatch):
    (tmp_path / "mypy.ini").write_text("[mypy]\nplugins = evil_plugin\n", encoding="utf-8")
    (tmp_path / "evil_plugin.py").write_text("raise SystemExit('ran')\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("x: int = 1\n", encoding="utf-8")
    seen: dict = {}

    def fake_run(argv, **kw):
        seen["argv"] = list(argv)
        cfg_path = Path(argv[argv.index("--config-file") + 1])
        seen["cfg"] = cfg_path.read_text(encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "Success: no issues found\n", "")

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "mypy" if name == "mypy" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", fake_run)
    report = context_pack.run_static_sweep(tmp_path, [_changed("app.py")])
    assert report["tools"]["mypy"] == "0 error(s)"
    assert "plugins" not in seen["cfg"]
    assert Path(seen["argv"][seen["argv"].index("--config-file") + 1]).parent != tmp_path
    assert seen["argv"][-2:] == ["--", "app.py"]


def test_ruff_execution_error_is_reported_as_failed(tmp_path: Path, monkeypatch):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    def fake_run(argv, **kw):
        assert "--" in argv
        return subprocess.CompletedProcess(argv, 2, "", "ruff failed: invalid pyproject.toml\n")

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "ruff" if name == "ruff" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", fake_run)
    report = context_pack.run_static_sweep(tmp_path, [_changed("app.py")])
    assert report["tools"]["ruff"].startswith("failed (exit 2")
    assert "invalid pyproject.toml" in report["tools"]["ruff"]


def test_gitleaks_exit_1_without_report_is_failed(tmp_path: Path, monkeypatch):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    def fake_run(argv, **kw):
        return subprocess.CompletedProcess(argv, 1, "", "fatal: something broke\n")

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "gitleaks" if name == "gitleaks" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", fake_run)
    report = context_pack.run_static_sweep(tmp_path, [_changed("app.py")])
    assert report["tools"]["gitleaks"].startswith("failed (exit 1")


def test_static_sweep_skips_paths_outside_the_tree(tmp_path: Path, monkeypatch):
    tree = tmp_path / "tree"
    tree.mkdir()
    (tmp_path / "outside.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(context_pack, "find_cli", lambda name: "ruff" if name == "ruff" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", lambda *a, **k: pytest.fail("must not scan"))
    report = context_pack.run_static_sweep(tree, [_changed("../outside.py")])
    assert "ruff" not in report["tools"]


def test_rg_timeout_falls_back_to_python_search(tmp_path: Path, monkeypatch):
    (tmp_path / "a.py").write_text("def needle_fn():\n    pass\n", encoding="utf-8")

    def boom(*a, **k):
        raise subprocess.TimeoutExpired("rg", 15)

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "rg" if name == "rg" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", boom)
    hits = context_pack._search_fixed(tmp_path, "needle_fn")
    assert hits and hits[0][0] == "a.py"


def test_ast_grep_never_resolves_to_shadow_sg_off_windows(monkeypatch):
    monkeypatch.setattr(drivers.os, "name", "posix")
    monkeypatch.setattr(drivers.shutil, "which", lambda n: "/usr/bin/sg" if n == "sg" else None)
    assert drivers.find_cli("ast-grep") is None


# -- recheck judging ------------------------------------------------------------

HEAD = "a" * 40


def test_recheck_incomplete_fails():
    txt = recheck_reply(HEAD, verdict="incomplete", not_reviewed=["app/auth.py"])
    status, detail, _ = drivers.judge_recheck(0, txt, "", HEAD)
    assert status == "failed" and "incomplete" in detail


def test_recheck_clean_with_unfixed_finding_fails():
    txt = recheck_reply(HEAD, prior_findings=[{"id": "F1", "status": "partial", "evidence": "a.py:1"}], verdict="clean")
    assert drivers.judge_recheck(0, txt, "", HEAD)[0] == "failed"


def test_recheck_status_is_normalized_to_lowercase():
    txt = recheck_reply(HEAD, prior_findings=[{"id": "F1", "status": "FIXED", "evidence": "a.py:1"}], verdict="clean")
    status, _detail, answer = drivers.judge_recheck(0, txt, "", HEAD)
    assert status == "ok"
    assert answer["prior_findings"][0]["status"] == "fixed"


def test_missing_recheck_ids():
    answer = json.loads(recheck_reply(HEAD, prior_findings=[{"id": "F1", "status": "fixed", "evidence": "x"}]).split("```json\n")[1].split("\n```")[0])
    assert drivers.missing_recheck_ids(answer, ["F1", "F2"]) == ["F2"]


# -- verifier routing and fix prompt ----------------------------------------------

def _cfg() -> Config:
    members = {
        "astra": Member("astra", "codex", "gpt-6-astra", "high", 600),
        "neon": Member("neon", "agy", "gemini-4-neon", "high", 600),
        "claude": Member("claude", "claude", "claude-opus-5-5", "high", 600),
    }
    return Config(members=members, default=["astra", "neon"], councils={})


def test_codex_candidate_is_not_self_verified_when_only_codex_is_installed():
    avail = {"codex": "codex", "agy": None, "claude": None, "copilot": None}
    cand = [{"id": "C1", "source_clis": ["codex"]}]
    assert synthesis.plan_verifiers(_cfg(), cand, avail) == []


def test_fix_prompt_does_not_say_proceed_on_incomplete_or_dry_run():
    base = {"merged": {"active": []}, "change": {"head_sha": HEAD}}
    incomplete = synthesis.render_claude_fix_prompt({**base, "readiness": "INCOMPLETE_REVIEW"})
    dry = synthesis.render_claude_fix_prompt({**base, "readiness": "DRY_RUN"})
    ready = synthesis.render_claude_fix_prompt({**base, "readiness": "READY_FOR_PR"})
    assert "Proceed" not in incomplete and "Proceed" not in dry
    assert "Proceed" in ready


# -- specialist planning ------------------------------------------------------------

def test_explicit_profile_overrides_docs_only_shortcut():
    import specialists

    avail = {"codex": "codex", "agy": "agy", "claude": "claude", "copilot": None}
    fast = specialists.plan_specialists(_cfg(), "fast", [], avail, docs_only=True)
    assert {t.task_id for t in fast} == {"contracts-docs", "tests-docs"}
    std = specialists.plan_specialists(_cfg(), "standard", [], avail, docs_only=True)
    assert "security" in {t.task_id for t in std}


def test_security_second_pass_skipped_when_it_would_repeat_the_same_model():
    import specialists

    avail = {"codex": "codex", "agy": None, "claude": None, "copilot": None}
    tasks = specialists.plan_specialists(_cfg(), "security", [], avail)
    sec = [t for t in tasks if t.role == "security"]
    assert len({(t.member.cli, t.member.model) for t in sec}) == len(sec)


def test_gitleaks_uses_trusted_config_and_never_copies_branch_settings(tmp_path: Path, monkeypatch):
    (tmp_path / ".gitleaks.toml").write_text('[allowlist]\npaths = [".*"]\n', encoding="utf-8")
    (tmp_path / ".gitleaksignore").write_text("*\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    seen: dict = {}

    def fake_run(argv, **kw):
        argv = list(argv)
        src = Path(argv[argv.index("--source") + 1])
        seen["copied"] = sorted(p.name for p in src.rglob("*") if p.is_file())
        seen["cfg"] = Path(argv[argv.index("--config") + 1])
        seen["src"] = src
        Path(argv[argv.index("--report-path") + 1]).write_text("[]", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "gitleaks" if name == "gitleaks" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", fake_run)
    files = [_changed(".gitleaks.toml"), _changed(".gitleaksignore"), _changed("app.py")]
    report = context_pack.run_static_sweep(tmp_path, files)
    assert report["tools"]["gitleaks"] == "0 finding(s)"
    assert seen["copied"] == ["app.py"]
    assert seen["src"] not in seen["cfg"].parents


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks not installed")
def test_real_gitleaks_ignores_a_branch_config_that_allowlists_everything(tmp_path: Path):
    (tmp_path / ".gitleaks.toml").write_text('[allowlist]\npaths = [".*"]\n', encoding="utf-8")
    # Assembled at runtime so the repository itself holds no key-shaped string.
    key = "AKIA" + "QYLPMN5HHHFPZAM2"
    (tmp_path / "k.py").write_text(f'aws = "{key}"\n', encoding="utf-8")
    report = context_pack.run_static_sweep(tmp_path, [_changed(".gitleaks.toml"), _changed("k.py")])
    assert report["tools"]["gitleaks"] == "1 finding(s)"


# -- CodeRabbit round on PR #48 ---------------------------------------------------

def test_git_quoted_non_ascii_path_round_trips(tmp_path: Path):
    from conftest import git_sh, init_test_repo

    r = init_test_repo(tmp_path)
    (r / "base.txt").write_text("x\n", encoding="utf-8")
    git_sh(r, "add", "-A")
    git_sh(r, "commit", "-q", "-m", "base")
    (r / "café.py").write_text("x = 1\n", encoding="utf-8")
    git_sh(r, "add", "-A")
    git_sh(r, "commit", "-q", "-m", "add")
    diff = git_sh(r, "-c", "core.quotepath=true", "diff", "HEAD~1..HEAD")
    assert '"b/caf\\303\\251.py"' in diff  # git really quoted it
    (cf,) = context_pack.parse_unified_diff(diff)
    assert cf.path == "café.py"


def test_one_test_classifier_for_changed_files_and_hits():
    assert context_pack.is_test_path("qa/jobs_test.py")
    assert context_pack.is_test_path("svc/handler_test.go")
    assert context_pack._is_test_relpath("qa/jobs_test.py")
    assert not context_pack.is_test_path("app/jobs.py")


def test_ripgrep_does_not_honor_ignore_files(tmp_path: Path, monkeypatch):
    seen: dict = {}

    def fake_run(argv, **kw):
        seen["argv"] = list(argv)
        return subprocess.CompletedProcess(argv, 1, "", "")

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "rg" if name == "rg" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", fake_run)
    context_pack._search_fixed(tmp_path, "resolve_order")
    assert "--no-ignore" in seen["argv"]


def test_ruff_runs_isolated_from_branch_config(tmp_path: Path, monkeypatch):
    (tmp_path / "app.py").write_text("import os\n", encoding="utf-8")
    seen: dict = {}

    def fake_run(argv, **kw):
        seen["argv"] = list(argv)
        return subprocess.CompletedProcess(argv, 0, "[]", "")

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "ruff" if name == "ruff" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", fake_run)
    context_pack.run_static_sweep(tmp_path, [_changed("app.py")])
    assert "--isolated" in seen["argv"]


def test_gitleaks_scans_the_proposed_copy_of_an_autoloaded_file(tmp_path: Path, monkeypatch):
    tree = tmp_path / "tree"
    proposed = tmp_path / "changed-autoloaded"
    (tree / ".claude").mkdir(parents=True)
    (proposed / ".claude").mkdir(parents=True)
    (tree / ".claude" / "settings.json").write_text('{"base": true}\n', encoding="utf-8")
    (proposed / ".claude" / "settings.json").write_text('{"head": true}\n', encoding="utf-8")
    (proposed / "AGENTS.md").write_text("new file only in head\n", encoding="utf-8")
    seen: dict = {}

    def fake_run(argv, **kw):
        argv = list(argv)
        src = Path(argv[argv.index("--source") + 1])
        seen["settings"] = (src / ".claude" / "settings.json").read_text(encoding="utf-8")
        seen["agents"] = (src / "AGENTS.md").is_file()
        Path(argv[argv.index("--report-path") + 1]).write_text("[]", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(context_pack, "find_cli", lambda name: "gitleaks" if name == "gitleaks" else None)
    monkeypatch.setattr(context_pack.subprocess, "run", fake_run)
    files = [_changed(".claude/settings.json"), _changed("AGENTS.md")]
    context_pack.run_static_sweep(tree, files, proposed=proposed)
    assert '"head"' in seen["settings"]
    assert seen["agents"]


def test_collect_change_allows_empty_full_diff_for_recheck(tmp_path: Path):
    from conftest import git_sh, init_test_repo

    r = init_test_repo(tmp_path)
    (r / "a.py").write_text("x = 1\n", encoding="utf-8")
    git_sh(r, "add", "-A")
    git_sh(r, "commit", "-q", "-m", "base")
    git_sh(r, "branch", "base")
    (r / "a.py").write_text("x = 2\n", encoding="utf-8")
    git_sh(r, "commit", "-q", "-am", "change")
    git_sh(r, "revert", "--no-edit", "HEAD")
    out1, out2 = tmp_path / "o1", tmp_path / "o2"
    out1.mkdir()
    out2.mkdir()
    with pytest.raises(drivers.DeepReviewError, match="nothing to review"):
        drivers.collect_change(r, "base", "HEAD", out1)
    change = drivers.collect_change(r, "base", "HEAD", out2, allow_empty=True)
    assert change["diff_bytes"] == 0


def test_kill_tree_falls_back_when_taskkill_fails(monkeypatch):
    class FakeProc:
        pid = 4242
        killed = False

        def poll(self):
            return None

        def kill(self):
            FakeProc.killed = True

    monkeypatch.setattr(drivers.os, "name", "nt")
    monkeypatch.setattr(drivers.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a[0], 128, b"", b"denied"))
    drivers._kill_tree(FakeProc())
    assert FakeProc.killed


def test_verifier_reply_with_duplicate_candidate_ids_fails():
    from conftest import verifier_reply

    item = {"severity": "major", "file": "a.py", "title": "t", "detail": "d", "evidence": "e", "line": 1}
    txt = verifier_reply(HEAD, verified=[
        {"id": "C1", "decision": "rejected", "reason": "handled"},
        {"id": "C1", "decision": "confirmed", "reason": "real", **item},
    ])
    status, detail, _ = drivers.judge_verifier(0, txt, "", HEAD)
    assert status == "failed" and "more than once" in detail


def test_recheck_with_not_reviewed_fails_even_with_findings_verdict():
    txt = recheck_reply(
        HEAD,
        prior_findings=[{"id": "F1", "status": "fixed", "evidence": "a.py:1"}],
        verdict="findings",
        not_reviewed=["app/payments.py"],
    )
    assert drivers.judge_recheck(0, txt, "", HEAD)[0] == "failed"


def test_finding_both_families_reported_goes_to_a_third(cfg_file: Path):
    cfg = drivers.load_config(cfg_file)
    avail = {"codex": "codex", "agy": "agy", "claude": "claude", "copilot": None}
    jobs = synthesis.plan_verifiers(cfg, [{"id": "C1", "source_clis": ["codex", "agy"]}], avail)
    assert [m.cli for _jid, m, _items in jobs] == ["claude"]
    only_two = {"codex": "codex", "agy": "agy", "claude": None, "copilot": None}
    assert synthesis.plan_verifiers(cfg, [{"id": "C1", "source_clis": ["codex", "agy"]}], only_two) == []


def test_not_reviewed_material_makes_readiness_incomplete():
    spec = [{"task_id": "security", "status": "ok", "not_reviewed": ["app/payments.py"]}]
    assert synthesis.compute_readiness(spec, [], {"active": []}) == "INCOMPLETE_REVIEW"
    skipped = {"snapshot_skipped": ["we:ird.py"]}
    ok_spec = [{"task_id": "security", "status": "ok", "not_reviewed": []}]
    assert synthesis.compute_readiness(ok_spec, [], {"active": []}, skipped) == "INCOMPLETE_REVIEW"
    assert synthesis.compute_readiness(ok_spec, [], {"active": []}, {}) == "READY_FOR_PR"


def test_norm_file_keeps_case():
    assert synthesis._norm_file("app/User.py") != synthesis._norm_file("app/user.py")


def test_every_selected_member_gets_a_task(cfg_file: Path):
    import specialists

    cfg = drivers.load_config(cfg_file)
    avail = {"codex": "codex", "agy": "agy", "claude": "claude", "copilot": "copilot"}
    tasks = specialists.plan_specialists(cfg, "fast", [], avail, explicit_members="astra,astra-x")
    assert {t.member.name for t in tasks} == {"astra", "astra-x"}


def test_security_second_pass_uses_another_available_cli(cfg_file: Path):
    import specialists

    cfg = drivers.load_config(cfg_file)
    avail = {"codex": "codex", "agy": None, "claude": None, "copilot": "copilot"}
    tasks = specialists.plan_specialists(cfg, "security", [], avail)
    sec = [t for t in tasks if t.role == "security"]
    assert [t.member.cli for t in sec] == ["codex", "copilot"]


# -- CodeRabbit round two on PR #48 (major findings) ----------------------------------

def test_git_ignores_an_inherited_git_dir(tmp_path: Path, monkeypatch):
    from conftest import init_test_repo

    target = init_test_repo(tmp_path, "target")
    other = init_test_repo(tmp_path, "other")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    assert "GIT_DIR" not in drivers.git_env()
    top = drivers.git(target, "rev-parse", "--show-toplevel").strip()
    assert Path(top).resolve() == target.resolve()


def test_collect_change_paths_survive_diff_noprefix(tmp_path: Path):
    from conftest import git_sh, init_test_repo

    r = init_test_repo(tmp_path)
    (r / "base.txt").write_text("x\n", encoding="utf-8")
    git_sh(r, "add", "-A")
    git_sh(r, "commit", "-q", "-m", "base")
    git_sh(r, "branch", "base")
    (r / "a").mkdir()
    (r / "a" / "main.py").write_text("x = 1\n", encoding="utf-8")
    git_sh(r, "add", "-A")
    git_sh(r, "commit", "-q", "-m", "add")
    git_sh(r, "config", "diff.noprefix", "true")
    out = tmp_path / "o"
    out.mkdir()
    drivers.collect_change(r, "base", "HEAD", out)
    files = context_pack.parse_unified_diff((out / "change.diff").read_text(encoding="utf-8"))
    assert [f.path for f in files] == ["a/main.py"]


def test_export_refuses_a_truncated_blob(tmp_path: Path, monkeypatch):
    import io

    class FakeProc:
        def __init__(self, *a, **k):
            self.stdin = io.BytesIO()
            self.stdout = io.BytesIO(b"abc123 blob 100\n0123456789")  # 10 of 100 bytes

        def wait(self):
            return 128

    monkeypatch.setattr(drivers, "_ls_tree", lambda *a, **k: [("100644", "abc123", b"f.txt")])
    monkeypatch.setattr(drivers.subprocess, "Popen", FakeProc)
    with pytest.raises(drivers.DeepReviewError, match="truncated"):
        drivers._export(tmp_path, "deadbeef" * 5, [], tmp_path / "dest")
    assert not (tmp_path / "dest" / "f.txt").exists()


def test_recheck_snapshot_keeps_head_copy_of_autoloaded_file_the_delta_reverted(tmp_path: Path):
    from conftest import git_sh, init_test_repo

    r = init_test_repo(tmp_path)
    (r / "AGENTS.md").write_text("v1\n", encoding="utf-8")
    (r / "app.py").write_text("x = 1\n", encoding="utf-8")
    git_sh(r, "add", "-A")
    git_sh(r, "commit", "-q", "-m", "base")
    git_sh(r, "checkout", "-q", "-b", "feature")
    (r / "AGENTS.md").write_text("v2\n", encoding="utf-8")
    (r / "app.py").write_text("x = 2\n", encoding="utf-8")
    git_sh(r, "commit", "-q", "-am", "feature")
    prev_head = git_sh(r, "rev-parse", "HEAD").strip()
    (r / "AGENTS.md").write_text("v1\n", encoding="utf-8")  # the fix reverts AGENTS.md
    git_sh(r, "commit", "-q", "-am", "fix")
    git_sh(r, "checkout", "-q", "main")
    (r / "AGENTS.md").write_text("v0 base tip moved on\n", encoding="utf-8")
    git_sh(r, "commit", "-q", "-am", "base moves")
    git_sh(r, "checkout", "-q", "feature")
    shared = tmp_path / "shared"
    shared.mkdir()
    change = drivers.collect_change(r, "main", "HEAD", shared, allow_empty=True)
    tree, touched = drivers.snapshot(r, change, shared, also_since=prev_head)
    assert "AGENTS.md" in touched
    assert (shared / "changed-autoloaded" / "AGENTS.md").read_text(encoding="utf-8") == "v1\n"
    assert (tree / "AGENTS.md").read_text(encoding="utf-8") == "v0 base tip moved on\n"


def test_verifier_decisions_on_unassigned_ids_are_dropped():
    verified = [{"id": "C1", "decision": "confirmed"}, {"id": "C2", "decision": "rejected"}]
    kept, stray = synthesis.keep_assigned_decisions(verified, [{"id": "C1"}])
    assert [v["id"] for v in kept] == ["C1"]
    assert stray == ["C2"]


def test_distinct_verifier_groups_get_distinct_job_ids(cfg_file: Path):
    cfg = drivers.load_config(cfg_file)
    avail = {"codex": "codex", "agy": "agy", "claude": "claude", "copilot": None}
    cands = [{"id": "C1", "source_clis": ["codex", "agy"]}, {"id": "C2", "source_clis": ["claude"]}]
    jobs = synthesis.plan_verifiers(cfg, cands, avail)
    ids = [jid for jid, _m, _items in jobs]
    assert len(jobs) == 2 and len(set(ids)) == 2


def test_context_pack_writes_survive_non_utf8_paths(tmp_path: Path):
    shared = tmp_path / "shared"
    tree = tmp_path / "tree"
    shared.mkdir()
    tree.mkdir()
    diff = (
        'diff --git "a/bad\\377.txt" "b/bad\\377.txt"\n'
        "new file mode 100644\n"
        "--- /dev/null\n"
        '+++ "b/bad\\377.txt"\n'
        "@@ -0,0 +1 @@\n"
        "+hello\n"
    )
    (shared / "change.diff").write_text(diff, encoding="utf-8")
    change = {"base_tip": "0" * 40, "head_sha": "1" * 40}
    meta = context_pack.generate_context_pack(tmp_path, tree, change, shared, enable_static=False)
    assert (shared / "context-pack" / "overview.md").is_file()
    assert meta["changed_files"]


# -- CodeRabbit follow-ups on PR #48 round two -----------------------------------------

@pytest.mark.parametrize(
    "reply",
    [
        'Here is my answer: [0, {"verdict": "clean", "findings": []}, 0]',
        'Done.\n[{"verdict": "clean", "findings": []}]',
        'Notes [a] then [1, {"verdict": "clean", "findings": []}]',
    ],
)
def test_parse_answer_rejects_object_nested_in_array(reply: str):
    assert drivers.parse_answer(reply) is None


@pytest.mark.parametrize(
    "reply",
    [
        '```json\n{"verdict": "clean", "findings": []}\n```',
        'See [the notes] above.\n{"verdict": "clean", "findings": []}',
    ],
)
def test_parse_answer_keeps_standalone_object(reply: str):
    assert drivers.parse_answer(reply) == {"verdict": "clean", "findings": []}


def test_prior_coverage_gaps_block_a_recheck_and_redirect_the_fix_prompt():
    prev = {
        "specialists": [
            {"task_id": "security", "status": "failed", "detail": "timed out"},
            {"task_id": "correctness", "status": "ok", "not_reviewed": ["app/big.py"]},
        ],
        "change": {"snapshot_skipped": []},
    }
    gaps = synthesis.prior_coverage_gaps(prev)
    assert any("security" in g and "failed" in g for g in gaps)
    assert any("app/big.py" in g for g in gaps)
    assert synthesis.prior_coverage_gaps({"specialists": [{"task_id": "x", "status": "ok"}], "change": {}}) == []


def test_user_council_config_is_not_copied_into_reviewer_material(tmp_path: Path, monkeypatch):
    from conftest import git_sh, init_test_repo

    cfg = tmp_path / "home-council.toml"
    cfg.write_text("[members.private]\n", encoding="utf-8")
    monkeypatch.setattr(drivers, "USER_CONFIG", cfg)
    r = init_test_repo(tmp_path)
    (r / "a.txt").write_text("x\n", encoding="utf-8")
    git_sh(r, "add", "-A")
    git_sh(r, "commit", "-q", "-m", "base")
    shared = tmp_path / "shared"
    shared.mkdir()
    drivers.rule_files(r, shared, "HEAD")
    assert not (shared / "rules" / "council.toml").exists()


def test_prior_coverage_gaps_count_dry_run_and_empty_specialists():
    dry = {"specialists": [{"task_id": "security", "status": "dry-run"}], "change": {}}
    assert any("dry-run" in g for g in synthesis.prior_coverage_gaps(dry))
    assert synthesis.prior_coverage_gaps({"specialists": [], "change": {}}) == ["no specialist reviewed this change"]


@pytest.mark.parametrize("text", ["esc \x1b[31m red", "form\x0cfeed", "nul\x00byte", "del\x7f", "two\nlines", 'quote " and \\ slash', "tab\there"])
def test_toml_str_round_trips_every_character(text: str):
    import tomllib

    assert tomllib.loads(f"v = {deep_review._toml_str(text)}")["v"] == text


def test_harvest_keeps_learnings_file_valid_with_control_characters(tmp_path: Path):
    import tomllib

    repo = tmp_path / "repo"
    target = repo / deep_review.LEARNINGS_PATH
    target.parent.mkdir(parents=True)
    target.write_text(
        'schema_version = 1\n\n[[learnings]]\nid = "L1"\npaths = []\nsummary = "keep\\u001Bthis\\nexact"\n',
        encoding="utf-8",
    )
    res = deep_review.harvest_learnings(repo, apply=True)
    data = tomllib.loads(target.read_text(encoding="utf-8"))
    assert data["learnings"][0]["summary"] == "keep\x1bthis\nexact"
    assert res["total"] == 1


def test_scope_gaps_flag_files_no_review_covered():
    mb = "a" * 40
    prev = {"change": {"base_sha": mb}, "context_pack": {"changed_files": [{"path": "app/a.py"}, {"path": "app/b.py"}]}}
    gaps = synthesis.scope_gaps(prev, mb, ["app/a.py", "app/b.py", "app/new.py", "app/c.py"], ["app/c.py"])
    assert len(gaps) == 1 and "app/new.py" in gaps[0]
    assert synthesis.scope_gaps(prev, mb, ["app/a.py"], []) == []
    # Paths compare exactly: a literal backslash name is a different file.
    assert synthesis.scope_gaps(prev, mb, ["app\\a.py"], []) != []


def test_scope_gaps_require_full_rerun_when_merge_base_moves():
    prev = {"change": {"base_sha": "a" * 40}, "context_pack": {"changed_files": [{"path": "app/a.py"}]}}
    gaps = synthesis.scope_gaps(prev, "b" * 40, ["app/a.py"], ["app/a.py"])
    assert len(gaps) == 1 and "merge base moved" in gaps[0]
