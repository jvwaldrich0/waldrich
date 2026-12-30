# SPDX-License-Identifier: GPL-3.0-or-later
import os
import stat
import unittest

from stubs import Sandbox

SCRIPT = "system/mark-rebuild"
HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "system", "hooks")
USER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "system", "user")
VERSIONS = "qt6-base 6.9.1-1\nkwin 6.3.4-1\nplasma-workspace 6.3.4-1\nkcoreaddons 6.14.0-1\n"


def parse(path):
    """Return (key, value) pairs in file order. Repeated keys are kept.

    Accepts both 'key = value' and 'key=value'. Blank lines and comments
    are skipped; section headers such as [Trigger] are kept as ('[', name).
    """
    pairs = []
    with open(path) as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                pairs.append(("[", line[1:-1]))
                continue
            key, sep, value = line.partition("=")
            if not sep:
                raise AssertionError(f"not a key = value line in {path}: {raw!r}")
            pairs.append((key.strip(), value.strip()))
    return pairs


def values(pairs, key):
    return [v for k, v in pairs if k == key]


class RebuildStampTest(unittest.TestCase):
    def test_stamp_written(self):
        with Sandbox() as sb:
            sb.stub("pacman", stdout=VERSIONS)
            r = sb.run(SCRIPT)
            self.assertEqual(r.returncode, 0, r.stderr)
            stamp = sb.path("var", "lib", "waldrich", "rebuild-stamp")
            with open(stamp) as f:
                self.assertEqual(f.read(), VERSIONS)
            self.assertEqual(stat.S_IMODE(os.stat(stamp).st_mode), 0o644)
            calls = sb.calls("pacman")
            self.assertEqual(calls, [["-Q", "qt6-base", "kwin",
                                      "plasma-workspace", "kcoreaddons"]])


class HookTargetsTest(unittest.TestCase):
    def setUp(self):
        self.pairs = parse(os.path.join(HOOKS, "90-waldrich-rebuild.hook"))

    def triggers(self):
        blocks, cur = [], None
        for k, v in self.pairs:
            if k == "[":
                cur = {} if v == "Trigger" else None
                if cur is not None:
                    blocks.append(cur)
            elif cur is not None:
                cur.setdefault(k, []).append(v)
        return blocks

    def test_hook_targets(self):
        blocks = self.triggers()
        self.assertEqual(len(blocks), 2)
        by_type = {b["Type"][0]: b for b in blocks}
        self.assertEqual(by_type["Path"]["Target"], [
            "usr/lib/libQt6*",
            "usr/lib/libKF6*",
            "usr/lib/libPlasma*",
            "usr/lib/libkwin*",
            "usr/lib/libLayerShellQt*",
        ])
        self.assertEqual(by_type["Package"]["Target"],
                         ["qt6-base", "kwin", "plasma-workspace", "kcoreaddons"])
        for b in blocks:
            self.assertEqual(sorted(b["Operation"]), ["Install", "Upgrade"])
        self.assertEqual(values(self.pairs, "When"), ["PostTransaction"])
        self.assertEqual(values(self.pairs, "Exec"),
                         ["/usr/local/libexec/waldrich/mark-rebuild"])


class PaccacheHookTest(unittest.TestCase):
    def test_paccache_hook(self):
        pairs = parse(os.path.join(HOOKS, "95-waldrich-paccache.hook"))
        self.assertEqual(values(pairs, "Exec"), ["/usr/bin/paccache -rk2"])
        self.assertEqual(values(pairs, "When"), ["PostTransaction"])
        self.assertEqual(values(pairs, "Type"), ["Package"])
        self.assertEqual(values(pairs, "Target"), ["*"])


class UnitsTest(unittest.TestCase):
    def test_units(self):
        path = parse(os.path.join(USER, "waldrich-rebuild.path"))
        self.assertEqual(values(path, "PathChanged"),
                         ["/var/lib/waldrich/rebuild-stamp"])
        self.assertEqual(values(path, "Unit"), ["waldrich-rebuild.service"])
        self.assertEqual(values(path, "WantedBy"), ["default.target"])

        svc = parse(os.path.join(USER, "waldrich-rebuild.service"))
        self.assertEqual(values(svc, "Type"), ["oneshot"])
        self.assertEqual(values(svc, "WantedBy"), ["default.target"])
        exec_start = values(svc, "ExecStart")
        self.assertEqual(len(exec_start), 1)
        self.assertIn("install-path", exec_start[0])
        self.assertIn("--rebuild", exec_start[0])


if __name__ == "__main__":
    unittest.main()
