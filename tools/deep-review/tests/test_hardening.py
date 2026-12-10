"""Regression tests for the review council's findings on the first deep-review PR."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import recheck_reply

import context_pack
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
