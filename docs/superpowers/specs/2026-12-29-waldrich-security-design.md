# Waldrich Security: design (draft)

> This draft records the decisions made on 2026-12-29. It is the roadmap's step 8 and is finished when that step begins. The builder's review and the remaining questions are left until then.

## Why

The full edition is for people who do security work: study, CTFs, bug bounty and real clients. They need a place to do it safely, apart from their personal and work life.
The author will use it on their work laptop, to test the security of the company they work for, and on their home PC, for labs and bug bounty. Other people will use it in other scenarios, so nothing here is specific to the author.

## Decided

- **A separate Security session.** In the login screen, "Waldrich Security" is a Plasma session for a separate Linux user. It has its own shell and a look that makes it clear where you are. The personal user's folders cannot be read from it.
- **Work is organised in jobs, with no limit on how many.** Each job has a type, and the type sets its rules:

| Type | Data | When it ends |
|---|---|---|
| Study / CTF | A ready environment, with no ceremony | Deleted in one click |
| Bug bounty | One per program, with the scope saved (allowed domains and IPs) | Kept, because you can return to the program |
| Client | An encrypted vault for that client alone (report, evidence, captured credentials), plus a log of commands and times | Archived encrypted, then deleted securely |

- **Each job is a container with its own network (approach B).**
  - The job's tools come from BlackArch.
  - The job's VPN exists only inside its container.
  - The scope is enforced there too: a target outside the scope gets a warning, or is refused.
  - Wi-Fi in monitor mode and USB adapters are passed to the job that asks for them.
- **The island shows the active job:** its name, its VPN and its outbound IP.
- **Each machine has its own jobs.** Nothing is synced between machines. Company data never leaves the work laptop.
- **"Open isolated"** is available from Dolphin, or by dragging a file onto the island, in any session, including the personal one. The file opens in a disposable VM with no network and no access to your folders. Only a copy of the file goes in, and the VM is deleted completely when the window closes. This is the only place where malware is handled.
- **X11 and Wayland** are both supported, as in the rest of Waldrich.

## Approaches considered

- A. A separate user only: every job shares the same network and VPN. It is simple, but it is easy to attack through the wrong connection.
- **B. A separate user, with a container and its own network for each job (chosen).** The system does not let jobs mix. It costs more pieces to build.
- C. A VM for each job: the strongest isolation, but heavy. Wi-Fi and USB depend on passthrough, and the desktop cannot integrate with what happens inside.

## Open (to settle when step 8 begins)

- The container technology (systemd-nspawn, podman, distrobox) and the VM technology for "Open isolated" are left to the builder. The constraint is that GUI tools (Burp, Wireshark) must open as normal windows in the Security session, on X11 and Wayland.
- Which tools each job type brings by default, and how to add more.
- What the command log records (only commands, or their output as well) and where it is stored.
- How the scope is enforced: a warning, or a block, for each tool.
- How a secure delete works on SSDs (destroying the vault's key, rather than overwriting the data).
- What crosses between the Security session and the personal session: nothing, the clipboard, or files through a shared folder.
