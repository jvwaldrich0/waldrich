# Waldrich rename implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rename the 22 Vitro apps, the island, the dock and the superproject to Waldrich (`lu.waldrich.*`) all at once, keeping Vitro as the name of the visual style, and leave this machine running the new versions.

**Architecture:** One rename tool with a rule table and tests lives in the superproject. It is applied repo by repo on a `waldrich-rename` branch. What the rules cannot decide is reviewed by hand from a residue list the tool prints. Then the old files on this machine are removed, everything is reinstalled, and the integrations and shortcuts are checked.

**Tech Stack:** Python 3 + pytest for the tool. CMake/Qt6/KF6 for the apps. Git and `gh`.

**Spec:** `docs/superpowers/specs/2026-12-29-waldrich-rename-design.md`

## Global constraints

- The theme repo `vitro`, the Qt style, the decoration, the colour schemes, `vitro-themes`, the CSS variables `--vitro-*` and the word "Vitro" when it means the visual style **keep their names**.
- IDs: `io.github.jvwaldrich0.Vitro<App>` → `lu.waldrich.<App>`, `io.github.jvwaldrich0.DynamicIsland` → `lu.waldrich.Island`, `lu.waldrich.BetterDock` → `lu.waldrich.Dock`. `io.github.jvwaldrich0.Vitro`, the theme, stays as it is (my call: the theme is outside this step).
- On screen (`Name=` in `.desktop`, window titles, About), the app shows its plain name, such as "Markdown". In READMEs it is "Waldrich Markdown".
- No aliases and no migration code. The old configs are only backed up.
- Nothing is published outside GitHub. GitHub repo renames and pushes need the author's confirmation in chat.
- `vitro-disks` installs to `/usr/local` with sudo, so the author runs that install.

## Review focus

1. A **"Vitro" that means the style** (for example "matches Vitro", `--vitro-red`, `QStyle "Vitro"`) is not changed. Covered by `test_style_words_untouched`.
2. **Derived names** of each app (`vitro-clockd`, `vitro-store-engine`, `vitro-disks-engine-bin`, `vitro_firewall`, `x-vitro-…` MIME types, DBus/systemd/polkit names) are all renamed, not just the base name. Covered by `test_derived_names`.
3. **Paths:** files and folders whose names contain `vitro-<app>` or `Vitro<App>` are moved with `git mv`, not left with the old name. Covered by `test_paths_renamed`.
4. **The island finds the new apps:** every link from the island points to `lu.waldrich.<App>` and `waldrich-<app>`. Covered by the island's existing tests plus the on-screen check in Task 7.
5. **Shortcuts survive the new component name:** the island's defaults and the dock's defaults give zero duplicates in `kglobalshortcutsrc` after a clean install. Covered by `dups.py` in Task 7.

---

### Task 1: Baseline and backup

**Files:**
- Create: `tools/baseline.sh` (superproject)

- [ ] **Step 1:** Write `tools/baseline.sh`. For each of the 24 repos it runs `cmake -B build-baseline -DBUILD_TESTING=ON && cmake --build build-baseline && ctest --test-dir build-baseline`, and writes `repo build=OK|FAIL tests=N/M` to `~/.local/state/waldrich-rename-backup/baseline.txt`. `vitro-themes` uses `python -m pytest` if it has tests.
- [ ] **Step 2:** Run it. Expected: a file with 24 lines. Failures that already exist are only recorded, not fixed.
- [ ] **Step 3:** Copy the following to `~/.local/state/waldrich-rename-backup/`:
  - `~/.config/vitro-*`, `~/.local/share/vitro-*` and `~/.local/state/vitro-*`
  - `~/.config/dynamic-island.conf`
  - `~/.config/betterdock`
  - `~/.config/kglobalshortcutsrc`
  - `~/.config/autostart/{dynamic-island,lu.waldrich.betterdock}.desktop`

  Expected: `ls` shows every item that existed.
- [ ] **Step 4:** Commit `tools/baseline.sh` on the `waldrich-rename` branch of the superproject.

### Task 2: The rename tool

**Files:**
- Create: `tools/rename.py`, `tools/test_rename.py` (superproject)

**Interfaces:**
- Produces:
  - `rename_text(text: str, apps: list[str]) -> str`
  - `rename_path(path: str, apps: list[str]) -> str`
  - CLI `python3 tools/rename.py <repo> [--dry-run]`. It rewrites the files, does `git mv` on the paths, and prints `RESIDUE <file>:<line>: <text>` for each "Vitro"/"vitro" left over.
- `APPS = ["archive","backup","calculator","calendar","cleaner","clock","connect","contacts","convert","disks","firewall","games","images","keepass","logs","markdown","monitor","network","notepad","shot","store","tasks"]`

Rules, applied in this order (most specific first):
1. `io.github.jvwaldrich0.Vitro<App>` → `lu.waldrich.<App>`. `io.github.jvwaldrich0.DynamicIsland` → `lu.waldrich.Island`.
2. `Vitro <App>` (prose, with a space) → `Waldrich <App>`.
3. `vitro-<app>` and `vitro_<app>` followed by any `[A-Za-z0-9_-]*` suffix → `waldrich-<app>…` / `waldrich_<app>…`. This covers `vitro-clockd` and `vitro-store-engine`.
4. `Vitro<App>` as an identifier (classes, QML) → `Waldrich<App>`. `VITRO_<APP>` → `WALDRICH_<APP>`.
5. `x-vitro-<app>` → `x-waldrich-<app>`.
6. Nothing else is touched. A bare `Vitro`/`vitro`/`--vitro-*` is left as it is and goes to the residue list.

Skip `.git/`, `build*/`, binaries (files with a NUL byte), and `po/*.po` except the `msgid`/`msgstr` lines that match rules 2 and 3.

- [ ] **Step 1: Write the tests**

```python
APPS = rename.APPS
def test_ids():
    assert rename_text("io.github.jvwaldrich0.VitroMarkdown", APPS) == "lu.waldrich.Markdown"
    assert rename_text("io.github.jvwaldrich0.DynamicIsland", APPS) == "lu.waldrich.Island"
    assert rename_text("io.github.jvwaldrich0.Vitro", APPS) == "io.github.jvwaldrich0.Vitro"
def test_derived_names():
    for old, new in [("vitro-clockd","waldrich-clockd"),("vitro-store-engine","waldrich-store-engine"),
                     ("vitro-disks-engine-bin","waldrich-disks-engine-bin"),("vitro_firewall","waldrich_firewall"),
                     ("x-vitro-games","x-waldrich-games"),("VitroShot","WaldrichShot"),("VITRO_STORE","WALDRICH_STORE")]:
        assert rename_text(old, APPS) == new
def test_prose():
    assert rename_text("Open it in Vitro Markdown", APPS) == "Open it in Waldrich Markdown"
def test_style_words_untouched():
    for s in ["matches Vitro, the application style", "--vitro-red", 'QStyleFactory::create("Vitro")', "vitro-themes", "VitroDark"]:
        assert rename_text(s, APPS) == s
def test_paths_renamed():
    assert rename_path("data/vitro-clock.desktop.in", APPS) == "data/waldrich-clock.desktop.in"
    assert rename_path("src/VitroShotWindow.qml", APPS) == "src/WaldrichShotWindow.qml"
    assert rename_path("qml/Theme.qml", APPS) == "qml/Theme.qml"
```

- [ ] **Step 2:** `python3 -m pytest tools/test_rename.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement `tools/rename.py` with the rules above. Use `re` with word boundaries (`\b`), and match app names exactly from `APPS` so that `vitro-themes` never matches.
- [ ] **Step 4:** Same pytest. Expected: all PASS.
- [ ] **Step 5:** Commit.

### Task 3: Apply to the 22 apps

**Files:** each `vitro-application/vitro-<app>/`, on branch `waldrich-rename`.

**Interfaces:**
- Consumes: CLI from Task 2.
- Produces: repos whose IDs and binaries follow `lu.waldrich.<App>` / `waldrich-<app>`. Task 5 relies on these names.

For each app, in alphabetical order:
- [ ] **Step 1:** `git switch -c waldrich-rename`, then `python3 ../tools/rename.py . `.
- [ ] **Step 2:** Settle each `RESIDUE` line by hand:
  - **The style** (keep): theme references, CSS, docs about the style.
  - **The app name** (change): in prose use "Waldrich <App>". On screen use the plain name.
- [ ] **Step 3:** Change `Name=` in the `.desktop` file and the window/About title to the plain name. Use the English name already in use: `Markdown`, `Disks`, `Firewall`, `KeePass`, `Store`… The translations in `.desktop` follow the same rule.
- [ ] **Step 4:** Build and test as in Task 1. Expected: the same result as the baseline line, or better.
- [ ] **Step 5:** `grep -rIi vitro --exclude-dir=build* --exclude-dir=.git .`. Expected: only style references.
- [ ] **Step 6:** Commit: `rename: Vitro <App> is now Waldrich <App> (lu.waldrich.<App>)`.

### Task 4: Superproject → `waldrich`

**Files:** `vitro-application/{.gitmodules,README.md,install.sh}` (modify)

- [ ] **Step 1:** In `.gitmodules`, change the paths and URLs `vitro-<app>` → `waldrich-<app>` (`vitro-themes` stays). Then `git mv` each submodule folder and run `git submodule sync`.
- [ ] **Step 2:** Rewrite the README:
  - Title: "Waldrich".
  - Intro: one line on the system, plus that its look is Vitro.
  - Table: plain names linking to `waldrich-<app>`.
- [ ] **Step 3:** `install.sh` uses the new folders. Expected: `./install.sh --dry-run`, or a read, lists only `waldrich-*`.
- [ ] **Step 4:** Commit, with the submodule pointers on the `waldrich-rename` commit of each app.

### Task 5: Island → `waldrich-island`

**Files:** `dynamic-island/` (whole repo), notably:
- `CMakeLists.txt`
- `src/panelshortcut.cpp`
- the KWin scripts
- `packaging/aur/*`
- the link files: `vaultlink`, `contactslink`, `notesstore`, `converter`, `imageopener`, `appsearch`, `systemstats`

**Interfaces:**
- Consumes: the app names from Task 3.
- Produces:
  - binary `waldrich-island`
  - config `waldrich-island.conf`
  - KWin scripts `waldrich-island-fullscreen` and `waldrich-island-tiling`
  - shortcut component `waldrich-island`
  - helper `waldrich-island-whisper`

- [ ] **Step 1:** Run the Task 2 tool with the extra rules: `dynamic-island` → `waldrich-island`, `DynamicIsland` → `WaldrichIsland`, and "Dynamic Island" → "Island" on screen and "Waldrich Island" in prose. Add these as a `--extra island` set in `rename.py`, with a test: `rename_text("dynamic-island-tiling", APPS, extra="island") == "waldrich-island-tiling"`.
- [ ] **Step 2:** Settle the residue as in Task 3.
- [ ] **Step 3: Default shortcuts.** In `panelshortcut.cpp`, `kSearchKeys` becomes `{QKeySequence(Qt::Key_Meta), QKeySequence(Qt::ALT | Qt::Key_Space)}`. Meta+N, Meta+Shift+V and Meta+Space stay as they are. Extend `tests/` with a test that the search action's default list is exactly those two keys.
- [ ] **Step 4:** Build. `ctest`: all 33 pass. That includes `tst_appsearch`, whose desktop file moves to `lu.waldrich.Markdown.desktop`.
- [ ] **Step 5:** Commit.

### Task 6: Dock → `waldrich-dock`

**Files:** `better-dock/` (whole repo). The `po/` folders, the `shell/package/contents/configuration/**` pages and `rpm/` hold most of it.

- [ ] **Step 1:** Add the extra rules to `rename.py` as `--extra dock`, with tests:
  - `lu.waldrich.BetterDock` → `lu.waldrich.Dock`
  - `lu.waldrich.betterdock` → `lu.waldrich.dock`
  - `better-dock` → `waldrich-dock`
  - `betterdock` → `waldrichdock` in CMake and plugin identifiers (for example `waldrichdock.plasma`, `waldrichdock-app_SRCS`)
  - "Better Dock" → "Dock" on screen and "Waldrich Dock" in prose

  The upstream `latte`/`Latte` names stay.
- [ ] **Step 2:** Apply it, and settle the residue.
- [ ] **Step 3: Default shortcuts.** Remove the dock's defaults that clash with the island: activate entry Meta+N, Meta+V, Meta+0, Meta+B, show view settings Meta+A, show latte view Meta+`. Find them in `app/shortcuts/`. Extend `tests/shortcutstest.cpp` to say that none of those keys is a default.
- [ ] **Step 4:** Build with the flags from the install (`-DCMAKE_PREFIX_PATH=$HOME/.local … -DKDE_INSTALL_QMLDIR=lib/qml`) plus `-DBUILD_TESTING=ON`. Run `ctest`. Expected: same as the baseline or better.
- [ ] **Step 5:** Commit.

### Task 7: Reinstall on this machine and check

- [ ] **Step 1: Stop and remove the old versions.**
  - Stop `dynamic-island` and the dock.
  - Unload the KWin scripts `dynamic-island-*` over DBus.
  - Remove from `~/.local`: `bin/vitro-*`, `share/applications/io.github.jvwaldrich0.Vitro*.desktop`, the old icons, metainfo, DBus services and systemd user units, `bin/dynamic-island*`, `share/kwin/scripts/dynamic-island-*`, the old dock and its plugins/QML, and the two old autostarts.

  Expected: `ls ~/.local/bin | grep -c vitro` → 0.
- [ ] **Step 2: Install the new versions.**
  - Install the 21 apps with `install.sh` from the superproject. `waldrich-disks` is excluded; the author runs it with sudo.
  - Install the island and the dock, with new autostarts `lu.waldrich.Island.desktop` and `lu.waldrich.Dock.desktop`.
  - Remove the old components `dynamic-island` and `betterdock` from `kglobalshortcutsrc` with `kwriteconfig6 --delete`.
  - Start both.
- [ ] **Step 3: Recreate the dock launchers.** A clean config has no launchers, so set `launchers59` again to the list in the backup (`~/.local/state/waldrich-rename-backup/betterdock/My Layout.layout.latte`). This is the only piece of the old config brought back: it is the author's list of apps, not a setting.
- [ ] **Step 4: Check.**
  - Run `python3 tools/dups.py ~/.config/kglobalshortcutsrc`. Expected: no duplicates.
  - From the island, open in turn:
    - search → Markdown (recent document)
    - vault → KeePass
    - contacts
    - notes
    - converter
    - images
    - system monitor

    Expected: each opens the `waldrich-*` app. The journal of `waldrich-island` has no errors.
  - Run `spectacle -b -n -f` and look at the island and the dock on the screen.
- [ ] **Step 5:** Tell the author that `waldrich-disks` is waiting for sudo, and give the command:

```bash
cd ~/Projects/waldrich/waldrich-disks && ./install.sh
```

### Task 8: GitHub (only with confirmation)

- [ ] **Step 1:** Show the author the list of 25 renames and wait for a "yes" in chat:
  - `vitro-<app>` → `waldrich-<app>`
  - `vitro-application` → `waldrich`
  - `dynamic-island` → `waldrich-island`
  - `better-dock` → `waldrich-dock`
- [ ] **Step 2:** With the yes, rename each repo with `gh repo rename`, update `origin`, push `waldrich-rename`, and open one PR per repo with the attribution line. The local folders in `~/Projects` move to the new names.
- [ ] **Step 3:** Merge the PRs only if the author asks.
