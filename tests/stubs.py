# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared test helper: a sandbox with a fake root and stub commands on PATH."""
import os
import shlex
import shutil
import stat
import subprocess
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Sandbox:
    """Temp dir with a fake root (root/) and stub commands (bin/)."""

    def __enter__(self):
        self.tmp = tempfile.mkdtemp(prefix="waldrich-test-")
        self.root = os.path.join(self.tmp, "root")
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(os.path.join(self.root, "home"))
        os.makedirs(self.bin)
        return self

    def __exit__(self, *exc):
        shutil.rmtree(self.tmp, ignore_errors=True)
        return False

    def stub(self, name, stdout="", rc=0, responses=None, passthrough=False):
        """Write an executable stub: prints stdout, logs argv, exits rc.

        responses maps the first argument to (stdout, rc), overriding the
        defaults for calls whose first argument matches.
        passthrough=True makes the stub log argv, then run the command after
        the first "--" argument (like runuser or dbus-run-session would).
        """
        path = os.path.join(self.bin, name)
        cases = ""
        for i, (key, (out, code)) in enumerate((responses or {}).items()):
            outfile = f"{path}.out.{i}"
            with open(outfile, "w") as f:
                f.write(out)
            cases += (f"    {shlex.quote(key)}) cat {shlex.quote(outfile)}; "
                      f"exit {int(code)} ;;\n")
        default = f"{path}.out"
        with open(default, "w") as f:
            f.write(stdout)
        with open(path, "w") as f:
            f.write(
                "#!/usr/bin/env bash\n"
                f'printf \'%s\\0\' "$#" "$@" >> {shlex.quote(path + ".calls")}\n'
                'case "${1-}" in\n'
                f"{cases}"
                "esac\n"
                + ('while [ "$#" -gt 0 ] && [ "$1" != -- ]; do shift; done\n'
                   'shift\nexec "$@"\n' if passthrough else "")
                +
                f"cat {shlex.quote(default)}\n"
                f"exit {int(rc)}\n"
            )
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def calls(self, name):
        """Return the argv lists of each call to a stub, in order."""
        path = os.path.join(self.bin, name + ".calls")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            fields = f.read().split("\0")[:-1]
        result = []
        i = 0
        while i < len(fields):
            n = int(fields[i])
            result.append(fields[i + 1:i + 1 + n])
            i += 1 + n
        return result

    def path(self, *parts):
        """Path inside the fake root."""
        return os.path.join(self.root, *parts)

    def run(self, script, *args, input=None, env=None, cwd=None):
        full = dict(os.environ)
        full["PATH"] = self.bin + os.pathsep + full.get("PATH", "")
        full["WALDRICH_ROOT"] = self.root
        full["HOME"] = os.path.join(self.root, "home")
        for k, v in (env or {}).items():
            if v is None:
                full.pop(k, None)
            else:
                full[k] = v
        if not os.path.isabs(script):
            script = os.path.join(REPO, script)
        return subprocess.run(
            [script, *args], input=input, env=full,
            capture_output=True, text=True, cwd=cwd,
        )
