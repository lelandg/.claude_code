"""Guard tests for setup_history.py: links, unfinished changes, failed commits."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import setup_history as sh  # noqa: E402
from test_setup_history import change, env, write_plan  # noqa: E402,F401

FAKE_SECRET_NAME = ".env"  # a name the guard must refuse; the content is a dummy


def _symlink_or_skip(link, target):
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted here")


def _dummy_secret(home):
    path = home / FAKE_SECRET_NAME
    path.write_text("DUMMY=1\n", encoding="utf-8")
    return path


def test_symlink_to_secret_is_refused(env, tmp_path):
    home, history = env
    _symlink_or_skip(home / "harmless.txt", _dummy_secret(home))
    with pytest.raises(sh.PlanError, match="secret"):
        sh.validate_plan(sh.load_plan(write_plan(tmp_path, [change(files=["~/harmless.txt"])])), home, history)


def test_symlink_escaping_home_is_refused(env, tmp_path):
    home, history = env
    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    _symlink_or_skip(home / "link.txt", outside)
    with pytest.raises(sh.PlanError, match="outside your home"):
        sh.validate_plan(sh.load_plan(write_plan(tmp_path, [change(files=["~/link.txt"])])), home, history)


def test_undo_refuses_when_target_became_a_link(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("a\n", encoding="utf-8")
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    sh.done(n, "applied", history)
    target.unlink()
    secret = _dummy_secret(home)
    _symlink_or_skip(target, secret)
    with pytest.raises(sh.PlanError):
        sh.undo(n, history, force=True)
    assert secret.read_text(encoding="utf-8") == "DUMMY=1\n"


def test_undo_of_unfinished_change_needs_force(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("a\n", encoding="utf-8")
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    target.write_text("partial\n", encoding="utf-8")
    with pytest.raises(sh.PlanError, match="never finished"):
        sh.undo(n, history)
    sh.undo(n, history, force=True)
    assert target.read_text(encoding="utf-8") == "a\n"


def test_undo_refuses_folder_where_file_was(env, tmp_path):
    home, history = env
    target = home / ".claude" / "new.md"
    n = sh.snapshot(write_plan(tmp_path, [change(files=["~/.claude/new.md"])]), "c1", home, history)
    sh.done(n, "applied", history)
    target.mkdir()
    with pytest.raises(sh.PlanError, match="folder"):
        sh.undo(n, history, force=True)


def test_failed_commit_leaves_no_half_entry(env, tmp_path):
    home, history = env
    sh.ensure_repo(history)
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    hook = hooks / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    subprocess.run(["git", "-C", str(history), "config", "core.hooksPath", str(hooks)], check=True, env=sh.git_env())
    with pytest.raises(sh.PlanError, match="commit"):
        sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    assert sh.history_list(history) == []
    status = subprocess.run(["git", "-C", str(history), "status", "--porcelain"],
                            capture_output=True, text=True, check=True, env=sh.git_env()).stdout
    assert status == ""
