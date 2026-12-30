# Waldrich essential CI: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every Waldrich repo builds and runs its fast tests on GitHub Actions for each PR and for each push to `main`. One shared workflow and one script in the superproject make this work.

**Architecture:**
- The superproject `jvwaldrich0/waldrich` holds the following:
  - `ci/build.sh`, which does all the work inside an Arch container;
  - `ci/Dockerfile` and `ci/local.sh`, which run the same thing locally;
  - a reusable workflow, `.github/workflows/app.yml`;
  - its own `.github/workflows/ci.yml`.
- Every other repo gets a 9-line caller workflow, plus an optional `.github/ci.env`.

**Tech Stack:** GitHub Actions, the `archlinux:latest` container, bash, cmake/ctest, Docker locally, shellcheck, Python unittest.

**Spec:** `docs/superpowers/specs/2026-12-30-waldrich-ci-design.md`

## Global Constraints

- **Repos:** the 22 apps live at `~/Projects/waldrich/waldrich-*` (submodules on `main`). The other repos are `~/Projects/waldrich-island`, `~/Projects/waldrich-dock`, `~/Projects/vitro`, `~/Projects/waldrich/vitro-themes` and the superproject `~/Projects/waldrich`.
- **Branch and PR:** in each repo, work on a branch named `ci`, opened from up-to-date `origin/main`, with one PR per repo. Merge it (as a merge commit, through `gh pr merge --merge`) only after its CI on GitHub is green.
- **Commits:** never commit `build*/`. The commit trailer is `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Each PR body ends with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
- **Per-repo file:** `.github/ci.env` may set only `CI_PACKAGES`, `CI_CMAKE_FLAGS`, `CI_SKIP_TESTS` (a ctest `-E` regex) and `CI_SKIP_REASON`. `CI_SKIP_REASON` is mandatory whenever `CI_SKIP_TESTS` is set, and it names each skipped test with its reason.
- **Skipping tests:** a test is skipped only when it depends on the host, such as network, netlink, a real display or window manager, D-Bus system services, or hardware. A test that fails because of a real bug is not skipped. Report it instead.
- **Caller workflow:** use this text exactly:

  ```yaml
  name: CI
  on:
    push:
      branches: [main]
    pull_request:
  concurrency:
    group: ci-${{ github.ref }}
    cancel-in-progress: true
  jobs:
    build:
      uses: jvwaldrich0/waldrich/.github/workflows/app.yml@main
  ```

- **App code:** do not change app code, with one exception. If a repo fails to build only on a clean Arch, for example because of a missing include or a missing `find_package`, a minimal fix in that repo's own commit is allowed, and it must be reported.
- **No sudo.** Docker works without sudo, because the user is in the `docker` group, once the daemon runs.
- **Disk space:** keep an eye on it. Use `docker run --rm`, and never keep stopped containers. One image, `waldrich-ci:latest`, is enough.
- **Time budget:** a repo's CI run should finish in under 10 minutes on GitHub. Report anything slower.
- **Nothing is published outside GitHub.**

## Review Focus

1. **Testing the caller before merge:** `app.yml@main` does not exist until Task 1 is merged, so the app PRs come after it.
2. **A repo with no tests:** ctest must report "No tests were found" and the run must stay green. Do not fail the run.
3. **`tst_*` target discovery:** finding no targets must not fail the build step.
4. **Test runs:** tests must not leave files outside the build dir, and must not need a home directory. Set `HOME` to a temp dir inside the container.
5. **Pacman keyring in a fresh container:** `pacman -Syu` must work in a brand new `archlinux:latest`. That needs `pacman-key --init` and `--populate` only if required.

---

### Task 1: shared CI in the superproject

**Files:**
- Create:
  - `ci/build.sh`
  - `ci/Dockerfile`
  - `ci/local.sh`
  - `.github/workflows/app.yml`
  - `.github/workflows/ci.yml`
  - `tests/test_ci_build.py`
- Modify: shell scripts that fail `shellcheck -x`, which are `install.sh`, `system/checkpoint`, `system/mark-rebuild`, `system/waldrich-rollback` and `tools/baseline.sh`. Only fix what shellcheck finds.

**Interfaces:**
- **`ci/build.sh <repo-dir>`:**
  - Install `system/deps-build.txt`, using its path relative to the script, plus `CI_PACKAGES`, with `pacman -Syu --noconfirm --needed`.
  - Skip the install when `WALDRICH_CI_NO_INSTALL=1`, because the local image already has the packages.
  - Copy the repo to `$WORK` (default `/tmp/waldrich-ci-src`) unless `WALDRICH_CI_INPLACE=1`.
  - If the repo has a `CMakeLists.txt`: configure into `build-ci/` with `-DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON $CI_CMAKE_FLAGS`, build with `-j$(nproc)`, build every `tst_*` target using the same filter as `tools/baseline.sh`, then run `ctest --test-dir build-ci --output-on-failure --timeout 300 ${CI_SKIP_TESTS:+-E "$CI_SKIP_TESTS"}`.
  - If the repo has no `CMakeLists.txt` but has `test_*.py` or `tests/`, run `python3 -m unittest discover` (or the repo's `test_install.py`).
  - Export `QT_QPA_PLATFORM=offscreen` and `HOME=$(mktemp -d)`.
  - Exit with ctest's rc.
  - Print `waldrich-ci: <repo> build OK, tests <passed>/<total> (skipped: <regex or none>)`.
- **`ci/local.sh <repo-dir>`:**
  - Build the image `waldrich-ci:latest` from `ci/Dockerfile` if it is missing (`--rebuild-image` forces a rebuild).
  - Then run `docker run --rm -v <repo>:/src:ro -v <superproject>/ci:/ci:ro -v <superproject>/system:/system:ro -e WALDRICH_CI_NO_INSTALL=1 waldrich-ci:latest /ci/build.sh /src`.
  - Make sure `build.sh` finds `deps-build.txt` through `../system`, which works with these mounts.
  - The repo's own `.github/ci.env` is read from `/src/.github/ci.env`. Its `CI_PACKAGES` must still be installed with pacman even under `WALDRICH_CI_NO_INSTALL=1`.
- **`ci/Dockerfile`:** `FROM archlinux:latest`, then `pacman -Syu --noconfirm --needed` with the packages in `system/deps-build.txt` plus `shellcheck`, then `pacman -Scc`.
- **`.github/workflows/app.yml`:** `on: workflow_call` with no inputs. One job `build` on `ubuntu-latest`, with `container: archlinux:latest` and `timeout-minutes: 20`. Its steps:
  1. `pacman -Syu --noconfirm --needed git`
  2. `actions/checkout@v4`
  3. `actions/checkout@v4` with `repository: jvwaldrich0/waldrich` and `path: .waldrich-ci`. Use the default ref, but without submodules.
  4. `bash .waldrich-ci/ci/build.sh "$GITHUB_WORKSPACE"`
- **`.github/workflows/ci.yml` (superproject):** on push to main and on pull_request, with the same concurrency block as the caller. It runs an `archlinux:latest` container, installs `python shellcheck git`, checks out without submodules, then runs:
  - `python3 -m unittest discover -s tests -v`
  - `shellcheck -x install.sh system/checkpoint system/mark-rebuild system/waldrich-rollback ci/*.sh tools/*.sh`

- [ ] **Tests:** write `tests/test_ci_build.py`. Run `ci/build.sh` with `tests/stubs.py` stubs for `pacman`, `cmake`, `ctest` and `nproc`, `WALDRICH_CI_INPLACE=1` and a fake repo dir. Test cases:
  - **`test_reads_ci_env`:** `ci.env` sets `CI_SKIP_TESTS='^tst_net$'`, `CI_SKIP_REASON='x'`, `CI_CMAKE_FLAGS='-DFOO=1'` and `CI_PACKAGES='foo'`. The ctest argv contains `-E` and `^tst_net$`, the cmake configure argv contains `-DFOO=1`, and pacman was called with `foo`.
  - **`test_skip_needs_reason`:** `CI_SKIP_TESTS` without `CI_SKIP_REASON` gives exit 2 and the message `CI_SKIP_REASON is required`.
  - **`test_no_install_flag`:** with `WALDRICH_CI_NO_INSTALL=1` and no `CI_PACKAGES`, pacman is not called.
  - **`test_python_repo`:** with no CMakeLists and a `test_install.py` that exits 0, the run returns 0 and cmake is not called.
  - **`test_rc_is_ctests`:** when ctest returns 8, the script exits 8.
- [ ] Run the tests and see them fail. Then implement the files above, and see the tests pass.
- [ ] **Local Docker check:**
  - `ci/local.sh ~/Projects/waldrich/waldrich-calculator` passes.
  - `ci/local.sh ~/Projects/waldrich/vitro-themes` passes.
  - Record the image size and the run times.
- [ ] **Shellcheck:** run shellcheck inside the image on the files named for `ci.yml`, and fix every finding with the smallest change. Re-run the full unittest suite after the fixes.
- [ ] **Commits:** in the superproject, on branch `ci`, use these messages: `Add shared CI: reusable workflow, build script and local runner` and `Fix shellcheck findings`.
- [ ] **PR:** push and open the PR, wait for the superproject's own CI to be green, then merge. After that, `app.yml@main` exists.

### Task 2: enable CI in apps, batch A

The batch covers archive, backup, calculator, calendar, cleaner, clock, connect, contacts, convert, disks and firewall.

For each repo:
- [ ] Run `ci/local.sh <repo>`. When a test fails, decide whether it depends on the host (skip it with a reason in `.github/ci.env`) or is a real bug (report it and do not skip it). If the build fails only on clean Arch, apply the minimal-fix rule. waldrich-disks needs `CI_CMAKE_FLAGS="-DBUILD_ENGINE=ON -DBUILD_INTERFACE=ON"`, as in `tools/baseline.sh`.
- [ ] Add `.github/workflows/ci.yml` (the exact text above) and `.github/ci.env` if needed. Commit on branch `ci`: `Add CI`.
- [ ] Push, open the PR, wait for green, then merge. If GitHub fails where local passed, find out why, fix it, and push again.
- [ ] Record per repo: the local result, the GitHub run time, the skipped tests with their reasons, and any fix.

### Task 3: enable CI in apps, batch B

The batch covers games, images, keepass, logs, markdown, monitor, network, notepad, shot, store and tasks. Follow the same steps as Task 2.

### Task 4: enable CI in island, dock, vitro and vitro-themes

Follow the same steps as Task 2. Notes:
- In a clean container the island and the dock have no `~/.local` prefix. Every dependency must come from pacman, through `deps-build.txt` or `CI_PACKAGES`.
- The dock needs `-DBUILD_TESTING=ON`. Its ctest has `wmtoolstest`, which depends on the host, and `coveragepytests`, which needs pytest. Add `python-pytest` through `CI_PACKAGES` rather than skipping it, unless it is slow.
- Watch the Qt5 `qmllint` problem from before: the image must not install `qt5-declarative`.
- If the dock's build takes more than 10 minutes on GitHub, report it with the time.

### Task 5: roadmap

- [ ] In `docs/roadmap.md`, mark step 2 and step 3 as done, with one line on what step 3 provides: shared CI, the local runner, and the tests skipped per repo. Add a short "CI" section to the superproject `README.md` that says how to run it locally with `ci/local.sh <repo>`. Commit and open a PR on the superproject, then merge it when it is green.
