# SPDX-License-Identifier: GPL-3.0-or-later
import os
import unittest

from stubs import Sandbox


class StubsTest(unittest.TestCase):
    def script(self, sb, body):
        path = os.path.join(sb.tmp, "t.sh")
        with open(path, "w") as f:
            f.write("#!/usr/bin/env bash\n" + body)
        os.chmod(path, 0o755)
        return path

    def test_zero_args(self):
        with Sandbox() as sb:
            sb.stub("foo")
            sb.run(self.script(sb, "foo\n"))
            self.assertEqual(sb.calls("foo"), [[]])

    def test_args_with_spaces_and_order(self):
        with Sandbox() as sb:
            sb.stub("foo")
            sb.run(self.script(sb, 'foo "a b" "" c\nfoo -x\n'))
            self.assertEqual(sb.calls("foo"), [["a b", "", "c"], ["-x"]])

    def test_no_calls(self):
        with Sandbox() as sb:
            sb.stub("foo")
            self.assertEqual(sb.calls("foo"), [])

    def test_responses_by_first_arg(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout="dflt\n", rc=3,
                    responses={"-Q": ("a 1-1\n", 0), "-T": ("foo\n", 127)})
            r = sb.run(self.script(sb, "pacman -Q; echo rc=$?; pacman -T; "
                                       "echo rc=$?; pacman -S; echo rc=$?\n"))
            self.assertEqual(
                r.stdout, "a 1-1\nrc=0\nfoo\nrc=127\ndflt\nrc=3\n")

    def test_env_override_and_remove(self):
        with Sandbox() as sb:
            path = self.script(sb, 'echo "${FOO-unset}|${BAR-unset}"\n')
            os.environ["BAR"] = "x"
            try:
                r = sb.run(path, env={"FOO": "1", "BAR": None})
            finally:
                del os.environ["BAR"]
            self.assertEqual(r.stdout, "1|unset\n")


if __name__ == "__main__":
    unittest.main()
