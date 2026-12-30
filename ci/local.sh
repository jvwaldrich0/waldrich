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

# The image is labelled with the hash of the package list and the Dockerfile, and rebuilt when either changes.
deps_hash="$(cat "$super/system/deps-build.txt" "$here/Dockerfile" | sha256sum | cut -d' ' -f1)"
have_hash="$(docker image inspect -f '{{index .Config.Labels "waldrich.deps-sha256"}}' "$image" 2>/dev/null || true)"
if [[ $rebuild == 1 || $have_hash != "$deps_hash" ]]; then
    docker build -t "$image" --label "waldrich.deps-sha256=$deps_hash" -f "$here/Dockerfile" "$super"
fi

# --init reaps orphaned child processes, as on GitHub's runners.
exec docker run --rm --init \
    -v "$repo":/src:ro \
    -v "$super/ci":/ci:ro \
    -v "$super/system":/system:ro \
    -e WALDRICH_CI_NO_INSTALL=1 \
    -e WALDRICH_CI_NAME="$(basename "$repo")" \
    "$image" /ci/build.sh /src
