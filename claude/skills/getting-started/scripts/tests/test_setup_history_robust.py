"""Robustness tests for setup_history.py: git env, partial snapshots, the lock."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import setup_history as sh  # noqa: E402
from test_setup_history import change, env, write_plan  # noqa: E402,F401


def test_git_location_variables_are_ignored(env, tmp_path, monkeypatch):
    home, history = env
    other = tmp_path / "other-repo"
    other.mkdir()
    subprocess.run(["git", "init", "-q", str(other)], check=True, env=sh.git_env())
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    assert (history / ".git").is_dir()
    log = subprocess.run(["git", "-C", str(other), "log", "--oneline"], capture_output=True,
                         text=True, env=sh.git_env())
    assert log.stdout == ""  # nothing was committed into the other repository


def test_failed_copy_leaves_no_entry(env, tmp_path, monkeypatch):
    home, history = env
    (home / ".claude" / "CLAUDE.md").write_text("a\n", encoding="utf-8")

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(sh.shutil, "copy2", boom)
    with pytest.raises(sh.PlanError, match="nothing was recorded"):
        sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    assert not (history / "changes" / "0001").exists()
    assert sh.history_list(history) == []


def test_list_skips_an_entry_without_a_record(env, tmp_path):
    home, history = env
    sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    (history / "changes" / "0002" / "before").mkdir(parents=True)  # debris from a crash
    assert [m["n"] for m in sh.history_list(history)] == [1]


def test_second_writer_is_refused(env, tmp_path, capsys):
    home, history = env
    plan = write_plan(tmp_path, [change()])
    with sh.HistoryLock(history):
        assert sh.main(["--history", str(history), "--home", str(home), "snapshot", str(plan), "c1"]) == 2
    assert "another session" in capsys.readouterr().err
    assert sh.main(["--history", str(history), "--home", str(home), "snapshot", str(plan), "c1"]) == 0
    assert not Path(str(history) + ".lock").exists()


def test_unfinished_change_reserves_its_files(env, tmp_path):
    home, history = env
    plan = write_plan(tmp_path, [change("c1"), change("c2"), change("c3", files=["~/.claude/other.md"])])
    n1 = sh.snapshot(plan, "c1", home, history)
    with pytest.raises(sh.PlanError, match="still in progress"):
        sh.snapshot(plan, "c2", home, history)
    sh.snapshot(plan, "c3", home, history)  # different file: fine
    sh.done(n1, "applied", history)
    sh.snapshot(plan, "c2", home, history)


def test_snapshot_records_the_plan_it_came_from(env, tmp_path):
    import hashlib
    home, history = env
    plan = write_plan(tmp_path, [change()])
    n = sh.snapshot(plan, "c1", home, history)
    m = sh.history_list(history)[n - 1]
    assert m["plan_sha256"] == hashlib.sha256(plan.read_bytes()).hexdigest()


def test_history_is_marked_local_only(env):
    _, history = env
    sh.ensure_repo(history)
    out = subprocess.run(["git", "-C", str(history), "config", "--get", "setup-history.localOnly"],
                         capture_output=True, text=True, env=sh.git_env())
    assert out.stdout.strip() == "true"


def test_marker_is_written_locally_even_if_set_globally(env, tmp_path, monkeypatch):
    _, history = env
    gconf = tmp_path / "global.gitconfig"
    gconf.write_text("[setup-history]\n\tlocalOnly = true\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gconf))
    sh.ensure_repo(history)
    out = subprocess.run(["git", "-C", str(history), "config", "--local", "--get", "setup-history.localOnly"],
                         capture_output=True, text=True, env=sh.git_env())
    assert out.stdout.strip() == "true"


def test_existing_project_repo_is_refused(env, tmp_path):
    repo = tmp_path / "my-project"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=sh.git_env())
    (repo / "work.txt").write_text("keep me", encoding="utf-8")
    with pytest.raises(sh.PlanError, match="not a setup history"):
        sh.ensure_repo(repo)
    assert (repo / "work.txt").read_text(encoding="utf-8") == "keep me"


def test_existing_folder_with_files_is_refused(env, tmp_path):
    folder = tmp_path / "stuff"
    folder.mkdir()
    (folder / "a.txt").write_text("x", encoding="utf-8")
    with pytest.raises(sh.PlanError, match="choose a new folder"):
        sh.ensure_repo(folder)


def test_existing_journal_is_reused_and_tightened(env):
    _, history = env
    sh.ensure_repo(history)
    if os.name != "nt":
        os.chmod(history, 0o755)
    sh.ensure_repo(history)
    if os.name != "nt":
        assert (history.stat().st_mode & 0o777) == 0o700


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_undo_keeps_tightened_permissions(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("a\n", encoding="utf-8")
    os.chmod(target, 0o644)
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    target.write_text("b\n", encoding="utf-8")
    sh.done(n, "applied", history)
    os.chmod(target, 0o600)
    sh.undo(n, history)
    assert target.read_text(encoding="utf-8") == "a\n"
    assert (target.stat().st_mode & 0o777) == 0o600


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_undo_recreates_a_deleted_file_with_its_old_mode(env, tmp_path):
    home, history = env
    target = home / ".claude" / "CLAUDE.md"
    target.write_text("private\n", encoding="utf-8")
    os.chmod(target, 0o600)
    n = sh.snapshot(write_plan(tmp_path, [change()]), "c1", home, history)
    target.unlink()
    sh.done(n, "applied", history)
    old = os.umask(0o022)
    try:
        sh.undo(n, history)
    finally:
        os.umask(old)
    assert target.read_text(encoding="utf-8") == "private\n"
    assert (target.stat().st_mode & 0o777) == 0o600


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_history_is_owner_only(env):
    _, history = env
    sh.ensure_repo(history)
    assert (history.stat().st_mode & 0o777) == 0o700
