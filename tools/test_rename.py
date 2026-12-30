import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))

import rename  # noqa: E402
from rename import rename_path, rename_text  # noqa: E402

APPS = rename.APPS


def test_ids():
    assert rename_text("io.github.jvwaldrich0.VitroMarkdown", APPS) == "lu.waldrich.Markdown"
    assert rename_text("io.github.jvwaldrich0.DynamicIsland", APPS) == "lu.waldrich.Island"
    assert rename_text("io.github.jvwaldrich0.Vitro", APPS) == "io.github.jvwaldrich0.Vitro"


def test_derived_names():
    for old, new in [("vitro-clockd", "waldrich-clockd"),
                     ("vitro-store-engine", "waldrich-store-engine"),
                     ("vitro-disks-engine-bin", "waldrich-disks-engine-bin"),
                     ("vitro_firewall", "waldrich_firewall"),
                     ("x-vitro-games", "x-waldrich-games"),
                     ("VitroShot", "WaldrichShot"),
                     ("VITRO_STORE", "WALDRICH_STORE")]:
        assert rename_text(old, APPS) == new


def test_prose():
    assert rename_text("Open it in Vitro Markdown", APPS) == "Open it in Waldrich Markdown"


def test_keepass_display_name():
    assert rename_text("Open Vitro KeePass", APPS) == "Open Waldrich KeePass"
    assert rename_text("io.github.jvwaldrich0.VitroKeepass", APPS) == "lu.waldrich.Keepass"


def test_dotted_mime():
    assert rename_text("application/x-vitro.clock", APPS) == "application/x-waldrich.clock"
    for app in ["store", "logs", "calendar", "backup"]:
        assert rename_text("x-vitro." + app, APPS) == "x-waldrich." + app
    assert rename_text("x-vitro.unknown", APPS) == "x-vitro.unknown"


def test_style_words_untouched():
    for s in ["matches Vitro, the application style", "--vitro-red",
              'QStyleFactory::create("Vitro")', "vitro-themes", "VitroDark",
              "vitroJob vitroCancel", "Vitro Dark"]:
        assert rename_text(s, APPS) == s


def test_paths_renamed():
    assert rename_path("data/vitro-clock.desktop.in", APPS) == "data/waldrich-clock.desktop.in"
    assert rename_path("src/VitroShotWindow.qml", APPS) == "src/WaldrichShotWindow.qml"
    assert rename_path("qml/Theme.qml", APPS) == "qml/Theme.qml"
    assert rename_path("i18n/vitro-clock_pt.ts", APPS) == "i18n/waldrich-clock_pt.ts"
    assert rename_path("data/system/vitro-firewall.service.in", APPS) == "data/system/waldrich-firewall.service.in"
    assert rename_path("io.github.jvwaldrich0.VitroStore.desktop", APPS) == "lu.waldrich.Store.desktop"


def test_mixed_line():
    src = "Exec=vitro-clockd --id io.github.jvwaldrich0.VitroClock # Vitro Clock, style Vitro, --vitro-red"
    out = "Exec=waldrich-clockd --id lu.waldrich.Clock # Waldrich Clock, style Vitro, --vitro-red"
    assert rename_text(src, APPS) == out


def test_rule_table_is_ordered_and_extensible():
    assert rename.RULES and all(len(r) == 3 for r in rename.RULES)
    extra = [("extra", rename._compile(r"\bFoo\b"), "Bar")]
    assert rename_text("Foo VitroShot", APPS, rules=rename.RULES + extra) == "Bar WaldrichShot"


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout


def _fixture(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "data/system").mkdir(parents=True)
    (repo / "po").mkdir()
    (repo / "build-x").mkdir()
    (repo / "data/system/vitro-firewall.service.in").write_text(
        "ExecStart=/usr/bin/vitro-firewall-back\nDescription=Vitro Firewall\n")
    (repo / "CMakeLists.txt").write_text("project(vitro-firewall)\nset(STYLE Vitro)\nfoo(vitroJob)\n")
    (repo / "po/pt.po").write_text(
        '# Vitro Firewall translators\nmsgid "Vitro Firewall"\nmsgstr "Vitro Firewall pt"\n'
        '"vitro-firewall-back"\n')
    (repo / "build-x/gen.txt").write_text("vitro-firewall\n")
    (repo / "bin.dat").write_bytes(b"vitro-firewall\x00\x01")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    return repo


def test_cli_dry_run_changes_nothing(tmp_path):
    repo = _fixture(tmp_path)
    before = _git(repo, "status", "--porcelain")
    r = subprocess.run([sys.executable, rename.__file__, str(repo), "--dry-run"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert _git(repo, "status", "--porcelain") == before
    assert (repo / "data/system/vitro-firewall.service.in").exists()
    assert "waldrich-firewall.service.in" in r.stdout
    assert "RESIDUE CMakeLists.txt:2: set(STYLE Vitro)" in r.stdout
    assert "RESIDUE CMakeLists.txt:3: foo(vitroJob)" in r.stdout


def test_cli_applies(tmp_path):
    repo = _fixture(tmp_path)
    r = subprocess.run([sys.executable, rename.__file__, str(repo)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    new = repo / "data/system/waldrich-firewall.service.in"
    assert new.exists() and not (repo / "data/system/vitro-firewall.service.in").exists()
    assert new.read_text() == "ExecStart=/usr/bin/waldrich-firewall-back\nDescription=Waldrich Firewall\n"
    # the move was done with git mv: staged as a rename, not left as delete + untracked
    status = _git(repo, "status", "--porcelain")
    assert "data/system/vitro-firewall.service.in -> data/system/waldrich-firewall.service.in" in status
    assert "??" not in status
    assert (repo / "CMakeLists.txt").read_text() == "project(waldrich-firewall)\nset(STYLE Vitro)\nfoo(vitroJob)\n"
    # .po: comments untouched, msgid/msgstr (and continuations) rewritten
    assert (repo / "po/pt.po").read_text() == (
        '# Vitro Firewall translators\nmsgid "Waldrich Firewall"\nmsgstr "Waldrich Firewall pt"\n'
        '"waldrich-firewall-back"\n')
    assert (repo / "build-x/gen.txt").read_text() == "vitro-firewall\n"
    assert (repo / "bin.dat").read_bytes() == b"vitro-firewall\x00\x01"
