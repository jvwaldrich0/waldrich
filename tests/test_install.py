# SPDX-License-Identifier: GPL-3.0-or-later
import os
import unittest

from stubs import REPO, Sandbox

SCRIPT = "install.sh"
VERSIONS = "qt6-base 6.9.1-1\nkwin 6.3.4-1\nplasma-workspace 6.3.4-1\nkcoreaddons 6.14.0-1\n"
NEWER = VERSIONS.replace("6.9.1", "6.9.2")


def sandbox_for_install(sb, siblings=("waldrich-island", "waldrich-dock", "vitro")):
    """Stub the commands install.sh calls and build a fake parent dir of siblings."""
    sb.stub("pacman", stdout=VERSIONS, responses={"-T": ("", 0)})
    for name in ("git", "cmake", "systemctl", "notify-send", "pkill", "setsid", "sudo"):
        sb.stub(name)
    sb.stub("pgrep", rc=1)
    parent = os.path.join(sb.tmp, "parent")
    os.makedirs(parent)
    for name in siblings:
        os.makedirs(os.path.join(parent, name))
    return {"WALDRICH_HERE": REPO, "WALDRICH_PARENT": parent}


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class InstallTest(unittest.TestCase):
    def test_dry_run_lists_everything(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            positions = [r.stdout.find(n) for n in
                         ("waldrich-calculator", "waldrich-firewall", "waldrich-island",
                          "waldrich-dock", "vitro")]
            self.assertTrue(all(p >= 0 for p in positions), r.stdout)
            self.assertEqual(positions, sorted(positions), r.stdout)
            self.assertIn("waldrich-disks", r.stdout)  # the Disks note
            self.assertEqual(sb.calls("cmake"), [])

    def test_missing_deps_stops(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            sb.stub("pacman", responses={"-T": ("foo\n", 127)})
            r = sb.run(SCRIPT, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("sudo pacman -S --needed foo", r.stdout + r.stderr)
            self.assertEqual(sb.calls("cmake"), [])

    def test_clones_missing_sibling(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb, siblings=("waldrich-island", "vitro"))
            r = sb.run(SCRIPT, "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("git clone https://github.com/jvwaldrich0/waldrich-dock.git", r.stdout)
            self.assertNotIn("waldrich-island.git", r.stdout)

    def test_rebuild_noop_when_equal(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            write(sb.path("var/lib/waldrich/rebuild-stamp"), VERSIONS)
            write(sb.path("home/.local/state/waldrich/built-against"), VERSIONS)
            r = sb.run(SCRIPT, "--rebuild", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout + r.stderr, "")
            self.assertEqual(sb.calls("notify-send"), [])
            self.assertEqual(sb.calls("cmake"), [])

    def test_rebuild_noop_without_stamp(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--rebuild", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(sb.calls("notify-send"), [])

    def test_rebuild_runs_when_different(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            write(sb.path("var/lib/waldrich/rebuild-stamp"), NEWER)
            write(sb.path("home/.local/state/waldrich/built-against"), VERSIONS)
            r = sb.run(SCRIPT, "--rebuild", "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            for step in ("waldrich-calculator", "waldrich-island", "waldrich-dock", "vitro"):
                self.assertIn(step, r.stdout)
            titles = [c[2] for c in sb.calls("notify-send")]
            self.assertIn("Rebuilding Waldrich", titles)
            self.assertIn("Waldrich is up to date", titles)

    def test_rebuild_failure_notifies_and_returns_1(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            sb.stub("cmake", rc=1)
            write(sb.path("var/lib/waldrich/rebuild-stamp"), NEWER)
            write(sb.path("home/.local/state/waldrich/built-against"), VERSIONS)
            # the apps are not checked out in the test repo, so the first step fails
            r = sb.run(SCRIPT, "--rebuild", env=env)
            self.assertEqual(r.returncode, 1)
            last = sb.calls("notify-send")[-1]
            self.assertEqual(last[2], "Waldrich rebuild failed")
            self.assertIn("waldrich-calculator", last[3])
            self.assertIn("rebuild.log", last[3])

    def test_env_file_idempotent(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            apps = sb.path("home/.local/share/applications")
            write(os.path.join(apps, "waldrich-island.desktop"), "[Desktop Entry]\nName=Island\n")
            write(os.path.join(apps, "lu.waldrich.dock.desktop"), "[Desktop Entry]\nName=Dock\n")
            r = sb.run(SCRIPT, "--setup-only", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            envfile = sb.path("home/.config/plasma-workspace/env/waldrich.sh")
            with open(envfile) as f:
                first = f.read()
            self.assertEqual(first.count('prepend QT_PLUGIN_PATH '), 1)
            self.assertEqual(first.count('prepend QML_IMPORT_PATH '), 1)
            self.assertIn("$HOME/.local/lib/plugins", first)
            self.assertIn("$HOME/.local/lib/qml", first)
            mtime = os.stat(envfile).st_mtime_ns
            with open(sb.path("home/.local/share/waldrich/install-path")) as f:
                self.assertEqual(f.read().strip(), os.path.join(REPO, "install.sh"))
            for unit in ("waldrich-rebuild.path", "waldrich-rebuild.service"):
                self.assertTrue(os.path.exists(sb.path("home/.config/systemd/user", unit)))
            autostart = sb.path("home/.config/autostart/waldrich-island.desktop")
            self.assertTrue(os.path.exists(autostart))
            self.assertTrue(os.path.exists(sb.path("home/.config/autostart/lu.waldrich.dock.desktop")))
            write(autostart, "[Desktop Entry]\nName=Mine\n")

            r = sb.run(SCRIPT, "--setup-only", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(envfile) as f:
                self.assertEqual(f.read(), first)
            self.assertEqual(os.stat(envfile).st_mtime_ns, mtime)
            with open(autostart) as f:
                self.assertEqual(f.read(), "[Desktop Entry]\nName=Mine\n")
            enables = [c for c in sb.calls("systemctl") if "enable" in c]
            self.assertTrue(all(c[:2] == ["--user", "enable"] for c in enables))

    def test_env_file_works_when_sourced(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            sb.run(SCRIPT, "--setup-only", env=env)
            envfile = sb.path("home/.config/plasma-workspace/env/waldrich.sh")
            import subprocess
            out = subprocess.run(
                ["bash", "-c", f'HOME=/h QT_PLUGIN_PATH=/x; unset QML_IMPORT_PATH; . {envfile}; . {envfile}; '
                               'echo "$QT_PLUGIN_PATH $QML_IMPORT_PATH"'],
                capture_output=True, text=True).stdout.strip()
            self.assertEqual(out, "/h/.local/lib/plugins:/x /h/.local/lib/qml")

    def test_system_dry_run_installs_root_parts(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--system", "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            out = r.stdout
            self.assertIn("sudo pacman -S --needed", out)
            self.assertIn("pacman-contrib", out)
            self.assertIn("/usr/local/bin/waldrich-rollback", out)
            self.assertIn("/usr/local/libexec/waldrich/mark-rebuild", out)
            self.assertIn("/etc/pacman.d/hooks/95-waldrich-paccache.hook", out)
            self.assertIn("install -dm755 /var/lib/waldrich", out)
            self.assertEqual(sb.calls("sudo"), [])

    def test_remove_dry_run(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--remove", "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("--remove", r.stdout)
            self.assertIn("install_manifest.txt", r.stdout)
            self.assertIn("waldrich.sh", r.stdout)

    def test_two_modes_are_refused(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--update", "--remove", env=env)
            self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
