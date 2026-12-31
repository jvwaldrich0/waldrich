# SPDX-License-Identifier: GPL-3.0-or-later
import os
import re
import shutil
import stat
import unittest

from stubs import REPO, Sandbox

SCRIPT = "install.sh"
VERSIONS = "qt6-base 6.9.1-1\nkwin 6.3.4-1\nplasma-workspace 6.3.4-1\nkcoreaddons 6.14.0-1\n"
NEWER = VERSIONS.replace("6.9.1", "6.9.2")


def sandbox_for_install(sb, siblings=("waldrich-island", "waldrich-dock", "vitro")):
    """Stub the commands install.sh calls and build a fake parent dir of siblings."""
    sb.stub("pacman", stdout=VERSIONS, responses={"-T": ("", 0)})
    for name in ("git", "cmake", "systemctl", "notify-send", "pkill", "sudo"):
        sb.stub(name)
    sb.stub("pgrep", rc=1)
    write(sb.path("etc/arch-release"), "")
    parent = os.path.join(sb.tmp, "parent")
    os.makedirs(parent)
    for name in siblings:
        os.makedirs(os.path.join(parent, name))
    return {"WALDRICH_HERE": REPO, "WALDRICH_PARENT": parent}


def fake_checkouts(sb, env):
    """Give every app and vitro an install.sh that succeeds."""
    here = os.path.join(sb.tmp, "here")
    ok = "#!/usr/bin/env bash\nexit 0\n"
    names = ("calculator connect shot tasks keepass monitor images notepad markdown archive "
             "clock calendar contacts logs cleaner convert store backup network games firewall settings").split()
    paths = [os.path.join(here, f"waldrich-{a}", "install.sh") for a in names]
    paths.append(os.path.join(env["WALDRICH_PARENT"], "vitro", "install.sh"))
    for p in paths:
        write(p, ok)
        os.chmod(p, 0o755)
    return dict(env, WALDRICH_HERE=here)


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
            sb.stub("pacman", stdout=VERSIONS, responses={"-T": ("foo\n", 127)})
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
            with open(sb.path("home/.local/state/waldrich/built-against")) as f:
                self.assertEqual(f.read(), VERSIONS)  # a failed rebuild never records itself as built

    def test_env_file_idempotent(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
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
            for unit in ("waldrich-rebuild.path", "waldrich-rebuild.service", "waldrich-shell.target"):
                self.assertTrue(os.path.exists(sb.path("home/.config/systemd/user", unit)))
            with open(sb.path("home/.local/share/applications/lu.waldrich.Shell.desktop")) as f:
                self.assertIn(f"Exec={sb.path('home')}/.local/bin/waldrich-island --settings", f.read())

            r = sb.run(SCRIPT, "--setup-only", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(envfile) as f:
                self.assertEqual(f.read(), first)
            self.assertEqual(os.stat(envfile).st_mtime_ns, mtime)
            enables = [c for c in sb.calls("systemctl") if "enable" in c]
            self.assertTrue(all(c[:2] == ["--user", "enable"] for c in enables))

    def enabled(self, sb):
        return [c[2] for c in sb.calls("systemctl") if c[:2] == ["--user", "enable"] and len(c) == 3]

    def test_autostart_entries_become_services_once(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            entries = [sb.path("home/.config/autostart", n) for n in ("waldrich-island.desktop", "lu.waldrich.dock.desktop")]
            for entry in entries:
                write(entry, "[Desktop Entry]\nName=Old\n")
            self.assertEqual(sb.run(SCRIPT, "--setup-only", env=env).returncode, 0)
            for name in ("waldrich-shell.target", "waldrich-island.service", "waldrich-dock.service"):
                self.assertEqual(self.enabled(sb).count(name), 1)
            self.assertEqual([e for e in entries if os.path.exists(e)], [])
            # turned off since: another install leaves it off
            self.assertEqual(sb.run(SCRIPT, "--setup-only", env=env).returncode, 0)
            self.assertEqual(self.enabled(sb).count("waldrich-dock.service"), 1)
            # turned on where systemd had no session: that entry moves over too
            write(entries[1], "[Desktop Entry]\nName=New\n")
            self.assertEqual(sb.run(SCRIPT, "--setup-only", env=env).returncode, 0)
            self.assertEqual(self.enabled(sb).count("waldrich-dock.service"), 2)
            self.assertEqual(self.enabled(sb).count("waldrich-island.service"), 1)
            self.assertFalse(os.path.exists(entries[1]))

    def test_a_disabled_autostart_entry_stays_off(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            write(sb.path("home/.config/autostart/waldrich-island.desktop"), "[Desktop Entry]\nHidden=true\n")
            self.assertEqual(sb.run(SCRIPT, "--setup-only", env=env).returncode, 0)
            self.assertNotIn("waldrich-island.service", self.enabled(sb))
            self.assertIn("waldrich-dock.service", self.enabled(sb))

    def test_entries_stay_when_the_services_cannot_be_enabled(self):
        for stub in ("[[ $2 != is-active ]]", "[[ $2 != enable ]]"):
            with self.subTest(stub), Sandbox() as sb:
                env = sandbox_for_install(sb)
                systemctl = os.path.join(sb.bin, "systemctl")
                write(systemctl, f"#!/usr/bin/env bash\n{stub}\n")
                os.chmod(systemctl, 0o755)
                entry = sb.path("home/.config/autostart/waldrich-island.desktop")
                write(entry, "[Desktop Entry]\nName=Old\n")
                self.assertEqual(sb.run(SCRIPT, "--setup-only", env=env).returncode, 0)
                self.assertTrue(os.path.exists(entry))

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
            self.assertIn("xargs -d '\\n' rm -f --", r.stdout)
            self.assertIn("waldrich.sh", r.stdout)

    def test_two_modes_are_refused(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--update", "--remove", env=env)
            self.assertEqual(r.returncode, 2)

    def test_rebuild_restarts_through_the_services(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            sb.stub("pgrep", rc=0)  # both apps are running
            write(sb.path("var/lib/waldrich/rebuild-stamp"), NEWER)
            write(sb.path("home/.local/state/waldrich/built-against"), VERSIONS)
            r = sb.run(SCRIPT, "--rebuild", "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            for name, app in (("waldrich-island", "waldrich-island"), ("waldrich-dock", "waldrichdock")):
                steps = [r.stdout.find(t) for t in (f"systemctl --user stop {name}.service", f"-x {app}, and wait",
                                                    f"systemctl --user start {name}.service")]
                self.assertTrue(-1 < steps[0] < steps[1] < steps[2], r.stdout)

    def test_rebuild_fails_when_restart_fails(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            here = os.path.join(sb.tmp, "here")
            fake_ok = "#!/usr/bin/env bash\nexit 0\n"
            for app in ("calculator connect shot tasks keepass monitor images notepad markdown archive "
                        "clock calendar contacts logs cleaner convert store backup network games "
                        "firewall settings").split():
                write(os.path.join(here, f"waldrich-{app}", "install.sh"), fake_ok)
                os.chmod(os.path.join(here, f"waldrich-{app}", "install.sh"), 0o755)
            vitro = os.path.join(env["WALDRICH_PARENT"], "vitro", "install.sh")
            write(vitro, fake_ok)
            os.chmod(vitro, 0o755)
            env["WALDRICH_HERE"] = here
            # the island runs before the rebuild (first pgrep answers 0) and is gone afterwards
            pgrep = os.path.join(sb.bin, "pgrep")
            write(pgrep, '#!/usr/bin/env bash\nm=%s/seen\n'
                  '[[ ! -e $m ]] && { touch "$m"; exit 0; }\nexit 1\n' % sb.bin)
            os.chmod(pgrep, 0o755)
            systemctl = os.path.join(sb.bin, "systemctl")
            write(systemctl, '#!/usr/bin/env bash\n[[ $2 != start ]]\n')
            os.chmod(systemctl, 0o755)
            write(sb.path("var/lib/waldrich/rebuild-stamp"), NEWER)
            write(sb.path("home/.local/state/waldrich/built-against"), VERSIONS)
            r = sb.run(SCRIPT, "--rebuild", env=env)
            self.assertEqual(r.returncode, 1, r.stderr)
            last = sb.calls("notify-send")[-1]
            self.assertEqual(last[2], "Waldrich rebuild failed")
            self.assertIn("waldrich-island", last[3])

    def test_rebuild_restarts_apps_with_autostart_that_are_not_running(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)  # pgrep says nothing is running
            write(sb.path("home/.config/autostart/waldrich-island.desktop"), "")
            write(sb.path("var/lib/waldrich/rebuild-stamp"), NEWER)
            write(sb.path("home/.local/state/waldrich/built-against"), VERSIONS)
            r = sb.run(SCRIPT, "--rebuild", "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("systemctl --user start waldrich-island.service", r.stdout)
            self.assertNotIn("systemctl --user start waldrich-dock.service", r.stdout)
            uid = str(os.getuid())
            self.assertIn(f"pkill -u {uid} -x waldrich-island", r.stdout)
            self.assertNotIn("pkill -x", r.stdout)

    def test_rebuild_scopes_pgrep_to_the_user(self):
        with Sandbox() as sb:
            env = fake_checkouts(sb, sandbox_for_install(sb))
            write(sb.path("home/.config/autostart/lu.waldrich.dock.desktop"), "")
            write(sb.path("var/lib/waldrich/rebuild-stamp"), NEWER)
            write(sb.path("home/.local/state/waldrich/built-against"), VERSIONS)
            r = sb.run(SCRIPT, "--rebuild", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            calls = sb.calls("pgrep") + sb.calls("pkill")
            self.assertTrue(calls)
            for argv in calls:
                self.assertEqual(argv[:2], ["-u", str(os.getuid())], argv)

    def test_stale_cmake_caches_are_removed(self):
        with Sandbox() as sb:
            env = fake_checkouts(sb, sandbox_for_install(sb))
            island = os.path.join(env["WALDRICH_PARENT"], "waldrich-island")
            app = os.path.join(env["WALDRICH_HERE"], "waldrich-clock")
            good = os.path.join(env["WALDRICH_PARENT"], "waldrich-dock")
            write(os.path.join(island, "build-waldrich/CMakeCache.txt"),
                  "CMAKE_HOME_DIRECTORY:INTERNAL=/old/place/waldrich-island\n")
            write(os.path.join(app, "build/CMakeCache.txt"),
                  "CMAKE_HOME_DIRECTORY:INTERNAL=/old/place/waldrich-clock\n")
            write(os.path.join(good, "build-waldrich/CMakeCache.txt"),
                  f"CMAKE_HOME_DIRECTORY:INTERNAL={good}\n")
            r = sb.run(SCRIPT, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(os.path.exists(os.path.join(island, "build-waldrich")))
            self.assertFalse(os.path.exists(os.path.join(app, "build")))
            self.assertTrue(os.path.exists(os.path.join(good, "build-waldrich/CMakeCache.txt")))
            self.assertIn("removing stale build directory", r.stdout)

    def test_remove_dry_run_note_only_has_the_remove_command(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--remove", "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            note = [ln for ln in r.stdout.splitlines() if ln.startswith("waldrich-disks needs root")]
            self.assertEqual(len(note), 1, r.stdout)
            self.assertIn("./install.sh --remove", note[0])
            self.assertNotIn("--system", note[0])

    def test_package_list_matches_mark_rebuild(self):
        with open(os.path.join(REPO, "system", "mark-rebuild")) as f:
            m = re.search(r"pacman -Q ((?:[a-z0-9-]+ ?)+) >", f.read())
        with open(os.path.join(REPO, SCRIPT)) as f:
            n = re.search(r"^versions_of=\(([^)]*)\)", f.read(), re.M)
        self.assertTrue(m and n)
        self.assertEqual(m.group(1).split(), n.group(1).split())
        self.assertEqual(len(m.group(1).split()), 4)

    def test_update_stops_on_dirty_submodule(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            sb.stub("git", stdout="waldrich-notepad\n")
            r = sb.run(SCRIPT, "--update", env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("waldrich-notepad", r.stderr)
            self.assertFalse(any("pull" in c or "update" in c for c in sb.calls("git")))

    def test_update_follows_submodule_branches(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            r = sb.run(SCRIPT, "--update", "--dry-run", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("submodule update --init --remote --merge", r.stdout)

    def test_platform_check(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            os.remove(sb.path("etc/arch-release"))
            r = sb.run(SCRIPT, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("not Arch", r.stderr)
            write(sb.path("etc/arch-release"), "")
            sb.stub("pacman", stdout="plasma-workspace 5.27.1-1\n", responses={"-T": ("", 0)})
            r = sb.run(SCRIPT, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("needs Plasma 6", r.stderr)
            self.assertEqual(sb.calls("cmake"), [])

    def test_missing_runtime_dep_only_warns(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            script = os.path.join(sb.bin, "pacman")
            with open(script, "w") as f:
                f.write('#!/usr/bin/env bash\n'
                        'if [[ $1 == -T ]]; then for a in "${@:2}"; do '
                        '[[ $a == restic ]] && { echo restic; rc=127; }; done; exit "${rc:-0}"; fi\n'
                        f'printf %b {VERSIONS!r}\n')
            os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)
            # the apps are not checked out in the test repo, so the install stops at the first one,
            # but only after the deps check let it through
            r = sb.run(SCRIPT, env=env)
            self.assertIn("Optional packages missing: restic", r.stderr)
            self.assertNotIn("Missing packages", r.stderr)
            self.assertIn("== waldrich-calculator", r.stdout)  # the build was reached

    def test_deps_file_missing_is_an_error(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            lone = os.path.join(sb.tmp, "lone")
            os.makedirs(lone)
            shutil.copy(os.path.join(REPO, "install.sh"), lone)
            r = sb.run(os.path.join(lone, "install.sh"), env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("Cannot read", r.stderr)
            self.assertEqual(sb.calls("cmake"), [])

    def test_remove_goes_on_after_a_failing_app(self):
        with Sandbox() as sb:
            env = sandbox_for_install(sb)
            here = os.path.join(sb.tmp, "here")
            app = os.path.join(here, "waldrich-calculator")
            os.makedirs(app)
            write(os.path.join(app, "install.sh"), "#!/usr/bin/env bash\nexit 1\n")
            os.chmod(os.path.join(app, "install.sh"), 0o755)
            env["WALDRICH_HERE"] = here
            envfile = sb.path("home/.config/plasma-workspace/env/waldrich.sh")
            write(envfile, "x\n")
            write(sb.path("home/.config/autostart/waldrich-island.desktop"), "x\n")
            r = sb.run(SCRIPT, "--remove", env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn("failed", r.stderr)
            self.assertIn(["--user", "disable", "--now", "waldrich-shell.target", "waldrich-island.service",
                           "waldrich-dock.service"], sb.calls("systemctl"))
            self.assertFalse(os.path.exists(envfile))
            self.assertFalse(os.path.exists(sb.path("home/.config/autostart/waldrich-island.desktop")))


if __name__ == "__main__":
    unittest.main()
