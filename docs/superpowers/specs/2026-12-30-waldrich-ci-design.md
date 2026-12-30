# Waldrich step 3: essential CI

Date: 2026-12-30. Approved in conversation.

## Why

Each of the 27 Waldrich repos should prove, on every PR and on every push to `main`, that it still builds and that its fast tests pass on current Arch. Today none of them has CI. The user wants only what is essential and fast, because slow CI holds back new features.

## Goals

- One shared definition in the superproject `jvwaldrich0/waldrich`: a reusable GitHub Actions workflow plus one script that does the work.
- Each other repo carries only a short caller workflow, plus, if needed, a list of the tests to skip in CI.
- A CI run takes under 10 minutes per repo. A new push cancels the older run on the same branch.
- The same script runs locally in Docker, so CI can be checked before pushing.
- The superproject's own CI runs its Python tests and `shellcheck` on its bash scripts. This closes the "shellcheck never ran" gap from step 2.

## Non-goals

- Branch protection or required checks. They change repo settings, so they are left to the user to decide later.
- Matrices, slow builds, integration tests, packaging, releases.
- Changing app code. The only allowed exception is a minimal fix when a build breaks only on a clean Arch, and that fix is reported.

## Anti-goals

- CI that is flaky because of the host: network, netlink, a display or a window manager. Such tests are skipped in CI with a reason, not retried.
- CI that needs secrets.

## Design

### Repos covered

- The 22 apps `waldrich-*`.
- `waldrich-island` and `waldrich-dock`.
- The theme `vitro` and the themes `vitro-themes`.
- The superproject `waldrich`.

### `ci/build.sh` (superproject)

`ci/build.sh <repo-dir>` runs inside an Arch container:

1. **Install packages.** It runs `pacman -Syu --noconfirm --needed` with the packages from `system/deps-build.txt`, plus the repo's own `ci-packages` if it has any.
2. **Choose how to build.**
   - If the repo has a `CMakeLists.txt`, it configures with `-DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON` plus any per-repo flags, then builds.
   - It also builds every `tst_*` target, because most repos mark tests `EXCLUDE_FROM_ALL`. This is the same rule as `tools/baseline.sh`.
   - Then it runs `ctest --output-on-failure --timeout 300` with `QT_QPA_PLATFORM=offscreen`.
   - If the repo has no `CMakeLists.txt` (vitro-themes), it runs the repo's Python test script.
3. **Per-repo settings** are optional and live in the repo at `.github/ci.env`, a bash-sourceable file:
   - `CI_PACKAGES="…"`
   - `CI_CMAKE_FLAGS="…"`
   - `CI_SKIP_TESTS="regex"` for ctest `-E`
   - `CI_SKIP_REASON="…"`, which is required whenever `CI_SKIP_TESTS` is set.
4. **Output.** The script prints a one-line summary at the end.

### Reusable workflow (superproject)

The workflow is `.github/workflows/app.yml`, triggered by `on: workflow_call`.

- It has a single job on `ubuntu-latest` with `container: archlinux:latest`.
- It checks out the caller repo, and checks out `jvwaldrich0/waldrich` into `.waldrich-ci`.
- It runs `.waldrich-ci/ci/build.sh .`.
- It has no secrets and no caches. A pacman cache can come later if it proves slow.

### Caller workflow (each repo)

Each repo has `.github/workflows/ci.yml`:

```yaml
name: CI
on:
  push: { branches: [main] }
  pull_request:
concurrency: { group: ci-${{ github.ref }}, cancel-in-progress: true }
jobs:
  build:
    uses: jvwaldrich0/waldrich/.github/workflows/app.yml@main
```

### Superproject's own CI

The superproject's own CI is `.github/workflows/ci.yml` in the superproject. It runs in an Arch container and does not check out the submodules. It runs:

- `python3 -m unittest discover -s tests`
- `shellcheck -x` on `install.sh`, `system/*` (the scripts, not the hooks or the units), `ci/*.sh` and `tools/*.sh`

Any shellcheck findings are fixed as part of this step.

### Local check

`ci/local.sh <repo-dir>` runs the same `ci/build.sh` in Docker:

- It uses a local image `waldrich-ci:latest`, built once from `ci/Dockerfile`: `archlinux:latest` plus `system/deps-build.txt`. This saves the package download on every run.
- The repo is mounted read-only, and the build happens in a copy.

## Constraints

- English everywhere. Commit trailer as usual.
- PRs are merged only when CI on GitHub is green, with a merge commit.
- One PR per repo.
- Nothing is published outside GitHub.

## Approaches considered

- **A copy of the full workflow in each repo.** Each repo is self-contained, but a change costs 27 edits. Rejected.
- **A reusable workflow plus a script in the superproject (chosen).** A change is one edit, and the same script also runs locally.

## Left to the builder

- The exact tests to skip per repo. Find them in the local run, and give a reason for each.
- Extra packages per repo.
- Whether island and dock need extra cmake flags in a clean container. They do not use `~/.local` there.
