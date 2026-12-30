#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Install every Waldrich app for the current user, one after the other, or remove them.
# waldrich-disks installs to /usr/local and needs root, so it is not run here. Store, cleaner and
# firewall call sudo themselves for their root part.
# usage: install.sh [--remove] [--dry-run]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)

apps=(calculator connect shot tasks keepass monitor images notepad markdown archive clock
      calendar contacts logs cleaner convert store backup network games firewall)
remove=() dry=0
for arg in "$@"; do
    case $arg in
        --remove) remove=(--remove) ;;
        --dry-run) dry=1 ;;
        *) echo "usage: install.sh [--remove] [--dry-run]" >&2; exit 2 ;;
    esac
done

disks_note() { # also on failure, so it is never missed
    echo "waldrich-disks needs root. Run it yourself: cd $here/waldrich-disks && ./install.sh ${remove[*]}"
}
((dry)) || trap disks_note EXIT

for app in "${apps[@]}"; do
    dir=$here/waldrich-$app
    if ((dry)); then echo "(cd $dir && ./install.sh ${remove[*]})"; continue; fi
    [[ -x $dir/install.sh ]] || { echo "waldrich-$app: no install.sh (run: git submodule update --init)" >&2; exit 1; }
    echo "== waldrich-$app"
    (cd "$dir" && ./install.sh "${remove[@]}")
done
if ((dry)); then disks_note; fi
