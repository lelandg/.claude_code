#!/bin/sh
# Snyk Code (SAST), once per branch head, before the pull request opens.
# Canonical source: tools/githooks/. Installed copy: ~/.githooks/.
#
#   sh ~/.githooks/snyk-code-pr.sh [-C <repo>] [<base ref>]
#
# Why this exists: the pre-commit hook used to run Snyk Code at most once a
# day per WORKTREE. With a worktree per feature, each one spent its own test
# each day and the monthly cap was reached in the first week -- after which
# nothing was scanned at all. One scan per branch
# head, at the same boundary as the review council, costs about one test per
# pull request.
#
# What it does:
#   - Nothing Snyk Code analyzes in the branch's diff against the base: no
#     test is spent (exit 0).
#   - This head already has a verdict at this severity threshold: it is
#     reused, clean or not. The stamp is keyed by commit and threshold and
#     lives in the COMMON git dir, so all worktrees of a repository share it.
#     SNYK_CODE_FORCE=1 scans again.
#   - Otherwise one `snyk code test`, counted against the same monthly soft
#     cap as the hook (SNYK_HOOK_CODE_CAP, default 90).
#
# <base ref> defaults to the remote's default branch (origin/HEAD), then
# origin/main, then origin/master.
#
# Snyk reads the working tree, not the commit, so the tree must match the
# head: tracked changes committed, and no untracked file Snyk Code analyzes.
# Otherwise the verdict would be stamped on a head it did not scan. The same
# is checked again after the scan, which takes a minute or two.
#
# Exit codes:
#   0  clean, no scan needed, or Snyk Code found no files it supports (the
#      message says which)
#   1  Snyk Code found issues at SNYK_HOOK_SEVERITY (default high) or above
#   3  NOT scanned: cap reached, no snyk CLI, a working tree that differs
#      from the head, a scan error, or a bad argument. Never report this as
#      a pass: say in the PR body that Snyk Code did not run, and why.
HOOK_DIR=$(cd "$(dirname "$0")" && pwd)
. "$HOOK_DIR/_lib.sh"

REPO=""
BASE=""
while [ $# -gt 0 ]; do
  case "$1" in
    -C) [ $# -ge 2 ] || { log "-C needs a path"; exit 3; }; REPO=$2; shift 2 ;;
    -h|--help) awk 'NR == 1 { next } /^#/ { sub(/^# ?/, ""); print; next } { exit }' "$0"; exit 0 ;;
    -*) log "unknown option $1"; exit 3 ;;
    *) [ -z "$BASE" ] || { log "one base ref only"; exit 3; }; BASE=$1; shift ;;
  esac
done
if [ -n "$REPO" ]; then
  cd "$REPO" 2>/dev/null || { log "cannot enter $REPO; Snyk Code NOT run"; exit 3; }
fi
TOP=$(git rev-parse --show-toplevel 2>/dev/null) || { log "not a git repository; Snyk Code NOT run"; exit 3; }
cd "$TOP" || exit 3
HEAD_SHA=$(git rev-parse --verify -q 'HEAD^{commit}') || { log "no commit on this branch yet; Snyk Code NOT run"; exit 3; }
COMMON=$(git rev-parse --git-common-dir)
case "$COMMON" in /*|[A-Za-z]:/*) ;; *) COMMON="$TOP/$COMMON" ;; esac
STAMPS="$COMMON/snyk-code-pr-stamps"

if [ -z "$BASE" ]; then
  BASE=$(git symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null)
  if [ -z "$BASE" ]; then
    for cand in origin/main origin/master; do
      if git rev-parse --verify -q "$cand^{commit}" >/dev/null 2>&1; then BASE=$cand; break; fi
    done
  fi
fi
if [ -z "$BASE" ] || ! git rev-parse --verify -q "$BASE^{commit}" >/dev/null 2>&1; then
  log "base ref '${BASE:-origin default branch}' not found; pass one: snyk-code-pr.sh <base ref>. Snyk Code NOT run"
  exit 3
fi

# The branch's own changes: merge base to head. Deletions cannot add an issue.
# T is a type change: a symlink replaced by a real source file is new source.
# A diff that fails leaves the answer unknown, and unknown means scan.
# -z, like the hook's staged_files: without it git C-quotes a path that holds
# a quote, a tab or a non-ASCII byte, the closing quote lands after the
# extension, and the match below would miss a source file.
if git diff --name-only --diff-filter=ACMRT "$BASE...HEAD" >/dev/null 2>&1; then
  git diff --name-only --diff-filter=ACMRT -z "$BASE...HEAD" | tr '\0' '\n' | has_snyk_code_file; HAS_CODE=$?
else
  HAS_CODE=2
fi
if [ "$HAS_CODE" = 1 ]; then
  log "nothing Snyk Code analyzes changed against $BASE; no Code test needed"
  exit 0
fi

SEVERITY=${SNYK_HOOK_SEVERITY:-high}
# One line per head and threshold: "<sha> <severity> <pass|fail>". A pass at
# `critical` says nothing about `high`, so the threshold is part of the key.
# `none` is Snyk's own "no supported files": not a clean scan, so it is kept
# apart from `pass` and never replaces a saved finding.
KEY="$HEAD_SHA $SEVERITY"
saved_verdict() {
  SAVED=$(grep "^$KEY " "$STAMPS" 2>/dev/null | tail -n1 | cut -d' ' -f3)
  if [ "${SNYK_CODE_FORCE:-0}" != 1 ]; then
    case "$SAVED" in
      pass) log "head $HEAD_SHA already scanned clean; not re-spent (SNYK_CODE_FORCE=1 to re-scan)"; exit 0 ;;
      none) log "head $HEAD_SHA already tried: Snyk Code found no supported files; not re-spent (SNYK_CODE_FORCE=1 to re-scan)"; exit 0 ;;
      fail) log "head $HEAD_SHA already scanned: Snyk Code found $SEVERITY+ issues, and that verdict stands (SNYK_CODE_FORCE=1 to re-scan)"; exit 1 ;;
    esac
  fi
}
saved_verdict
# From here on a saved failure stays in force unless a COMPLETED scan replaces
# it: a capped or errored re-scan produces no verdict.
no_verdict() { # no_verdict <message>
  log "$1"
  if [ "$SAVED" = fail ]; then
    log "the earlier finding on this head still stands"
  fi
  exit 3
}

# Empty output: the working tree is the head, as far as Snyk Code can tell.
# A git command that fails counts as a difference: unknown is not "clean".
tree_differs() {
  if ! _st=$(git status --porcelain --untracked-files=no 2>/dev/null); then
    echo "git status failed, so the working tree could not be compared with the head"
  elif [ -n "$_st" ]; then
    echo "uncommitted changes to tracked files; commit first"
  elif ! _lv=$(git ls-files -v 2>/dev/null); then
    echo "git ls-files failed, so the index flags could not be read"
  elif printf '%s\n' "$_lv" | LC_ALL=C grep -q '^[a-zS] '; then
    # Two index flags make git call a tree clean when it is not the head.
    # skip-worktree (S, a sparse checkout): the file may be absent, so Snyk
    # would not read source the head contains. assume-unchanged (a lowercase
    # tag): git does not compare the file, so an edit to it is invisible.
    echo "sparse checkout, skip-worktree or assume-unchanged files, which git does not compare with the head; scan from a full, unflagged checkout"
  elif ! git ls-files --others --exclude-standard >/dev/null 2>&1; then
    echo "git ls-files failed, so untracked files could not be listed"
  elif git ls-files --others --exclude-standard -z 2>/dev/null | tr '\0' '\n' | has_snyk_code_file; then
    echo "untracked source files, which Snyk would scan too; commit, remove or ignore them first"
  else
    # Snyk Code reads these to decide what it scans (.gitignore only in CLI
    # versions before 1.1307.0, and this script does not pin one). A copy
    # that is not in the head (untracked or git-ignored) would shape a
    # verdict saved for the head. A tracked copy with edits is caught by
    # `git status` above. (The untracked-source check above is separate: it
    # uses git's own ignore rules, whatever the Snyk CLI version.)
    for _f in .dcignore .snyk .gitignore; do
      if [ -e "$_f" ] && ! git ls-files --error-unmatch -- "$_f" >/dev/null 2>&1; then
        echo "$_f is not committed, and Snyk Code reads it to choose what it scans; commit or remove it first"
        break
      fi
    done
  fi
}
why=$(tree_differs)
if [ -n "$why" ]; then
  no_verdict "$why: the verdict is recorded against the head commit. Snyk Code NOT run"
fi
if ! command -v snyk >/dev/null 2>&1; then
  no_verdict "snyk CLI not on PATH; Snyk Code NOT run"
fi

# One scan at a time per repository. The verdict file and the scan are shared
# by every worktree, so without this two worktrees on one head both spend a
# test, and two writers can publish each other's stale copy of the file.
# mkdir is the lock: atomic on every filesystem this runs on. A lock older
# than 30 minutes is a killed run's, and is taken over.
LOCK="$STAMPS.lock"
LOCK_WAIT=${SNYK_CODE_LOCK_WAIT:-600}
_waited=0; _stale=0
until mkdir "$LOCK" 2>/dev/null; do
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +30 2>/dev/null)" ]; then
    # Retry at once only when the removal worked. A lock that cannot be
    # removed (not empty, no permission) is waited on like a live one, so
    # the wait limit below still ends the loop.
    if rmdir "$LOCK" 2>/dev/null; then
      log "took over a Snyk Code lock older than 30 minutes ($LOCK)"
      continue
    fi
    if [ "$_stale" = 0 ]; then
      _stale=1
      log "a Snyk Code lock older than 30 minutes could not be removed ($LOCK); if no run is active, delete that directory by hand"
    fi
  fi
  if [ "$_waited" -ge "$LOCK_WAIT" ]; then
    no_verdict "another Snyk Code run holds $LOCK and did not finish in ${LOCK_WAIT}s; Snyk Code NOT run"
  fi
  [ "$_waited" = 0 ] && log "another Snyk Code run is in progress for this repository; waiting"
  sleep 5; _waited=$((_waited + 5))
done
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
trap 'exit 3' HUP INT TERM
# Read the verdict again under the lock, waited or not: another run may have
# saved one for this very head between the first read and the mkdir, and a
# stale empty SAVED would let an exit 3 replace its finding with `none`.
saved_verdict

snyk_org_setup
CODE_CAP=${SNYK_HOOK_CODE_CAP:-90}
used=$(usage_get "$ORG" code)
if [ "$used" -ge "$CODE_CAP" ]; then
  no_verdict "Code soft cap reached ($used/$CODE_CAP this month, org $ORG); Code test NOT run"
fi

log "Snyk Code test for the pull request (org $ORG, $((used + 1))/$CODE_CAP this month, head $HEAD_SHA)"
REPO_URL_OPT=""; [ -n "$REMOTE" ] && REPO_URL_OPT="--remote-repo-url=$REMOTE"
# shellcheck disable=SC2086  # deliberate: the two options are empty or one word
snyk code test $ORG_OPT $REPO_URL_OPT --severity-threshold="$SEVERITY"
rc=$?
usage_inc "$ORG" code

# The scan took a minute or two. If the head moved or the tree changed under
# it, the result describes neither: save nothing.
if [ "$(git rev-parse --verify -q 'HEAD^{commit}')" != "$HEAD_SHA" ]; then
  # The saved verdict, if any, is the old head's: the new head starts fresh.
  # Not no_verdict: its "on this head" line would name the wrong head.
  log "the head moved while Snyk Code ran (exit $rc); no verdict saved. Run it again"
  [ "$SAVED" != fail ] || log "the earlier finding still stands for $HEAD_SHA, the head the scan started on"
  exit 3
fi
if [ -n "$(tree_differs)" ]; then
  # Same head. An older verdict for it (this was a forced re-scan) would
  # answer a plain retry without scanning, so the retry has to be forced too.
  _again="Run it again"
  [ -z "$SAVED" ] || _again="An older verdict ($SAVED) is still on file for this head, so run it again with SNYK_CODE_FORCE=1"
  no_verdict "the working tree changed while Snyk Code ran (exit $rc); no verdict saved. $_again"
fi

# stamp <pass|fail>: one line per head and threshold, newest 200 kept. The
# temp name carries the PID: sibling worktrees share this file, and two runs
# writing one temp name would lose a verdict. A lost line costs a re-scan.
# Fails (and leaves no temp file) when the line could not be published; a
# directory in the file's place would swallow the mv, so it is refused first.
stamp() {
  [ ! -d "$STAMPS" ] || return 1
  if { grep -v "^$KEY " "$STAMPS" 2>/dev/null | tail -n 199; printf '%s %s\n' "$KEY" "$1"; } > "$STAMPS.tmp.$$" \
    && mv "$STAMPS.tmp.$$" "$STAMPS"; then
    return 0
  fi
  rm -f "$STAMPS.tmp.$$"
  return 1
}
case $rc in
  0) stamp pass || log "the clean verdict could not be saved ($STAMPS); the next run reuses whatever that file holds for this head, or scans again"
     log "Snyk Code: clean at $SEVERITY+"; exit 0 ;;
  1) stamp fail || log "the finding could NOT be saved ($STAMPS): an older verdict for this head may still be on file, so fix that file or scan with SNYK_CODE_FORCE=1"
     log "Snyk Code found $SEVERITY+ issues. Triage them the same day; a finding is never ignored"; exit 1 ;;
  3) if [ "$SAVED" = fail ]; then
       no_verdict "Snyk Code reported no supported files (exit 3) on a head with a saved finding; that is not a clean scan"
     fi
     stamp none || log "the verdict could not be saved ($STAMPS); the next run reuses whatever that file holds for this head, or scans again"
     log "Snyk Code: no supported files, nothing to scan"; exit 0 ;;
  *) no_verdict "Snyk Code error (exit $rc); no verdict. Snyk Code NOT run to completion" ;;
esac
