# Waldrich: roadmap

Waldrich is a distribution built on Arch Linux and KDE Plasma. Its interface is of very high quality, and its apps talk to each other. It comes in two editions: `waldrich-desktop` for everyday use, and `waldrich-full`, which adds tools for development and security.

## Decisions taken (2026-12-29)

- **Delivery:** first a pacman repository with meta-packages, then an ISO with an installer once things are stable. Until the system is usable, nothing is published outside GitHub.
- **Name:** the system and its apps are called Waldrich, with `lu.waldrich.*` IDs. Vitro stays as the name of the visual style.
- **Shell:** the island and the dock become a single shell, set up from a single settings app (approach C: curated, with an "Advanced" section).
- **Every app works on its own.** It can run without the rest of the desktop. Installed alongside the whole suite, it gains integration and features. Repos stay separate.
- **X11 and Wayland are both supported.** The author uses Xorg at work and Wayland on their personal machine.
- **CI only for what matters.** Builds and tests run fast, on each PR. Anything slow stays out, so it does not hold back new features.

## Steps

1. **Rename to Waldrich.** Done (`docs/superpowers/plans/2026-12-29-waldrich-rename.md`).
2. **Install from GitHub, made safe.** Done (PR #59):
   - A single install script that clones, builds and configures everything.
   - A pacman hook that rebuilds Waldrich when KDE/Qt are updated. The 6.8.3 → 6.8.4 update broke the dock and the island.
   - Light rollback instead of snapshots: a checkpoint of the package list and `/etc` before each pacman transaction (the 5 newest kept), the pacman cache keeping 2 versions of each package, and `waldrich-rollback` to return to a checkpoint. This machine's root is ext4 with 17 GB free, so full snapshots do not fit here.
3. **Essential CI.** Done. Each repo builds and runs its fast tests on an Arch container, for every PR and every push to `main`:
   - One shared workflow (`.github/workflows/app.yml`) and one script (`ci/build.sh`) in the superproject. Each of the 26 repos has a 9-line caller. The build and the tests run as an unprivileged user, with a D-Bus session, the UTC time zone and ccache.
   - `ci/local.sh <repo>` runs the same build in Docker on this machine.
   - Tests skipped, each with its reason in the repo's `.github/ci.env`: Firewall `service` (needs user namespaces) and Dock `scriptguardtest` (needs a GPU).
   - Known follow-ups: Vitro has no `enable_testing()`, so its tests never run. The Dock's test scripts hardcode a Fedora `lib64` QML path. The island takes about 13 minutes on a cold cache (about 5 warm).
4. **A single appearance definition.** The theme, the island, the dock and third-party themes all read from it, and change live.
5. **Settings app** (Advanced section and the curated front), together with a **first-run assistant**:
   - light/dark mode
   - accent colour
   - accounts
   - the tools for the full edition

   It also gets a **Privacy panel**. The panel shows what leaves the machine and where it goes (voice → Claude, Google/CalDAV accounts, Todoist, prices, weather), and has a switch to turn each of those features on or off.
6. **A shared protocol between apps.** This is a DBus interface that each app implements: "search", "open", "recent". The island and search ask every installed app without knowing which apps they are, and an app works fine on its own when nobody asks it. This replaces the links written by hand inside the island.
7. **Unify the island and the dock into one shell**, keeping X11 and Wayland. Before unifying, test the island and the dock with **multiple screens and fractional scaling**, on both X11 and Wayland.
8. **The full edition** (dev + pentest through BlackArch), with a separate **Security session**. Security testing runs there, safely and apart from the personal and work machine. *Still to be discussed: how far the isolation goes (a separate user, a container, a VM), the network, and what crosses over between the sessions.*
9. **Polish**, then publish the pacman repo. Before publishing, do a **security review of the apps that run as root or hold secrets**: Firewall, Store, Disks, Backup and KeePass (helpers, polkit, storage).
10. **ISO** with an installer.

## For later (not now)

- Accessibility tied to the single appearance definition (reduced motion, high contrast, text size)
- A performance budget for the shell (for example < 1% CPU when idle)
- waldrich.lu as the project's home (docs, `repo.waldrich.lu`)
- Full snapshots (snapper on btrfs, Timeshift rsync) for machines with room
