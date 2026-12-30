# SPDX-License-Identifier: GPL-3.0-or-later
import os
import time
import stat
import unittest

from stubs import Sandbox

SCRIPT = "ci/build.sh"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def make_repo(sb, cmake=True, ci_env=None, py_rc=None):
    repo = os.path.join(sb.tmp, "repo")
    os.makedirs(repo)
    if cmake:
        write(os.path.join(repo, "CMakeLists.txt"), "project(x)\n")
    if ci_env is not None:
        write(os.path.join(repo, ".github", "ci.env"), ci_env)
    if py_rc is not None:
        p = os.path.join(repo, "test_install.py")
        write(p, f"import sys\nsys.exit({py_rc})\n")
    return repo


def stub_tools(sb, ctest_rc=0, ctest_out="100% tests passed, 0 tests failed out of 3\n"):
    sb.stub("pacman")
    sb.stub("cmake")
    sb.stub("nproc", stdout="2\n")
    sb.stub("ctest", stdout=ctest_out, rc=ctest_rc)
    sb.stub("dbus-run-session", passthrough=True)
    sb.stub("ccache")


def env_for(**extra):
    return dict({"WALDRICH_CI_INPLACE": "1", "WALDRICH_CI_UID": "1000"}, **extra)


class BuildTest(unittest.TestCase):
    def test_reads_ci_env(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb, ci_env=(
                "CI_SKIP_TESTS='^tst_net$'\nCI_SKIP_REASON='x'\n"
                "CI_CMAKE_FLAGS='-DFOO=1'\nCI_PACKAGES='foo'\n"))
            r = sb.run(SCRIPT, repo, env=env_for())
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            ctest = sb.calls("ctest")[0]
            self.assertIn("-E", ctest)
            self.assertIn("^tst_net$", ctest)
            configure = [c for c in sb.calls("cmake") if "-DFOO=1" in c]
            self.assertTrue(configure)
            self.assertIn("-DBUILD_TESTING=ON", configure[0])
            self.assertIn("foo", sb.calls("pacman")[0])
            self.assertIn("tests 3/3 (skipped: ^tst_net$)", r.stdout)

    def test_skip_needs_reason(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb, ci_env="CI_SKIP_TESTS='^tst_net$'\n")
            r = sb.run(SCRIPT, repo, env=env_for())
            self.assertEqual(r.returncode, 2)
            self.assertIn("CI_SKIP_REASON is required", r.stdout + r.stderr)
            self.assertEqual(sb.calls("cmake"), [])

    def test_no_install_flag(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(sb.calls("pacman"), [])
            self.assertNotIn("-E", sb.calls("ctest")[0])

    def test_python_repo(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb, cmake=False, py_rc=0)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(sb.calls("cmake"), [])

    def test_python_repo_failure(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb, cmake=False, py_rc=1)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 1)

    def test_rc_is_ctests(self):
        with Sandbox() as sb:
            stub_tools(sb, ctest_rc=8)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 8)

    def test_no_tests_found_is_green(self):
        with Sandbox() as sb:
            stub_tools(sb, ctest_out="No tests were found!!!\n")
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 0)
            self.assertIn("tests 0/0 (skipped: none)", r.stdout)

    def test_builds_tst_targets(self):
        with Sandbox() as sb:
            stub_tools(sb)
            sb.stub("cmake", stdout="... tst_a\n... tst_a_autogen\n... app\n... tst_b\n")
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            built = [c for c in sb.calls("cmake") if "--target" in c and "help" not in c]
            self.assertEqual(len(built), 1)
            self.assertEqual(built[0][built[0].index("--target") + 1:], ["tst_a", "tst_b"])

    def test_nonroot_has_no_useradd_or_runuser(self):
        with Sandbox() as sb:
            stub_tools(sb)
            for tool in ("useradd", "runuser", "chown", "id"):
                sb.stub(tool)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for tool in ("useradd", "runuser", "chown"):
                self.assertEqual(sb.calls(tool), [], tool)

    def test_root_builds_as_builder(self):
        with Sandbox() as sb:
            stub_tools(sb)
            sb.stub("id", rc=1)
            sb.stub("useradd")
            sb.stub("chown")
            sb.stub("pkill")
            sb.stub("runuser", passthrough=True)
            repo = make_repo(sb)
            localtime = os.path.join(sb.tmp, "localtime")
            r = sb.run(SCRIPT, repo, env={
                "WALDRICH_CI_NO_INSTALL": "1", "WALDRICH_CI_UID": "0",
                "WORK": os.path.join(sb.tmp, "src"), "WALDRICH_CI_LOCALTIME": localtime})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(sb.calls("useradd"), [["-m", "builder"]])
            self.assertEqual(sb.calls("chown")[0][:2], ["-R", "builder:"])
            self.assertTrue(sb.calls("runuser"))
            for argv in sb.calls("runuser"):
                self.assertEqual(argv[:3], ["-u", "builder", "--"])
            self.assertTrue(os.path.islink(localtime))
            self.assertEqual(sb.calls("pkill"), [["-KILL", "-u", "builder"]])

    def test_root_default_ccache_dir_is_builders(self):
        with Sandbox() as sb:
            stub_tools(sb)
            sb.stub("id", rc=1)
            for tool in ("useradd", "chown", "mkdir", "chmod", "pkill"):
                sb.stub(tool)
            sb.stub("runuser", passthrough=True)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env={
                "WALDRICH_CI_NO_INSTALL": "1", "WALDRICH_CI_UID": "0", "CCACHE_DIR": None,
                "WORK": os.path.join(sb.tmp, "src"),
                "WALDRICH_CI_LOCALTIME": os.path.join(sb.tmp, "localtime")})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn(["/home/builder/.ccache"], [c[-1:] for c in sb.calls("mkdir")])
            self.assertEqual(sb.calls("runuser")[0][:5],
                             ["-u", "builder", "--", "env", "HOME=/home/builder"])
            self.assertIn("XDG_RUNTIME_DIR=/tmp/xdg-builder", sb.calls("runuser")[0])
            self.assertEqual(sb.calls("chown")[0],
                             ["-R", "builder:", os.path.join(sb.tmp, "src"), "/home/builder/.ccache"])

    def test_tz_is_exported(self):
        with Sandbox() as sb:
            stub_tools(sb)
            sb.stub("ctest", stdout="")
            with open(os.path.join(sb.bin, "ctest"), "w") as f:
                f.write("#!/usr/bin/env bash\necho \"TZ=$TZ\"\n")
            os.chmod(os.path.join(sb.bin, "ctest"), 0o755)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1", TZ="America/Chicago"))
            self.assertIn("TZ=UTC", r.stdout)

    def test_ctest_runs_under_dbus_run_session(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(sb.calls("dbus-run-session")[0][:2], ["--", "ctest"])

    def test_leftover_process_does_not_hang_the_step(self):
        # A test that leaves a background process holding stdout must not keep the job waiting.
        with Sandbox() as sb:
            stub_tools(sb)
            with open(os.path.join(sb.bin, "ctest"), "w") as f:
                f.write("#!/usr/bin/env bash\n(sleep 8) &\n"
                        "echo '100% tests passed, 0 tests failed out of 3'\n")
            os.chmod(os.path.join(sb.bin, "ctest"), 0o755)
            repo = make_repo(sb)
            start = time.monotonic()
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertLess(time.monotonic() - start, 6)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("tests 3/3", r.stdout)

    def test_ccache_launcher_flags(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            configure = [c for c in sb.calls("cmake") if "-S" in c][0]
            self.assertIn("-DCMAKE_C_COMPILER_LAUNCHER=ccache", configure)
            self.assertIn("-DCMAKE_CXX_COMPILER_LAUNCHER=ccache", configure)
            self.assertEqual(sb.calls("ccache"), [["-s"]])

    def test_callers_ci_env_vars_are_ignored(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(
                CI_SKIP_TESTS="^x$", CI_PACKAGES="evil", CI_CMAKE_FLAGS="-DEVIL=1"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("-E", sb.calls("ctest")[0])
            self.assertNotIn("evil", sb.calls("pacman")[0])
            self.assertFalse([c for c in sb.calls("cmake") if "-DEVIL=1" in c])

    def test_no_globbing_in_packages(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb, ci_env="CI_PACKAGES='a* b'\n")
            # A file that matches the glob, in the directory the script runs from.
            workdir = os.path.join(sb.tmp, "cwd")
            os.makedirs(workdir)
            write(os.path.join(workdir, "a1"), "")
            r = sb.run(SCRIPT, repo, env=env_for(), cwd=workdir)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(sb.calls("pacman")[0][-2:], ["a*", "b"])

    def test_summary_uses_name_from_env(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1", WALDRICH_CI_NAME="myrepo"))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("waldrich-ci: myrepo build OK", r.stdout)

    def test_configure_failure_prints_failed_line(self):
        with Sandbox() as sb:
            stub_tools(sb)
            sb.stub("cmake", rc=3)
            repo = make_repo(sb)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1"))
            self.assertEqual(r.returncode, 3)
            self.assertIn("waldrich-ci: repo FAILED at configure", r.stdout)

    def test_temp_home_is_removed(self):
        with Sandbox() as sb:
            stub_tools(sb)
            repo = make_repo(sb)
            tmpdir = os.path.join(sb.tmp, "t")
            os.makedirs(tmpdir)
            r = sb.run(SCRIPT, repo, env=env_for(WALDRICH_CI_NO_INSTALL="1", TMPDIR=tmpdir))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(os.listdir(tmpdir), [])


if __name__ == "__main__":
    unittest.main()
