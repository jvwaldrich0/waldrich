# SPDX-License-Identifier: GPL-3.0-or-later
import os
import subprocess
import unittest

from stubs import Sandbox

SCRIPT = "system/waldrich-rollback"
QUIET = {"-U": ("", 0), "-R": ("", 0)}


def make_checkpoint(sb, cid, packages, etc=None):
    """Build a checkpoint by hand. etc maps relative paths to contents."""
    d = sb.path("var", "lib", "waldrich", "checkpoints", cid)
    os.makedirs(d)
    with open(os.path.join(d, "packages"), "w") as f:
        f.write(packages)
    with open(os.path.join(d, "reason"), "w") as f:
        f.write("pacman -Syu\n")
    src = os.path.join(sb.tmp, "etcsrc-" + cid)
    os.makedirs(os.path.join(src, "etc"))
    for rel, text in (etc or {}).items():
        with open(os.path.join(src, "etc", rel), "w") as f:
            f.write(text)
    subprocess.run(["tar", "--zstd", "-C", src, "-cf",
                    os.path.join(d, "etc.tar.zst"), "etc"], check=True)
    return d


def cache_file(sb, name):
    d = sb.path("var", "cache", "pacman", "pkg")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    open(p, "w").close()
    return p


def installs(sb):
    return [c for c in sb.calls("pacman") if c[:1] == ["-U"]]


class RollbackTest(unittest.TestCase):
    def test_list(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\nb 1-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\nb 1-1\n")
            make_checkpoint(sb, "20260102T000000Z", "a 1-1\nb 1-1\nc 1-1\n")
            r = sb.run(SCRIPT, "--list")
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = r.stdout.strip().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertIn("20260102T000000Z", lines[0])
            self.assertIn("2", lines[0].split("20260102T000000Z", 1)[1])
            self.assertIn("20260101T000000Z", lines[1])
            self.assertIn("1", lines[1].split("20260101T000000Z", 1)[1])

    def test_plan_downgrade_from_cache(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n")
            p = cache_file(sb, "a-1-1-x86_64.pkg.tar.zst")
            r = sb.run(SCRIPT, input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Back to saved version:", r.stdout)
            self.assertEqual(installs(sb), [["-U", "--noconfirm", p]])

    def test_answer_no_changes_nothing(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\nc 1-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n")
            cache_file(sb, "a-1-1-x86_64.pkg.tar.zst")
            r = sb.run(SCRIPT, input="n\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(installs(sb), [])
            self.assertEqual([c for c in sb.calls("pacman") if c[:1] == ["-R"]], [])

    def test_added_package_removed(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\nc 1-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n")
            r = sb.run(SCRIPT, input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Remove:", r.stdout)
            self.assertIn(["-R", "--noconfirm", "c"], sb.calls("pacman"))
            self.assertEqual(installs(sb), [])

    def test_missing_listed_not_fatal(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\nb 2-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\nb 1-1\n")
            p = cache_file(sb, "a-1-1-x86_64.pkg.tar.zst")
            r = sb.run(SCRIPT, input="y\nn\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Not found:", r.stdout)
            self.assertIn("b 1-1", r.stdout.split("Not found:", 1)[1])
            self.assertEqual(installs(sb), [["-U", "--noconfirm", p]])

    def test_archive_url_keeps_plus(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="gtk+ 2-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "gtk+ 1-1\n")
            r = sb.run(SCRIPT, input="y\ny\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Fetch 1 missing packages", r.stdout)
            self.assertEqual(installs(sb), [[
                "-U", "--noconfirm",
                "https://archive.archlinux.org/packages/g/gtk+/"
                "gtk+-1-1-x86_64.pkg.tar.zst"]])

    def test_archive_arch_from_cached_other_version(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="d 2-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "d 1-1\n")
            cache_file(sb, "d-2-1-any.pkg.tar.zst")
            r = sb.run(SCRIPT, input="y\ny\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(installs(sb)[0][2],
                             "https://archive.archlinux.org/packages/d/d/d-1-1-any.pkg.tar.zst")

    def test_etc_restore_keeps_backup(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n",
                            etc={"x.conf": "saved\n"})
            os.makedirs(sb.path("etc"))
            with open(sb.path("etc", "x.conf"), "w") as f:
                f.write("changed\n")
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(sb.path("etc", "x.conf")) as f:
                self.assertEqual(f.read(), "saved\n")
            with open(sb.path("etc", "x.conf.waldrich-rollback")) as f:
                self.assertEqual(f.read(), "changed\n")

    def test_etc_untouched_without_flag(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n",
                            etc={"x.conf": "saved\n"})
            os.makedirs(sb.path("etc"))
            with open(sb.path("etc", "x.conf"), "w") as f:
                f.write("changed\n")
            r = sb.run(SCRIPT, input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(sb.path("etc", "x.conf")) as f:
                self.assertEqual(f.read(), "changed\n")

    @unittest.skipIf(os.geteuid() == 0, "needs a non-root user")
    def test_needs_root(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            r = sb.run(SCRIPT, env={"WALDRICH_ROOT": ""})
            self.assertEqual(r.returncode, 1)
            self.assertIn("run it with sudo", r.stderr + r.stdout)

    def test_no_checkpoints(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 1)
            self.assertIn("No checkpoints", r.stderr + r.stdout)

    def test_explicit_id(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n")
            make_checkpoint(sb, "20260102T000000Z", "a 2-1\n")
            p = cache_file(sb, "a-1-1-x86_64.pkg.tar.zst")
            r = sb.run(SCRIPT, "20260101T000000Z", input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(installs(sb), [["-U", "--noconfirm", p]])


if __name__ == "__main__":
    unittest.main()
