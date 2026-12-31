#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Install, update, rebuild or remove all of Waldrich for the current user.
#   install.sh            install or update the 22 apps, the island, the dock and the Vitro theme
#   install.sh --update   git pull the superproject, its submodules and the siblings, then the same
#   install.sh --rebuild  rebuild when KDE or Qt changed since the last build (the user unit runs this)
#   install.sh --system   the root part: packages, Disks, engines, pacman hooks, rollback
#   install.sh --remove   undo the user install (data and config are kept)
#   --dry-run             print the steps, change nothing
# waldrich-disks installs to /usr/local and needs root, so only --system runs it. Store, cleaner
# and firewall need root for their engines too; --system installs those with --engine.
# WALDRICH_HERE, WALDRICH_PARENT and WALDRICH_ROOT move the app checkouts, the sibling repos and
# the root-owned stamp (tests and Task 6 use them). --setup-only is for tests: no deps check, no build.
set -euo pipefail

self=$(cd "$(dirname "$0")" && pwd) # where this script and its system/ files are
here=${WALDRICH_HERE:-$self} # the superproject with the app submodules
parent=${WALDRICH_PARENT:-$(dirname "$here")}
root=${WALDRICH_ROOT:-}
state=$HOME/.local/state/waldrich
github=https://github.com/jvwaldrich0

apps=(calculator connect shot tasks keepass monitor images notepad markdown archive clock
      calendar contacts logs cleaner convert store backup network games firewall settings)
engines=(store cleaner firewall)
siblings=(waldrich-island waldrich-dock vitro)
hooks=(10-waldrich-checkpoint 90-waldrich-rebuild 95-waldrich-paccache)
units=(waldrich-rebuild.path waldrich-rebuild.service waldrich-shell.target)
shell=(waldrich-island waldrich-dock) # their services, which the two repos install
versions_of=(qt6-base kwin plasma-workspace kcoreaddons)

mode=install dry=0
build_deps=() runtime_deps=() restart_failed=()

usage() { echo "usage: install.sh [--update|--rebuild|--system|--remove] [--dry-run]" >&2; exit 2; }

# ---- helpers: every step goes through these so --dry-run can print it instead ----

run() { # run <command...>
    if ((dry)); then echo "$*"; else "$@" || exit 1; fi
}
soft() { # like run, but a failure only warns
    if ((dry)); then echo "$*"; else "$@" || echo "warning: $* failed" >&2; fi
}
in_dir() { # in_dir <dir> <command...>
    local dir=$1; shift
    if ((dry)); then echo "(cd $dir && $*)"; return; fi
    [[ -d $dir ]] || { echo "$dir is missing (run: git submodule update --init)" >&2; exit 1; }
    (cd "$dir" && "$@") || exit 1
}
step() { echo "== $1"; } # the rebuild reads the last one from the log to name the failing repo
notify() { # a missing notification daemon never fails the rebuild
    notify-send -a Waldrich "$@" || true
}
list_from() { # list_from <file>: the package names in it; a missing or empty file is an error
    local out
    [[ -r $1 ]] || { echo "Cannot read $1" >&2; return 1; }
    out=$(awk '{ sub(/#.*/, ""); for (i = 1; i <= NF; i++) print $i }' "$1") || return 1
    [[ -n $out ]] || { echo "$1 lists no packages" >&2; return 1; }
    printf '%s\n' "$out"
}
load_deps() {
    local build runtime
    build=$(list_from "$self/system/deps-build.txt") || return 1
    runtime=$(list_from "$self/system/deps-runtime.txt") || return 1
    mapfile -t build_deps <<< "$build"
    mapfile -t runtime_deps <<< "$runtime"
}

disks_note() { # also on failure, so it is never missed
    if [[ $mode == remove ]]; then
        echo "waldrich-disks needs root. To remove it, run: cd $here/waldrich-disks && ./install.sh --remove"
    else
        echo "waldrich-disks needs root. Run: $self/install.sh --system  (or: cd $here/waldrich-disks && ./install.sh)"
    fi
}

# ---- before building ----

refuse() { echo "$1" >&2; ((dry)); } # fails the check, except in a dry run, which still shows the plan

check_platform() { # Arch with Plasma 6
    local v
    [[ -f $root/etc/arch-release ]] || { refuse "This is not Arch Linux ($root/etc/arch-release is missing)."; return; }
    command -v pacman > /dev/null || { refuse "pacman was not found. Waldrich needs Arch Linux."; return; }
    v=$(pacman -Q plasma-workspace 2> /dev/null | awk '$1 == "plasma-workspace" { print $2 }') || true
    [[ -n $v ]] || { refuse "plasma-workspace is not installed. Waldrich needs Plasma 6."; return; }
    [[ $v == 6.* ]] || { refuse "Plasma $v found. Waldrich needs Plasma 6."; return; }
}

check_deps() { # missing build packages stop the install; missing runtime ones only warn
    local missing rc=0
    load_deps || return 1
    missing=$(pacman -T "${runtime_deps[@]}") || true
    [[ -z $missing ]] || echo "Optional packages missing: ${missing//$'\n'/ } (./install.sh --system installs them)" >&2
    missing=$(pacman -T "${build_deps[@]}") || rc=$?
    ((rc)) || return 0
    if [[ -z $missing ]]; then refuse "Could not check the packages (pacman -T failed with $rc)."; return; fi
    refuse "Missing packages. Run: sudo pacman -S --needed ${missing//$'\n'/ }  (or ./install.sh --system)"
}

preflight() { check_platform && check_deps; }

ensure_siblings() {
    local name
    for name in "${siblings[@]}"; do
        [[ -e $parent/$name ]] || run git clone "$github/$name.git" "$parent/$name"
    done
}

# ---- setup: environment, units, autostart ----

env_content() {
    cat <<'EOF'
# Generated by Waldrich install.sh: the island, the dock and the theme install C++ plugins and QML
# modules into ~/.local, which is not a system prefix. The guards keep the paths from being added twice.
prepend() {  # prepend <var> <dir>
    local cur=${!1:-}
    case ":$cur:" in
        *":$2:"*) return 0 ;;
    esac
    export "$1=$2${cur:+:$cur}"
}

prepend QML_IMPORT_PATH "$HOME/.local/lib/qml"
prepend QT_PLUGIN_PATH  "$HOME/.local/lib/plugins"

unset -f prepend
EOF
}

write_env_file() {
    local file=$HOME/.config/plasma-workspace/env/waldrich.sh
    if ((dry)); then echo "write $file (only if its content differs)"; return; fi
    if env_content | cmp -s - "$file" 2> /dev/null; then return 0; fi
    mkdir -p "$(dirname "$file")"
    env_content > "$file"
}

write_install_path() { # the user service reads this to find install.sh
    local file=$HOME/.local/share/waldrich/install-path
    if ((dry)); then echo "write $file ($self/install.sh)"; return; fi
    mkdir -p "$(dirname "$file")"
    echo "$self/install.sh" > "$file"
}

install_units() {
    local unit dest=$HOME/.config/systemd/user
    for unit in "${units[@]}"; do
        if ((dry)); then echo "install -Dm644 $self/system/user/$unit $dest/$unit"
        elif ! cmp -s "$self/system/user/$unit" "$dest/$unit" 2> /dev/null; then
            install -Dm644 "$self/system/user/$unit" "$dest/$unit"
        fi
    done
    soft systemctl --user daemon-reload
    soft systemctl --user enable --now waldrich-rebuild.path
    soft systemctl --user enable waldrich-rebuild.service
}

autostart_of() { # the autostart entry the island or the dock had before it had a service
    case $1 in waldrich-island) echo waldrich-island.desktop ;; *) echo lu.waldrich.dock.desktop ;; esac
}
binary_of() { case $1 in waldrich-dock) echo waldrichdock ;; *) echo "$1" ;; esac; }
enabled() { [[ -L $HOME/.config/systemd/user/graphical-session.target.wants/$1.service ]]; }

install_menu_entry() { # one entry for the pair; the two are built without theirs
    local dest=$HOME/.local/share/applications/lu.waldrich.Shell.desktop
    if ((dry)); then echo "write $dest"; return; fi
    mkdir -p "$(dirname "$dest")"
    sed "s|@BIN@|$HOME/.local/bin|" "$self/system/user/lu.waldrich.Shell.desktop" > "$dest"
}

# Start the island and the dock with the session through their services. The first time everybody gets
# them, as with the autostart entries before; after that, who turned one off keeps it off.
enable_shell() {
    local name entry moved=$state/shell-services
    if ((dry)); then
        echo "systemctl --user enable waldrich-shell.target ${shell[*]/%/.service} (once), and remove their autostart entries"
        return
    fi
    if ! systemctl --user is-active --quiet graphical-session.target; then
        echo "note: no graphical session was found, so the island and the dock are not set to start with it. Run install.sh again from Plasma." >&2
        return
    fi
    soft systemctl --user daemon-reload
    soft systemctl --user enable waldrich-shell.target
    for name in "${shell[@]}"; do
        entry=$HOME/.config/autostart/$(autostart_of "$name")
        # an entry is there after the first time when the setting was turned on in a session without systemd
        if [[ -e $moved && ! -e $entry ]]; then continue; fi
        if [[ -e $entry ]] && grep -qiE '^(Hidden=true|X-GNOME-Autostart-enabled=false)' "$entry"; then continue; fi
        if systemctl --user enable "$name.service"; then rm -f "$entry"
        else echo "warning: $name.service could not be enabled" >&2; fi
    done
    mkdir -p "$state"
    touch "$moved"
}

# plugin and QML paths for children that run before the next login (the theme check, the restarts)
export_paths() {
    case ":${QT_PLUGIN_PATH:-}:" in *":$HOME/.local/lib/plugins:"*) ;;
        *) export QT_PLUGIN_PATH=$HOME/.local/lib/plugins${QT_PLUGIN_PATH:+:$QT_PLUGIN_PATH} ;; esac
    case ":${QML_IMPORT_PATH:-}:" in *":$HOME/.local/lib/qml:"*) ;;
        *) export QML_IMPORT_PATH=$HOME/.local/lib/qml${QML_IMPORT_PATH:+:$QML_IMPORT_PATH} ;; esac
}

setup_user() {
    write_env_file
    write_install_path
    install_units
}

# ---- building ----

drop_stale_build() { # drop_stale_build <source dir> <build dir name>: a cache from another checkout path breaks cmake
    local src=$1 name=$2 build cached
    build=$src/$name
    [[ -f $build/CMakeCache.txt ]] || return 0
    cached=$(sed -n 's/^CMAKE_HOME_DIRECTORY:[A-Z]*=//p' "$build/CMakeCache.txt" | head -n 1)
    [[ $cached != "$src" ]] || return 0
    case $build in
        "$src"/build | "$src"/build-waldrich) ;;
        *) echo "refusing to remove $build" >&2; exit 1 ;;
    esac
    echo "removing stale build directory $build (it was configured for ${cached:-another source})"
    if ((dry)); then return 0; fi
    rm -rf -- "$build"
}

cmake_build() { # cmake_build <dir> [extra cmake args]
    local dir=$1; shift
    drop_stale_build "$dir" build-waldrich
    in_dir "$dir" cmake -S . -B build-waldrich -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_PREFIX_PATH="$HOME/.local" -DCMAKE_INSTALL_PREFIX="$HOME/.local" "$@"
    in_dir "$dir" cmake --build build-waldrich -j"${JOBS:-$(nproc)}"
    in_dir "$dir" cmake --install build-waldrich
}

build_apps() {
    local app
    for app in "${apps[@]}"; do
        step "waldrich-$app"
        drop_stale_build "$here/waldrich-$app" build
        in_dir "$here/waldrich-$app" ./install.sh
    done
}

build_island() { step waldrich-island; cmake_build "$parent/waldrich-island" -DMENU_ENTRY=OFF; }

build_dock() {
    step waldrich-dock
    cmake_build "$parent/waldrich-dock" -DKDE_INSTALL_QTPLUGINDIR=lib/plugins \
        -DKDE_INSTALL_PLUGINDIR=lib/plugins -DKDE_INSTALL_QMLDIR=lib/qml -DBUILD_TESTING=OFF -DMENU_ENTRY=OFF
}

build_theme() { # its install.sh refuses unless QT_PLUGIN_PATH has ~/.local/lib/plugins
    step vitro
    export_paths
    in_dir "$parent/vitro" env "QT_PLUGIN_PATH=$QT_PLUGIN_PATH" ./install.sh
}

record_built() {
    if ((dry)); then echo "pacman -Q ${versions_of[*]} > $state/built-against"; return; fi
    # explicit exits: in a rebuild this runs where errexit is off
    mkdir -p "$state" || exit 1
    pacman -Q "${versions_of[@]}" > "$state/built-against.tmp" || exit 1
    mv "$state/built-against.tmp" "$state/built-against" || exit 1
}

build_all() { build_apps; build_island; build_dock; build_theme; step built-against; record_built; }

# ---- modes ----

do_install() {
    preflight || exit 1
    ensure_siblings
    setup_user
    build_all
    install_menu_entry
    enable_shell
}

do_update() {
    local name dirty
    # --remote follows each submodule's branch; a plain update would rewind the ones ahead of the superproject
    # shellcheck disable=SC2016  # $displaypath is expanded by git submodule foreach, not here
    dirty=$(git -C "$here" submodule foreach --quiet 'git diff --quiet && git diff --cached --quiet || echo "$displaypath"') ||
        { echo "Could not check the submodules for changes." >&2; exit 1; }
    if [[ -n $dirty ]]; then
        echo "Uncommitted changes in: ${dirty//$'\n'/ }. Commit or stash them, then run --update again." >&2
        exit 1
    fi
    run git -C "$here" pull --ff-only
    run git -C "$here" submodule update --init --remote --merge
    for name in "${siblings[@]}"; do
        if [[ -e $parent/$name ]]; then run git -C "$parent/$name" pull --ff-only; fi
    done
    # the pull may have changed this script, so the install runs the new one
    if ((dry)); then exec "$self/install.sh" --dry-run; fi
    exec "$self/install.sh"
}

# restart_shell <name...>: stop them, also one that was started by hand, wait for them to go, and start
# their services. Failures go to restart_failed.
restart_shell() {
    local name p i
    restart_failed=()
    # the session may be older than ~/.config/plasma-workspace/env/waldrich.sh
    soft systemctl --user import-environment QT_PLUGIN_PATH QML_IMPORT_PATH
    soft systemctl --user daemon-reload
    for name in "$@"; do soft systemctl --user stop "$name.service"; done
    for name in "$@"; do
        p=$(binary_of "$name")
        if ((dry)); then echo "pkill -u $(id -u) -x $p, and wait until it has exited (5 s at most)"; continue; fi
        pkill -u "$(id -u)" -x "$p" || true
        for ((i = 0; i < 50; i++)); do pgrep -u "$(id -u)" -x "$p" > /dev/null || break; sleep 0.1; done
    done
    for name in "$@"; do
        if ((dry)); then echo "systemctl --user start $name.service"
        elif pgrep -u "$(id -u)" -x "$(binary_of "$name")" > /dev/null; then restart_failed+=("$name") # still alive: no second copy
        elif ! systemctl --user start "$name.service"; then restart_failed+=("$name"); fi
    done
    ((${#restart_failed[@]} == 0))
}

do_rebuild() {
    local stamp=$root/var/lib/waldrich/rebuild-stamp built=$state/built-against
    local log=$state/rebuild.log running=() ok=1 repo p
    [[ -f $stamp ]] || return 0
    if [[ -f $built && $(< "$stamp") == "$(< "$built")" ]]; then return 0; fi

    notify "Rebuilding Waldrich" "KDE or Qt was updated."
    if ((dry)); then
        { preflight && ensure_siblings && build_all; } && ok=0
    else
        mkdir -p "$state"
        # every step exits on failure, so the subshell stops at the first broken repo
        (preflight || exit 1; ensure_siblings; build_all) > "$log" 2>&1 && ok=0
    fi
    if ((ok)); then
        repo=$(grep '^== ' "$log" 2> /dev/null | tail -1 | cut -c4- || true)
        notify "Waldrich rebuild failed" "${repo:-setup} — see $log"
        return 1
    fi
    # decided after the build: one that started meanwhile, or starts with the session, comes back
    for p in "${shell[@]}"; do
        if pgrep -u "$(id -u)" -x "$(binary_of "$p")" > /dev/null || enabled "$p" || [[ -e $HOME/.config/autostart/$(autostart_of "$p") ]]; then
            running+=("$p")
        fi
    done
    export_paths
    if ! restart_shell "${running[@]}"; then
        echo "could not restart: ${restart_failed[*]}" >> "$log"
        notify "Waldrich rebuild failed" "could not restart ${restart_failed[*]} — see $log"
        return 1
    fi
    notify "Waldrich is up to date"
}

do_system() {
    local name
    load_deps || exit 1
    run sudo pacman -S --needed "${build_deps[@]}" "${runtime_deps[@]}" pacman-contrib
    in_dir "$here/waldrich-disks" ./install.sh
    for name in "${engines[@]}"; do in_dir "$here/waldrich-$name" ./install.sh --engine; done
    run sudo install -Dm755 "$self/system/mark-rebuild" /usr/local/libexec/waldrich/mark-rebuild
    run sudo install -Dm755 "$self/system/checkpoint" /usr/local/libexec/waldrich/checkpoint
    run sudo install -Dm755 "$self/system/waldrich-rollback" /usr/local/bin/waldrich-rollback
    for name in "${hooks[@]}"; do
        run sudo install -Dm644 "$self/system/hooks/$name.hook" "/etc/pacman.d/hooks/$name.hook"
    done
    run sudo install -dm755 /var/lib/waldrich
}

attempt() { # attempt <command...>: a failure warns and is remembered, the removal goes on
    ( "$@" ) || { echo "warning: $* failed" >&2; failed=1; }
}

do_remove() {
    local app dir name failed=0
    # before their files go
    soft systemctl --user disable --now waldrich-shell.target "${shell[@]/%/.service}"
    for app in "${apps[@]}"; do
        if [[ ! -d $here/waldrich-$app ]] && ((!dry)); then echo "waldrich-$app is not checked out, skipped" >&2; continue; fi
        attempt in_dir "$here/waldrich-$app" ./install.sh --remove
    done
    for name in waldrich-island waldrich-dock; do
        dir=$parent/$name
        # shellcheck disable=SC2028  # echo prints the command; the \n is for xargs
        if ((dry)); then echo "(cd $dir && xargs -d '\n' rm -f -- < build-waldrich/install_manifest.txt)"
        elif [[ -f $dir/build-waldrich/install_manifest.txt ]]; then
            # shellcheck disable=SC2016  # eval expands $dir
            attempt eval 'cd "$dir" && xargs -d "\n" rm -f -- < build-waldrich/install_manifest.txt'
        else echo "$name: no install manifest, nothing to remove" >&2; fi
    done
    if [[ -d $parent/vitro ]] || ((dry)); then attempt in_dir "$parent/vitro" ./install.sh --remove; fi
    soft systemctl --user disable --now waldrich-rebuild.path
    soft systemctl --user disable waldrich-rebuild.service
    for name in "${units[@]}"; do attempt run rm -f "$HOME/.config/systemd/user/$name"; done
    soft systemctl --user daemon-reload
    attempt run rm -f "$HOME/.config/plasma-workspace/env/waldrich.sh" "$HOME/.local/share/waldrich/install-path"
    for name in "${shell[@]}"; do attempt run rm -f "$HOME/.config/autostart/$(autostart_of "$name")"; done
    attempt run rm -f "$HOME/.local/share/applications/lu.waldrich.Shell.desktop" "$state/shell-services"
    return "$failed"
}

main() {
    local arg
    for arg in "$@"; do
        case $arg in
            --dry-run) dry=1 ;;
            --update|--rebuild|--system|--remove|--setup-only)
                [[ $mode == install ]] || usage
                mode=${arg#--} ;;
            *) usage ;;
        esac
    done
    case $mode in
        install) ((dry)) || trap disks_note EXIT; do_install; ((!dry)) || disks_note ;;
        update) do_update ;;
        rebuild) do_rebuild ;;
        system) do_system ;;
        remove) ((dry)) || trap disks_note EXIT; do_remove; ((!dry)) || disks_note ;;
        setup-only) setup_user; install_menu_entry; enable_shell ;;
    esac
}
main "$@"
