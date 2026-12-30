# Goal: build Waldrich up to release readiness

This is the standing goal for an agent working on Waldrich unattended. The work lives in the GitHub project **Waldrich** (https://github.com/users/jvwaldrich0/projects/14): five epics, each with tasks as sub-issues and an **Order** field.

## The goal

Make Waldrich a complete desktop that its author uses every day, on X11 at work and on Wayland at home, with no blocking bugs. The simple edition never needs a terminal: someone who can only read and click must be able to do everything (the reference user is a designer on a laptop who doesn't know Linux).

**Stop point:** the epic *Release readiness* (#71) is done. Packaging, the pacman repository and the ISO are a separate project. Do not start them.

## How the run works

**Speed first.** The aim is to have everything working as soon as possible. Build the feature, make it work, test it, merge, and move on. Keep documentation to the minimum: a README line when something is not obvious, nothing more. Polish and measurements wait for *Release readiness*.

**One orchestrator, one developer.** The main agent is the orchestrator. It keeps the plan, picks the task, reviews and merges. It does not write the code itself.
- For each task it starts **one development subagent** with a short brief: the issue number, the repo, what done means, and the rules below. The subagent keeps its own context, does the work on a branch, opens the PR and reports back in a few lines.
- A **second subagent** only when really needed: to test or verify while the developer works, or for work that is not development (CI investigation, a review of a large diff). **Never more than two at a time.**
- The orchestrator **reviews every diff before merging**: it reads the PR, checks CI is green and that the change does what the issue asks and follows these rules. If something is wrong, it sends the same developer subagent back with the findings. Merge only after that review.

**State lives on GitHub, not in the conversation.** Everything needed to resume is in the project and the issues:
- Status in the project (*In Progress* means someone was working on it).
- A short comment on the issue after each step: branch, PR, what is done, what is next.

So a run can stop at any time (token or usage limits, a restart) and the next run picks up from there.

**Resuming.** At the start of every run:
1. Read the *In Progress* tasks first.
2. For each, look at its last comment, its branch and its PR, and continue it.
3. Only then take a new task.

If another run is active, the lock file `~/.local/state/waldrich-goal.lock` has a timestamp less than 30 minutes old. In that case, exit without doing anything. Otherwise write the current time to it, and refresh it after each step.

**Never stop on your own.** After a task, take the next one. Stop only when *Release readiness* is done, or when every remaining task is waiting on the author (label `question`).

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
- **One branch and one PR per change.** Merge (as a merge commit) only when CI is green and the orchestrator has reviewed the diff.
  - Commits end with the project's co-author trailer.
  - Never commit build directories.
  - In the superproject, never stage the submodule gitlinks and never use `git commit -a`.
- **Install on the daily machine with `./install.sh --update`** after merging something that changes what the author runs.
- **Public text is in English:** issues, PRs, commits, code, docs.
- **Tests skip only what depends on the host**, with the reason in `.github/ci.env`. A real bug is fixed, not skipped.

## When a task is done

- The PR was reviewed by the orchestrator, CI is green and it is merged.
- It works on its own, and integrates when the rest of Waldrich is there.
- It was tried on the daily machine (`./install.sh --update`). The other display server (X11 or Wayland) is checked when possible; otherwise the issue says so.
- The issue has a short comment with the PRs and the decisions taken, and its Status is *Done*.
