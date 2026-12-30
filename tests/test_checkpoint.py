# SPDX-License-Identifier: GPL-3.0-or-later
import os
import stat
import subprocess
import unittest

from stubs import Sandbox

SCRIPT = "system/checkpoint"
PKGS = "a 1-1\nb 2-1\n"


class CheckpointTest(unittest.TestCase):
    def cpdir(self, sb):
        return sb.path("var", "lib", "waldrich", "checkpoints")

    def test_writes_checkpoint(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout=PKGS)
            os.makedirs(sb.path("etc"))
            with open(sb.path("etc", "hostname"), "w") as f:
                f.write("host\n")
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 0, r.stderr)
            dirs = os.listdir(self.cpdir(sb))
            self.assertEqual(len(dirs), 1)
            d = os.path.join(self.cpdir(sb), dirs[0])
            with open(os.path.join(d, "packages")) as f:
                self.assertEqual(f.read(), PKGS)
            names = subprocess.run(
                ["tar", "--zstd", "-tf", os.path.join(d, "etc.tar.zst")],
                capture_output=True, text=True, check=True).stdout.split()
            self.assertIn("etc/hostname", names)
            self.assertEqual(stat.S_IMODE(os.stat(d).st_mode), 0o700)
            self.assertTrue(os.path.exists(os.path.join(d, "reason")))

    def fake_tar(self, sb, rc):
        path = os.path.join(sb.bin, "tar")
        with open(path, "w") as f:
            f.write('#!/usr/bin/env bash\n'
                    'while [ $# -gt 0 ]; do [ "$1" = -cf ] && { echo data > "$2"; break; }; shift; done\n'
                    f'exit {rc}\n')
        os.chmod(path, 0o755)

    def test_tar_rc1_keeps_the_checkpoint_with_a_warning(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout=PKGS)
            os.makedirs(sb.path("etc"))
            self.fake_tar(sb, 1)
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("changed", r.stderr)
            dirs = os.listdir(self.cpdir(sb))
            self.assertEqual(len(dirs), 1)
            self.assertTrue(os.path.exists(os.path.join(self.cpdir(sb), dirs[0], "etc.tar.zst")))

    def test_tar_rc2_fails_the_checkpoint_but_exits_zero(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout=PKGS)
            os.makedirs(sb.path("etc"))
            self.fake_tar(sb, 2)
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("checkpoint skipped", r.stdout)
            self.assertEqual(os.listdir(self.cpdir(sb)), [])

    def test_keeps_five(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout=PKGS)
            os.makedirs(sb.path("etc"))
            for i in range(7):
                os.makedirs(os.path.join(self.cpdir(sb), f"20260101T00000{i}Z"))
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 0, r.stderr)
            dirs = sorted(os.listdir(self.cpdir(sb)))
            self.assertEqual(len(dirs), 5)
            for i in range(3):
                self.assertNotIn(f"20260101T00000{i}Z", dirs)
            for i in range(3, 7):
                self.assertIn(f"20260101T00000{i}Z", dirs)
            new = [d for d in dirs if not d.startswith("20260101T00000")]
            self.assertEqual(len(new), 1)

    def test_never_fails(self):
        with Sandbox() as sb:
            sb.stub("pacman", rc=1)
            os.makedirs(os.path.dirname(self.cpdir(sb)))
            with open(self.cpdir(sb), "w") as f:
                f.write("not a dir")
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 0)
            self.assertTrue(
                any(l.startswith("waldrich: checkpoint skipped:")
                    for l in (r.stdout + r.stderr).splitlines()),
                r.stdout + r.stderr)

    def test_creates_state_dir(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout=PKGS)
            os.makedirs(sb.path("etc"))
            self.assertFalse(os.path.exists(sb.path("var", "lib", "waldrich")))
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(os.path.isdir(sb.path("var", "lib", "waldrich")))


if __name__ == "__main__":
    unittest.main()
