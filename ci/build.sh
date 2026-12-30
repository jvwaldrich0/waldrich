#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build one Waldrich repo and run its fast tests. Used by GitHub Actions and ci/local.sh.
# Usage: ci/build.sh <repo-dir>
# Env: WALDRICH_CI_NO_INSTALL=1 skips the base package install (the image has it),
#      WALDRICH_CI_INPLACE=1 builds in <repo-dir> instead of a copy, WORK sets the copy dir.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_arg="${1:?usage: build.sh <repo-dir>}"
repo="$(cd "$repo_arg" && pwd)" || exit 2
name="$(basename "$repo")"
deps="$here/../system/deps-build.txt"

unset CI_PACKAGES CI_CMAKE_FLAGS CI_SKIP_TESTS CI_SKIP_REASON
if [[ -r $repo/.github/ci.env ]]; then
    # shellcheck disable=SC1091
    . "$repo/.github/ci.env"
fi
if [[ -n ${CI_SKIP_TESTS:-} && -z ${CI_SKIP_REASON:-} ]]; then
    echo "waldrich-ci: CI_SKIP_REASON is required when CI_SKIP_TESTS is set" >&2
    exit 2
fi

export QT_QPA_PLATFORM=offscreen
HOME="$(mktemp -d)"
export HOME

pkgs=()
if [[ ${WALDRICH_CI_NO_INSTALL:-} != 1 ]]; then
    [[ -r $deps ]] || { echo "waldrich-ci: cannot read $deps" >&2; exit 2; }
    mapfile -t pkgs < <(awk '{ sub(/#.*/, ""); for (i = 1; i <= NF; i++) print $i }' "$deps")
fi
# shellcheck disable=SC2206
pkgs+=(${CI_PACKAGES:-})
if [[ ${#pkgs[@]} -gt 0 ]]; then
    pacman -Syu --noconfirm --needed "${pkgs[@]}" || exit $?
fi

if [[ ${WALDRICH_CI_INPLACE:-} == 1 ]]; then
    src="$repo"
else
    src="${WORK:-/tmp/waldrich-ci-src}"
    rm -rf "$src"
    mkdir -p "$src"
    cp -a "$repo/." "$src/" || exit $?
fi
cd "$src" || exit 2

skipped="${CI_SKIP_TESTS:-none}"
if [[ -f CMakeLists.txt ]]; then
    # shellcheck disable=SC2086
    cmake -S . -B build-ci -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON ${CI_CMAKE_FLAGS:-} || exit $?
    jobs="$(nproc)"
    cmake --build build-ci -j"$jobs" || exit $?
    # Test executables are EXCLUDE_FROM_ALL in most repos: build every tst_* target too.
    targets="$(cmake --build build-ci --target help | sed -nE 's/^\.\.\. (tst_[A-Za-z0-9_]+).*/\1/p' \
        | grep -Ev '_(autogen|autogen_timestamp_deps|qmlimportscan|qmlpreview|qmllint|qmllint_json|qmllint_module|qmlcachegen|other_files|resources)$' \
        | sort -u | tr '\n' ' ')"
    if [[ -n $targets ]]; then
        # shellcheck disable=SC2086
        cmake --build build-ci -j"$jobs" --target $targets || exit $?
    fi
    log="$(mktemp)"
    ctest --test-dir build-ci --output-on-failure --timeout 300 ${CI_SKIP_TESTS:+-E "$CI_SKIP_TESTS"} 2>&1 | tee "$log"
    rc=${PIPESTATUS[0]}
    line="$(grep -E 'tests passed' "$log" | tail -1)"
    total="$(sed -nE 's/.*out of ([0-9]+).*/\1/p' <<<"$line")"
    failed="$(sed -nE 's/.*passed, ([0-9]+) tests? failed.*/\1/p' <<<"$line")"
    total="${total:-0}"
    passed=$((total - ${failed:-0}))
elif [[ -f test_install.py ]]; then
    python3 test_install.py; rc=$?
    total=1; passed=$((rc == 0 ? 1 : 0))
elif [[ -d tests ]] || compgen -G 'test_*.py' >/dev/null; then
    python3 -m unittest discover; rc=$?
    total=1; passed=$((rc == 0 ? 1 : 0))
else
    rc=0; total=0; passed=0
fi

if [[ $rc -eq 0 ]]; then
    echo "waldrich-ci: $name build OK, tests $passed/$total (skipped: $skipped)"
else
    echo "waldrich-ci: $name FAILED rc=$rc, tests $passed/$total (skipped: $skipped)"
fi
exit "$rc"
