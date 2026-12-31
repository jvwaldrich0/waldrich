#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# The island and the dock under a real systemd user manager, in a nested KWin and a home made for it:
# moving over from the autostart entries, login, a crash of one, restart, stop, each alone, removal.
# Not part of the fast tests: it needs both programs built and takes a minute on each platform.
#   STAGE=<prefix both are installed to> DOCK=<waldrich-dock checkout> tests/shell_session.sh [wayland|xcb]
# The namespaces keep it apart from the session it is run from: its own processes, all gone at the end,
# and its own view of the cgroups.
set -u
here=$(cd "$(dirname "$0")" && pwd)
: "${STAGE:?}" "${DOCK:?}"
export STAGE DOCK PLATFORM=${1:-wayland}

case ${2-} in
"")
    work=$(mktemp -d /tmp/waldrich-shell.XXXXXX) || exit 2
    export WORK=$work
    DBUS_SYSTEM_BUS_ADDRESS=unix:path=/nonexistent unshare --user --map-current-user --keep-caps --mount --pid \
        --fork --kill-child --mount-proc --cgroup "$0" "$PLATFORM" compositor
    rc=$?
    ((rc == 0)) || { tail -n 25 "$work/systemd.log" "$work/log"; }
    rm -rf --one-file-system -- "$work" "/tmp/waldrichdock.${work##*.}.lock"
    exit $rc ;;
compositor)
    mount -t cgroup2 none /sys/fs/cgroup || exit 2
    # The real one is root's, whom nobody is in here, and KWin wants to know the owner.
    mount -t tmpfs -o mode=1777 none /tmp/.X11-unix || exit 2
    # shellcheck disable=SC1091
    . "$DOCK/tests/lib/nested_kwin.sh"
    mkdir -p "$WORK/home/.config/autostart" "$WORK/empty"
    cp -a "$STAGE" "$WORK/home/.local"
    # The dock's lock file in /tmp goes by the user's name; a real dock may be running.
    printf '#!/bin/bash\nexport USER=%s\nexec "%s" "%s" session\n' "${WORK##*.}" "$here/$(basename "$0")" "$PLATFORM" > "$WORK/session.sh"
    chmod +x "$WORK/session.sh"
    launch_nested_kwin --home "$WORK/home" --width 1920 --height 1080 --timeout 300 --kwin --xwayland -- "$WORK/session.sh" 2> "$WORK/log"
    exit $? ;;
esac

# ---- inside the compositor ----

failed=0
check() { # check <what> <command...>
    local what=$1; shift
    if "$@"; then echo "pass  $PLATFORM: $what"; else echo "FAIL  $PLATFORM: $what"; failed=1; fi
}
pid() { systemctl --user show -P MainPID "$1.service"; }
up() { local n; for n in "$@"; do [[ $(systemctl --user is-active "$n") == active && $(pid "$n") != 0 ]] || return 1; done; }
down() { local n; for n in "$@"; do [[ $(systemctl --user is-active "$n") =~ ^(inactive|failed|unknown)$ ]] || return 1; done; }
one_each() { [[ $(pgrep -xc waldrich-island) == "$1" && $(pgrep -xc waldrichdock) == "$2" ]]; }
on_bus() { busctl --user status lu.waldrich.Island.Instance > /dev/null 2>&1; }
login() { systemctl --user start session.target; sleep "${1:-12}"; }
logout_() { systemctl --user stop session.target graphical-session.target; sleep 3; }
installer() { WALDRICH_HERE=$WORK/empty WALDRICH_PARENT=$WORK/empty "$here/../install.sh" "$@" > /dev/null 2>&1; }

export QT_QPA_PLATFORM=$PLATFORM XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 XDG_DATA_DIRS=/usr/local/share:/usr/share
export QT_PLUGIN_PATH=$HOME/.local/lib/plugins QML_IMPORT_PATH=$HOME/.local/lib/qml
wants=$HOME/.config/systemd/user/graphical-session.target.wants
mkdir -p "$HOME/.config/systemd/user"
# Stands in for Plasma's own session target.
printf '[Unit]\nBindsTo=graphical-session.target\nBefore=graphical-session.target\n' > "$HOME/.config/systemd/user/session.target"
printf '[behaviour]\ntourSeen=true\n' > "$HOME/.config/waldrich-island.conf"
unset NOTIFY_SOCKET INVOCATION_ID JOURNAL_STREAM MANAGERPID SYSTEMD_EXEC_PID
/usr/lib/systemd/systemd --user --unit=basic.target 2> "$WORK/systemd.log" &
sleep 2
# Plasma does this at login.
systemctl --user import-environment DISPLAY XAUTHORITY WAYLAND_DISPLAY QT_QPA_PLATFORM QT_PLUGIN_PATH QML_IMPORT_PATH XDG_DATA_DIRS \
    XDG_CURRENT_DESKTOP KDE_FULL_SESSION KDE_SESSION_VERSION DBUS_SESSION_BUS_ADDRESS USER

for name in waldrich-island lu.waldrich.dock; do
    cp "$HOME/.local/share/applications/$name.desktop" "$HOME/.config/autostart/"
done
login 1
installer --setup-only
check "the autostart entries are gone" test -z "$(ls -A "$HOME/.config/autostart")"
check "both services are enabled" test -L "$wants/waldrich-island.service" -a -L "$wants/waldrich-dock.service"
logout_

login
check "login starts both" up waldrich-island waldrich-dock
check "one of each runs" one_each 1 1
check "Plasma's volume popup is off" grep -q 'Enabled=false' "$HOME/.config/plasmarc"

for name in waldrich-island waldrich-dock; do
    other=waldrich-dock; [[ $name == waldrich-dock ]] && other=waldrich-island
    was=$(pid "$name") stays=$(pid "$other")
    [[ $was == 0 ]] || kill -KILL "$was"
    sleep 4
    check "$name comes back after a crash" test "$(pid "$name")" != "$was" -a "$(pid "$name")" != 0
    check "$other is left alone" test "$(pid "$other")" = "$stays"
done

was=$(pid waldrich-island) stays=$(pid waldrich-dock)
systemctl --user restart waldrich-shell.target; sleep 4
check "restart restarts both" up waldrich-island waldrich-dock
check "with new processes" test "$(pid waldrich-island)" != "$was" -a "$(pid waldrich-dock)" != "$stays"
systemctl --user stop waldrich-shell.target
for ((i = 0; i < 50; i++)); do down waldrich-island waldrich-dock && break; sleep 0.1; done
echo "      they needed $((i / 10)).$((i % 10)) s"
check "stop stops both" one_each 0 0
check "none of them failed" test -z "$(systemctl --user list-units --failed --plain --no-legend 'waldrich-*')"
check "and Plasma has its volume popup back" bash -c '! grep -q Enabled=false "$HOME/.config/plasmarc"'
systemctl --user start waldrich-shell.target; sleep 8
check "start starts both" up waldrich-island waldrich-dock

busctl --user call lu.waldrich.waldrichdock /WaldrichDock lu.waldrich.Dock setAutostart b false
check "the dock's own setting turns its service off" test ! -e "$wants/waldrich-dock.service"
installer --setup-only
check "and an update leaves it off" test ! -e "$wants/waldrich-dock.service" -a -L "$wants/waldrich-island.service"
logout_
check "logout stops both" one_each 0 0
login 6
check "the island starts alone" one_each 1 0
systemctl --user disable -q waldrich-island.service
systemctl --user enable -q waldrich-dock.service
logout_; login
check "the dock starts alone" one_each 0 1

"$HOME/.local/bin/waldrich-island" --settings & sleep 4
"$STAGE/bin/waldrich-island" --settings
check "a second island asks the first for its settings" test $? = 0 -a "$(pgrep -xc waldrich-island)" = 1
check "the island is on the bus" on_bus
kill %2 2> /dev/null

installer --remove
check "removal stops both" down waldrich-island waldrich-dock
check "and leaves no unit, link or entry" test -z "$(find "$HOME/.config" "$HOME/.local/share/applications" -name '*waldrich-shell*' -o -name '*Shell.desktop' -o -path '*wants*' -name 'waldrich-*')"
exit $failed
