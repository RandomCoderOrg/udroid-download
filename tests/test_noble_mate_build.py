import json
import runpy
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
VARIANT = ROOT / "suites/noble/mateRaw"


class NobleMateBuildTest(unittest.TestCase):
    def run_build(self, architecture="arm64"):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "plugins").mkdir()
            (work / "core/pv").mkdir(parents=True)
            (work / "core/pv/pv-arm64.deb").write_text("test package")
            for source in VARIANT.iterdir():
                if source.is_file():
                    shutil.copy2(source, work / source.name)
            record = work / "sources.list"
            calls = work / "calls.txt"
            tar_record = work / "tar-args.txt"
            bindir = work / "bin"
            bindir.mkdir()
            fake_tar = bindir / "tar"
            fake_tar.write_text("""#!/usr/bin/env bash
set -Eeuo pipefail
printf '%s\\n' "$*" >> "$TAR_RECORD"
while (($#)); do
    if [[ "$1" == "-czf" ]]; then
        shift
        printf 'mock rootfs archive\\n' | gzip -c > "$1"
        exit 0
    fi
    shift
done
echo "tar output path missing" >&2
exit 2
""")
            fake_tar.chmod(0o755)
            (work / "plugins/envsetup").write_text(r"""
ROOT_DIR="$PWD"
SUDO=""
die() { echo "$*" >&2; exit 1; }
shout() { :; }
lshout() { :; }
run_cmd() { :; }
run_shell_script() {
    test -s "$1" || { echo "missing setup script: $1" >&2; exit 1; }
    printf '%s\n' "$1" >> "$CALLS"
}
do_build() {
    chroot_dir="$1"
    t_arch="$2"
    if [ "$t_arch" = "amd64" ]; then
        MIRROR="http://archive.ubuntu.com/ubuntu/"
    else
        MIRROR="http://ports.ubuntu.com/ubuntu-ports/"
    fi
    mkdir -p "$chroot_dir/etc/apt"
    additional_setup
    cp "$chroot_dir/etc/apt/sources.list" "$RECORD"
}
do_compress() { mkdir -p "$(dirname "$1")"; touch "$1.tar.gz"; }
do_unmount() { :; }
""")
            result = subprocess.run(
                ["bash", str(VARIANT / "mateRaw.sh"), architecture],
                cwd=work, capture_output=True, text=True,
                env={
                    **os.environ,
                    "PATH": f"{bindir}:{os.environ['PATH']}",
                    "RECORD": str(record),
                    "CALLS": str(calls),
                    "TAR_RECORD": str(tar_record),
                },
            )
            sources = record.read_text() if record.exists() else ""
            invoked = calls.read_text().splitlines() if calls.exists() else []
            archives = [p.name for p in work.glob("out/*.tar.gz")]
            tar_args = tar_record.read_text() if tar_record.exists() else ""
            return result, sources, invoked, archives, tar_args

    def test_noble_mate_build_sets_sources_and_packs_arm64(self):
        result, sources, invoked, archives, tar_args = self.run_build()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("noble main restricted universe multiverse", sources)
        self.assertIn("noble-updates", sources)
        self.assertIn("noble-backports", sources)
        self.assertEqual(
            invoked,
            ["mateRaw-setup.sh", "mateRaw-fixes.sh", "mateRaw-cleanup.sh"],
        )
        self.assertEqual(archives, ["noble-mateRaw-arm64.tar.gz"])
        self.assertIn("--hard-dereference", tar_args)
        self.assertIn("--one-file-system", tar_args)
        self.assertIn("--exclude=./dev/*", tar_args)

    def test_noble_mate_build_sets_sources_and_packs_amd64(self):
        result, sources, invoked, archives, tar_args = self.run_build("amd64")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("noble main restricted universe multiverse", sources)
        self.assertEqual(
            invoked,
            ["mateRaw-setup.sh", "mateRaw-fixes.sh", "mateRaw-cleanup.sh"],
        )
        self.assertEqual(archives, ["noble-mateRaw-amd64.tar.gz"])
        self.assertIn("--hard-dereference", tar_args)

    def test_rejects_unsupported_architectures_without_creating_archive(self):
        result, _, _, archives, _ = self.run_build("armhf")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(archives, [])

    def test_amd64_is_opt_in_and_does_not_expand_default_architectures(self):
        generator = runpy.run_path(str(ROOT / "gen_data/gen-suite-matrix.py"))
        self.assertEqual(generator["ARCHITECTURES"], ["arm64", "armhf"])
        self.assertEqual(
            generator["SUPPORTED_ARCHITECTURES"], ["amd64", "arm64", "armhf"]
        )

    def test_matrix_contains_noble_mate_arm64_and_amd64(self):
        matrix = subprocess.check_output(
            [sys.executable, "gen_data/gen-suite-matrix.py"],
            cwd=ROOT, text=True,
        )
        rows = json.loads(matrix)["include"]
        matches = [
            row for row in rows
            if row["suite"] == "noble" and row["variant"] == "mateRaw"
        ]
        self.assertEqual(matches, [
            {"suite": "noble", "variant": "mateRaw", "architecture": "arm64"},
            {"suite": "noble", "variant": "mateRaw", "architecture": "amd64"},
        ])

    def test_setup_creates_xdg_config_before_optional_user_dir_update(self):
        setup = (VARIANT / "mateRaw-setup.sh").read_text()
        config_dir = setup.index("install -d /root/.config")
        user_dirs = setup.index("xdg-user-dirs-update")
        dconf_keyfile = setup.index("cat > /etc/dconf/db/local.d/00-udroid-mate-session")
        self.assertLess(config_dir, user_dirs)
        self.assertLess(user_dirs, dconf_keyfile)
        self.assertIn("XDG_CONFIG_HOME=/root/.config", setup)
        self.assertIn("if ! HOME=/root XDG_CONFIG_HOME=/root/.config xdg-user-dirs-update; then", setup)
        self.assertIn("continuing with the pre-created directories", setup)

    def test_setup_installs_the_full_mate_desktop_and_indicator_stack(self):
        setup = (VARIANT / "mateRaw-setup.sh").read_text()
        self.assertIn("ubuntu-mate-desktop", setup)
        self.assertIn("ubuntu-mate-themes", setup)
        self.assertIn("tigervnc-xorg-extension", setup)
        self.assertIn("mate-indicator-applet", setup)
        self.assertIn("mate-applet-brisk-menu", setup)
        self.assertIn("mate-tweak", setup)
        self.assertIn("mate-control-center", setup)
        self.assertIn("mate-terminal", setup)
        self.assertIn("plank", setup)
        self.assertIn("ubuntu-mate-wallpapers-jammy", setup)
        for package in (
            "ayatana-indicator-application",
            "ayatana-indicator-datetime",
            "ayatana-indicator-messages",
            "ayatana-indicator-notifications",
            "ayatana-indicator-power",
            "ayatana-indicator-printers",
            "ayatana-indicator-session",
            "ayatana-indicator-sound",
            "atril",
            "engrampa",
            "eom",
            "epiphany-browser",
            "gnome-keyring",
            "mate-calc",
            "mate-media",
            "mate-notification-daemon",
            "mate-system-monitor",
            "pluma",
        ):
            self.assertIn(package, setup)
        self.assertIn("ubuntu-mate-default-settings", setup)
        self.assertIn("ubuntu-mate-icon-themes", setup)
        self.assertIn("gvfs-backends", setup)
        self.assertIn("udroid-web-browser.desktop", setup)
        self.assertIn("epiphany %U", setup)
        self.assertIn("gtk-theme='Yaru-MATE-dark'", setup)
        self.assertIn("icon-theme='Yaru-MATE-dark'", setup)
        self.assertIn("default-layout='mutiny'", setup)
        self.assertIn("dock='plank'", setup)
        self.assertIn("Jammy-Jellyfish_WP_4096x2304_Green.png", setup)
        fixes = (VARIANT / "mateRaw-fixes.sh").read_text()
        self.assertIn("Mutiny-dark", fixes)
        self.assertIn("window-type='dash'", setup)
        self.assertIn("label-visible=true", setup)
        for launcher in (
            "caja-browser.dockitem",
            "clock.dockitem",
            "desktop.dockitem",
            "firefox_firefox.dockitem",
            "mate-calc.dockitem",
            "mate-system-monitor.dockitem",
            "mate-terminal.dockitem",
            "matecc.dockitem",
            "trash.dockitem",
        ):
            self.assertIn(launcher, setup)
        self.assertIn("install -d /root/.config/plank/dock1/launchers", setup)
        self.assertIn("Launcher=file:///usr/share/applications/udroid-web-browser.desktop", setup)
        self.assertIn("Launcher=docklet://trash", setup)
        self.assertIn("Exec=mate-control-center", setup)
        self.assertIn("Exec=mate-terminal", setup)
        self.assertIn("udroid-web-browser.desktop", setup)
        self.assertIn("computer-icon-visible=false", setup)
        self.assertNotIn("mate-desktop-environment-core", setup)
        self.assertNotIn("lightdm", setup)
        self.assertNotIn("\n    xorg", setup)

    def test_launcher_checks_x11_and_uses_dbus_session(self):
        fixes = (VARIANT / "mateRaw-fixes.sh").read_text()
        self.assertIn("org.freedesktop.login1.service", fixes)
        self.assertIn('xdpyinfo -display "$DISPLAY"', fixes)
        self.assertIn("dbus-daemon --system --fork", fixes)
        self.assertIn("dbus-run-session -- bash -c", fixes)
        self.assertIn('mate-session "$@" &', fixes)
        self.assertIn("caja --no-default-window --force-desktop", fixes)
        self.assertIn("gsettings get org.mate.panel default-layout", fixes)
        self.assertIn("gsettings set org.mate.session.required-components dock \"plank\"", fixes)
        self.assertIn("dconf write /net/launchpad/plank/docks/dock1/position", fixes)
        self.assertIn("mate-desktop-state.txt", fixes)
        launcher_body = fixes.split(
            "exec dbus-run-session -- bash -c '\n", 1
        )[1].split("\n' udroid-mate-session", 1)[0]
        self.assertNotIn("'", launcher_body)
        self.assertIn("Ubuntu MATE panel layout:", fixes)
        self.assertIn("UDROID_MATE_RUNTIME_DIR", fixes)
        self.assertEqual(fixes.count("XKB_CONFIG_ROOT=/usr/share/X11/xkb"), 2)
        self.assertIn("WINDOW_MANAGER=/usr/bin/marco", fixes)
        self.assertIn('gsettings set org.mate.Marco.general theme "Yaru-dark"', fixes)
        self.assertIn('gsettings set org.mate.background picture-filename "/usr/share/backgrounds/ubuntu-mate-jammy/Jammy-Jellyfish_WP_4096x2304_Green.png"', fixes)
        self.assertIn('marco_theme="$(gsettings get org.mate.Marco.general theme)"', fixes)

    def test_default_mate_session_uses_the_schema_dconf_path_and_marco(self):
        setup = (VARIANT / "mateRaw-setup.sh").read_text()
        self.assertIn("[org/mate/desktop/session]", setup)
        self.assertIn("[org/mate/desktop/session/required-components]", setup)
        self.assertIn("windowmanager='marco'", setup)
        self.assertIn("panel='mate-panel'", setup)
        self.assertIn("filemanager='caja'", setup)
        self.assertIn("default-layout='mutiny'", setup)
        self.assertIn("dock='plank'", setup)
        self.assertIn("[org/mate/Marco/general]", setup)
        self.assertIn("theme='Yaru-dark'", setup)
        self.assertIn("[net/launchpad/plank/docks/dock1]", setup)
        self.assertIn("theme='Mutiny-dark'", setup)
        self.assertIn("picture-filename='/usr/share/backgrounds/ubuntu-mate-jammy/Jammy-Jellyfish_WP_4096x2304_Green.png'", setup)
        self.assertIn("required-components-list=['panel']", setup)
        self.assertNotIn("[org/mate/session]", setup)
        self.assertNotIn("dock=''", setup)

    def test_launcher_runs_mate_after_starting_the_system_bus(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bindir = root / "bin"
            bindir.mkdir()
            state = root / "system-bus-ready"
            started = root / "mate-started"
            runtime = root / "runtime"
            caja_started = root / "caja-started"

            scripts = {
                "xdpyinfo": "#!/bin/sh\nexit 0\n",
                "dbus-uuidgen": "#!/bin/sh\nexit 0\n",
                "dbus-send": (
                    "#!/bin/sh\n"
                    f"[ -f '{state}' ]\n"
                ),
                "dbus-daemon": (
                    "#!/bin/sh\n"
                    f"touch '{state}'\n"
                ),
                "rm": "#!/bin/sh\nexit 0\n",
                "gsettings": (
                    "#!/bin/sh\n"
                    "if [ \"$1\" = get ] && [ \"$2\" = org.mate.panel ] && [ \"$3\" = default-layout ]; then echo \"'mutiny'\"; fi\n"
                    "if [ \"$1\" = get ] && [ \"$2\" = org.mate.session.required-components ] && [ \"$3\" = dock ]; then echo \"'plank'\"; fi\n"
                    "if [ \"$1\" = get ] && [ \"$2\" = com.solus-project.brisk-menu ] && [ \"$3\" = window-type ]; then echo \"'dash'\"; fi\n"
                    "if [ \"$1\" = get ] && [ \"$2\" = org.mate.Marco.general ] && [ \"$3\" = theme ]; then echo \"'Yaru-dark'\"; fi\n"
                    "exit 0\n"
                ),
                "dconf": (
                    "#!/bin/sh\n"
                    "if [ \"$1\" = read ] && [ \"$2\" = /net/launchpad/plank/docks/dock1/position ]; then echo \"'left'\"; fi\n"
                    "exit 0\n"
                ),
                "plank": "#!/bin/sh\nsleep 12\n",
                "pgrep": "#!/bin/sh\nexit 0\n",
                "marco": "#!/bin/sh\nsleep 12\n",
                "caja": (
                    "#!/bin/sh\n"
                    f"printf '%s\\n' \"$*\" > '{caja_started}'\n"
                    "sleep 12\n"
                ),
                "dbus-run-session": "#!/bin/sh\n[ \"$1\" = -- ] && shift\nexec \"$@\"\n",
                "mate-session": (
                    "#!/bin/sh\n"
                    f"printf '%s\\n' \"$DISPLAY|$XDG_CURRENT_DESKTOP|$XDG_SESSION_TYPE\" > '{started}'\n"
                    "sleep 12\n"
                ),
            }
            for name, script in scripts.items():
                path = bindir / name
                path.write_text(script)
                path.chmod(0o755)

            fixes = (VARIANT / "mateRaw-fixes.sh").read_text()
            payload = fixes.split(
                "cat > /usr/local/bin/udroid-mate-x11 <<'EOF_LAUNCHER'\n", 1
            )[1].split("\nEOF_LAUNCHER", 1)[0]
            launch_path = root / "udroid-mate-x11"
            launch_path.write_text(payload)
            launch_path.chmod(0o755)

            result = subprocess.run(
                ["bash", str(launch_path)], capture_output=True, text=True,
                env={
                    **os.environ,
                    "PATH": f"{bindir}:{os.environ['PATH']}",
                    "DISPLAY": ":0",
                    "UDROID_MATE_RUNTIME_DIR": str(runtime),
                },
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(state.exists(), "system D-Bus was not started")
            self.assertEqual(started.read_text().strip(), ":0|MATE|x11")
            self.assertIn("Ubuntu MATE panel layout: 'mutiny'", result.stdout)
            self.assertIn("Required dock component: 'plank'", result.stdout)
            self.assertIn("Plank dock position: 'left'", result.stdout)
            self.assertIn("brisk_menu_type='dash'", (runtime / "mate-desktop-state.txt").read_text())
            self.assertIn("marco_theme='Yaru-dark'", (runtime / "mate-desktop-state.txt").read_text())
            self.assertTrue((runtime / "mate-desktop-state.txt").exists())
            self.assertTrue(caja_started.exists(), "Caja desktop was not launched")
            self.assertEqual(caja_started.read_text().strip(), "--no-default-window --force-desktop")
            self.assertTrue(runtime.is_dir())
            self.assertEqual(runtime.stat().st_mode & 0o777, 0o700)

    def test_shell_scripts_parse(self):
        for path in sorted(VARIANT.glob("*.sh")):
            result = subprocess.run(
                ["bash", "-n", str(path)], capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, f"{path}: {result.stderr}")


if __name__ == "__main__":
    unittest.main()
