# Waldrich

A desktop built on Arch Linux and KDE Plasma, whose apps work together and whose look is [Vitro](https://github.com/jvwaldrich0/vitro).

The shell:

- [Island](https://github.com/jvwaldrich0/waldrich-island), the notch at the top of the screen, where the apps show what they are doing.
- [Dock](https://github.com/jvwaldrich0/waldrich-dock), the dock for the apps.

The apps:

| | |
|---|---|
| [Calculator](https://github.com/jvwaldrich0/waldrich-calculator) | A calculator with basic, scientific, programmer and converter modes |
| [Disks](https://github.com/jvwaldrich0/waldrich-disks) | A partition manager with the engine of GParted |
| [Connect](https://github.com/jvwaldrich0/waldrich-connect) | A window for KDE Connect |
| [Screenshot](https://github.com/jvwaldrich0/waldrich-shot) | Screenshots with the tools and the keys of Flameshot |
| [Tasks](https://github.com/jvwaldrich0/waldrich-tasks) | A to-do list, on its own or in step with Todoist |
| [KeePass](https://github.com/jvwaldrich0/waldrich-keepass) | A password manager for the vaults of KeePassXC |
| [Monitor](https://github.com/jvwaldrich0/waldrich-monitor) | A system monitor, by app and by process |
| [Images](https://github.com/jvwaldrich0/waldrich-images) | An image viewer, with crop and turn |
| [Notepad](https://github.com/jvwaldrich0/waldrich-notepad) | A text editor that never loses text |
| [Markdown](https://github.com/jvwaldrich0/waldrich-markdown) | A reader for Markdown that opens nothing behind your back |
| [Archive](https://github.com/jvwaldrich0/waldrich-archive) | An archive manager that never writes over a file of yours |
| [Clock](https://github.com/jvwaldrich0/waldrich-clock) | Alarms, timers, a stopwatch and the world clock, that ring with the window closed |
| [Calendar](https://github.com/jvwaldrich0/waldrich-calendar) | A calendar in step with Google Calendar and CalDAV, that works offline and shows your tasks beside the events |
| [Contacts](https://github.com/jvwaldrich0/waldrich-contacts) | The people you know, in step with Google Contacts and CardDAV, with birthdays and safe merging |
| [Logs](https://github.com/jvwaldrich0/waldrich-logs) | What the computer and its services say, and a notice when one fails |
| [Cleaner](https://github.com/jvwaldrich0/waldrich-cleaner) | What takes the room on the disk, and a careful cleaning that shows everything first |
| [Convert](https://github.com/jvwaldrich0/waldrich-convert) | Pictures, videos, sound, PDF and documents into another format; the original stays |
| [Store](https://github.com/jvwaldrich0/waldrich-store) | Apps, packages, Flatpaks, firmware and updates for Arch Linux, with everything that will change shown before |
| [Backup](https://github.com/jvwaldrich0/waldrich-backup) | Encrypted backups with restic, and restoring that shows first what it will change |
| [Network](https://github.com/jvwaldrich0/waldrich-network) | Which programs use the network, which ports are open and which devices are there, without root |
| [Settings](https://github.com/jvwaldrich0/waldrich-settings) | Everything that can be set on the computer: what you need every day in front, the rest of Plasma under Advanced |
| [Games](https://github.com/jvwaldrich0/waldrich-games) | Your games from Steam, Heroic, Lutris, Bottles and the menu in one window, with their time, and quiet while you play |
| [Firewall](https://github.com/jvwaldrich0/waldrich-firewall) | Who in the network gets to your computer. Every change goes back by itself unless you keep it |
| [vitro-themes](https://github.com/jvwaldrich0/vitro-themes) | The same glass for Orca, VSCode, Zed, Konsole, Warp, Obsidian, qBittorrent, VLC, OpenCode, PdfCraft, WordCraft, DeckCraft and GridCraft |

## Install

```sh
git clone --recurse-submodules https://github.com/jvwaldrich0/waldrich
cd waldrich
./install.sh
```

This installs the apps, the island, the dock and the Vitro theme for your user. It needs no root. Run it again to rebuild what is checked out. To pull the newest code first, use `--update`. If packages are missing, it prints the `sudo pacman -S --needed ...` line to run, or you can use `./install.sh --system`.

The root part is separate. It installs the packages Waldrich needs, Disks, the optional engines (Store, Cleaner, Firewall) and the pacman hooks. It asks for sudo:

```sh
./install.sh --system
```

Other options:

- `./install.sh --update` pulls the superproject, its submodules and the other repositories, then installs again. It follows the `main` branch of each app.
- `./install.sh --remove` removes what was installed in `~/.local`. Your data stays.
- `./install.sh --dry-run` prints the steps and changes nothing.

To install one app, run `./install.sh` in its folder (`./install.py` for the themes). What it needs is in its own README.

### The island and the dock

They are two programs that start, stop and restart together with your session, each as a service of its own: a crash of one brings back only that one. **Island and Dock** in the app menu opens the settings of the island, with a way to those of the dock and back.

```sh
systemctl --user restart waldrich-shell.target   # or stop, or start
systemctl --user status waldrich-island waldrich-dock
```

To start only one of them with the session, turn the other off in its own settings. An update keeps that. The autostart entries of earlier versions are replaced by the services the next time `install.sh` runs in your session; a copy that is already running stays until you log in again.

### After a KDE or Qt update

When an update changes Qt, KDE Frameworks, Plasma or KWin, the pacman hook records the new versions. Waldrich then rebuilds itself in your session and restarts the island and the dock. You get a notification when it starts and when it ends. If it fails, the notification names the repository, and the full log is in `~/.local/state/waldrich/rebuild.log`. If you were logged out during the update, the rebuild runs at your next login.

### Rolling back

Before each pacman transaction, Waldrich saves the package list and a copy of `/etc` as a checkpoint. The 5 newest checkpoints are kept, and the pacman cache keeps the 2 latest versions of each package. Checkpoints are in `/var/lib/waldrich/checkpoints`, which only root can read.

```sh
sudo waldrich-rollback --list    # the checkpoints, and how many packages differ from now
sudo waldrich-rollback           # go back to the newest checkpoint
sudo waldrich-rollback <id>      # go back to another checkpoint
sudo waldrich-rollback --etc     # also restore the /etc files that differ
```

`<id>` is a checkpoint name from `--list`. Rollback shows the plan and asks before it changes anything. Packages missing from the cache are offered from the Arch Linux Archive, only if you agree. Any package that cannot be found is listed and skipped. Each `/etc` file it replaces is first saved as `<file>.waldrich-rollback`. A rollback is a pacman transaction too, so it leaves a checkpoint of its own.

## CI

Every repo builds and runs its fast tests on GitHub Actions, for each pull request and each push to `main`. The shared workflow is `.github/workflows/app.yml` and the work is done by `ci/build.sh`, in an Arch Linux container. A test that cannot run there is skipped in the repo's `.github/ci.env`, with the reason. Runs take under 10 minutes with a warm ccache; a cold run (the first run, or after the cache expires or the compiler changes) can take longer, about 13 minutes for the island.

To run the same build on your machine, you need Docker running:

```sh
ci/local.sh <repo>                 # for example: ci/local.sh waldrich-calculator
ci/local.sh --rebuild-image <repo> # rebuild the container image first
```

The repo is mounted read-only, and the build happens inside the container. The first run builds the image `waldrich-ci:latest`, which is rebuilt when `system/deps-build.txt` or `ci/Dockerfile` changes.

## Update (for maintainers)

Users run `./install.sh --update`. This section is for maintainers who pin the submodules.

Each submodule stays at a fixed commit. To move them all to the latest `main` of their repositories:

```sh
git submodule update --init --remote
git commit -am "Update the applications"
```

## License

Each application has its own license, in its repository. All of them are GPL-3.0.

The plan for what comes next is in [docs/roadmap.md](docs/roadmap.md).
