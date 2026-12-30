# Waldrich, step 1: the rename

## Why

Waldrich is a desktop built on Arch Linux and KDE Plasma. It aims for high quality, with apps that work together and one consistent look.
Everything built after this step should already carry the name Waldrich, so the rename comes first.
Nothing has been published outside GitHub, and the only real user is the author.

## Decided

- **Waldrich** is the name of the system and of every app. **Vitro** stays as the name of the glass design language.
  The `vitro` theme, the Qt style, the window decoration, the colour schemes and `vitro-themes` keep their names.
- Technical IDs take the prefix `lu.waldrich.*`. The author owns waldrich.lu.
- On screen, apps show a plain name ("Markdown", "Disks"), not "Waldrich Markdown".
- The rename is done all at once (approach A). There are no aliases for the old names and no data migration.
  Each app starts with a fresh configuration.

## What changes

| Today | After |
|---|---|
| `vitro-<app>` (22 repos: archive … tasks) | `waldrich-<app>`: binary, package, `.desktop`, icon, config folder |
| `io.github.jvwaldrich0.Vitro<App>` | `lu.waldrich.<App>` (app ID, DBus, AppStream metainfo) |
| `vitro-application` (superproject) | `waldrich`: the system's home repo, where the install script and the design docs will live |
| `dynamic-island` | `waldrich-island`: `lu.waldrich.Island`, `waldrich-island.conf`, KWin scripts `waldrich-island-*`, shortcuts component |
| `better-dock` | `waldrich-dock`: `lu.waldrich.Dock` (today `lu.waldrich.BetterDock`), config folder `waldrich-dock` |
| The island's links to the apps (vault, contacts, notes, converter, images, search, system monitor…) | Point only to the new IDs |
| Visible text, READMEs, badges | "Waldrich", with each app's plain name |

## Approaches considered

- **A. All at once, with no compatibility (chosen).** This is the simplest route. The only thing lost is the author's configuration, and it is backed up.
- B. App by app, with aliases. Safe for a large user base, which does not exist yet. It would add complexity for no benefit.
- C. All at once, plus migrating config folders. This adds migration code that is only useful to one person.

## My calls (correct them if they are wrong)

- **Backup, not migration.** Before reinstalling, the old configs of the Vitro apps, the island and the dock are copied to `~/.local/state/waldrich-rename-backup/`. They are kept, but no code reads them.
- **Shortcuts become the default.** Today's conflict-free layout becomes the island's default, so any new installation starts without conflicts:
  - Meta and Alt+Space: search
  - Meta+Space: voice
  - Meta+N: panel
  - Dock shortcuts that clash with the island are turned off
- **The old files on this machine are removed.** That covers `vitro-*` binaries, `.desktop` files, icons, the `dynamic-island` and `better-dock` autostarts, and the old KWin scripts. The new versions are installed in their place.
- **Repo renames on GitHub** happen at the end, with the author's confirmation. Local `origin` remotes are updated.
- **`vitro-disks`** is installed in `/usr/local` and needs sudo, so the author reinstalls it.

## Done when

- `grep -ri vitro` in each renamed repo only finds the theme and the design language.
- Every repo builds, and its tests pass.
- From the island, search, the vault, contacts, notes, the converter, images and the system monitor all open the new apps.
- The island and the dock start in the session under their new names, with no conflicting shortcuts. This is checked with the duplicate checker.
- Nothing is published outside GitHub.
