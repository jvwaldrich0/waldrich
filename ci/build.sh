#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build one Waldrich repo and run its fast tests. Used by GitHub Actions and ci/local.sh.
# Usage: ci/build.sh <repo-dir>
# Env: WALDRICH_CI_NO_INSTALL=1 skips the base package install (the image has it),
#      WALDRICH_CI_INPLACE=1 builds in <repo-dir> instead of a copy, WORK sets the copy dir,
#      CCACHE_DIR sets the ccache directory (the workflow caches it).
#      WALDRICH_CI_NAME names the repo in the summary line (local.sh passes it).
#      WALDRICH_CI_UID and WALDRICH_CI_LOCALTIME exist only so the tests can fake root.
# As root it installs packages, then builds and tests as the user "builder".
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_arg="${1:?usage: build.sh <repo-dir>}"
repo="$(cd "$repo_arg" && pwd)" || exit 2
name="${WALDRICH_CI_NAME:-$(basename "$repo")}"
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

# Running as root (the Actions container) means: install packages as root, then build and test
# as an unprivileged "builder" user, because several tests fail only as root. The uid can be
# overridden with WALDRICH_CI_UID so the tests can exercise both paths with stub commands.
uid="${WALDRICH_CI_UID:-$(id -u)}"

export QT_QPA_PLATFORM=offscreen
export TZ=UTC
tmphome="$(mktemp -d)"
log="$(mktemp)"
trap 'rm -rf "$tmphome" "$log"' EXIT
HOME="$tmphome"
export HOME

localtime="${WALDRICH_CI_LOCALTIME:-/etc/localtime}"
if [[ $uid -eq 0 && ! -e $localtime ]]; then
    ln -sf /usr/share/zoneinfo/UTC "$localtime" 2>/dev/null || true
fi

# Whole words only, no globbing. A flag cannot contain spaces.
extra_pkgs=()
extra_flags=()
read -r -a extra_pkgs <<<"${CI_PACKAGES:-}"
read -r -a extra_flags <<<"${CI_CMAKE_FLAGS:-}"

pkgs=()
if [[ ${WALDRICH_CI_NO_INSTALL:-} != 1 ]]; then
    [[ -r $deps ]] || { echo "waldrich-ci: cannot read $deps" >&2; exit 2; }
    mapfile -t pkgs < <(awk '{ sub(/#.*/, ""); for (i = 1; i <= NF; i++) print $i }' "$deps")
    pkgs+=(ccache dbus)
fi
pkgs+=("${extra_pkgs[@]}")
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

# run: command prefix for build, test and stats steps.
run=()
export CCACHE_MAXSIZE="${CCACHE_MAXSIZE:-1G}"
if [[ $uid -eq 0 && ${WALDRICH_CI_INPLACE:-} != 1 ]]; then
    id -u builder >/dev/null 2>&1 || useradd -m builder || exit $?
    # The default must be reachable by builder: the temp HOME is a root-only directory.
    export CCACHE_DIR="${CCACHE_DIR:-/home/builder/.ccache}"
    mkdir -p "$CCACHE_DIR"
    chown -R builder: "$src" "$CCACHE_DIR" || exit $?
    # A session-like environment for the build user. Without it the island's qml test
    # test_the_music failed in about a quarter of the runs (10 of 10 passed with it).
    xdg=/tmp/xdg-builder
    mkdir -p "$xdg" && chmod 700 "$xdg" && chown builder: "$xdg" || exit $?
    run=(runuser -u builder -- env HOME=/home/builder XDG_RUNTIME_DIR="$xdg")
    "${run[@]}" fc-cache -f >/dev/null 2>&1 || true
fi
export CCACHE_DIR="${CCACHE_DIR:-$HOME/.ccache}"
mkdir -p "$CCACHE_DIR"
cd "$src" || exit 2
echo "waldrich-ci: $name builds as $("${run[@]}" id -un) in $src"

launcher=()
if command -v ccache >/dev/null 2>&1; then
    launcher=(-DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache)
fi

# step <name> <command...>: run it, and on failure print the summary line and exit.
step() {
    local what="$1" code
    shift
    "$@"
    code=$?
    if [[ $code -ne 0 ]]; then
        echo "waldrich-ci: $name FAILED at $what"
        exit "$code"
    fi
}

skipped="${CI_SKIP_TESTS:-none}"
if [[ -f CMakeLists.txt ]]; then
    step configure "${run[@]}" cmake -S . -B build-ci -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
        "${launcher[@]}" "${extra_flags[@]}"
    jobs="$(nproc)"
    step build "${run[@]}" cmake --build build-ci -j"$jobs"
    # Test executables are EXCLUDE_FROM_ALL in most repos: build every tst_* target too.
    targets="$("${run[@]}" cmake --build build-ci --target help | sed -nE 's/^\.\.\. (tst_[A-Za-z0-9_]+).*/\1/p' \
        | grep -Ev '_(autogen|autogen_timestamp_deps|qmlimportscan|qmlpreview|qmllint|qmllint_json|qmllint_module|qmlcachegen|other_files|resources)$' \
        | sort -u | tr '\n' ' ')"
    if [[ -n $targets ]]; then
        read -r -a target_list <<<"$targets"
        step "build tests" "${run[@]}" cmake --build build-ci -j"$jobs" --target "${target_list[@]}"
    fi
    # ctest writes to a file, not to a pipe: a test that leaves a background process behind
    # (the dock's nested kwin) would otherwise hold the pipe open and hang the job after the
    # tests passed. tail shows the log as it grows.
    tail -n +1 -f "$log" &
    tailpid=$!
    "${run[@]}" dbus-run-session -- ctest --test-dir build-ci --output-on-failure --timeout 300 \
        ${CI_SKIP_TESTS:+-E "$CI_SKIP_TESTS"} >"$log" 2>&1 </dev/null
    rc=$?
    sleep 1
    kill "$tailpid" 2>/dev/null
    wait "$tailpid" 2>/dev/null
    # Whatever the tests left running is not needed any more.
    if [[ ${#run[@]} -gt 0 ]]; then pkill -KILL -u builder || true; fi
    line="$(grep -E 'tests passed' "$log" | tail -1)"
    total="$(sed -nE 's/.*out of ([0-9]+).*/\1/p' <<<"$line")"
    failed="$(sed -nE 's/.*passed, ([0-9]+) tests? failed.*/\1/p' <<<"$line")"
    total="${total:-0}"
    passed=$((total - ${failed:-0}))
    if [[ ${#launcher[@]} -gt 0 ]]; then "${run[@]}" ccache -s || true; fi
elif [[ -f test_install.py ]]; then
    "${run[@]}" python3 test_install.py; rc=$?
    total=1; passed=$((rc == 0 ? 1 : 0))
elif [[ -d tests ]] || compgen -G 'test_*.py' >/dev/null; then
    "${run[@]}" python3 -m unittest discover; rc=$?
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
