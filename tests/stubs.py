# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared test helper: a sandbox with a fake root and stub commands on PATH."""
import os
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

    def stub(self, name, stdout="", rc=0):
        """Write an executable stub: prints stdout, logs argv, exits rc."""
        out = os.path.join(self.bin, name + ".out")
        with open(out, "w") as f:
            f.write(stdout)
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(
                "#!/usr/bin/env bash\n"
                f'printf \'%s\\0\' "$@" >> "{path}.calls"\n'
                f'printf \'\\n\' >> "{path}.calls"\n'
                f'cat "{out}"\n'
                f"exit {int(rc)}\n"
            )
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def calls(self, name):
        """Return the argv lists of each call to a stub."""
        path = os.path.join(self.bin, name + ".calls")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            lines = f.read().split("\n")
        result = []
        for line in lines[:-1]:
            result.append(line.split("\0")[:-1] if line else [])
        return result

    def path(self, *parts):
        """Path inside the fake root."""
        return os.path.join(self.root, *parts)

    def run(self, script, *args, input=None):
        env = dict(os.environ)
        env["PATH"] = self.bin + os.pathsep + env.get("PATH", "")
        env["WALDRICH_ROOT"] = self.root
        env["HOME"] = os.path.join(self.root, "home")
        if not os.path.isabs(script):
            script = os.path.join(REPO, script)
        return subprocess.run(
            [script, *args], input=input, env=env,
            capture_output=True, text=True,
        )
