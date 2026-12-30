#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run the CI build of one repo locally, in the same kind of container. Usage:
#   ci/local.sh [--rebuild-image] <repo-dir>
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
super="$(dirname "$here")"
image=waldrich-ci:latest

rebuild=0
if [[ ${1:-} == --rebuild-image ]]; then rebuild=1; shift; fi
repo_arg="${1:?usage: local.sh [--rebuild-image] <repo-dir>}"
repo="$(cd "$repo_arg" && pwd)"

if [[ $rebuild == 1 ]] || ! docker image inspect "$image" >/dev/null 2>&1; then
    docker build -t "$image" -f "$here/Dockerfile" "$super"
fi

exec docker run --rm \
    -v "$repo":/src:ro \
    -v "$super/ci":/ci:ro \
    -v "$super/system":/system:ro \
    -e WALDRICH_CI_NO_INSTALL=1 \
    "$image" /ci/build.sh /src
