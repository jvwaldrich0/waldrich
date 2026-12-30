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


# ---- --extra dock -----------------------------------------------------------

def _dock(text):
    return rename_text(text, APPS, rules=rename.rules_with_extra(["dock"]))


def test_dock_ids():
    assert _dock("lu.waldrich.BetterDock") == "lu.waldrich.Dock"
    assert _dock("lu.waldrich.betterdock") == "lu.waldrich.dock"
    assert _dock("lu.waldrich.betterdock.plasma") == "lu.waldrich.dock.plasma"
    assert _dock("lu.waldrich.betterdock.desktop") == "lu.waldrich.dock.desktop"
    assert _dock("usr/lib64/qt6/qml/lu/waldrich/betterdock/core") == "usr/lib64/qt6/qml/lu/waldrich/dock/core"
    assert _dock("QStringLiteral(\"/BetterDock\")") == "QStringLiteral(\"/WaldrichDock\")"
    assert _dock("BetterDock/Indicator") == "WaldrichDock/Indicator"


def test_dock_identifiers():
    assert _dock("better-dock") == "waldrich-dock"
    assert _dock("https://github.com/jvwaldrich0/better-dock.git") == "https://github.com/jvwaldrich0/waldrich-dock.git"
    assert _dock("betterdock") == "waldrichdock"
    assert _dock("betterdock-app_SRCS betterdock-objs") == "waldrichdock-app_SRCS waldrichdock-objs"
    assert _dock("share/betterdock/indicators") == "share/waldrichdock/indicators"
    assert _dock("plasma_containmentactions_betterdockcontextmenu") == "plasma_containmentactions_waldrichdockcontextmenu"
    assert _dock('qmlRegisterAnonymousType<QScreen>("betterdock", 1)') == 'qmlRegisterAnonymousType<QScreen>("waldrichdock", 1)'


def test_dock_config_folder_is_waldrich_dock():
    # the spec's config folder wins over the `waldrichdock` identifier rule
    assert _dock("~/.config/betterdockrc") == "~/.config/waldrich-dockrc"
    assert _dock("~/.config/betterdock/layouts") == "~/.config/waldrich-dock/layouts"
    assert _dock('configPath() + QStringLiteral("/betterdock")') == 'configPath() + QStringLiteral("/waldrich-dock")'
    assert _dock('configPath() + QStringLiteral("/betterdockrc")') == 'configPath() + QStringLiteral("/waldrich-dockrc")'
    assert _dock('QStringLiteral("betterdock/templates/")') == 'QStringLiteral("waldrich-dock/templates/")'
    assert _dock('QDir(p).mkdir(QStringLiteral("betterdock"))') == 'QDir(p).mkdir(QStringLiteral("waldrich-dock"))'
    assert _dock('c + QStringLiteral("/betterdock/templates/")') == 'c + QStringLiteral("/waldrich-dock/templates/")'
    # data and cache folders and the app name are not the config folder
    assert _dock('QStringLiteral("/betterdock/indicators")') == 'QStringLiteral("/waldrichdock/indicators")'
    assert _dock('setApplicationName(QStringLiteral("betterdock"))') == 'setApplicationName(QStringLiteral("waldrichdock"))'
    assert _dock("/usr/share/betterdock/templates/x") == "/usr/share/waldrichdock/templates/x"


def test_dock_names_on_screen_and_in_prose():
    rules = rename.rules_with_extra(["dock"])
    # on screen: the plain name
    assert _dock('i18n("Quit Better Dock")') == 'i18n("Quit Dock")'
    assert _dock("Name=Better Dock") == "Name=Dock"
    # in prose files: "Waldrich Dock"
    data = b"Better Dock picks it up. Open **Better Dock** from the menu.\n"
    out = rename.rewrite_content("README.md", data, APPS, rules)
    assert out == b"Waldrich Dock picks it up. Open **Waldrich Dock** from the menu.\n"
    out = rename.rewrite_content("app/main.cpp", b'i18n("Better Dock")\n', APPS, rules)
    assert out == b'i18n("Dock")\n'


def test_dock_keeps_latte_names():
    for s in ["Latte Dock", "lattedockrc", "Latte::Corona", "latte-imgdiff",
              "KAboutData latte", "kglobalshortcutsrc"]:
        assert _dock(s) == s


def test_dock_po_files():
    rules = rename.rules_with_extra(["dock"])
    po = ('# Better Dock translators\n'
          'msgid "Quit Better Dock"\n'
          'msgstr "Beenden Better Dock"\n'
          '"Project-Id-Version: betterdock\\n"\n')
    out = rename.rewrite_content("po/de/betterdock.po", po.encode(), APPS, rules).decode()
    assert out == ('# Better Dock translators\n'
                   'msgid "Quit Dock"\n'
                   'msgstr "Beenden Dock"\n'
                   '"Project-Id-Version: waldrichdock\\n"\n')


def test_dock_paths_renamed():
    rules = rename.rules_with_extra(["dock"])
    for old, new in [
        ("app/betterdock-indicators.knsrc", "app/waldrichdock-indicators.knsrc"),
        ("app/lu.waldrich.betterdock.desktop.cmake", "app/lu.waldrich.dock.desktop.cmake"),
        ("app/dbus/lu.waldrich.BetterDock.xml", "app/dbus/lu.waldrich.Dock.xml"),
        ("rpm/better-dock.spec", "rpm/waldrich-dock.spec"),
        ("icons/16-apps-betterdock.svg", "icons/16-apps-waldrichdock.svg"),
        ("po/de/betterdock_indicator_lu.waldrich.betterdock.default.po",
         "po/de/waldrichdock_indicator_lu.waldrich.dock.default.po"),
        ("indicators/lu.waldrich.betterdock.plasma/metadata.json",
         "indicators/lu.waldrich.dock.plasma/metadata.json"),
    ]:
        assert rename_path(old, APPS, rules) == new


def test_extra_unknown_is_rejected():
    import pytest
    with pytest.raises(SystemExit):
        rename.rules_with_extra(["nope"])


def test_cli_extra_dock(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "app").mkdir()
    (repo / "app/betterdock.notifyrc").write_text("Name=Better Dock\n")
    (repo / "README.md").write_text("Better Dock, based on Latte Dock\n")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    r = subprocess.run([sys.executable, rename.__file__, str(repo), "--extra", "dock"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (repo / "app/waldrichdock.notifyrc").read_text() == "Name=Dock\n"
    assert (repo / "README.md").read_text() == "Waldrich Dock, based on Latte Dock\n"
    assert "betterdock.notifyrc -> app/waldrichdock.notifyrc" in _git(repo, "status", "--porcelain")


# ---- --extra island ---------------------------------------------------------

def _island(text):
    return rename_text(text, APPS, extra="island")


def test_island_identifiers():
    assert _island("dynamic-island-tiling") == "waldrich-island-tiling"
    assert _island("dynamic-island-whisper") == "waldrich-island-whisper"
    assert _island("dynamic-island.conf") == "waldrich-island.conf"
    assert _island("https://github.com/jvwaldrich0/dynamic-island.git") == "https://github.com/jvwaldrich0/waldrich-island.git"
    assert _island("/dynamicisland/BluetoothAgent") == "/waldrichisland/BluetoothAgent"
    assert _island("DYNAMIC_ISLAND_BATTERY") == "WALDRICH_ISLAND_BATTERY"
    assert _island("io.github.jvwaldrich0.DynamicIsland.Tiling") == "lu.waldrich.Island.Tiling"


def test_island_keeps_upstream_credit():
    for s in ["https://github.com/Alnyz/dynamic-island",
              "https://github.com/Alnyz/dynamic-island/tree/port/plasma5-x11",
              "[Dynamic Island](https://github.com/Alnyz/dynamic-island) by Alnyz",
              "Notchy and the Dynamic Island on Apple's devices: the idea."]:
        assert rename.rewrite_content("README.md", s.encode(), APPS, rename.rules_with_extra(["island"])) is None


def test_island_names_on_screen_and_in_prose():
    rules = rename.rules_with_extra(["island"])
    assert rename.rewrite_content("qml/X.qml", b'title: "Dynamic Island settings"\n', APPS, rules) \
        == b'title: "Island settings"\n'
    assert rename.rewrite_content("data/x.desktop.in", b"Name=Dynamic Island\n", APPS, rules) \
        == b"Name=Island\n"
    assert rename.rewrite_content("README.md", b"Open **Dynamic Island** from the menu.\n", APPS, rules) \
        == b"Open **Waldrich Island** from the menu.\n"


def test_island_shot_is_screenshot():
    assert _island("as those of Vitro Shot") == "as those of Waldrich Screenshot"
    assert _island("waldrich-shot") == "waldrich-shot"
    assert _island("lu.waldrich.Shot") == "lu.waldrich.Shot"
