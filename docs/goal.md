# Goal: build Waldrich up to release readiness

This is the standing goal for an agent working on Waldrich unattended. The work lives in the GitHub project **Waldrich** (https://github.com/users/jvwaldrich0/projects/14): five epics, each with tasks as sub-issues and an **Order** field.

## The goal

Make Waldrich a complete desktop that its author uses every day, on X11 at work and on Wayland at home, with no blocking bugs. The simple edition never needs a terminal: someone who can only read and click must be able to do everything (the reference user is a designer on a laptop who doesn't know Linux).

**Stop point:** the epic *Release readiness* (#71) is done. Packaging, the pacman repository and the ISO are a separate project. Do not start them.

## How to pick the next piece of work

1. Open issues with the `daily-use` label come first. They are problems found in real use.
2. Otherwise, take the open task with the lowest **Order** whose prerequisites are done. Order is one sequence for the whole plan (1, 2, 3, …): the project's **Plan** view lists the open tasks in that order. A new issue gets an Order that puts it where it belongs; renumber the ones after it if needed.
3. Apps and themes may go ahead while Foundation is unfinished. When a Foundation piece lands (appearance definition, protocol, addons), bring the apps up to it.
4. Set the task's Status to *In Progress* when you start it and *Done* when you close it.

## Deciding on your own

The tasks say what to achieve, not how. Make the technical, design and ordering decisions yourself: prefer what serves daily use, what fits the existing code and what keeps every app standalone. Write each decision as a comment on the issue, with the reason. If you find something on the way (a bug, a missing piece, a better idea), open an issue for it, attach it to the right epic with an Order, and carry on.

Ask the author only for:
- anything that needs `sudo` or root;
- deleting user data, or anything that cannot be undone;
- publishing anything outside GitHub, or spending money;
- changing the security model, such as the Security session or polkit rules.

When blocked on one of these, comment on the issue, label it `question`, and move on to the next task.

## Rules that always hold

- **Every app works on its own.** It gains integration when the rest of Waldrich is installed, and it never depends on the interface.
- **X11 and Wayland are both supported.** Anything not checked on one of them is written in the README.
- **Everything optional can be turned off**, for example the AI features. With a feature off, nothing of it is shown or running.
- **One branch and one PR per change.** Merge (as a merge commit) only when CI is green, after reviewing your own diff.
  - Commits end with the project's co-author trailer.
  - Never commit build directories.
  - In the superproject, never stage the submodule gitlinks and never use `git commit -a`.
- **Install on the daily machine with `./install.sh --update`** after merging something that changes what the author runs.
- **Public text is in English:** issues, PRs, commits, code, docs.
- **Tests skip only what depends on the host**, with the reason in `.github/ci.env`. A real bug is fixed, not skipped.

## When a task is done

- CI is green and the PR is merged.
- It works on its own, and integrates when the rest of Waldrich is there.
- It was checked on X11 and Wayland, or the README says what was not.
- It is installed on the daily machine.
- The issue has a comment with the PRs, the tests run and the decisions taken.
