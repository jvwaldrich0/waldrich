#!/usr/bin/env python3
"""Rename the Vitro apps to Waldrich in one repo.

    python3 tools/rename.py <repo> [--dry-run]

Rewrites tracked/untracked-not-ignored text files, moves paths with
`git mv`, and prints `RESIDUE <file>:<line>: <text>` for every "vitro"
left over (the visual style, lowercase identifiers, ...) for review by hand.

RULES is an ordered table of (name, compiled regex, replacement), most
specific first. Later rule sets (island, dock) can be appended by callers.
"""
import argparse
import os
import re
import subprocess
import sys

APPS = ["archive", "backup", "calculator", "calendar", "cleaner", "clock",
        "connect", "contacts", "convert", "disks", "firewall", "games",
        "images", "keepass", "logs", "markdown", "monitor", "network",
        "notepad", "shot", "store", "tasks"]


# Display names that differ from str.capitalize().
DISPLAY = {"keepass": "KeePass"}


def _camel_names(apps):
    names = []
    for a in apps:
        for n in (DISPLAY.get(a, a.capitalize()), a.capitalize()):
            if n not in names:
                names.append(n)
    return names


def _compile(pattern):
    return re.compile(pattern)


def build_rules(apps):
    lower = "|".join(apps)
    camel = "|".join(_camel_names(apps))
    upper = "|".join(a.upper() for a in apps)
    # Leading guard: not glued to the end of a longer alphanumeric word.
    pre = r"(?<![A-Za-z0-9])"
    return [
        ("id", _compile(r"io\.github\.jvwaldrich0\.Vitro(" + camel + r")(?![a-z])"),
         r"lu.waldrich.\1"),
        ("id", _compile(r"io\.github\.jvwaldrich0\.DynamicIsland(?![A-Za-z0-9])"),
         "lu.waldrich.Island"),
        ("prose", _compile(r"\bVitro (" + camel + r")\b"), r"Waldrich \1"),
        ("derived", _compile(pre + r"x-vitro-(" + lower + ")"), r"x-waldrich-\1"),
        ("derived", _compile(pre + r"x-vitro\.(" + lower + ")"), r"x-waldrich.\1"),
        ("derived", _compile(pre + r"vitro([-_])(" + lower + ")"), r"waldrich\1\2"),
        ("ident", _compile(r"Vitro(" + camel + ")"), r"Waldrich\1"),
        ("ident", _compile(pre + r"VITRO_(" + upper + ")"), r"WALDRICH_\1"),
    ]


RULES = build_rules(APPS)
PO_KINDS = {"prose", "derived"}


def _rules_for(apps, rules):
    if rules is not None:
        return rules
    return RULES if apps == APPS else build_rules(apps)


def rename_text(text, apps, rules=None, kinds=None):
    for kind, rx, repl in _rules_for(apps, rules):
        if kinds is None or kind in kinds:
            text = rx.sub(repl, text)
    return text


def rename_path(path, apps, rules=None):
    return rename_text(path, apps, rules)


def _rename_po(text, apps, rules):
    out, in_msg = [], False
    for line in text.splitlines(keepends=True):
        if line.startswith(("msgid", "msgstr")):
            in_msg = True
        elif not line.startswith('"'):
            in_msg = False
        out.append(rename_text(line, apps, rules, PO_KINDS) if in_msg else line)
    return "".join(out)


def rewrite_content(rel, data, apps, rules=None):
    """Return new bytes for a file, or None if binary / unchanged."""
    if b"\0" in data:
        return None
    text = data.decode("utf-8", errors="surrogateescape")
    new = _rename_po(text, apps, rules) if rel.endswith((".po", ".pot")) \
        else rename_text(text, apps, rules)
    if new == text:
        return None
    return new.encode("utf-8", errors="surrogateescape")


def _skip(rel):
    parts = rel.split("/")
    return ".git" in parts or any(p.startswith("build") for p in parts[:-1]) \
        or (parts[0].startswith("build"))


def list_files(repo):
    out = subprocess.run(
        ["git", "-C", repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        check=True, capture_output=True).stdout
    files = sorted({f.decode("utf-8", "surrogateescape") for f in out.split(b"\0") if f})
    return [f for f in files if not _skip(f)]


def run(repo, apps=APPS, dry_run=False, rules=None, out=sys.stdout):
    files = list_files(repo)
    rewritten, moves, residue = [], [], []
    for rel in files:
        full = os.path.join(repo, rel)
        if os.path.islink(full) or not os.path.isfile(full):
            new_rel = rename_path(rel, apps, rules)
            if new_rel != rel:
                moves.append((rel, new_rel))
            continue
        with open(full, "rb") as f:
            data = f.read()
        new = rewrite_content(rel, data, apps, rules)
        if new is not None:
            rewritten.append(rel)
            if not dry_run:
                with open(full, "wb") as f:
                    f.write(new)
        new_rel = rename_path(rel, apps, rules)
        if new_rel != rel:
            moves.append((rel, new_rel))
        final = new if new is not None else data
        if b"\0" not in final:
            for n, line in enumerate(final.decode("utf-8", "surrogateescape").splitlines(), 1):
                if re.search("vitro", line, re.I):
                    residue.append(f"RESIDUE {new_rel}:{n}: {line.strip()}")
        if re.search("vitro", new_rel, re.I):
            residue.append(f"RESIDUE {new_rel}:0: (path)")
    for rel in rewritten:
        print(f"{'WOULD REWRITE' if dry_run else 'REWRITE'} {rel}", file=out)
    targets = {}
    for old, new in moves:
        if new in targets or (os.path.lexists(os.path.join(repo, new))
                              and new not in {o for o, _ in moves}):
            raise SystemExit(f"error: move target already exists: {old} -> {new}")
        targets[new] = old
    for old, new in moves:
        print(f"{'WOULD MOVE' if dry_run else 'MOVE'} {old} -> {new}", file=out)
        if not dry_run:
            os.makedirs(os.path.dirname(os.path.join(repo, new)) or repo, exist_ok=True)
            subprocess.run(["git", "-C", repo, "mv", old, new], check=True)
    for line in residue:
        print(line, file=out)
    return rewritten, moves, residue


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("repo")
    ap.add_argument("--dry-run", action="store_true",
                    help="print what would change, change nothing")
    args = ap.parse_args(argv)
    run(os.path.abspath(args.repo), dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
