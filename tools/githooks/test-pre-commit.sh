#!/bin/sh
# Self-test for the pre-commit hook: the dependency-delta logic, the Snyk Code
# source gate, and the secret gate. Runs the CANONICAL hook next to this script
# (not the installed copy) in a throwaway repo. No Snyk quota is spent: most
# cases use SNYK_HOOK_MODE=off, and the end-to-end cases put a stub `snyk`
# first on PATH. Also covers snyk-code-pr.sh (cases T40 to T70). Needs git, node, and gitleaks on PATH.
#
#   sh tools/githooks/test-pre-commit.sh
#
# Exit 0 when every case passes, 1 otherwise. Add a case here before changing
# deps_changed(), staged_files(), or code_staged(); the table in
# The helpers are tested by
# extracting the hook text between `DEPS_JS=` and `# ---- 1. Open Source`, so
# any new helper must be defined inside that window. tools/githooks/README.md
# explains what each case is guarding.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
HOOK="$HERE/pre-commit"
T=$(mktemp -d)
F=$(mktemp)   # extracted hook functions live OUTSIDE the temp repo: reset_tree runs git clean
trap 'rm -rf "$T" "$F"' EXIT INT TERM
FAIL=0
pass() { printf 'ok    %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; FAIL=1; }
# `git hook run` arrived in Git 2.36. On anything older it is an unknown
# subcommand, and that is far worse than it sounds: git fails before any hook
# runs, so every case asserting a BLOCKED commit passes for the wrong reason --
# the non-zero exit came from git, not from the gate. A suite that reports a
# working secret gate on a machine where it never ran is worse than no suite.
# Ubuntu 22.04 LTS still ships 2.34, so this is not hypothetical.
#
# Rather than refuse to run, fall back to invoking the hook the way git would:
# these cases call pre-commit with no arguments. The interception lives in `g`
# so the call sites, with their inline env prefixes, stay untouched.
# TEST_NO_HOOK_RUN=1 forces the fallback on a modern git, so the old-git path is
# exercisable rather than taken on trust. Run the suite both ways after touching
# either branch.
GIT_MM=$(git --version | sed -E 's/^[^0-9]*([0-9]+)\.([0-9]+).*/\1 \2/')
# shellcheck disable=SC2086
set -- $GIT_MM
if [ "${TEST_NO_HOOK_RUN:-0}" = 1 ]; then
  HAVE_HOOK_RUN=0
  printf 'note  TEST_NO_HOOK_RUN=1: exercising the pre-2.36 fallback\n'
elif [ "$1" -gt 2 ] 2>/dev/null || { [ "$1" -eq 2 ] && [ "$2" -ge 36 ]; } 2>/dev/null; then
  HAVE_HOOK_RUN=1
else
  HAVE_HOOK_RUN=0
  printf 'note  git %s.%s has no `git hook run`; invoking hooks directly\n' "$1" "$2"
fi
g() {
  if [ "$HAVE_HOOK_RUN" = 0 ] && [ "$1" = hook ] && [ "$2" = run ]; then
    _hp=$(git -C "$T" config core.hooksPath 2>/dev/null)
    [ -n "$_hp" ] || _hp="$(git -C "$T" rev-parse --absolute-git-dir)/hooks"
    _hn=$3; shift 3
    ( cd "$T" && sh "$_hp/$_hn" "$@" )
    return $?
  fi
  git -C "$T" "$@"
}
# Run deps_changed from the hook against the temp repo; echoes its exit code.
deps() { ( cd "$T" && . "$F" && deps_changed "$1" >/dev/null 2>&1; echo $? ); }
# Run code_staged from the hook against the temp repo; echoes its exit code.
code() { ( cd "$T" && . "$HERE/_lib.sh" && . "$F" && code_staged >/dev/null 2>&1; echo $? ); }
# Does staged_files list this exact path, unquoted? Echoes grep's exit code.
lists() { ( cd "$T" && . "$F" && staged_files | grep -qxF "$1"; echo $? ); }
expect() { # expect <label> <got> <want>
  if [ "$2" = "$3" ]; then pass "$1 (rc=$2)"; else fail "$1 (rc=$2, want $3)"; fi
}
reset_tree() { g checkout -q -- . 2>/dev/null; g reset -q; g clean -qfd; }

for bin in git node gitleaks; do
  command -v "$bin" >/dev/null 2>&1 || { echo "missing: $bin"; exit 1; }
done

git init -q "$T"
g config user.email t@t.local
g config user.name t
g config core.hooksPath "$HERE"

# Fixtures: an npm manifest + lockfile, a Ruby manifest + lockfile, a pip manifest.
printf '{"name":"t","version":"1.0.0","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1"}}\n' > "$T/package.json"
printf '{"name":"t","version":"1.0.0","lockfileVersion":3,"packages":{"":{"name":"t","version":"1.0.0","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1"}},"node_modules/left-pad":{"version":"1.0.0","resolved":"x"},"node_modules/is-odd":{"version":"3.0.1","resolved":"y"}}}\n' > "$T/package-lock.json"
printf 'source "https://rubygems.org"\ngem "rake"\n' > "$T/Gemfile"
printf 'GEM\n  specs:\n    rake (13.0.0)\n' > "$T/Gemfile.lock"
printf 'requests==2.0.0\n' > "$T/requirements.txt"
g add -A
g commit -q --no-verify -m fixtures

# The hook's helper functions, extracted verbatim.
awk '/^DEPS_JS=/,/^# ---- 1\. Open Source/' "$HOOK" | awk '!/^# ---- 1/' > "$F"

# --- deps_changed ---------------------------------------------------------
printf '{"name":"t","version":"1.0.1","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1"}}\n' > "$T/package.json"; g add package.json
expect "T1 package.json: version only -> unchanged" "$(deps package.json)" 1; reset_tree

printf '{"name":"t","version":"1.0.0","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1","ms":"2.1.3"}}\n' > "$T/package.json"; g add package.json
expect "T2 package.json: dependency added -> changed" "$(deps package.json)" 0; reset_tree

printf '{"name":"t","version":"1.0.0","dependencies":{"is-odd":"3.0.1","left-pad":"1.0.0"}}\n' > "$T/package.json"; g add package.json
expect "T3 package.json: keys reordered -> unchanged" "$(deps package.json)" 1; reset_tree

printf '{"name":"t","version":"1.0.0","lockfileVersion":3,"packages":{"":{"name":"t","version":"1.0.0","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1"}},"node_modules/left-pad":{"version":"1.0.1","resolved":"x"},"node_modules/is-odd":{"version":"3.0.1","resolved":"y"}}}\n' > "$T/package-lock.json"; g add package-lock.json
expect "T4 package-lock.json only: transitive bump -> changed" "$(deps package.json)" 0; reset_tree

printf '{"name":"t","version":"1.0.1","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1"}}\n' > "$T/package.json"
printf '{"name":"t","version":"1.0.1","lockfileVersion":3,"packages":{"":{"name":"t","version":"1.0.1","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1"}},"node_modules/left-pad":{"version":"1.0.0","resolved":"x"},"node_modules/is-odd":{"version":"3.0.1","resolved":"y"}}}\n' > "$T/package-lock.json"
g add package.json package-lock.json
expect "T5 manifest + lockfile: root version only -> unchanged" "$(deps package.json)" 1; reset_tree

printf 'GEM\n  specs:\n    rake (13.0.1)\n' > "$T/Gemfile.lock"; g add Gemfile.lock
expect "T6 Gemfile.lock only -> changed" "$(deps Gemfile)" 0; reset_tree

printf 'requests==2.0.0\n-r extra.txt\n' > "$T/requirements.txt"; g add requirements.txt
expect "T7 requirements.txt: added -r line -> changed" "$(deps requirements.txt)" 0; reset_tree

# --- secret gate -----------------------------------------------------------
tok="ghp_$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 36)"
printf 'token = "%s"\n' "$tok" > "$T/leak.txt"; g add leak.txt
SNYK_HOOK_MODE=off g hook run pre-commit >/dev/null 2>&1; rc=$?
expect "T8 staged fake GitHub PAT -> blocked" "$rc" 1

SNYK_SKIP=1 SNYK_HOOK_MODE=off g hook run pre-commit >/dev/null 2>&1; rc=$?
expect "T9 same, with SNYK_SKIP=1 -> still blocked (no env bypass)" "$rc" 1
reset_tree

printf 'hello\n' > "$T/ok.txt"; g add ok.txt
SNYK_HOOK_MODE=off g hook run pre-commit >/dev/null 2>&1; rc=$?
expect "T10 clean stage -> passes" "$rc" 0
reset_tree

# --- secret gate: fail-closed paths (added with the 2026-10-29 hardening) ---
# Two environments are needed. S is a stub dir placed FIRST on PATH, so the
# stub shadows the real binary: that covers "the scan errored". NOGL is PATH
# with every directory holding a gitleaks executable removed: that covers "no
# binary at all". Removing the directories, not one entry, handles a second
# install. Both live outside $T, which reset_tree cleans. SNYK_SKIP=1 makes the
# hook exit right after step 0, so these cases need nothing but git.
S=$(mktemp -d)
printf '#!/bin/sh\nexit 1\n' > "$S/gitleaks"; chmod +x "$S/gitleaks"
trap 'rm -rf "$T" "$F" "$S"' EXIT INT TERM
NOGL=$(printf '%s\n' "$PATH" | tr ':' '\n' | while IFS= read -r d; do
  [ -n "$d" ] || continue
  [ -x "$d/gitleaks" ] || [ -x "$d/gitleaks.exe" ] || printf '%s\n' "$d"
done | paste -sd: -)

# Every case below asserts the hook's own message, not just the exit code.
# Exit code alone is not enough: if NOGL were missing git, or still had a
# gitleaks, the hook would exit non-zero or zero for an unrelated reason and
# T21/T23 would pass for the wrong reason. The message names the code path.
saw() { # saw <label> <output> <needle>
  case "$2" in *"$3"*) pass "$1" ;; *) fail "$1 (no '$3' in output)" ;; esac
}

printf 'hello\n' > "$T/ok.txt"; g add ok.txt

# Guard: NOGL must really be "git yes, gitleaks no", or these three cannot run.
if ! ( PATH="$NOGL"; export PATH; command -v git >/dev/null 2>&1 ); then
  fail "T21-T23 unrunnable: removing the gitleaks directory also removed git"
elif ( PATH="$NOGL"; export PATH; command -v gitleaks >/dev/null 2>&1 ); then
  fail "T21-T23 unrunnable: a gitleaks is still on PATH after filtering"
else
  out=$( PATH="$NOGL"; export PATH; SNYK_SKIP=1 g hook run pre-commit 2>&1 ); rc=$?
  expect "T21 gitleaks absent -> blocked (fail closed)" "$rc" 1
  saw   "T21a ... and says so" "$out" "gitleaks not on PATH"

  out=$( PATH="$NOGL"; export PATH; GITLEAKS_DEGRADED_OK=1 SNYK_SKIP=1 g hook run pre-commit 2>&1 ); rc=$?
  expect "T22 gitleaks absent + GITLEAKS_DEGRADED_OK=1 -> passes unscanned" "$rc" 0
  saw   "T22a ... and warns it is unscanned" "$out" "committing UNSCANNED"

  out=$( PATH="$NOGL"; export PATH; GITLEAKS_DEGRADED_OK=false SNYK_SKIP=1 g hook run pre-commit 2>&1 ); rc=$?
  expect "T23 gitleaks absent + GITLEAKS_DEGRADED_OK=false -> blocked (only 1 enables)" "$rc" 1
  saw   "T23a ... and does not claim the override" "$out" "commit blocked"
fi

out=$( PATH="$S:$PATH"; export PATH; SNYK_SKIP=1 g hook run pre-commit 2>&1 ); rc=$?
expect "T24 scan errors (exit 1) -> blocked" "$rc" 1
saw   "T24a ... as a scan error, not a finding" "$out" "could not complete the scan"

out=$( PATH="$S:$PATH"; export PATH; GITLEAKS_DEGRADED_OK=1 SNYK_SKIP=1 g hook run pre-commit 2>&1 ); rc=$?
expect "T25 scan errors + GITLEAKS_DEGRADED_OK=1 -> passes unscanned" "$rc" 0
saw   "T25a ... and warns it is unscanned" "$out" "committing UNSCANNED"
reset_tree

# A finding exits 3 under --exit-code 3, and no override passes it.
tok2="ghp_$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 36)"
printf 'token = "%s"\n' "$tok2" > "$T/leak2.txt"; g add leak2.txt
out=$(GITLEAKS_DEGRADED_OK=1 SNYK_SKIP=1 g hook run pre-commit 2>&1); rc=$?
expect "T26 staged PAT + GITLEAKS_DEGRADED_OK=1 -> still blocked (a finding is never overridable)" "$rc" 1
saw   "T26a ... as a finding, not a degraded scan" "$out" "found a secret"
reset_tree

# --- code_staged: Snyk Code runs only when source is staged ---------------
printf '# docs\n' > "$T/README.md"; printf 'a: 1\n' > "$T/c.yml"; g add README.md c.yml
expect "T11 docs + config only -> no source staged" "$(code)" 1; reset_tree
printf 'export const x = 1\n' > "$T/a.ts"; g add a.ts
expect "T12 a .ts file staged -> source staged" "$(code)" 0; reset_tree
printf '# docs\n' > "$T/README.md"; printf 'x = 1\n' > "$T/b.py"; g add README.md b.py
expect "T13 docs + a .py file -> source staged" "$(code)" 0; reset_tree
printf 'class A {}\n' > "$T/A.JAVA"; g add A.JAVA
expect "T14 upper-case extension -> source staged" "$(code)" 0; reset_tree
printf '1\n' > "$T/gone.js"; g add gone.js; g commit -q --no-verify -m gone; g rm -q gone.js
expect "T15 only a deletion staged -> no source staged" "$(code)" 1; reset_tree
g reset -q --hard HEAD~1
printf '{"name":"t","version":"1.0.2","dependencies":{"left-pad":"1.0.0","is-odd":"3.0.1"}}\n' > "$T/package.json"; g add package.json
expect "T16 release-style package.json bump -> no source staged" "$(code)" 1; reset_tree

# --- staged_files: non-ASCII paths come through unquoted (core.quotePath) ---
mkdir -p "$T/src"; printf 'export const y = 2\n' > "$T/src/café.ts"; g add src
expect "T17 non-ASCII .ts path -> source staged" "$(code)" 0; reset_tree
mkdir -p "$T/café"; printf '{"name":"c","version":"1.0.0"}\n' > "$T/café/package.json"; g add café
expect "T18 non-ASCII manifest dir -> listed unquoted for the manifest scan" "$(lists 'café/package.json')" 0; reset_tree

# --- end to end: the daily stamp, with a stub snyk (no quota spent) --------
# A copy of the hook runs from a temp dir: the usage counters write next to
# the hook, and the canonical tree must stay clean.
# These cases, and the snyk-code-pr.sh ones below, assert the defaults: a
# switch exported by the caller must not change what they test.
unset SNYK_CODE_FORCE SNYK_HOOK_CODE_AT_COMMIT SNYK_HOOK_SEVERITY SNYK_HOOK_CODE_CAP SNYK_CODE_LOCK_WAIT SNYK_HOOK_ORG SNYK_SKIP SNYK_HOOK_CHAINED
HK=$(mktemp -d); STUB=$(mktemp -d); LOG="$STUB/calls"
cp "$HOOK" "$HERE/_lib.sh" "$HK/"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"; : > "$LOG"
g config core.hooksPath "$HK"
STAMPF="$(g rev-parse --absolute-git-dir)/snyk-code-stamp"; rm -f "$STAMPF"
printf '# docs\n' > "$T/README.md"; g add README.md
PATH="$STUB:$PATH" SNYK_HOOK_MODE=warn g hook run pre-commit >/dev/null 2>&1
ran=$(grep -c '^code test' "$LOG" 2>/dev/null); [ -f "$STAMPF" ] && st=1 || st=0
expect "T19 docs-only commit -> no Code run, no stamp" "$ran$st" 00; reset_tree
: > "$LOG"   # count only this case's calls
printf 'export const z = 3\n' > "$T/z.ts"; g add z.ts
# The default: no metered Code test at commit time. The daily stamp was per
# worktree, so every new worktree spent a test a day.
out=$( PATH="$STUB:$PATH" SNYK_HOOK_MODE=warn g hook run pre-commit 2>&1 )
ran=$(grep -c '^code test' "$LOG" 2>/dev/null); [ -f "$STAMPF" ] && st=1 || st=0
expect "T20d a source commit, default -> no Code run at commit, no stamp" "$ran$st" 00
saw   "T20e ... and it points at the pre-PR script" "$out" "snyk-code-pr.sh"
: > "$LOG"
PATH="$STUB:$PATH" SNYK_HOOK_CODE_AT_COMMIT=1 SNYK_HOOK_MODE=warn g hook run pre-commit >/dev/null 2>&1
ran=$(grep -c '^code test' "$LOG" 2>/dev/null); [ -f "$STAMPF" ] && st=1 || st=0
expect "T20 opted in at commit time -> Code runs once, stamp written" "$ran$st" 11
: > "$LOG"
PATH="$STUB:$PATH" SNYK_HOOK_CODE_AT_COMMIT=1 SNYK_HOOK_MODE=warn g hook run pre-commit >/dev/null 2>&1
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T20f opted in again the same day -> not re-spent" "$ran" 0; reset_tree

# A Code finding has to survive the once-a-day skip. Carrying only the date lost
# the block: the finding stamped the day, the retry an hour later took the skip,
# FAIL started at 0 again, and in block mode the same commit went through with
# the finding unfixed.
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$*" in "code test"*) exit 1 ;; esac\nexit 0\n' "$LOG" > "$STUB/snyk"
chmod +x "$STUB/snyk"
rm -f "$STAMPF"; : > "$LOG"
printf 'export const a = 1\n' > "$T/a.ts"; g add a.ts
PATH="$STUB:$PATH" SNYK_HOOK_CODE_AT_COMMIT=1 SNYK_HOOK_MODE=block g hook run pre-commit >/dev/null 2>&1
first=$?
expect "T27 Code finding, opted in -> blocked in block mode" "$first" 1
expect "T27a ... and the stamp records the verdict, not just the date" \
  "$(grep -c ':fail' "$STAMPF" 2>/dev/null)" 1
: > "$LOG"
PATH="$STUB:$PATH" SNYK_HOOK_MODE=block g hook run pre-commit >/dev/null 2>&1
second=$?
reran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T27b same-day retry -> still blocked, and no metered re-scan" "$second$reran" 10
reset_tree
rm -f "$STAMPF"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"

# --- snyk-code-pr.sh: one Code test per branch head, before the PR ---------
# Runs the copy in $HK, so the usage counter lands next to it and not in the
# canonical tree. Each case uses paths no other case has committed.
cp "$HERE/snyk-code-pr.sh" "$HK/"
PRS="$HK/snyk-code-pr.sh"
PSTAMP="$(g rev-parse --absolute-git-dir)/snyk-code-pr-stamps"
prs() { ( PATH="$STUB:$PATH" sh "$PRS" -C "$T" "$@" 2>&1 ); }
BASE=$(g rev-parse HEAD)
printf '# pr docs\n' > "$T/PRDOCS.md"; g add PRDOCS.md; g commit -q --no-verify -m prdocs
: > "$LOG"; out=$(prs "$BASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T40 docs-only branch -> not needed, no test spent" "$rc$ran" 00
saw   "T40a ... and says why" "$out" "nothing Snyk Code analyzes"
printf 'export const pr1 = 1\n' > "$T/pr1.ts"; g add pr1.ts; g commit -q --no-verify -m pr1
: > "$LOG"; out=$(prs "$BASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T41 branch with source -> one Code test, clean" "$rc$ran" 01
: > "$LOG"; out=$(prs "$BASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T42 same head again -> clean verdict reused, not re-spent" "$rc$ran" 00
saw   "T42a ... and says the head was already scanned" "$out" "already scanned"
# A verdict already saved for the head is about the COMMIT, so a dirty tree
# does not disturb it; a head with no verdict cannot be scanned from one.
printf 'export const dirty = 1\n' >> "$T/pr1.ts"
: > "$LOG"; out=$(prs "$BASE"); rc=$?
expect "T43p dirty tree, head already has a clean verdict -> the verdict is reused" "$rc" 0
reset_tree
printf 'export const pr1b = 1\n' > "$T/pr1b.ts"; g add pr1b.ts; g commit -q --no-verify -m pr1b
printf 'export const dirty = 1\n' >> "$T/pr1b.ts"
: > "$LOG"; out=$(prs "$BASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T43 new head, uncommitted change to a tracked file -> refused (exit 3), not spent" "$rc$ran" 30
saw   "T43a ... and says to commit first" "$out" "commit"
reset_tree
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) exit 1 ;; esac\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
printf 'export const pr2 = 2\n' > "$T/pr2.ts"; g add pr2.ts; g commit -q --no-verify -m pr2
: > "$LOG"; out=$(prs "$BASE"); rc=$?
expect "T44 new head, Snyk Code finding -> exit 1" "$rc" 1
: > "$LOG"; out=$(prs "$BASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T45 same head again -> the finding stands, not re-spent" "$rc$ran" 10
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) exit 2 ;; esac\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
: > "$LOG"; out=$( SNYK_CODE_FORCE=1 prs "$BASE" ); rc=$?
expect "T46 forced re-scan that errors -> exit 3 (no verdict)" "$rc" 3
: > "$LOG"; out=$(prs "$BASE"); rc=$?
expect "T46a ... and the saved finding still stands afterwards" "$rc" 1
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
printf 'export const pr3 = 3\n' > "$T/pr3.ts"; g add pr3.ts; g commit -q --no-verify -m pr3
: > "$LOG"; out=$( SNYK_HOOK_CODE_CAP=0 prs "$BASE" ); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T47 monthly cap reached -> exit 3, not run" "$rc$ran" 30
saw   "T47a ... and says the scan did NOT run" "$out" "NOT run"
: > "$LOG"; out=$(prs no-such-ref); rc=$?
expect "T48 unknown base ref -> exit 3, never a silent pass" "$rc" 3
: > "$LOG"; out=$( PATH="$STUB:$PATH" sh "$PRS" -C "$T/nope" 2>&1 ); rc=$?
expect "T49 a path that cannot be entered -> exit 3" "$rc" 3
NOREPO=$(mktemp -d)
: > "$LOG"; out=$( PATH="$STUB:$PATH" sh "$PRS" -C "$NOREPO" 2>&1 ); rc=$?
saw   "T49a a directory that is not a repository -> says so" "$out" "not a git repository"
expect "T49b ... and exits 3" "$rc" 3
rm -rf "$NOREPO"
# The documented call passes no base: it falls back to origin/main.
g update-ref refs/remotes/origin/main "$BASE"
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T50 no base given -> origin/main is the base, one Code test" "$rc$ran" 01
# The verdict lives in the COMMON git dir: a sibling worktree on the same head
# reuses it.
WT2=$(mktemp -d); rmdir "$WT2"; g worktree add -q --detach "$WT2" HEAD
: > "$LOG"; out=$( PATH="$STUB:$PATH" sh "$PRS" -C "$WT2" 2>&1 ); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T51 sibling worktree, same head -> verdict shared, not re-spent" "$rc$ran" 00
g worktree remove --force "$WT2"
# A pass at a laxer threshold is not a pass at the default one.
: > "$LOG"; out=$( SNYK_HOOK_SEVERITY=critical prs ); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T52 same head, another severity threshold -> scanned again" "$rc$ran" 01
# An untracked source file would be scanned too, and is not in the head.
printf 'export const pr4 = 4\n' > "$T/pr4.ts"; g add pr4.ts; g commit -q --no-verify -m pr4
printf 'export const loose = 1\n' > "$T/loose.ts"
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T53 untracked source file -> refused (exit 3), not spent" "$rc$ran" 30
rm -f "$T/loose.ts"
# A path git would C-quote must still count as source.
printf 'export const q = 1\n' > "$T/pr café.ts"; g add -A; g commit -q --no-verify -m quoted
QBASE=$(g rev-parse HEAD~1)
: > "$LOG"; out=$(prs "$QBASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T54 only a non-ASCII source path changed -> still scanned" "$rc$ran" 01
# .es6 is JavaScript to Snyk Code.
printf 'export const e = 1\n' > "$T/pr5.es6"; g add pr5.es6; g commit -q --no-verify -m es6
EBASE=$(g rev-parse HEAD~1)
: > "$LOG"; out=$(prs "$EBASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T56 only an .es6 file changed -> still scanned" "$rc$ran" 01
# A symlink replaced by a real source file is status T, not M.
ln -s pr1.ts "$T/link.ts"; g add link.ts; g commit -q --no-verify -m link
rm "$T/link.ts"; printf 'export const real = 1\n' > "$T/link.ts"; g add link.ts; g commit -q --no-verify -m typechange
TBASE=$(g rev-parse HEAD~1)
: > "$LOG"; out=$(prs "$TBASE"); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T57 only a type change (symlink -> source file) -> still scanned" "$rc$ran" 01
# An uncommitted .dcignore changes what Snyk scans without changing the head.
printf 'export const pr6 = 6\n' > "$T/pr6.ts"; g add pr6.ts; g commit -q --no-verify -m pr6
printf 'pr6.ts\n' > "$T/.dcignore"
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T58 untracked .dcignore -> refused (exit 3), not spent" "$rc$ran" 30
saw   "T58a ... and names the file" "$out" ".dcignore"
mkdir -p "$T/.git/info"; printf '.dcignore\n' >> "$T/.git/info/exclude"
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T58b git-ignored .dcignore -> refused as well" "$rc$ran" 30
rm -f "$T/.dcignore"
# Another run holds the lock: wait, then give up without spending.
mkdir "$PSTAMP.lock"
: > "$LOG"; out=$( SNYK_CODE_LOCK_WAIT=0 prs ); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T59 another run holds the lock -> exit 3, not spent" "$rc$ran" 30
if [ -d "$PSTAMP.lock" ]; then pass "T59a ... and the other run's lock is left alone"; else fail "T59a the other run's lock was removed"; fi
# A lock a killed run left behind is taken over.
touch -d '2 hours ago' "$PSTAMP.lock"
: > "$LOG"; out=$( SNYK_CODE_LOCK_WAIT=0 prs ); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T60 stale lock -> taken over, one Code test" "$rc$ran" 01
if [ -d "$PSTAMP.lock" ]; then fail "T60a the lock was left behind after the run"; else pass "T60a ... and the lock is released afterwards"; fi
# A stale lock that cannot be removed (here: not empty) must not spin: it is
# waited on like a live one, and the wait limit ends the run.
mkdir "$PSTAMP.lock"; : > "$PSTAMP.lock/x"; touch -d '2 hours ago' "$PSTAMP.lock"
printf 'export const pr6b = 6
' > "$T/pr6b.ts"; g add pr6b.ts; g commit -q --no-verify -m pr6b
: > "$LOG"; out=$( SNYK_CODE_LOCK_WAIT=0 prs ); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T64 stale lock that cannot be removed -> exit 3, no endless retry" "$rc$ran" 30
saw   "T64a ... and says to delete it by hand" "$out" "by hand"
rm -rf "$PSTAMP.lock"
# skip-worktree hides a file from the working tree while git calls it clean.
g update-index --skip-worktree pr6b.ts
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T65 skip-worktree file (sparse checkout) -> refused (exit 3), not spent" "$rc$ran" 30
saw   "T65a ... and says why" "$out" "sparse checkout"
g update-index --no-skip-worktree pr6b.ts
# assume-unchanged hides an edit: git status is clean, the file is not the head.
g update-index --assume-unchanged pr6b.ts
printf 'export const hidden = 1
' >> "$T/pr6b.ts"
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T66 assume-unchanged file with an edit -> refused (exit 3), not spent" "$rc$ran" 30
g update-index --no-assume-unchanged pr6b.ts; reset_tree
# An untracked root .gitignore can hide committed source from older Snyk CLIs.
printf 'pr6b.ts
' > "$T/.gitignore"
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T67 untracked root .gitignore -> refused (exit 3), not spent" "$rc$ran" 30
saw   "T67a ... and names the file" "$out" ".gitignore"
rm -f "$T/.gitignore"
# A verdict that cannot be published is reported, and leaves no temp file.
mv "$PSTAMP" "$PSTAMP.keep"; mkdir "$PSTAMP"
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T68 verdict file cannot be written -> the scan's result, one test" "$rc$ran" 01
saw   "T68a ... and says the verdict was not saved" "$out" "could not be saved"
left=$(find "$(dirname "$PSTAMP")" -maxdepth 1 -name 'snyk-code-pr-stamps.tmp.*' | wc -l | tr -d ' ')
expect "T68b ... and no temp file is left behind" "$left" 0
rmdir "$PSTAMP"; mv "$PSTAMP.keep" "$PSTAMP"
# The directory is refused before anything is written. A failed mv is the
# case that leaves a temp file to clean up: the stand-in mv always fails.
printf '#!/bin/sh\nexit 1\n' > "$STUB/mv"; chmod +x "$STUB/mv"
: > "$LOG"; out=$(prs); rc=$?
rm -f "$STUB/mv"
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T68c verdict file cannot be replaced -> the scan's result, one test" "$rc$ran" 01
saw   "T68d ... and says the verdict was not saved" "$out" "could not be saved"
left=$(find "$(dirname "$PSTAMP")" -maxdepth 1 -name 'snyk-code-pr-stamps.tmp.*' | wc -l | tr -d ' ')
expect "T68e ... and the temp file it wrote is removed" "$left" 0
# The index flags cannot be read: unknown is not clean. The stand-in git
# fails that one call and passes every other one through.
REAL_GIT=$(command -v git)
printf '#!/bin/sh\ncase "$*" in "ls-files -v") exit 1 ;; esac\nexec "%s" "$@"\n' "$REAL_GIT" > "$STUB/git"; chmod +x "$STUB/git"
: > "$LOG"; out=$(prs); rc=$?
rm -f "$STUB/git"
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T69 index flags cannot be read -> refused (exit 3), not spent" "$rc$ran" 30
saw   "T69a ... and says why" "$out" "index flags could not be read"
# A forced re-scan whose tree changes under it saves nothing, and the older
# verdict would answer a plain retry: the message says to force the retry.
: > "$LOG"; out=$(prs); rc=$?
expect "T70 setup: this head has a clean verdict" "$rc" 0
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) printf "export const late = 1\n" > "%s/late.ts"; exit 1 ;; esac\nexit 0\n' "$LOG" "$T" > "$STUB/snyk"; chmod +x "$STUB/snyk"
: > "$LOG"; out=$( SNYK_CODE_FORCE=1 prs ); rc=$?
rm -f "$T/late.ts"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
expect "T70a forced re-scan, tree changed under it -> exit 3" "$rc" 3
saw   "T70b ... and says the retry must be forced" "$out" "again with SNYK_CODE_FORCE=1"
# The head moving is different: the older verdict is the old head's, and the
# new head has none, so a plain retry scans. No forcing is asked for.
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) git -C "%s" commit -q --no-verify --allow-empty -m moved; exit 0 ;; esac\nexit 0\n' "$LOG" "$T" > "$STUB/snyk"; chmod +x "$STUB/snyk"
: > "$LOG"; out=$( SNYK_CODE_FORCE=1 prs ); rc=$?
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
expect "T70c forced re-scan, head moved under it -> exit 3" "$rc" 3
saw   "T70d ... and says the head moved" "$out" "the head moved"
case $out in *SNYK_CODE_FORCE=1*) fail "T70e the head moved, yet the message asks for a forced retry" ;; *) pass "T70e ... and does not ask for a forced retry" ;; esac
# A saved finding belongs to the head the scan started on, not the new one.
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) exit 1 ;; esac\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
: > "$LOG"; out=$(prs); rc=$?
expect "T70f setup: this head has a saved finding" "$rc" 1
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) git -C "%s" commit -q --no-verify --allow-empty -m moved2; exit 0 ;; esac\nexit 0\n' "$LOG" "$T" > "$STUB/snyk"; chmod +x "$STUB/snyk"
: > "$LOG"; out=$( SNYK_CODE_FORCE=1 prs ); rc=$?
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
expect "T70g forced re-scan of a head with a finding, head moved -> exit 3" "$rc" 3
saw   "T70h ... and names the head the finding belongs to" "$out" "the head the scan started on"
case $out in *"on this head still stands"*) fail "T70i the finding is pinned on the new head" ;; *) pass "T70i ... and does not pin the finding on the new head" ;; esac
# Snyk's exit 3 is "no supported files": not a clean scan, and never a pass.
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) exit 3 ;; esac\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
printf 'export const pr7 = 7\n' > "$T/pr7.ts"; g add pr7.ts; g commit -q --no-verify -m pr7
: > "$LOG"; out=$(prs); rc=$?
expect "T61 Snyk reports no supported files -> exit 0" "$rc" 0
if grep -q "^$(g rev-parse HEAD) high none$" "$PSTAMP"; then pass "T61a ... recorded as none, not pass"; else fail "T61a no-supported-files was not recorded as none"; fi
: > "$LOG"; out=$(prs); rc=$?
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T61b same head again -> not re-spent" "$rc$ran" 00
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) exit 1 ;; esac\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
printf 'export const pr8 = 8\n' > "$T/pr8.ts"; g add pr8.ts; g commit -q --no-verify -m pr8
: > "$LOG"; out=$(prs); rc=$?
printf '#!/bin/sh\necho "$*" >> "%s"\ncase "$1" in code) exit 3 ;; esac\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
: > "$LOG"; out=$( SNYK_CODE_FORCE=1 prs ); rc=$?
expect "T62 forced re-scan reports no supported files on a head with a finding -> exit 3" "$rc" 3
: > "$LOG"; out=$(prs); rc=$?
expect "T62a ... and the finding still stands" "$rc" 1
# Another run saves a finding for this head after the first read of the
# verdict and before this run takes the lock (which it gets without waiting).
# The mkdir stand-in writes that finding at the moment the lock is taken.
printf 'export const pr9 = 9\n' > "$T/pr9.ts"; g add pr9.ts; g commit -q --no-verify -m pr9
REAL_MKDIR=$(command -v mkdir)
printf '#!/bin/sh\ncase "$1" in *.lock) printf "%%s high fail\\n" "%s" >> "%s" ;; esac\nexec "%s" "$@"\n' "$(g rev-parse HEAD)" "$PSTAMP" "$REAL_MKDIR" > "$STUB/mkdir"; chmod +x "$STUB/mkdir"
: > "$LOG"; out=$(prs); rc=$?
rm -f "$STUB/mkdir"
ran=$(grep -c '^code test' "$LOG" 2>/dev/null)
expect "T63 finding saved by another run just before the lock -> exit 1, not scanned" "$rc$ran" 10
: > "$LOG"; out=$(prs); rc=$?
expect "T63a ... and the finding was not replaced by none" "$rc" 1
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$LOG" > "$STUB/snyk"; chmod +x "$STUB/snyk"
out=$( sh "$PRS" --help 2>&1 )
case "$out" in *'HOOK_DIR='*) fail "T55 --help prints code" ;; *'Exit codes'*) pass "T55 --help prints the header comment and no code" ;; *) fail "T55 --help printed nothing useful" ;; esac
g update-ref -d refs/remotes/origin/main
rm -f "$PSTAMP"

# A repo-local hook must run under its own shebang, not forced through `sh`.
# Husky and the pre-commit framework both generate non-sh hooks, so forcing sh
# broke exactly the hooks the chaining exists to preserve. A python3 hook is the
# discriminator: run as `sh`, it is a syntax error and the commit fails.
printf '#!/bin/sh\nexit 0\n' > "$STUB/snyk"; chmod +x "$STUB/snyk"
# The interpreter is a stub we control, so the test needs no python/bash and
# does not depend on how any real interpreter resolves paths. Executed directly,
# the shebang runs the stub and the marker appears. Forced through `sh`, the
# shebang is just a comment, the body runs under sh, and no marker appears.
LOCALHOOKS="$(g rev-parse --absolute-git-dir)/hooks"; mkdir -p "$LOCALHOOKS"
MARK="$STUB/local-hook-ran"
printf '#!/bin/sh\nprintf ran > "%s"\nexit 0\n' "$MARK" > "$STUB/myterp"
chmod +x "$STUB/myterp"
printf '#!%s\nexit 0\n' "$STUB/myterp" > "$LOCALHOOKS/pre-commit"
chmod +x "$LOCALHOOKS/pre-commit"
rm -f "$MARK" "$STAMPF"
printf '# docs\n' > "$T/README.md"; g add README.md
PATH="$STUB:$PATH" SNYK_HOOK_MODE=off g hook run pre-commit >/dev/null 2>&1
rc=$?
[ -f "$MARK" ] && chained=1 || chained=0
expect "T28 a project hook runs under its own shebang, not forced through sh" "$rc$chained" 01
rm -f "$LOCALHOOKS/pre-commit" "$MARK"; reset_tree

g config core.hooksPath "$HERE"; rm -rf "$HK" "$STUB"

# core.hooksPath makes git ignore a repo's .git/hooks for EVERY event, so any
# client-side event without a forwarding hook here silently stops working in
# every repo on the machine. This guards the set rather than the behaviour: add
# the forwarder when you add an event, or this fails.
EXPECTED="applypatch-msg commit-msg post-applypatch post-checkout post-commit
post-index-change post-merge post-rewrite pre-applypatch pre-auto-gc
pre-commit pre-merge-commit pre-push pre-rebase prepare-commit-msg
push-to-checkout sendemail-validate"
missing=""
for h in $EXPECTED; do
  [ -f "$HERE/$h" ] || missing="$missing $h"
done
expect "T29 every client-side hook event is forwarded (missing:${missing:- none})" "${missing:-none}" none

# --- the pip opt-in, which shipped with no coverage at all ----------------
# `pip install -r` BUILDS packages, and a source distribution's build runs
# arbitrary code as the developer, so the switch has to be off by default and an
# emptied switch has to stay off. The second case is why these exist: the
# original used `${VAR:-...}`, which substitutes on EMPTY as well as unset, so
# an explicitly emptied switch fell through to an enabled git setting and ran
# the build. A one-character bug in a hook nobody was testing.
HK2=$(mktemp -d); STUB2=$(mktemp -d); LOG2="$STUB2/calls"
cp "$HOOK" "$HERE/_lib.sh" "$HK2/"
printf '#!/bin/sh
echo "$*" >> "%s"
exit 0
' "$LOG2" > "$STUB2/snyk"; chmod +x "$STUB2/snyk"; : > "$LOG2"

# Stub the Python side as well, because these cases exist to prove that no
# package build happens -- so when one FAILS it must not perform the build in
# order to report it. With the `:-` bug restored, T30a reached a real
# `python -m venv` and a real `pip install`, downloading and building packages
# on the developer's machine before printing its failure: the regression test
# doing the exact thing it forbids. `-m venv` here fabricates a venv whose
# interpreter is another stub, so the hook still takes its success path and the
# pip call is recorded instead of run.
# PYLOG is exported, and the stubs reference it at RUNTIME through a QUOTED
# heredoc. An unquoted heredoc bakes the path in at generation time, so a temp
# path containing a dollar sign would be re-expanded when the stub ran: the
# append would go nowhere, the stub would still exit 0, and no_py would read an
# empty log and report ok. Verified -- /tmp/has$dollar/pycalls bakes down to
# /tmp/has/pycalls. Quoting the heredoc removes the escaping problem outright
# rather than managing it.
export PYLOG="$STUB2/pycalls"; : > "$PYLOG"
for _py in python python3; do
  cat > "$STUB2/$_py" <<'PYSTUB'
#!/bin/sh
# A stub that cannot record is worse than no stub: the log reads empty and the
# assertion reports ok. Fail loudly rather than silently.
[ -n "$PYLOG" ] || { echo "PYSTUB-ERROR: PYLOG unset" >&2; exit 97; }
echo "$*" >> "$PYLOG" || { echo "PYSTUB-ERROR: cannot write PYLOG" >&2; exit 97; }
if [ "$1" = -m ] && [ "$2" = venv ] && [ -n "$3" ]; then
  mkdir -p "$3/bin" || exit 1
  printf '#!/bin/sh\n[ -n "$PYLOG" ] || { echo "PYSTUB-ERROR: PYLOG unset" >&2; exit 97; }\necho "venv-python $*" >> "$PYLOG" || { echo "PYSTUB-ERROR: cannot write PYLOG" >&2; exit 97; }\nexit 0\n' > "$3/bin/python"
  chmod +x "$3/bin/python"
fi
exit 0
PYSTUB
  chmod +x "$STUB2/$_py"
done
no_py() { # no_py <label> <output> -- assert Python was not invoked at all
  n=$(wc -c < "$PYLOG" 2>/dev/null | tr -d ' ')
  # The call log is the primary detector, but an empty log is NOT sufficient on
  # its own, because it cannot tell "nothing ran" from "something ran that we
  # could not see". The hook invokes both `python -m venv` and `pip install`
  # with >/dev/null 2>&1, so the stub's PYSTUB-ERROR on stderr never reaches
  # this output; what surfaces instead is the hook's OWN fallback message,
  # because the stub's exit 97 makes the venv step fail. Those messages are
  # therefore positive evidence that Python was invoked. The old T31a assertion
  # already detected them and I dropped that signal when I replaced it -- the
  # replacement was right about the backwards shape and wrong to discard the
  # coverage. Caught by CodeRabbit on #432. (Note the hook logs NOTHING on the
  # success path, so for a successful install the log is the only detector,
  # which is why both checks have to stay.)
  case "$2" in
    *PYSTUB-ERROR*|*"could not create a temp venv"*|*"pip install into a temp venv failed"*)
      fail "$1 (the hook reached its venv/pip fallback, so Python ran; an empty log proves nothing)"
      : > "$PYLOG"; return ;;
  esac
  if [ "${n:-0}" = 0 ]; then pass "$1"; else fail "$1 (ran: $(tr '\n' ';' < "$PYLOG"))"; fi
  : > "$PYLOG"
}
g config core.hooksPath "$HK2"
printf 'requests==2.31.0
' > "$T/requirements.txt"; g add requirements.txt

# SNYK_HOOK_OS_CAP is pinned in every case below. All three share one hook copy
# and therefore one monthly Open Source usage counter, which each run
# increments, and the hook reads `${SNYK_HOOK_OS_CAP:-180}`. So a low cap
# exported in the caller's environment -- or simply enough accumulated runs --
# would make a later case reach the cap and SKIP the manifest before the opt-in
# is ever read. It would then report ok without having tested its subject.
g config hook.snykPipInstall 0
out=$( unset SNYK_HOOK_PIP_INSTALL; PATH="$STUB2:$PATH" SNYK_HOOK_OS_CAP=999 SNYK_HOOK_MODE=warn g hook run pre-commit 2>&1 )
saw "T30 changed requirements -> no pip install by default" "$out" "not installing it to test it"
no_py "T30 ... and Python was never invoked" "$out"

g config hook.snykPipInstall 1
out=$( SNYK_HOOK_PIP_INSTALL= PATH="$STUB2:$PATH" SNYK_HOOK_OS_CAP=999 SNYK_HOOK_MODE=warn g hook run pre-commit 2>&1 )
saw "T30a empty switch beats an enabled git setting -> still no pip install" "$out" "not installing it to test it"
no_py "T30a ... and Python was never invoked" "$out"

# A GLOBAL setting must not enable it either: the README promises a
# PER-REPOSITORY opt-in, and plain `git config --get` reads local, then global,
# then system. GIT_CONFIG_GLOBAL points git at a throwaway file, so this proves
# the scoping without touching the developer's real ~/.gitconfig.
g config --unset hook.snykPipInstall 2>/dev/null
printf '[hook]
	snykPipInstall = 1
' > "$STUB2/fakeglobal"
out=$( unset SNYK_HOOK_PIP_INSTALL; GIT_CONFIG_GLOBAL="$STUB2/fakeglobal" PATH="$STUB2:$PATH" SNYK_HOOK_OS_CAP=999 SNYK_HOOK_MODE=warn g hook run pre-commit 2>&1 )
saw "T30b a global setting does not enable it -> still no pip install" "$out" "not installing it to test it"
no_py "T30b ... and Python was never invoked" "$out"

g config --unset hook.snykPipInstall 2>/dev/null
g config core.hooksPath "$HERE"; rm -rf "$HK2" "$STUB2"; reset_tree

[ "$FAIL" -eq 0 ] && echo "all cases pass" || echo "FAILURES above"
exit "$FAIL"
