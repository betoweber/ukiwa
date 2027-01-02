"""Installs Ukiwa Study and Ukiwa, for this user only.

python3 install.py                   install or update
python3 install.py --study           only Ukiwa Study
python3 install.py --no-translation  the overlay without automatic translation (270 MB less)
python3 install.py --remove          take the launchers and programs away; your study data stays

The overlay comes from dist/ if you built it (overlay/build.sh), otherwise from the project's latest release.
The ready-made packages (packaging/) run this file too, with a Python of their own in python/.
"""
import ast
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import venv
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import models  # noqa: E402  (standard library only)
from yomibento import config, startup  # noqa: E402  (this too)

DATA = config.DATA
VENV = DATA / "venv"
BIN = VENV / ("Scripts" if os.name == "nt" else "bin")
PYTHON = BIN / ("python.exe" if os.name == "nt" else "python")
WINDOWED = BIN / "pythonw.exe" if os.name == "nt" else PYTHON
VERSION = "3.6.2+20261228215504"
DICTIONARY = "https://github.com/scriptin/jmdict-simplified/releases/download/" + urllib.parse.quote(VERSION) + "/"

COMMAND = Path.home() / ".local/bin/yomibento-study"
OVERLAY_LINK = Path.home() / ".local/bin/yomibento"
OVERLAY = config.OVERLAY
MAC_APP = Path.home() / "Applications/Ukiwa.app"
BEFORE = "Yomibento"  # the name until 0.3.0. The files, folders and keys nobody reads still have it
MAC_APP_BEFORE = MAC_APP.with_name(f"{BEFORE}.app")
# The name of the release's file, and what is in it.
PACKED, OVERLAY_PARTS = {
    "win32": ("yomibento-windows-x86_64.zip", ["yomibento.exe", "yomibento_ct2.dll"]),
    "darwin": ("yomibento-macos-arm64.tar.gz", ["Ukiwa.app"]),
}.get(sys.platform, ("yomibento-linux-x86_64.tar.gz", ["yomibento", "libyomibento_ct2.so"]))
RELEASE = "https://github.com/betoweber/yomibento/releases/latest/download/" + PACKED
APPS = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications"
# Its name was icon.svg until 0.3.0. That one came out wrong in KDE, which may still have it in memory.
ICON = HERE / "yomibento/web/ukiwa.svg"
ENTRIES = ["yomibento-study", "yomibento", "yomibento-read", "yomibento-toggle", "yomibento-mark"]
KEY, KEY_BEFORE = "Shift+F8", "Ctrl+Alt+J"  # the second until 0.3.0: whoever has it keeps it, and the overlay offers the new one once
SHORTCUTS = [("toggle", "Ukiwa: capture text or close", KEY), ("mark", "Ukiwa: pick on screen", "Shift+F9")]
BUNDLED = (HERE / "python").is_dir()
BUNDLE = "io.github.betoweber.yomibento"


def right_python():
    """The one there was made by this kind of installer, and what it stands on is still there."""
    try:
        text = (VENV / "pyvenv.cfg").read_text("utf-8")
    except OSError:
        return False
    settings = dict(re.findall(r"^(\S+) = (.*)$", text, re.M))
    home = Path(settings.get("home", ""))
    if BUNDLED:
        return PYTHON.exists() and home == Path(sys._base_executable).parent
    return PYTHON.exists() and settings.get("include-system-site-packages") == "false"


def packages():
    if not right_python():
        print("Preparing Python...", flush=True)
        # A package's Python already has what requirements.txt asks for.
        venv.create(VENV, clear=VENV.exists(), symlinks=os.name != "nt", with_pip=not BUNDLED, system_site_packages=BUNDLED)
    if not BUNDLED:
        subprocess.run([PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(HERE / "requirements.txt")], check=True)
    # So that `python -m yomibento` works from any folder: the overlay has Study say words that way.
    places = subprocess.run([PYTHON, "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], check=True, capture_output=True, text=True).stdout.strip()
    (Path(places) / "yomibento.pth").write_text(f"{HERE}\n", "utf-8")


def data():
    """Runs with the installed Python."""
    from yomibento import dictionary
    if config.DICTIONARY.exists() and dictionary.is_current():
        return
    made = []
    for name, archive in (("jmdict", "jmdict-examples-eng"), ("kanjidic", "kanjidic2-en")):
        packed, plain = DATA / f"dict/{name}.tgz", DATA / f"dict/{name}.json"
        if not plain.exists():
            models.fetch(f"{DICTIONARY}{archive}-{urllib.parse.quote(VERSION)}.json.tgz", packed)
            with tarfile.open(packed) as tar:
                half = plain.with_name(plain.name + ".part")
                half.write_bytes(tar.extractfile(next(m for m in tar if m.isfile())).read())
                half.replace(plain)
            packed.unlink()
        made.append(plain)
    print("Building the dictionary...", flush=True)
    half = DATA / "dictionary.part"
    dictionary.build(*made, half)
    half.replace(config.DICTIONARY)
    for plain in made:
        plain.unlink()


# Only what we made is replaced or deleted.

def our_entry(path):
    try:
        text = path.read_text("utf-8")
    except (OSError, ValueError):
        return False
    return "X-Yomibento=1" in text or f"Exec={COMMAND} " in text


def our_command():
    try:
        return "-m yomibento " in COMMAND.read_text("utf-8")
    except (OSError, ValueError):
        return False


def our_link():
    return OVERLAY_LINK.is_symlink() and Path(os.readlink(OVERLAY_LINK)) == OVERLAY


def our_app(app):
    try:
        return BUNDLE in (app / "Contents/Info.plist").read_text("utf-8")
    except (OSError, ValueError):
        return False


def windows_menu():
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"


def mac_app(name):
    return Path.home() / f"Applications/{name}.app"


def remove_launchers():
    if sys.platform == "win32":
        for name in ("Ukiwa", "Ukiwa Study", BEFORE, f"{BEFORE} Study"):
            (windows_menu() / f"{name}.lnk").unlink(missing_ok=True)
    elif sys.platform == "darwin":
        for name in ("Ukiwa Study", f"{BEFORE} Study"):
            if our_app(mac_app(name)):
                shutil.rmtree(mac_app(name))
    else:
        for name in ENTRIES:
            if our_entry(APPS / f"{name}.desktop"):
                (APPS / f"{name}.desktop").unlink()
        if our_command():
            COMMAND.unlink()
        if our_link():
            OVERLAY_LINK.unlink()


def stop_starting():
    """What the settings had start with the computer."""
    startup.set_study(False)
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as run:
            try:
                winreg.DeleteValue(run, BEFORE)
            except FileNotFoundError:
                pass
    elif sys.platform == "darwin":
        (Path.home() / f"Library/LaunchAgents/{BUNDLE}.plist").unlink(missing_ok=True)
    else:
        entry = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart/yomibento.desktop"
        if our_entry(entry):
            entry.unlink()


def first_key():
    """Which shortcut a new overlay listens for, where it does so itself. One that was already here keeps the old one."""
    file = DATA / "overlay.json"
    try:
        kept = json.loads(file.read_text("utf-8"))
    except (OSError, ValueError):
        kept = {}
    if "read_key" not in kept:
        here = OVERLAY.is_file() or (DATA / "models/ocr").is_dir()
        file.write_text(json.dumps(kept | {"read_key": KEY_BEFORE if here else KEY}), "utf-8")


def plasma_key(verb, key):
    """Plasma takes the shortcut from the menu entry until another one is chosen: an entry that is ours keeps its own."""
    entry = APPS / f"yomibento-{verb}.desktop"
    found = re.search(r"^X-KDE-Shortcuts=(.+)$", entry.read_text("utf-8"), re.M) if our_entry(entry) else None
    return found[1] if found else key


def gnome_key(keys):
    """`Ctrl+Alt+J` as GNOME writes it: `<Ctrl><Alt>j`, like gtk_key in overlay/keys.blood."""
    *held, key = keys.split("+")
    key = {"PageUp": "Page_Up", "PageDown": "Page_Down"}.get(key, key)
    return "".join(f"<{'Super' if name == 'Meta' else name}>" for name in held) + (key.lower() if len(key) == 1 else key)


def gnome_shortcuts(wanted):
    """GNOME keeps shortcuts in a list of its own. A key you changed there stays."""
    keys = "org.gnome.settings-daemon.plugins.media-keys"
    folder = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/yomibento-"

    def setting(*words):
        return subprocess.run(["gsettings", *words], capture_output=True, text=True, check=True, timeout=20).stdout.strip()
    try:
        there = ast.literal_eval(setting("get", keys, "custom-keybindings").removeprefix("@as "))
        for verb, title, key in SHORTCUTS:
            path = f"{folder}{verb}/"
            one = f"{keys}.custom-keybinding:{path}"
            if wanted:
                setting("set", one, "name", repr(title))
                setting("set", one, "command", repr(f'"{OVERLAY}" {verb}'))
                if path not in there:
                    setting("set", one, "binding", repr(gnome_key(key)))
            elif path in there:
                setting("reset-recursively", one)
        rest = [path for path in there if not path.startswith(folder)]
        now = there + [f"{folder}{verb}/" for verb, _, _ in SHORTCUTS if f"{folder}{verb}/" not in there] if wanted else rest
        if now != there:
            setting("set", keys, "custom-keybindings", str(now))
        return True
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError):
        return False


def download_overlay(folder):
    packed, digest = folder / PACKED, folder / "overlay.sha256"
    models.fetch(RELEASE + ".sha256", digest)
    models.fetch(RELEASE, packed, digest.read_text().split()[0])
    if packed.suffix == ".zip":
        with zipfile.ZipFile(packed) as z:
            z.extractall(folder)
    else:
        with tarfile.open(packed) as tar:
            tar.extractall(folder, filter="data")


def quit_overlay():
    for program in {OVERLAY, MAC_APP_BEFORE / "Contents/MacOS" / OVERLAY.name}:
        if program.is_file():
            subprocess.run([program, "quit"], check=False, timeout=30)
            time.sleep(1)


def remove_app_before():
    """The app's first name on macOS: the app itself, or the link that `install_program` leaves."""
    if MAC_APP_BEFORE.is_symlink():
        MAC_APP_BEFORE.unlink()
    elif our_app(MAC_APP_BEFORE):
        shutil.rmtree(MAC_APP_BEFORE)


def install_program(source):
    if sys.platform != "linux":  # these two do not replace a program that runs
        quit_overlay()
    if sys.platform == "darwin":
        if MAC_APP.exists() and not our_app(MAC_APP):
            raise OSError(f"{MAC_APP} is not ours; it was left alone")
        half = MAC_APP.with_name("Ukiwa.part")
        shutil.rmtree(half, ignore_errors=True)
        shutil.copytree(source / MAC_APP.name, half, symlinks=True)
        if MAC_APP.exists():
            shutil.rmtree(MAC_APP)
        half.rename(MAC_APP)
        remove_app_before()
        if not os.path.lexists(MAC_APP_BEFORE):
            # A Study older than 0.3.0 that updates itself opens the overlay there when it is done. Finder does not show it.
            MAC_APP_BEFORE.symlink_to(MAC_APP.name)
            os.chflags(MAC_APP_BEFORE, stat.UF_HIDDEN, follow_symlinks=False)
        return
    OVERLAY.parent.mkdir(parents=True, exist_ok=True)
    for name in OVERLAY_PARTS:
        part = OVERLAY.with_name(name + ".part")
        shutil.copyfile(source / name, part)
        part.chmod(0o755)
        part.replace(OVERLAY.with_name(name))  # on Linux a running overlay keeps the old one
    if sys.platform == "win32":
        models.visual_c(OVERLAY.parent)


def install_overlay(translation):
    """The program, then the models it reads with."""
    with tempfile.TemporaryDirectory() as temporary:
        source = HERE / "dist"
        if not (source / OVERLAY_PARTS[0]).exists():
            source = Path(temporary)
            download_overlay(source)
        install_program(source)
    models.reading(DATA)
    if translation:
        models.libraries(models.LIBRARY[sys.platform], DATA / "lib")
        models.translation(DATA, str(OVERLAY))


def launchers():
    shortcuts = [(verb, title, plasma_key(verb, key)) for verb, title, key in SHORTCUTS]
    remove_launchers()
    if sys.platform == "win32":
        script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:N_LINK);$s.TargetPath=$env:N_PROGRAM;"
                  "$s.Arguments=$env:N_ARGUMENTS;$s.WorkingDirectory=$env:N_HERE;$s.IconLocation=$env:N_ICON;$s.Save()")
        links = [("Ukiwa Study", WINDOWED, "-m yomibento study")] + [("Ukiwa", OVERLAY, "")] * OVERLAY.is_file()
        for name, program, arguments in links:
            subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, env=os.environ | {
                "N_LINK": str(windows_menu() / f"{name}.lnk"), "N_PROGRAM": str(program), "N_ARGUMENTS": arguments, "N_HERE": str(HERE),
                "N_ICON": str(HERE / "overlay/native/icon.ico")})
        return "Open " + " or ".join(f"\"{name}\"" for name, _, _ in links) + " from the Start menu."
    starter = f'#!/bin/sh\ncd "{HERE}" && exec "{PYTHON}" -m yomibento "$@"\n'
    if sys.platform == "darwin":
        app = mac_app("Ukiwa Study") / "Contents"
        for folder in ("MacOS", "Resources"):
            (app / folder).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / "overlay/native/icon.icns", app / "Resources/icon.icns")
        (app / "Info.plist").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>CFBundleName</key><string>Ukiwa Study</string>'
            f"<key>CFBundleIdentifier</key><string>{BUNDLE}-study</string>"
            "<key>CFBundleExecutable</key><string>yomibento-study</string><key>CFBundleIconFile</key><string>icon</string><key>CFBundlePackageType</key><string>APPL</string></dict></plist>\n", "utf-8")
        run = app / "MacOS/yomibento-study"
        run.write_text(starter, "utf-8")
        run.chmod(0o755)
        return ("Open \"Ukiwa Study\" or \"Ukiwa\" in the Applications folder of your home. The overlay asks once to record "
                "the screen: allow it, then open the overlay again." if OVERLAY.is_file() else "Open \"Ukiwa Study\" in the Applications folder of your home.")
    for folder in (COMMAND.parent, APPS):
        folder.mkdir(parents=True, exist_ok=True)
    command = COMMAND
    if os.path.lexists(COMMAND):  # someone else's
        command = VENV / "yomibento-study"
    command.write_text(starter, "utf-8")
    command.chmod(0o755)
    entries = [("yomibento-study", "Ukiwa Study", f'"{command}" study', "Comment=Your Japanese words and practice\nCategories=Education;\n")]
    message = "Open \"Ukiwa Study\" from the application menu."
    if OVERLAY.is_file():
        if not os.path.lexists(OVERLAY_LINK):
            OVERLAY_LINK.symlink_to(OVERLAY)
        # KWin gives pictures of the screen only to a program whose entry asks for it. It may look at any of the three.
        pictures = "StartupNotify=false\nX-KDE-DBUS-Restricted-Interfaces=org.kde.KWin.ScreenShot2\n"
        entries.append(("yomibento", "Ukiwa", f'"{OVERLAY}"',
                        f"Comment=Read the Japanese on your screen\nCategories=Education;\n{pictures}Actions=settings;\n\n"
                        f'[Desktop Action settings]\nName=Settings\nExec="{OVERLAY}" settings\n'))
        if config.plasma():
            entries += [(f"yomibento-{verb}", title, f'"{OVERLAY}" {verb}', f"NoDisplay=true\nX-KDE-Shortcuts={keys}\n{pictures}")
                        for verb, title, keys in shortcuts]
        message = "Open \"Ukiwa Study\" or \"Ukiwa\" from the application menu."
        if (config.gnome() and not gnome_shortcuts(True)) or (os.environ.get("WAYLAND_DISPLAY") and not config.gnome() and not config.plasma()):
            message += "\nGive two keys to these commands in your desktop's keyboard settings: \"yomibento read\" and \"yomibento toggle\"."
    for name, title, run, more in entries:
        entry = APPS / f"{name}.desktop"
        if os.path.lexists(entry):  # still there after remove_launchers: not ours
            print("Left alone, it is not ours:", entry)
            continue
        entry.write_text(f"[Desktop Entry]\nType=Application\nName={title}\nExec={run}\nIcon={ICON}\n"
                         f"X-Yomibento=1\n{more}", "utf-8")
    refresh_menu()
    return message


def refresh_menu():
    if config.plasma() and shutil.which("kbuildsycoca6"):
        subprocess.run(["kbuildsycoca6"], capture_output=True, check=False)


def remove(downloads=True):
    remove_launchers()
    quit_overlay()
    if sys.platform == "darwin":
        remove_app_before()
        if our_app(MAC_APP):
            shutil.rmtree(MAC_APP)
    if sys.platform not in ("win32", "darwin"):
        if shutil.which("gsettings"):
            gnome_shortcuts(False)
        refresh_menu()
    if (VENV / "pyvenv.cfg").exists():
        shutil.rmtree(VENV)
    # Programs and downloads, by name: everything else in the folder is yours.
    for name in OVERLAY_PARTS:
        (DATA / "bin" / name).unlink(missing_ok=True)
    if not downloads:
        return print("Removed. The downloads, your words and your settings are still in", DATA)
    stop_starting()
    for folder in ("models/sugoi", "models/ocr", "models/tts"):
        shutil.rmtree(DATA / folder, ignore_errors=True)
    libraries = [*models.RUNTIME[sys.platform][2].values(), *models.LIBRARY[sys.platform][2].values()] if sys.platform in models.RUNTIME else []
    programs = [*OVERLAY_PARTS, *(models.VISUAL_C[2] if sys.platform == "win32" else [])]
    for name in ("models/ipadic.bin", "dictionary.sqlite", "dictionary.part", "dict/jmdict.json", "dict/kanjidic.json",
                 *(f"lib/{name}" for name in libraries), *(f"bin/{name}" for name in programs)):
        (DATA / name).unlink(missing_ok=True)
    for folder in ("models", "lib", "bin", "dict"):
        try:
            (DATA / folder).rmdir()
        except OSError:
            pass
    if BUNDLED and HERE == DATA / "app":  # where the AppImage puts itself
        shutil.rmtree(HERE)
    print(f"Removed. Your words and settings are still in {DATA}")


def main():
    args = sys.argv[1:]
    if sys.version_info < (3, 11):
        sys.exit("Ukiwa Study needs Python 3.11 or newer.")
    if args == ["--data"]:
        return data()
    if args == ["--remove"]:
        return remove()
    if args == ["--remove", "--keep-downloads"]:  # Homebrew does this before each update
        return remove(downloads=False)
    if set(args) - {"--study", "--no-translation"}:
        sys.exit(__doc__)
    DATA.mkdir(parents=True, exist_ok=True)
    packages()
    subprocess.run([PYTHON, __file__, "--data"], check=True)
    complete = True
    if models.supported():
        try:
            models.speech(DATA)
        except OSError as error:
            complete = False
            print("Pronunciation voice not installed:", error)
    if "--study" not in args:
        if models.supported():
            first_key()
            try:
                install_overlay("--no-translation" not in args)
            except (OSError, KeyError, tarfile.TarError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
                complete = False
                print("Ukiwa is not complete:", error, "\nUkiwa Study is ready. Run this again later for the overlay.")
        else:
            print("Ukiwa is made for 64-bit Linux and Windows on Intel or AMD, and for Macs with Apple silicon. Installing only Ukiwa Study.")
    startup.renew()
    print("Ready.", launchers())
    if not complete:
        sys.exit(1)


if __name__ == "__main__":
    main()
