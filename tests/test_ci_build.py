# SPDX-License-Identifier: GPL-3.0-or-later
import os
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


def env_for(**extra):
    return dict({"WALDRICH_CI_INPLACE": "1"}, **extra)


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


if __name__ == "__main__":
    unittest.main()
