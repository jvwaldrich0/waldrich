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
| [Games](https://github.com/jvwaldrich0/waldrich-games) | Your games from Steam, Heroic, Lutris, Bottles and the menu in one window, with their time, and quiet while you play |
| [Firewall](https://github.com/jvwaldrich0/waldrich-firewall) | Who in the network gets to your computer. Every change goes back by itself unless you keep it |
| [vitro-themes](https://github.com/jvwaldrich0/vitro-themes) | The same glass for Orca, VSCode, Zed, Konsole, Obsidian, qBittorrent, VLC, OpenCode, PdfCraft, WordCraft, DeckCraft and GridCraft |

## Get them all

```sh
git clone --recurse-submodules https://github.com/jvwaldrich0/waldrich
cd waldrich
```

To install one, run `./install.sh` in its folder (`./install.py` for the themes). What it needs is in its own README.

Or install all of them at once with the top-level `./install.sh`.

## Update

Each submodule stays at a fixed commit. To move them all to the latest `main` of their repositories:

```sh
git submodule update --init --remote
git commit -am "Update the applications"
```

## License

Each application has its own license, in its repository. All of them are GPL-3.0.

The plan for what comes next is in [docs/roadmap.md](docs/roadmap.md).
