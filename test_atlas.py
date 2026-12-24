"""Tests for the rules that decide who installed what. Run with: python3 -m unittest"""
import importlib.util
import sys
import tempfile
import unittest
from datetime import datetime
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
loader = SourceFileLoader("atlas", str(Path(__file__).resolve().parent / "atlas"))
atlas = importlib.util.module_from_spec(importlib.util.spec_from_loader("atlas", loader))
loader.exec_module(atlas)


def at(clock):
    return f"2026-02-12T{clock}-0300"


class InstallerEnd(unittest.TestCase):
    def end(self, *clocks, home="10:00:00"):
        """Result for a log with these times, on a system whose home folder was created at the given time."""
        created = str(int(datetime.fromisoformat(at(home)).timestamp())) if home else ""
        with mock.patch.object(atlas, "run", return_value=created):
            return atlas.installer_end([at(c) for c in clocks])

    def test_empty_log(self):
        self.assertEqual(atlas.installer_end([]), "")

    def test_stops_at_the_first_pause(self):
        self.assertEqual(self.end("10:00:00", "10:04:00", "10:30:00", "10:31:00"), at("10:04:00"))

    def test_five_minutes_is_not_a_pause_yet(self):
        self.assertEqual(self.end("10:00:00", "10:05:00", "10:10:01"), at("10:05:00"))

    def test_without_a_pause_everything_is_from_the_installer(self):
        self.assertEqual(self.end("10:00:00", "10:01:00", "10:02:00"), at("10:02:00"))

    def test_ignores_pauses_before_the_home_folder_exists(self):
        self.assertEqual(self.end("10:00:00", "10:40:00", "10:41:00", "12:00:00", home="10:39:00"), at("10:41:00"))

    def test_home_folder_older_than_the_system_is_ignored(self):
        self.assertEqual(self.end("10:00:00", "10:01:00", "11:00:00", home="08:00:00"), at("10:01:00"))

    def test_home_folder_created_much_later_is_ignored(self):
        self.assertEqual(self.end("10:00:00", "10:01:00", "11:00:00", home="13:00:01"), at("10:01:00"))

    def test_unknown_home_folder_date(self):
        self.assertEqual(self.end("10:00:00", "10:01:00", "11:00:00", home=None), at("10:01:00"))


class InstalledBy(unittest.TestCase):
    END, LATER = at("10:00:00"), at("15:00:00")

    def by(self, cmd="", when=LATER, explicit=True, pkg="vim"):
        return atlas.installed_by(pkg, explicit, when, cmd, self.END)

    def test_dependency_wins_over_everything(self):
        self.assertEqual(self.by("pacman -S vim", explicit=False), "dependency")
        self.assertEqual(self.by(when=self.END, explicit=False), "dependency")

    def test_up_to_the_end_of_the_installer_is_the_system(self):
        self.assertEqual(self.by("pacman -S vim", when=self.END), "system")

    def test_after_the_installer_is_you(self):
        self.assertEqual(self.by("pacman -S vim"), "you")

    def test_not_in_the_log_is_you(self):
        self.assertEqual(self.by(when=""), "you")

    def test_brought_in_by_an_upgrade(self):
        for cmd in ("pacman -Syu", "pacman -Syyu --noconfirm", "pacman -Su", "pacman -S -y -u", "pacman -S --sysupgrade"):
            with self.subTest(cmd):
                self.assertEqual(self.by(cmd), "update")

    def test_asked_for_by_name_during_an_upgrade(self):
        self.assertEqual(self.by("pacman -Syu vim"), "you")

    def test_similar_name_during_an_upgrade_does_not_count(self):
        self.assertEqual(self.by("pacman -Syu vim-runtime"), "update")

    def test_installing_a_file_is_not_an_upgrade(self):
        self.assertEqual(self.by("pacman -U /tmp/vim.pkg.tar.zst"), "you")
        self.assertEqual(self.by("pacman --upgrade --noconfirm -- /tmp/vim.pkg.tar.zst"), "you")


class Repository(unittest.TestCase):
    UNRECORDED = "repositories (which one was not recorded)"

    def test_recorded_by_pacman(self):
        for repo, group in (("extra", "arch"), ("cachyos-extra-v3", "cachyos")):
            with self.subTest(repo):
                info = {"Installed From": repo, "Packager": "Someone <a@cachyos.org>"}
                self.assertEqual(atlas.repository(info, False), (group, f"pacman, {repo} repository"))

    def test_falls_back_to_the_packager(self):
        for packager, expected in (("CachyOS <admin@cachyos.org>", ("cachyos", f"pacman, CachyOS {self.UNRECORDED}")),
                                   ("Dev <dev@ArchLinux.org>", ("arch", f"pacman, Arch {self.UNRECORDED}")),
                                   ("Unknown Packager", ("arch", "pacman (the repository was not recorded)"))):
            with self.subTest(packager):
                self.assertEqual(atlas.repository({"Installed From": "None", "Packager": packager}, False), expected)

    def test_nothing_recorded(self):
        self.assertEqual(atlas.repository({}, False), ("arch", "pacman (the repository was not recorded)"))

    def test_not_in_any_repository(self):
        self.assertEqual(atlas.repository({}, True), ("aur", "AUR, or a local package"))


class NeededBy(unittest.TestCase):
    @staticmethod
    def packages(**required_by):
        """name=[who needs it]. Names in capitals were installed directly, the others are dependencies."""
        return {name: {"by": "you" if name.isupper() else "dependency", "required_by": needs}
                for name, needs in required_by.items()}

    def test_nothing_needs_it(self):
        self.assertEqual(atlas.needed_by("lib", self.packages(lib=[])), [])

    def test_follows_dependencies_and_starts_with_the_closest(self):
        packages = self.packages(lib=["mid", "NEAR"], mid=["FAR"], NEAR=[], FAR=[])
        self.assertEqual(atlas.needed_by("lib", packages), ["NEAR", "FAR"])

    def test_cycles_end_and_do_not_include_the_package_itself(self):
        packages = self.packages(A=["b"], b=["A", "C"], C=["b"])
        self.assertEqual(atlas.needed_by("A", packages), ["C"])

    def test_reached_by_two_paths_appears_once(self):
        packages = self.packages(lib=["x", "y"], x=["APP"], y=["APP"], APP=[])
        self.assertEqual(atlas.needed_by("lib", packages), ["APP"])

    def test_names_that_are_not_installed_are_skipped(self):
        self.assertEqual(atlas.needed_by("lib", self.packages(lib=["ghost", "APP"], APP=[])), ["APP"])


class Locations(unittest.TestCase):
    def check(self, name, files, command="", folder="", commands=1):
        self.assertEqual(atlas.locations(name, files), {"command": command, "commands": commands, "folder": folder})

    def test_command_alone(self):
        self.check("ripgrep", ["/usr/bin/rg", "/usr/share/fish/vendor_completions.d/rg.fish", "/usr/share/man/man1/rg.1.gz"],
                   "/usr/bin/rg")

    def test_command_and_its_own_folder(self):
        self.check("code", ["/usr/bin/code", "/usr/bin/code-url", "/usr/lib/code/a/1.js", "/usr/lib/code/a/2.js",
                            "/usr/share/licenses/code/LICENSE"], "/usr/bin/code", "/usr/lib/code", commands=2)

    def test_folder_in_opt(self):
        self.check("brave-bin", ["/opt/brave-bin/locales/a", "/opt/brave-bin/locales/b", "/opt/brave-bin/brave",
                                 "/usr/bin/brave"], "/usr/bin/brave", "/opt/brave-bin")

    def test_name_ignores_case(self):
        self.check("networkmanager", ["/usr/bin/NetworkManager", "/usr/bin/nmcli", "/usr/lib/NetworkManager/a",
                                      "/usr/lib/libnm.so"], "/usr/bin/NetworkManager", "/usr/lib/NetworkManager", commands=2)

    def test_many_commands_without_a_main_one(self):
        self.check("coreutils", ["/usr/bin/cat", "/usr/bin/ls", "/usr/share/locale/pt_BR/LC_MESSAGES/coreutils.mo"],
                   commands=2)

    def test_library(self):
        self.check("libxcb", ["/usr/include/xcb/xcb.h", "/usr/lib/libxcb.so", "/usr/lib/libxcb.so.1",
                              "/usr/lib/pkgconfig/xcb.pc"], folder="/usr/lib", commands=0)
        self.check("cryptsetup", ["/usr/bin/cryptsetup", "/usr/lib/libcryptsetup.so"], "/usr/bin/cryptsetup", "/usr/lib")

    def test_kernel_shows_its_version(self):
        self.check("linux", ["/usr/lib/modules/7.4.0/kernel/drivers/a.ko", "/usr/lib/modules/7.4.0/kernel/drivers/b.ko"],
                   folder="/usr/lib/modules/7.4.0", commands=0)

    def test_only_settings(self):
        self.check("mirrorlist", ["/etc/pacman.d/mirrorlist"], folder="/etc/pacman.d", commands=0)

    def test_package_without_files(self):
        self.check("base", [], commands=0)


class OutsidePacman(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()

    def file(self, path):
        (self.home / path).parent.mkdir(parents=True, exist_ok=True)
        (self.home / path).touch()

    def link(self, path, target):
        (self.home / path).parent.mkdir(parents=True, exist_ok=True)
        (self.home / path).symlink_to(self.home / target)

    def found(self, owners="", keys=("name", "through", "path")):
        """What is found in the test home folder, when pacman gives this answer about the owners of the files."""
        pacman = mock.Mock()
        pacman.communicate.return_value = (owners, None)
        with mock.patch.multiple(atlas, HOME=self.home, start=mock.Mock(return_value=pacman)), \
                mock.patch.object(atlas.shutil, "which", return_value=None):
            return sorted(tuple(o[k] for k in keys) for o in atlas.outside_pacman() if o["path"][0] == "~")

    BY_HAND = "its own installer, or a file added by hand"

    def test_files_that_belong_to_a_package_are_left_out(self):
        self.link(".local/bin", "real-bin")
        self.file("real-bin/mine")
        self.file("real-bin/packaged")
        self.link("real-bin/broken", "missing")
        self.assertEqual(self.found(f"{self.home}/real-bin/packaged is owned by vim 9.1-1\n"),
                         [("mine", self.BY_HAND, "~/real-bin/mine")])

    def test_uv_with_its_own_installer_is_listed(self):
        self.file(".local/bin/uv")
        self.assertEqual(self.found(), [("uv", self.BY_HAND, "~/.local/bin/uv")])

    def test_links_to_programs_already_found_are_not_listed_again(self):
        self.file("go/bin/dlv")
        self.link(".local/bin/dlv", "go/bin/dlv")
        self.file(".local/share/uv/tools/ruff/bin/ruff")
        self.link(".local/bin/ruff", ".local/share/uv/tools/ruff/bin/ruff")
        self.file(".local/share/uv/python/cpython-3.13.13-linux/bin/python3.13")
        self.link(".local/share/uv/python/cpython-3.13-linux", ".local/share/uv/python/cpython-3.13.13-linux")
        self.link(".local/bin/python3.13", ".local/share/uv/python/cpython-3.13-linux/bin/python3.13")
        self.file(".local/lib/node_modules/npm/bin/npm-cli.js")
        self.link(".local/bin/npm", ".local/lib/node_modules/npm/bin/npm-cli.js")
        self.assertEqual([(name, through) for name, through, _ in self.found()],
                         [("Python 3.13.13", "uv python install"), ("dlv", "go install"), ("npm", "npm install -g"),
                          ("ruff", "uv tool install")])

    def test_command_and_folder(self):
        self.file("go/bin/dlv")
        self.file(".local/lib/node_modules/npm/index.js")
        self.file(".local/bin/loose")
        self.file(".local/share/claude/versions/2.1")
        self.link(".local/bin/claude", ".local/share/claude/versions/2.1")
        self.file("project/atlas")
        self.link(".local/bin/atlas", "project/atlas")
        self.assertEqual(self.found(keys=("name", "command", "folder")),
                         [("atlas", "~/.local/bin/atlas", "~/project"),
                          ("claude", "~/.local/bin/claude", "~/.local/share/claude"),
                          ("dlv", "~/go/bin/dlv", ""), ("loose", "~/.local/bin/loose", ""),
                          ("npm", "", "~/.local/lib/node_modules/npm")])


class Page(unittest.TestCase):
    def test_has_each_marker_once(self):
        page = atlas.PAGE.read_text(encoding="utf-8")
        for marker in ("__ICON__", "__DATA__"):
            self.assertEqual(page.count(marker), 1, marker)


if __name__ == "__main__":
    unittest.main()
