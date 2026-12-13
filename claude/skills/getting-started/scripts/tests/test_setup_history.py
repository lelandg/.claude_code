"""Tests for setup_history.py. Each test uses a tmp home and a tmp history repo."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import setup_history as sh  # noqa: E402


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    history = home / ".claude-setup-history"
    return home, history


def write_plan(tmp_path, changes, version=0):
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"version": version, "changes": changes}), encoding="utf-8")
    return p


def change(cid="c1", files=("~/.claude/CLAUDE.md",), risk="writes-config", **kw):
    return {"id": cid, "entry": f"entry {cid}", "kind": "config-file", "risk": risk,
            "files": list(files), "commands": [], **kw}


# ------------------------------------------------------------ validation

def test_validate_accepts_page_risk_labels(env, tmp_path):
    home, history = env
    plan = write_plan(tmp_path, [change(risk="adds instructions")])
    assert len(sh.validate_plan(sh.load_plan(plan), home, history)) == 1


@pytest.mark.parametrize("bad", [
    "~/.env", "~/.ssh/id_rsa", "~/.codex/auth.json", "~/.npmrc", "~/.claude/api_token.txt",
])
def test_validate_refuses_secret_files(env, tmp_path, bad):
    home, history = env
    plan = write_plan(tmp_path, [change(files=[bad])])
    with pytest.raises(sh.PlanError, match="secret"):
        sh.validate_plan(sh.load_plan(plan), home, history)


def test_validate_refuses_paths_outside_home(env, tmp_path):
    home, history = env
    outside = tmp_path / "elsewhere.txt"
    plan = write_plan(tmp_path, [change(files=[str(outside)])])
    with pytest.raises(sh.PlanError, match="outside your home"):
        sh.validate_plan(sh.load_plan(plan), home, history)


def test_validate_refuses_dotdot_escape(env, tmp_path):
    home, history = env
    plan = write_plan(tmp_path, [change(files=["~/../escape.txt"])])
    with pytest.raises(sh.PlanError, match="outside your home"):
        sh.validate_plan(sh.load_plan(plan), home, history)


def test_validate_refuses_history_repo_and_relative(env, tmp_path):
    home, history = env
    with pytest.raises(sh.PlanError, match="history repository"):
        sh.validate_plan(sh.load_plan(write_plan(tmp_path, [change(files=["~/.claude-setup-history/x"])])), home, history)
    with pytest.raises(sh.PlanError, match="absolute"):
        sh.validate_plan(sh.load_plan(write_plan(tmp_path, [change(files=["relative.txt"])])), home, history)


@pytest.mark.parametrize("changes,msg", [
    ([], "no changes"),
    ([change(), change()], "repeated"),
    ([change(risk="yolo")], "risk"),
    ([{**change(), "entry": ""}], "entry"),
    ([{**change(), "commands": "rm -rf ~"}], "commands"),
])
def test_validate_rejects_malformed(env, tmp_path, changes, msg):
    home, history = env
    with pytest.raises(sh.PlanError, match=msg):
        sh.validate_plan(sh.load_plan(write_plan(tmp_path, changes)), home, history)


def test_validate_rejects_wrong_version(env, tmp_path):
    home, history = env
    with pytest.raises(sh.PlanError, match="version"):
        sh.validate_plan(sh.load_plan(write_plan(tmp_path, [change()], version=1)), home, history)


# ------------------------------------------------------------ apply / undo

def test_snapshot_refuses_unplanned_change(env, tmp_path):
    home, history = env
    with pytest.raises(sh.PlanError, match="not in the plan"):
        sh.snapshot(write_plan(tmp_path, [change()]), "c9", home, history)


def test_undo_restores_modified_file(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("original\n", encoding="utf-8")
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    target.write_text("changed by setup\n", encoding="utf-8")
    sh.done(n, "applied", history)
    sh.undo(n, history)
    assert target.read_text(encoding="utf-8") == "original\n"
    assert sh.history_list(history)[0]["status"] == "undone"


def test_undo_deletes_file_the_change_created(env, tmp_path):
    home, history = env
    target = home / ".claude" / "new.md"
    n = sh.snapshot(write_plan(tmp_path, [change(files=["~/.claude/new.md"])]), "c1", home, history)
    target.write_text("new\n", encoding="utf-8")
    sh.done(n, "applied", history)
    sh.undo(n, history)
    assert not target.exists()


def test_undo_refuses_when_edited_since(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("a\n", encoding="utf-8")
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    target.write_text("b\n", encoding="utf-8")
    sh.done(n, "applied", history)
    target.write_text("hand edit\n", encoding="utf-8")
    with pytest.raises(sh.PlanError, match="edited since"):
        sh.undo(n, history)
    sh.undo(n, history, force=True)
    assert target.read_text(encoding="utf-8") == "a\n"


def test_undo_refuses_when_later_change_shares_files(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("a\n", encoding="utf-8")
    plan = write_plan(tmp_path, [change("c1"), change("c2")])
    n1 = sh.snapshot(plan, "c1", home, history)
    target.write_text("b\n", encoding="utf-8")
    sh.done(n1, "applied", history)
    n2 = sh.snapshot(plan, "c2", home, history)
    target.write_text("c\n", encoding="utf-8")
    sh.done(n2, "applied", history)
    with pytest.raises(sh.PlanError, match="later change"):
        sh.undo(n1, history)
    sh.undo(n2, history)
    sh.undo(n1, history)
    assert target.read_text(encoding="utf-8") == "a\n"


def test_failed_change_can_be_rolled_back(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("a\n", encoding="utf-8")
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    target.write_text("half-written", encoding="utf-8")
    sh.done(n, "failed", history)
    sh.undo(n, history)
    assert target.read_text(encoding="utf-8") == "a\n"


def test_double_done_and_double_undo_refused(env, tmp_path):
    home, history = env
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    sh.done(n, "applied", history)
    with pytest.raises(sh.PlanError, match="already"):
        sh.done(n, "applied", history)
    sh.undo(n, history)
    with pytest.raises(sh.PlanError, match="already undone"):
        sh.undo(n, history)


def test_every_step_is_a_commit(env, tmp_path):
    home, history = env
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    sh.done(n, "applied", history)
    sh.undo(n, history)
    log = subprocess.run(["git", "-C", str(history), "log", "--format=%s"],
                         capture_output=True, text=True, check=True, env=sh.git_env()).stdout.splitlines()
    assert log[:3] == ["#1 undone: entry c1", "#1 applied: entry c1", "#1 before: entry c1"]


def test_history_with_a_remote_is_refused(env, tmp_path):
    home, history = env
    sh.ensure_repo(history)
    subprocess.run(["git", "-C", str(history), "remote", "add", "origin", "https://example.invalid/x.git"], check=True, env=sh.git_env())
    with pytest.raises(sh.PlanError, match="remote"):
        sh.ensure_repo(history)


def test_cli_list_and_exit_codes(env, tmp_path, capsys):
    home, history = env
    plan = write_plan(tmp_path, [change()])
    assert sh.main(["--history", str(history), "--home", str(home), "snapshot", str(plan), "c1"]) == 0
    assert sh.main(["--history", str(history), "list"]) == 0
    assert "entry c1" in capsys.readouterr().out
    assert sh.main(["--history", str(history), "--home", str(home), "snapshot", str(plan), "nope"]) == 2


def test_cli_relative_home_and_history(env, tmp_path, monkeypatch):
    home, _ = env
    monkeypatch.chdir(tmp_path)
    plan = write_plan(tmp_path, [change()])
    args = ["--history", "home/.claude-setup-history", "--home", "home"]
    assert sh.main([*args, "validate", str(plan)]) == 0
    assert sh.main([*args, "snapshot", str(plan), "c1"]) == 0
