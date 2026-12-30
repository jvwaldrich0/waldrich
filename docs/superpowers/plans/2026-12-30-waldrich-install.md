# Waldrich install, rebuild and rollback: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One command installs and updates all of Waldrich for the user. Pacman hooks trigger a user-side rebuild after KDE/Qt updates and take light checkpoints that `waldrich-rollback` can return to.

**Architecture:** Bash scripts in the superproject.
- `install.sh` handles the user side.
- `system/` holds the root side: pacman hooks, small libexec scripts and a rollback command.
- Two systemd user units connect a root-owned stamp file to a rebuild running as the user.
- Tests are Python `unittest`. They run the scripts with stub commands on `PATH` and against a fake root (`WALDRICH_ROOT`).

**Tech Stack:** bash, pacman hooks (alpm-hooks(5)), systemd user units, Python 3 unittest, shellcheck.

**Spec:** `docs/superpowers/specs/2026-12-30-waldrich-install-design.md`

## Global Constraints

- Repo: `~/Projects/waldrich`, branch `waldrich-install`. Never commit `build*/` dirs.
- Never run `sudo` or touch real `/etc`, `/var`, `/usr` in tests or while implementing. Every system script honours `WALDRICH_ROOT` (default empty = `/`); all absolute paths are prefixed with it.
- Bash: `#!/usr/bin/env bash`, `# SPDX-License-Identifier: GPL-3.0-or-later`, `set -euo pipefail`, shellcheck-clean (`shellcheck -x`). If shellcheck is not installed, say so in the report and skip it.
- Tests: `python3 -m unittest discover -s tests -v` from the repo root. No pytest, no third-party modules.
- Paths, exact:
  - `/var/lib/waldrich/rebuild-stamp`
  - `/var/lib/waldrich/checkpoints/<YYYYmmddTHHMMSSZ>/{packages,etc.tar.zst,reason}`
  - `/usr/local/libexec/waldrich/{mark-rebuild,checkpoint}`
  - `/usr/local/bin/waldrich-rollback`
  - `/etc/pacman.d/hooks/{10-waldrich-checkpoint,90-waldrich-rebuild,95-waldrich-paccache}.hook`
  - `~/.config/systemd/user/waldrich-rebuild.{path,service}`
  - `~/.local/state/waldrich/{built-against,rebuild.log}`
- The stamp and built-against format: four lines, `pacman -Q` output for `qt6-base kwin plasma-workspace kcoreaddons`, in that order.
- Keep 5 checkpoints. `paccache -rk2`.
- A checkpoint never fails a pacman transaction: it always exits 0.
- English for code, comments, messages, commits. Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- X11 and Wayland: nothing session-specific; do not use Wayland-only or X11-only tools.

## Review Focus

1. A checkpoint run when `/var/lib/waldrich` does not exist yet, or the disk is full: it must create the dir or warn, and exit 0.
2. Rollback when a package in the plan is not in the cache: it is listed as missing (or offered from the archive), and never makes the whole rollback abort.
3. `install.sh` run twice in a row: the second run adds no duplicate env lines, autostart entries or units.
4. Rebuild triggered while the user is logged out: it runs at the next login, and is a no-op when the stamp equals built-against.
5. Package names with `+` or `.` (e.g. `gtk+`, `libc++`) in the plan and in archive URLs: they are not mangled.

---

### Task 1: checkpoint script and hook

**Files:**
- Create: `system/checkpoint`, `system/hooks/10-waldrich-checkpoint.hook`
- Create: `tests/stubs.py` (shared helper), `tests/test_checkpoint.py`

**Interfaces:**
- Produces: `tests/stubs.py` with `class Sandbox` (a context manager). It creates a temp dir with a fake root `root/` and `bin/` for stubs. `sandbox.stub(name, stdout="", rc=0)` writes an executable stub that prints the stdout, logs its argv to `bin/<name>.calls`, and exits with rc. `sandbox.run(script, *args, input=None)` runs it with `PATH=bin:$PATH`, `WALDRICH_ROOT=root`, `HOME=root/home` and returns `CompletedProcess`. `sandbox.calls(name) -> list[list[str]]`.
- Produces: the checkpoint dir layout from the Global Constraints. Later tasks read it.

- [ ] Write `tests/test_checkpoint.py`:
  - `test_writes_checkpoint`: with stub `pacman -Q` printing `a 1-1\nb 2-1\n` and `root/etc/hostname` present, run → exactly one dir under `root/var/lib/waldrich/checkpoints/`, its `packages` equals the stub output, `etc.tar.zst` lists `etc/hostname` (check with `tar --zstd -tf`), and the dir is mode 0700.
  - `test_keeps_five`: pre-create 7 dirs named `20260101T00000{0..6}Z` and run → 5 remain, the oldest ones are gone, the new one is present.
  - `test_never_fails`: stub `pacman` with rc=1, make the checkpoints dir a file → the script exits 0 and prints a line starting with `waldrich: checkpoint skipped:`.
  - `test_creates_state_dir`: there is no `var/lib/waldrich` → it is created.
- [ ] Run them and see them fail.
- [ ] Implement `system/checkpoint`:
  - Use `date -u +%Y%m%dT%H%M%SZ`; if that name exists, append `-2`.
  - Write `reason` from `/proc/$PPID/cmdline` with NULs turned into spaces, or empty.
  - Use `tar --zstd -C "$ROOT/" -cf … etc`.
  - Prune with a sorted list.
  - Wrap everything in one function and trap errors, so it always exits 0.
- [ ] Write the hook:

  ```
  [Trigger]
  Operation = Install
  Operation = Upgrade
  Operation = Remove
  Type = Package
  Target = *

  [Action]
  Description = Saving a Waldrich checkpoint...
  When = PreTransaction
  Exec = /usr/local/libexec/waldrich/checkpoint
  ```

  No `AbortOnFail`: a checkpoint must never stop the transaction.
- [ ] Tests pass and shellcheck is clean. Commit: `Add pacman checkpoints before each transaction`.

### Task 2: waldrich-rollback

**Files:**
- Create: `system/waldrich-rollback`, `tests/test_rollback.py`

**Interfaces:**
- Consumes: the checkpoint layout (Task 1) and `tests/stubs.py`.
- Cache dir: `$ROOT/var/cache/pacman/pkg`. Package files are `<name>-<ver>-<arch>.pkg.tar.zst`, where arch is `x86_64` or `any`.
- Archive URL: `https://archive.archlinux.org/packages/<first char of name>/<name>/<name>-<ver>-<arch>.pkg.tar.zst`. The arch comes from a cached file of any version of that package, else `x86_64`.

- [ ] Write `tests/test_rollback.py`. Each test builds a checkpoint by hand; stub `pacman -Q` prints the "now" state.
  - `test_list`: two checkpoints → `--list` prints both ids, newest first, each with the number of differing packages.
  - `test_plan_downgrade_from_cache`: checkpoint has `a 1-1`, now has `a 2-1`, and the cache has `a-1-1-x86_64.pkg.tar.zst` → with input `y\n` it calls `pacman -U --noconfirm <cache path>` once (check `sandbox.calls('pacman')`).
  - `test_answer_no_changes_nothing`: same setup, input `n\n` → no `pacman -U` call, exit 0.
  - `test_added_package_removed`: now has an extra `c 1-1` → with `y`, `pacman -R --noconfirm c` is called.
  - `test_missing_listed_not_fatal`: the package is not in the cache and the archive is declined (`y\nn\n`: plan yes, archive no) → output lists it under `Not found:`, the other packages still go through `pacman -U`, exit 0.
  - `test_archive_url_keeps_plus`: package `gtk+ 1-1` with no cache, archive accepted → the `pacman -U` argument contains `https://archive.archlinux.org/packages/g/gtk+/gtk+-1-1-x86_64.pkg.tar.zst`.
  - `test_etc_restore_keeps_backup`: with `--etc`, a changed `root/etc/x.conf` → after `y`, the file has the checkpoint content and `x.conf.waldrich-rollback` has the old content.
  - `test_needs_root`: when `WALDRICH_ROOT` is empty and EUID ≠ 0 → exit 1 with `run it with sudo`. The test sets `WALDRICH_ROOT=""` explicitly.
- [ ] Run them and see them fail.
- [ ] Implement `system/waldrich-rollback [--list] [--etc] [<id>]`:
  - The default is the newest checkpoint.
  - Compute the diff with `join` or associative arrays.
  - Print the plan in three groups: `Back to saved version:`, `Reinstall:`, `Remove:`.
  - Ask `Go ahead? [y/N]`. If anything was not cached, ask `Fetch N missing packages from the Arch Linux Archive? [y/N]`.
  - Run a single `pacman -U --noconfirm` with all the files and URLs, then `pacman -R --noconfirm` for the added packages.
  - Read answers from stdin with `read -r`, so the tests can drive them.
- [ ] Tests pass and shellcheck is clean. Commit: `Add waldrich-rollback to return to a checkpoint`.

### Task 3: rebuild trigger and paccache hook

**Files:**
- Create: `system/mark-rebuild`, `system/hooks/90-waldrich-rebuild.hook`, `system/hooks/95-waldrich-paccache.hook`
- Create: `system/user/waldrich-rebuild.path`, `system/user/waldrich-rebuild.service`
- Create: `tests/test_rebuild_trigger.py`

**Interfaces:**
- Produces: the stamp at `$ROOT/var/lib/waldrich/rebuild-stamp`, mode 0644, in the four-line format.
- `waldrich-rebuild.service` runs `%h/.local/share/waldrich/install-path`. That is a one-line file written by Task 4, holding the absolute path of the superproject's `install.sh`. The `ExecStart` is: `/usr/bin/bash -c 'exec "$(cat %h/.local/share/waldrich/install-path)" --rebuild'`.

- [ ] Write `tests/test_rebuild_trigger.py`:
  - `test_stamp_written`: stub `pacman` printing four lines → the stamp equals them and is mode 0644.
  - `test_hook_targets`: parse `90-waldrich-rebuild.hook`. It must have `Type = Path`, the five `Target` lines from the spec (`usr/lib/libQt6*`, `usr/lib/libKF6*`, `usr/lib/libPlasma*`, `usr/lib/libkwin*`, `usr/lib/libLayerShellQt*`), `When = PostTransaction`, and `Exec = /usr/local/libexec/waldrich/mark-rebuild`.
  - `test_paccache_hook`: `Exec = /usr/bin/paccache -rk2`, `When = PostTransaction`, `Type = Package`, `Target = *`.
  - `test_units`: the path unit has `PathChanged=/var/lib/waldrich/rebuild-stamp` and `Unit=waldrich-rebuild.service`. The service is `Type=oneshot`, has `WantedBy=default.target`, and its ExecStart references `install-path` and `--rebuild`.
- [ ] Implement. The path unit gets `WantedBy=default.target` too.
- [ ] Tests pass and shellcheck is clean. Commit: `Mark Waldrich for a rebuild after KDE and Qt updates`.

### Task 4: install.sh

**Files:**
- Modify (rewrite): `install.sh`
- Create: `system/deps.txt` (one pacman package per line; `#` starts a comment), `tests/test_install.py`

**Interfaces:**
- Consumes: `system/` from Tasks 1–3.
- Flags: `--update`, `--rebuild`, `--system`, `--remove`, `--dry-run`. Only one mode; `--dry-run` may combine with the others.
- Siblings: `parent=$(dirname "$here")`; repos `waldrich-island`, `waldrich-dock`, `vitro` under `$parent`; clone URL `https://github.com/jvwaldrich0/<name>.git`.
- Island build: `cmake -S . -B build-waldrich -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=$HOME/.local -DCMAKE_INSTALL_PREFIX=$HOME/.local && cmake --build build-waldrich -j"${JOBS:-$(nproc)}" && cmake --install build-waldrich`.
- Dock build: the same plus `-DKDE_INSTALL_QTPLUGINDIR=lib/plugins -DKDE_INSTALL_PLUGINDIR=lib/plugins -DKDE_INSTALL_QMLDIR=lib/qml -DBUILD_TESTING=OFF`.
- Theme: `(cd vitro && ./install.sh)`. It already refuses when `QT_PLUGIN_PATH` lacks `~/.local/lib/plugins`. Export `QT_PLUGIN_PATH` for that call, and write the env file first.
- Env file `~/.config/plasma-workspace/env/waldrich.sh`:
  - prepends `$HOME/.local/lib/plugins` to `QT_PLUGIN_PATH` and `$HOME/.local/lib/qml` to `QML_IMPORT_PATH`
  - uses the same `prepend` guard as the existing `kara.sh` on this machine (see the spec)
  - is written only if its content differs
- Writes `~/.local/share/waldrich/install-path` with the absolute path of `install.sh`.
- Copies the two user units to `~/.config/systemd/user/` and runs `systemctl --user daemon-reload` and `systemctl --user enable --now waldrich-rebuild.path`, plus `enable waldrich-rebuild.service`.
- Autostart: `~/.config/autostart/waldrich-island.desktop` and `lu.waldrich.dock.desktop`, copied from `~/.local/share/applications/` **only if missing**.
- After a full successful build it writes `built-against` with the same `pacman -Q` four-line format.
- `--rebuild`:
  - Compare `$ROOT/var/lib/waldrich/rebuild-stamp` with `built-against`. If they are equal or the stamp is missing, exit 0 silently.
  - Otherwise `notify-send -a Waldrich "Rebuilding Waldrich" "KDE or Qt was updated."`, build everything with output to `rebuild.log`, restart the island and the dock (`pkill -x waldrich-island; pkill -x waldrichdock; setsid -f waldrich-island; setsid -f waldrichdock`, only those that were running before), then notify `"Waldrich is up to date"` or `"Waldrich rebuild failed" "<repo> — see <log>"` (rc 1).
- `--update`: `git pull --ff-only` in the superproject, then `git submodule update --init`, then `git -C <sibling> pull --ff-only` for each sibling, then a full install.
- `--system` (uses `sudo` itself; never exercised by tests except under `--dry-run`):
  - `sudo pacman -S --needed $(deps)` plus `pacman-contrib`
  - `(cd waldrich-disks && ./install.sh)`
  - for each of store, cleaner and firewall, `./install.sh --engine`
  - `sudo install -Dm755` the three scripts into the paths above and `-Dm644` the three hooks
  - `sudo install -dm755 /var/lib/waldrich`
- Before building, the deps check:
  - `pacman -T $(deps)` prints the missing packages.
  - If any are missing, print `Missing packages. Run: sudo pacman -S --needed <list>` (or `./install.sh --system`) and exit 1.
- `--remove`:
  - runs each app's `./install.sh --remove`
  - removes the island and the dock with `xargs rm -f < build-waldrich/install_manifest.txt` when the manifest exists
  - disables and removes the user units, the env file, `install-path` and the two autostart entries
  - never removes data or config
- Keep today's behaviours: the apps' order list, the Disks note when not `--system`, and `--dry-run` printing each step instead of running it.

- [ ] Write `tests/test_install.py`. It runs `install.sh --dry-run` with `HOME` in the sandbox and stubs for `pacman`, `git`, `cmake`, `systemctl` and `notify-send`.
  - `test_dry_run_lists_everything`: the output mentions every app dir, `waldrich-island`, `waldrich-dock` and `vitro`, in that order (apps, island, dock, theme).
  - `test_missing_deps_stops`: stub `pacman -T` prints `foo` with rc 127 → a non-dry run exits 1 with `sudo pacman -S --needed foo`.
  - `test_clones_missing_sibling`: the sandbox parent has no `waldrich-dock` → the dry run prints `git clone https://github.com/jvwaldrich0/waldrich-dock.git`.
  - `test_rebuild_noop_when_equal`: the stamp equals built-against → `--rebuild` exits 0, and neither `notify-send` nor `cmake` was called.
  - `test_rebuild_runs_when_different`: they differ (use `--dry-run`) → the output contains the build steps, and `notify-send` was called (notify even in dry-run, through the stub).
  - `test_env_file_idempotent`: call the env-writing step twice through a `--setup-only` hidden flag (add it; it skips building) → the file exists once, its content is unchanged the second time, and the autostart is not overwritten when it already exists with other content.
  - For these tests, make the location of the superproject and the siblings injectable with `WALDRICH_HERE` and `WALDRICH_PARENT` env vars (defaults derived from `$0`).
- [ ] Run them and see them fail.
- [ ] Gather `system/deps.txt` from the READMEs of all repos (each app's README "Requirements" or "Build" section, the island README's pacman line, the dock's README/CMake, and `vitro`). Deduplicate and sort, with a comment line per source repo.
- [ ] Implement `install.sh`.
- [ ] Tests pass, shellcheck is clean, and `./install.sh --dry-run` on the real machine prints a sane plan. Commit: `Install, update and rebuild all of Waldrich with one script`.

### Task 5: docs

**Files:**
- Modify: `README.md` (an Install section), `docs/roadmap.md` (step 2 text; "For later" gains full snapshots)

- [ ] README "Install":
  - the bootstrap: `git clone --recurse-submodules https://github.com/jvwaldrich0/waldrich && cd waldrich && ./install.sh`
  - then `./install.sh --system` for the root part
  - `--update`, `--remove`
  - what happens after a KDE/Qt update
  - how to roll back (`sudo waldrich-rollback --list`, `sudo waldrich-rollback`, `--etc`)
  - Short; English; matching the README's tone.
- [ ] Roadmap step 2: replace the snapshot bullet with the light rollback and mark step 1 as done. Under "For later", add "Full snapshots (snapper on btrfs, Timeshift rsync) for machines with room".
- [ ] Commit: `Document installing, updating and rolling back`.

### Task 6: install on this machine (user part) and verify

No new files unless a fix is needed (each fix is its own commit, with a test where possible).

- [ ] Run `./install.sh --dry-run`, then `./install.sh`. It runs in the background because it takes minutes; the log is in the scratchpad. If it stops on missing deps, record the list in the report; do not sudo.
- [ ] Verify:
  - `waldrich-island` and `waldrichdock` are running
  - `systemctl --user is-enabled waldrich-rebuild.path waldrich-rebuild.service`
  - `~/.local/state/waldrich/built-against` has 4 lines
  - the env file exists
  - `tools/dups.py ~/.config/kglobalshortcutsrc` prints nothing
  - running `./install.sh --rebuild` with no stamp exits 0 at once
- [ ] Simulate the trigger without root:
  - Use a temp `WALDRICH_ROOT` holding a stamp that differs from built-against: `WALDRICH_ROOT=<tmp> ./install.sh --rebuild` rebuilds and sends the notification, and the island and dock come back up.
  - Do not touch the real `/var`.
- [ ] Report what the user must run with sudo: `./install.sh --system`.
