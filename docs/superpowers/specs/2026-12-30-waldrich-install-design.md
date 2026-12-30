# Waldrich step 2: install from GitHub, made safe

Date: 2026-12-30. Approved in conversation; this writes it down.

## Why

Waldrich is for any Arch + Plasma user. Today installing it means building 24 repos by hand. A KDE/Qt update can break the island and the dock without warning, as 6.8.3 → 6.8.4 did. And nothing protects the user if an update goes wrong. Step 2 makes Waldrich installable with one command, keeps it working across KDE/Qt updates, and gives the user a way back after an update.

## Goals

1. **One command installs everything for the current user:** the 21 apps, the island, the dock and the Vitro theme. The same command, run again, updates everything (`git pull` + rebuild). Another flag removes it.
2. **The root part is separate and explicit:** Disks, the optional engines (Store, Cleaner, Firewall) and the pacman hooks. It runs only with `--system`, through sudo.
3. **Rebuild after KDE/Qt updates:** when pacman updates Qt, KDE Frameworks, Plasma or KWin libraries, Waldrich is rebuilt as the user, and the island and dock are restarted. The user gets a notification when it starts and when it ends, or when it fails.
4. **Light rollback instead of snapshots.** This machine, and many others, has no room for full snapshots (17 GB free on `/`).
   - Before each pacman transaction, a checkpoint saves the exact package list and a copy of `/etc`.
   - The 5 most recent checkpoints are kept.
   - The pacman cache keeps the 2 latest versions of each package.
   - `waldrich-rollback` goes back to a checkpoint.

## Non-goals

- Full system snapshots (Timeshift/snapper). That is left for later, as an option for machines with btrfs or spare space.
- An AUR package or a pacman repo. Nothing is published outside GitHub yet.
- CI. That is step 3.
- Changes to the apps themselves.

## Anti-goals

These would make it a failure even if it works:

- The hook building as root, or writing into the user's home as root.
- A pacman transaction blocked or slowed by a rebuild. The rebuild runs after the transaction, in the user's session, not inside pacman.
- Rollback changing anything without first showing the plan and asking.
- Secrets from `/etc` (shadow, keys) becoming readable by anyone but root.
- Breaking X11 or Wayland.

## Design

### Sources

- The superproject `waldrich` holds the 22 apps as submodules (as today), plus `vitro-themes`.
- The island, the dock and the theme live in their own repos, **cloned next to the superproject**: `<parent>/waldrich-island`, `<parent>/waldrich-dock`, `<parent>/vitro`. On this machine that is exactly `~/Projects/…`, so nothing moves.
- If a sibling is missing, the installer clones it from `https://github.com/jvwaldrich0/<name>`.

### `install.sh` (superproject root, replaces today's)

```
./install.sh            install or update everything for this user
./install.sh --update   git pull superproject + submodules + siblings, then the same as above
./install.sh --system   the root part (asks for sudo): deps, Disks, engines, hooks
./install.sh --remove   remove what install put in ~/.local (user data kept)
./install.sh --dry-run  print the steps, change nothing
```

- **Before building:** it checks that this is Arch with Plasma 6. It checks the build dependencies with `pacman -T`. If any are missing, it prints the exact `sudo pacman -S --needed …` line and stops (or `--system` installs them).
- **Building:** the apps use their own `./install.sh`. The island, the dock and the theme are built with the cmake lines already used on this machine (prefix `~/.local`, the dock with `KDE_INSTALL_*DIR=lib/…` and `-DBUILD_TESTING=OFF`). Their build dirs are `build-waldrich/` inside each repo.
- **Setup:**
  - autostart entries `waldrich-island.desktop` and `lu.waldrich.dock.desktop` (only if missing)
  - `QT_PLUGIN_PATH`/`QML_IMPORT_PATH` for `~/.local` via `~/.config/plasma-workspace/env/waldrich.sh` (idempotent, same guard style as the existing env file)
  - the user units `waldrich-rebuild.{path,service}`
- At the end it records what it built against in `~/.local/state/waldrich/built-against`: the versions of qt6-base, kwin, plasma-workspace and kcoreaddons, one per line.
- It is idempotent. Running it twice changes nothing the second time except rebuilding.

### Rebuild after updates

There are three pieces:

1. **A pacman hook,** `/etc/pacman.d/hooks/90-waldrich-rebuild.hook`:
   - `Type = Path`, `Operation = Install, Upgrade`
   - Targets `usr/lib/libQt6*`, `usr/lib/libKF6*`, `usr/lib/libPlasma*`, `usr/lib/libkwin*`, `usr/lib/libLayerShellQt*`
   - `When = PostTransaction`
   - `Exec` runs `/usr/local/libexec/waldrich/mark-rebuild`, which only writes the current versions of the four packages above to `/var/lib/waldrich/rebuild-stamp` (mode 0644). It never builds.
2. **A user path unit,** `waldrich-rebuild.path`, with `PathChanged=/var/lib/waldrich/rebuild-stamp`. It starts `waldrich-rebuild.service`.
3. **A user service,** `waldrich-rebuild.service` (oneshot). It also runs once at login (`WantedBy=default.target`), so an update made while the user was logged out is caught. It runs `install.sh --rebuild`:
   - If the stamp equals `built-against`, it exits at once.
   - Otherwise it notifies "Waldrich is rebuilding after a KDE/Qt update" (`notify-send`), rebuilds everything, restarts the island and the dock, updates `built-against`, and notifies the result.
   - On failure, the notification names the repo that failed and the log path `~/.local/state/waldrich/rebuild.log`.

### Light rollback

- **Hook** `/etc/pacman.d/hooks/10-waldrich-checkpoint.hook`:
  - `Type = Package`, `Target = *`, `Operation = Install, Upgrade, Remove`
  - `When = PreTransaction`
  - `Exec` runs `/usr/local/libexec/waldrich/checkpoint`. It writes `/var/lib/waldrich/checkpoints/<UTC timestamp>/` containing:
    - `packages`, the output of `pacman -Q`
    - `etc.tar.zst`
    - `reason`, the pacman command line if it can be read from the parent process, otherwise empty
  - The directory is mode 0700 root. Only the 5 newest checkpoints are kept.
  - A checkpoint must never make the transaction fail. On any error it prints a warning and exits 0.
- **Hook** `/etc/pacman.d/hooks/95-waldrich-paccache.hook`: PostTransaction, runs `paccache -rk2` (from pacman-contrib, a dependency of `--system`).
- **Command** `/usr/local/bin/waldrich-rollback`. It is run with sudo.
  - `waldrich-rollback --list` lists the checkpoints: date, reason, and how many packages differ from now.
  - `waldrich-rollback [<id>]` uses the newest checkpoint by default. It computes the plan:
    - packages to downgrade or upgrade back to the saved version
    - packages to reinstall, which were removed since
    - packages to remove, which were installed since
  - For each package it looks in the pacman cache first, then in the Arch Linux Archive (`https://archive.archlinux.org/packages/…`). The archive is used only after the user agrees.
  - It prints the plan and asks yes/no, then runs a single `pacman -U` (plus `pacman -R` for added packages).
  - `--etc` also restores `/etc` files that differ, after showing the list. Each file it replaces is first saved as `<file>.waldrich-rollback`.
  - Packages it cannot find anywhere are listed and skipped; it does not fail.
- The rollback's own pacman transaction creates a checkpoint too, so a rollback can itself be undone.

### Where the files live

- In the superproject: `install.sh`, `system/` (the hooks, `mark-rebuild`, `checkpoint`, `waldrich-rollback`, the two user units), and `tests/` (Python `unittest`, stubbing `pacman`, `paccache`, `notify-send` and `git` through `PATH`, with a fake root directory).
- The system scripts take `WALDRICH_ROOT` (default `/`) so the tests run without root.
- Bash for the scripts, matching the rest of the repo. `shellcheck`-clean.

## Constraints

- Never run sudo inside tests. The real `--system` run is the user's.
- X11 and Wayland both keep working (nothing here is session-specific).
- Every app still installs on its own with its own `./install.sh`.
- Commit messages and README in English. The README gets an "Install" section with the one-line bootstrap (`git clone --recurse-submodules https://github.com/jvwaldrich0/waldrich && cd waldrich && ./install.sh`).
- The roadmap's step 2 is updated: snapshots become the light rollback, with full snapshots listed under "For later".

## Approaches considered

- **Rebuild inside the pacman hook (as root, dropping to the user with `runuser`):** simple, but it blocks pacman for 10+ minutes, has to guess which users to rebuild for, and runs a build from a root context. Rejected.
- **Marker file + user systemd path unit (chosen):** pacman stays fast, builds run as the user in their session, and multiple users work.
- **Full snapshots (Timeshift rsync / snapper):** they need about 60–80 GB, and this machine has 17 GB. Kept for later as an option.
- **Light checkpoints + package cache + Arch Linux Archive (chosen):** under 100 MB, and covers the common case where an update breaks the system.

## Left to the builder

- The exact dependency list, gathered from each repo's README / CMake `find_package`.
- How the island and the dock are restarted (`kill` + `setsid -f`, or `kstart`), as long as it works on X11 and Wayland.
- The notification wording (English, short).
