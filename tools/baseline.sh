#!/usr/bin/env bash
# Records whether each repo builds and passes its tests before the Waldrich rename.
# Usage: tools/baseline.sh [repo-name ...]   (default: all 25 repos)
# Output: ~/.local/state/waldrich-rename-backup/baseline.txt  (one line per repo:
#         "repo build=OK|FAIL tests=PASSED/TOTAL"), logs in ../logs/<repo>.log.
# Builds go to build-baseline inside each repo. Nothing is installed.
set -u
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
projects="$(dirname "$root")"
out="$HOME/.local/state/waldrich-rename-backup"
logs="$out/logs"; log=
mkdir -p "$logs"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
jobs="$(nproc)"

repos=(
  "$root"/waldrich-{archive,backup,calculator,calendar,cleaner,clock,connect,contacts,convert,disks,firewall,games,images,keepass,logs,markdown,monitor,network,notepad,shot,store,tasks} "$root"/vitro-themes
  "$projects/waldrich-island"
  "$projects/waldrich-dock"
)

extra_flags() {
  case "$(basename "$1")" in
    waldrich-disks)    echo "-DBUILD_ENGINE=ON -DBUILD_INTERFACE=ON" ;;
    waldrich-island) echo "-DCMAKE_PREFIX_PATH=$HOME/.local" ;;
    waldrich-dock)   echo "-DCMAKE_PREFIX_PATH=$HOME/.local -DCMAKE_INSTALL_PREFIX=$HOME/.local -DKDE_INSTALL_QTPLUGINDIR=lib/plugins -DKDE_INSTALL_PLUGINDIR=lib/plugins -DKDE_INSTALL_QMLDIR=lib/qml" ;;
  esac
}

# Test executables are EXCLUDE_FROM_ALL in most repos: build every tst_* target too.
build_tests() {
  local t
  t="$(cmake --build build-baseline --target help | sed -nE 's/^\.\.\. (tst_[A-Za-z0-9_]+).*/\1/p' | grep -Ev '_(autogen|autogen_timestamp_deps|qmlimportscan|qmlpreview|qmllint|qmllint_json|qmllint_module|qmlcachegen|other_files|resources)$' | sort -u | tr '\n' ' ')"
  [ -z "$t" ] && return 0
  # shellcheck disable=SC2086
  cmake --build build-baseline -j"$jobs" --target $t >> "$log" 2>&1
}

run_one() {
  local dir="$1" name build tests total rc
  name="$(basename "$dir")"; log="$logs/$name.log"; : > "$log"
  cd "$dir" || { echo "$name build=FAIL tests=-/-"; return; }
  if [ "$name" = vitro-themes ]; then
    # test_install.py is a standalone script (no pytest tests), so run it as one test.
    if python -c 'import pytest' 2>/dev/null && ls test_*.py >/dev/null 2>&1 && python -m pytest --collect-only -q >/dev/null 2>&1; then
      python -m pytest -q >> "$log" 2>&1; rc=$?
      tests="$(grep -Eo '[0-9]+ passed' "$log" | tail -1 | grep -Eo '[0-9]+')"; tests="${tests:-0}"
      local failed; failed="$(grep -Eo '[0-9]+ failed' "$log" | tail -1 | grep -Eo '[0-9]+')"
      total=$((tests + ${failed:-0}))
    else
      python test_install.py >> "$log" 2>&1; rc=$?
      if [ $rc -eq 0 ]; then tests=1; else tests=0; fi; total=1
    fi
    if [ $rc -eq 0 ]; then build=OK; else build=FAIL; fi
    echo "$name build=$build tests=$tests/$total"
    return
  fi
  # shellcheck disable=SC2046
  if cmake -S . -B build-baseline -DBUILD_TESTING=ON $(extra_flags "$dir") >> "$log" 2>&1 \
     && cmake --build build-baseline -j"$jobs" >> "$log" 2>&1 \
     && build_tests; then
    build=OK
    ctest --test-dir build-baseline --timeout 600 >> "$log" 2>&1
    local line total failed
    line="$(grep -E 'tests passed' "$log" | tail -1)"
    total="$(sed -nE 's/.*out of ([0-9]+).*/\1/p' <<<"$line")"
    failed="$(sed -nE 's/.*passed, ([0-9]+) tests failed.*/\1/p' <<<"$line")"
    if [ -n "$total" ]; then tests="$((total - ${failed:-0}))/$total"; else tests="0/0"; fi
  else
    build=FAIL; tests="-/-"
  fi
  echo "$name build=$build tests=$tests"
}

if [ $# -gt 0 ]; then
  sel=(); for n in "$@"; do for r in "${repos[@]}"; do [ "$(basename "$r")" = "$n" ] && sel+=("$r"); done; done
  repos=("${sel[@]}")
  : > "$out/baseline.partial.txt"
  for r in "${repos[@]}"; do run_one "$r" | tee -a "$out/baseline.partial.txt"; done
  exit 0
fi
: > "$out/baseline.txt"
for r in "${repos[@]}"; do run_one "$r" | tee -a "$out/baseline.txt"; done
