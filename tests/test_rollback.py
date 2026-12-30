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

    def test_etc_symlink_not_followed(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n",
                            etc={"resolv.conf": "saved\n"})
            os.makedirs(sb.path("etc"))
            os.makedirs(sb.path("run"))
            with open(sb.path("run", "target"), "w") as f:
                f.write("outside\n")
            os.symlink("../run/target", sb.path("etc", "resolv.conf"))
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(sb.path("run", "target")) as f:
                self.assertEqual(f.read(), "outside\n")
            bak = sb.path("etc", "resolv.conf.waldrich-rollback")
            self.assertTrue(os.path.islink(bak))
            self.assertEqual(os.readlink(bak), "../run/target")
            self.assertFalse(os.path.islink(sb.path("etc", "resolv.conf")))
            with open(sb.path("etc", "resolv.conf")) as f:
                self.assertEqual(f.read(), "saved\n")

    def test_etc_symlinked_parent_refused(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            d = make_checkpoint(sb, "20260101T000000Z", "a 1-1\n")
            src = os.path.join(sb.tmp, "etcsrc-20260101T000000Z", "etc", "sub")
            os.makedirs(src)
            with open(os.path.join(src, "y.conf"), "w") as f:
                f.write("saved\n")
            subprocess.run(["tar", "--zstd", "-C", os.path.join(sb.tmp, "etcsrc-20260101T000000Z"),
                            "-cf", os.path.join(d, "etc.tar.zst"), "etc"], check=True)
            os.makedirs(sb.path("etc"))
            os.makedirs(sb.path("elsewhere"))
            os.symlink("../elsewhere", sb.path("etc", "sub"))
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("symlink", r.stderr)
            self.assertEqual(os.listdir(sb.path("elsewhere")), [])

    def _etc_with_parents(self, sb, modes):
        d = make_checkpoint(sb, "20260101T000000Z", "a 1-1\n")
        base = os.path.join(sb.tmp, "etcsrc-20260101T000000Z")
        for sub, mode in modes.items():
            os.makedirs(os.path.join(base, "etc", sub))
            with open(os.path.join(base, "etc", sub, "y.conf"), "w") as f:
                f.write("saved\n")
            os.chmod(os.path.join(base, "etc", sub), mode)
        subprocess.run(["tar", "--zstd", "-C", base, "-cf",
                        os.path.join(d, "etc.tar.zst"), "etc"], check=True)
        for sub, mode in modes.items():
            os.chmod(os.path.join(base, "etc", sub), 0o755)
        os.makedirs(sb.path("etc"))

    def test_etc_recreated_parent_keeps_checkpoint_mode(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            self._etc_with_parents(sb, {"private": 0o700, "public": 0o755})
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(os.stat(sb.path("etc", "private")).st_mode & 0o777, 0o700)
            self.assertEqual(os.stat(sb.path("etc", "public")).st_mode & 0o777, 0o755)
            with open(sb.path("etc", "private", "y.conf")) as f:
                self.assertEqual(f.read(), "saved\n")

    def test_second_etc_rollback_keeps_the_first_backup(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n", etc={"x.conf": "saved\n"})
            os.makedirs(sb.path("etc"))
            with open(sb.path("etc", "x.conf"), "w") as f:
                f.write("changed once\n")
            self.assertEqual(sb.run(SCRIPT, "--etc", input="y\n").returncode, 0)
            with open(sb.path("etc", "x.conf"), "w") as f:
                f.write("changed twice\n")
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(sb.path("etc", "x.conf.waldrich-rollback")) as f:
                self.assertEqual(f.read(), "changed once\n")
            with open(sb.path("etc", "x.conf.waldrich-rollback.20260101T000000Z")) as f:
                self.assertEqual(f.read(), "changed twice\n")

    def test_foreign_package_never_goes_to_the_archive(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\nb 2-1\nforeigner 2-1\n",
                    responses={"-U": ("", 0), "-R": ("", 0), "-Qqm": ("foreigner\n", 0)})
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\nb 1-1\nforeigner 1-1\n")
            p = cache_file(sb, "a-1-1-x86_64.pkg.tar.zst")
            r = sb.run(SCRIPT, input="y\ny\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Fetch 1 missing packages", r.stdout)
            self.assertIn("foreigner 1-1", r.stdout.split("Not found:", 1)[1])
            self.assertEqual(installs(sb), [[
                "-U", "--noconfirm", p,
                "https://archive.archlinux.org/packages/b/b/b-1-1-x86_64.pkg.tar.zst"]])

    def test_install_failure_stops_everything(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\nc 1-1\n",
                    responses={"-U": ("", 1), "-R": ("", 0)})
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n",
                            etc={"x.conf": "saved\n"})
            cache_file(sb, "a-1-1-x86_64.pkg.tar.zst")
            os.makedirs(sb.path("etc"))
            with open(sb.path("etc", "x.conf"), "w") as f:
                f.write("changed\n")
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("FAILED", r.stderr)
            self.assertNotIn("Done.", r.stdout)
            self.assertEqual([c for c in sb.calls("pacman") if c[:1] == ["-R"]], [])
            with open(sb.path("etc", "x.conf")) as f:
                self.assertEqual(f.read(), "changed\n")

    def test_stray_dir_ignored(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 2-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n")
            os.makedirs(sb.path("var", "lib", "waldrich", "checkpoints", "20260105T000000Z"))
            p = cache_file(sb, "a-1-1-x86_64.pkg.tar.zst")
            r = sb.run(SCRIPT, input="y\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("20260101T000000Z", r.stdout)
            self.assertEqual(installs(sb), [["-U", "--noconfirm", p]])
            r = sb.run(SCRIPT, "--list")
            self.assertNotIn("20260105T000000Z", r.stdout)

    def test_epoch_cache_and_url(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="foo 2-1\nbar 2-1\n", responses=QUIET)
            make_checkpoint(sb, "20260101T000000Z", "foo 1:2-1\nbar 1:1-1\n")
            p = cache_file(sb, "foo-1:2-1-x86_64.pkg.tar.zst")
            r = sb.run(SCRIPT, input="y\ny\n")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(installs(sb), [[
                "-U", "--noconfirm", p,
                "https://archive.archlinux.org/packages/b/bar/"
                "bar-1:1-1-x86_64.pkg.tar.zst"]])

    def test_etc_mv_failure_is_reported(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            sb.stub("mv", rc=1)
            make_checkpoint(sb, "20260101T000000Z", "a 1-1\n",
                            etc={"x.conf": "saved\n"})
            os.makedirs(sb.path("etc"))
            with open(sb.path("etc", "x.conf"), "w") as f:
                f.write("changed\n")
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("FAILED", r.stderr)
            self.assertNotIn("Done.", r.stdout)
            with open(sb.path("etc", "x.conf")) as f:
                self.assertEqual(f.read(), "changed\n")

    def test_etc_partial_restore_exits_nonzero(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="a 1-1\n", responses=QUIET)
            d = make_checkpoint(sb, "20260101T000000Z", "a 1-1\n",
                                etc={"x.conf": "saved\n"})
            base = os.path.join(sb.tmp, "etcsrc-20260101T000000Z")
            os.makedirs(os.path.join(base, "etc", "sub"))
            with open(os.path.join(base, "etc", "sub", "y.conf"), "w") as f:
                f.write("saved\n")
            subprocess.run(["tar", "--zstd", "-C", base, "-cf",
                            os.path.join(d, "etc.tar.zst"), "etc"], check=True)
            os.makedirs(sb.path("etc"))
            os.makedirs(sb.path("elsewhere"))
            os.symlink("../elsewhere", sb.path("etc", "sub"))
            with open(sb.path("etc", "x.conf"), "w") as f:
                f.write("changed\n")
            r = sb.run(SCRIPT, "--etc", input="y\n")
            self.assertNotEqual(r.returncode, 0)
            self.assertNotIn("Done.", r.stdout)
            with open(sb.path("etc", "x.conf")) as f:
                self.assertEqual(f.read(), "saved\n")
            self.assertEqual(os.listdir(sb.path("elsewhere")), [])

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
