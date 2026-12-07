#!/bin/sh
# Shared helpers for the global git hooks.
# Source lives in a repo; the installed copy is whatever core.hooksPath
# points at (install.sh defaults to ~/.githooks). Re-run install.sh after editing.
# Runs under POSIX sh: WSL /bin/sh and Git for Windows sh.exe.

# Run the repo-local hook of the same name, if the repo has one.
# Git ignores .git/hooks when core.hooksPath is set, so the global hook chains to it.
chain_local_hook() {
  _name=$1
  shift
  # Recursion guard: git rev-parse --git-path hooks returns core.hooksPath (this dir),
  # so resolve the repo's own hooks dir from the common git dir instead.
  [ "${SNYK_HOOK_CHAINED:-0}" = 0 ] || return 0
  _common=$(git rev-parse --git-common-dir 2>/dev/null) || return 0
  case "$_common" in /*|[A-Za-z]:/*) ;; *) _common="$(git rev-parse --show-toplevel)/$_common" ;; esac
  _local="$_common/hooks"
  [ "$_local" = "$HOOK_DIR" ] && return 0
  if [ -f "$_local/$_name" ]; then
    # Run it the way git would: let its shebang choose the interpreter. Forcing
    # `sh` breaks any hook written for bash, node or python -- which is most of
    # them, since Husky and the pre-commit framework both generate non-sh hooks.
    # `sh` stays as the fallback for a hook with no executable bit, common on
    # Windows checkouts where git cannot store the mode.
    if [ -x "$_local/$_name" ]; then
      SNYK_HOOK_CHAINED=1 "$_local/$_name" "$@" || return $?
    else
      SNYK_HOOK_CHAINED=1 sh "$_local/$_name" "$@" || return $?
    fi
  fi
  return 0
}

log() { printf 'snyk-hook: %s\n' "$*" >&2; }

# Monthly soft counter, one file per org per month, shared by WSL and Windows.
usage_file() {
  _dir="$HOOK_DIR/usage"
  mkdir -p "$_dir"
  printf '%s/%s-%s.txt' "$_dir" "$(date +%Y-%m)" "$1"
}
usage_get() { # usage_get <org> <key>
  _f=$(usage_file "$1")
  [ -f "$_f" ] || { echo 0; return; }
  _v=$(grep "^$2=" "$_f" | tail -n1 | cut -d= -f2)
  echo "${_v:-0}"
}
usage_inc() { # usage_inc <org> <key>
  _f=$(usage_file "$1")
  _n=$(( $(usage_get "$1" "$2") + 1 ))
  if [ -f "$_f" ] && grep -q "^$2=" "$_f"; then
    sed -i "s/^$2=.*/$2=$_n/" "$_f"
  else
    printf '%s=%s\n' "$2" "$_n" >> "$_f"
  fi
}

# Does stdin (one path per line) name a file Snyk Code analyzes?
# Docs, data, and config (.md, .json, .yml, .toml, lockfiles) are not.
# Extensions are matched case-insensitively. The hooks are global, so the list
# covers the languages and server-side templates Snyk Code analyzes, not only
# the ones these repos use. When in doubt, add an extension: a spent test is
# cheaper than a missed scan.
# Exit 0: at least one. Exit 1: definitely none. Anything else: unknown.
has_snyk_code_file() {
  tr '[:upper:]' '[:lower:]' \
    | grep -qE '\.(js|jsx|mjs|cjs|es|es6|ts|tsx|mts|cts|vue|ejs|html|htm|py|java|jsp|jspx|kt|kts|go|rb|erb|php|phtml|cs|cshtml|aspx|vb|c|cc|cpp|cxx|h|hh|hpp|hxx|m|swift|scala|groovy|rs|ex|exs|cls|trigger)$'
}

# Snyk org. Free-plan test budgets are counted per org, so a repo that
# belongs to a second org should name it and get its own budget:
#   git config --local hook.snykOrg <org-slug>     (one repo)
#   SNYK_HOOK_ORG=<org-slug> git commit ...        (one commit or one run)
# Unset, the Snyk CLI's own default org is used and the counter is shared.
# Sets REMOTE, ORG and ORG_OPT for the repository in the current directory.
# shellcheck disable=SC2034  # read by the scripts that source this file
snyk_org_setup() {
  REMOTE=$(git remote get-url origin 2>/dev/null)
  ORG=${SNYK_HOOK_ORG:-$(git config --get hook.snykOrg 2>/dev/null)}
  if [ -n "$ORG" ]; then ORG_OPT="--org=$ORG"; else ORG=default; ORG_OPT=""; fi
}
