#!/usr/bin/env python3
"""Local Spotify Theme Studio for Spicetify themes."""

from __future__ import annotations

import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

WINDOWS = os.name == "nt"
HOME = Path.home()
BASE = Path(__file__).resolve().parent
WEB = BASE / "web"


def spicetify_dir() -> Path:
    custom = os.environ.get("SPICETIFY_CONFIG")
    if custom:
        return Path(custom)
    if WINDOWS:
        return Path(os.environ.get("APPDATA") or HOME / "AppData/Roaming") / "spicetify"
    return Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "spicetify"


SPICETIFY_DIR = spicetify_dir()
THEMES_DIR = SPICETIFY_DIR / "Themes"
CONFIG = SPICETIFY_DIR / "config-xpui.ini"
# Menu launchers often miss ~/.spicetify in PATH, so fall back to the default install path.
SPICETIFY = shutil.which("spicetify") or str(HOME / ".spicetify/spicetify")
DEFAULT_SPOTIFY_DIR = HOME / ".local/share/spotify-launcher/install/usr/share/spotify"
WRAPPER = HOME / ".local/bin/spotify-spicetify"
STAMP = SPICETIFY_DIR / ".patched-version"
EXTENSIONS_DIR = SPICETIFY_DIR / "Extensions"
ANIMATED_EXTENSION = "appleAnimatedCovers.js"
ANIMATED_SERVICE = "spotify-animated-covers.service"
ANIMATED_HELPER = HOME / ".local/share/spotify-animated-covers/server.py"
THEMES_LABEL = "~/.config/spicetify/Themes"

if WINDOWS:
    LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA") or HOME / "AppData/Local")
    # A terminal opened before Spicetify was installed has no PATH entry for it.
    SPICETIFY = shutil.which("spicetify.exe") or str(LOCAL_APPDATA / "spicetify/spicetify.exe")
    DEFAULT_SPOTIFY_DIR = Path(os.environ.get("APPDATA") or HOME / "AppData/Roaming") / "Spotify"
    ANIMATED_HELPER = BASE / "animated-covers/server.py"
    # install.ps1 creates the shortcut; enabling the helper copies it to the Startup folder.
    ANIMATED_SHORTCUT = BASE / "animated-covers/Spotify Animated Covers.lnk"
    ANIMATED_HEALTH = "http://127.0.0.1:8792/health"
    THEMES_LABEL = r"%APPDATA%\spicetify\Themes"
    STORE_MESSAGE = (
        "Spotify is installed from the Microsoft Store, which Spicetify does not fully support. "
        "Uninstall it and install Spotify from spotify.com/download/windows."
    )
    # The registry can map .js to text/plain.
    mimetypes.add_type("text/javascript", ".js")

# Without these flags each console program would flash a window.
DETACHED: dict = (
    {
        "creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        "stdin": subprocess.DEVNULL,
    }
    if WINDOWS
    else {"start_new_session": True}
)
HIDDEN: dict = (
    {"creationflags": subprocess.CREATE_NO_WINDOW, "stdin": subprocess.DEVNULL} if WINDOWS else {}
)

HOST = "127.0.0.1"
PORT = 8791
URL = f"http://{HOST}:{PORT}/"
# Ignores proxy settings, which must not apply to the loopback address.
LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
TOKEN = secrets.token_urlsafe(24)
APPLY_LOCK = threading.Lock()
STATIC_FILES = {"index.html", "style.css", "app.js", "favicon.svg", "favicon.ico"}


def title_case(value: str) -> str:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    value = re.sub(r"([A-Za-z])(\d)", r"\1 \2", value)
    value = re.sub(r"[-_]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    words = []
    for word in value.split(" "):
        if re.fullmatch(r"[A-Z0-9]{2,4}", word):
            words.append(word)
        else:
            words.append(word[:1].upper() + word[1:])
    return " ".join(words)


def parse_color_ini(path: Path) -> dict[str, dict[str, str]]:
    schemes: dict[str, dict[str, str]] = {}
    current: str | None = None
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return schemes
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith(";") or line.startswith("#"):
            continue
        section = re.match(r"^\[(.+?)\]$", line)
        if section:
            current = section.group(1).strip()
            schemes[current] = {}
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        # Themes such as Dribbblish annotate values with inline "; Name" comments.
        value = re.split(r"\s*;|\s+#", value.strip(), maxsplit=1)[0]
        if re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
            schemes[current][key.strip()] = "#" + value.lstrip("#")
    return schemes


def normalize_hex(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid color value.")
    value = value.strip()
    if not value.startswith("#"):
        value = "#" + value
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Invalid color value.")
    return value.lower()


def write_custom_color_ini(theme_dir: Path, colors: dict[str, str]) -> None:
    lines = ["[Custom]"]
    for key, value in colors.items():
        lines.append(f"{key} = {value.lstrip('#')}")
    (theme_dir / "color.ini").write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_config() -> dict[str, str]:
    values: dict[str, str] = {}
    if not CONFIG.exists():
        return values
    for raw in CONFIG.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" in raw:
            key, value = raw.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def read_current() -> tuple[str, str]:
    config = read_config()
    return config.get("current_theme", ""), config.get("color_scheme", "")


def spotify_running() -> bool:
    if WINDOWS:
        result = run_command(["tasklist", "/FI", "IMAGENAME eq Spotify.exe", "/FO", "CSV", "/NH"], timeout=10)
        return '"spotify.exe"' in result.stdout.lower()
    return subprocess.run(
        ["pgrep", "-x", "spotify"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    ).returncode == 0


def windows_spotify_exe() -> Path:
    configured = read_config().get("spotify_path")
    if configured and "SpotifyAB.SpotifyMusic" not in configured:
        binary = Path(os.path.expandvars(configured)) / "Spotify.exe"
        if binary.is_file():
            return binary
    return DEFAULT_SPOTIFY_DIR / "Spotify.exe"


def only_store_spotify() -> bool:
    return not windows_spotify_exe().is_file() and any(
        (LOCAL_APPDATA / "Packages").glob("SpotifyAB.SpotifyMusic_*")
    )


def windows_spotify_version() -> str:
    # Spotify.exe has no --version on Windows, it would open the client.
    configured = read_config().get("prefs_path")
    prefs = Path(configured) if configured else DEFAULT_SPOTIFY_DIR / "prefs"
    try:
        text = prefs.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    match = re.search(r'^app\.last-launched-version="([^"]+)"', text, re.M)
    return match.group(1) if match else ""


def spotify_version() -> str:
    if WINDOWS:
        return windows_spotify_version()
    configured = read_config().get("spotify_path")
    binary = (Path(configured) if configured else DEFAULT_SPOTIFY_DIR) / "spotify"
    if not binary.exists():
        return ""
    try:
        result = subprocess.run(
            [str(binary), "--version"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        parts = result.stdout.split()
        return parts[2].rstrip(",") if len(parts) >= 3 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def run_command(command: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        **HIDDEN,
    )


def stop_spotify() -> bool:
    if not spotify_running():
        return False
    if WINDOWS:
        # A plain taskkill only closes the window, which can leave Spotify in the tray.
        run_command(["taskkill", "/IM", "Spotify.exe"], timeout=10)
        deadline = time.time() + 3
        while time.time() < deadline and spotify_running():
            time.sleep(0.25)
        for _ in range(8):
            if not spotify_running():
                return True
            run_command(["taskkill", "/F", "/IM", "Spotify.exe"], timeout=10)
            time.sleep(0.25)
        raise RuntimeError("Spotify could not be closed. Close it yourself and try again.")
    run_command(["pkill", "-TERM", "-x", "spotify"], timeout=10)
    deadline = time.time() + 6
    while time.time() < deadline:
        if not spotify_running():
            return True
        time.sleep(0.25)
    run_command(["pkill", "-KILL", "-x", "spotify"], timeout=10)
    time.sleep(0.5)
    return True


def spotify_command() -> list[str]:
    if WINDOWS:
        binary = windows_spotify_exe()
        return [str(binary)] if binary.is_file() else []
    if WRAPPER.is_file():
        return [str(WRAPPER)]
    for name in ("spotify-launcher", "spotify"):
        found = shutil.which(name)
        if found:
            return [found]
    return []


def launch_spotify() -> None:
    command = spotify_command()
    if not command:
        print("[spotify] No Spotify command found; start Spotify yourself", flush=True)
        return
    subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **DETACHED,
    )


def require_spicetify() -> None:
    if not Path(SPICETIFY).is_file():
        raise ValueError("Spicetify was not found. Install it from spicetify.app first.")
    if WINDOWS and only_store_spotify():
        raise ValueError(STORE_MESSAGE)


def apply_command() -> list[str]:
    # On Windows the Studio starts Spotify itself, so Spicetify must not start a second one.
    return [str(SPICETIFY), "apply"] + (["--no-restart"] if WINDOWS else [])


def remove_tree(path: Path) -> None:
    if not WINDOWS:
        shutil.rmtree(path)
        return

    def retry_writable(function, name, _error) -> None:
        os.chmod(name, stat.S_IWRITE)
        function(name)

    # Cloned themes contain read-only .git files, which Windows refuses to delete.
    shutil.rmtree(path, onexc=retry_writable)


def build_theme_payload() -> dict:
    themes: list[dict] = []
    if THEMES_DIR.exists():
        for directory in sorted(THEMES_DIR.iterdir(), key=lambda item: item.name.lower()):
            if not directory.is_dir() or directory.name == "marketplace" or directory.name.startswith("."):
                continue
            color_file = directory / "color.ini"
            if not color_file.exists():
                continue
            schemes = parse_color_ini(color_file)
            if not schemes:
                continue
            scheme_list = [{"name": name, "colors": colors} for name, colors in schemes.items()]
            themes.append({"name": directory.name, "schemes": scheme_list})
    theme, scheme = read_current()
    return {
        "themes": themes,
        "themesFolder": THEMES_LABEL,
        "current": {"theme": theme, "scheme": scheme},
        "running": spotify_running(),
        "version": spotify_version(),
    }


def apply_theme(theme: str, scheme: str, custom_colors: object = None) -> dict:
    theme_dir = THEMES_DIR / theme
    if (
        not theme
        or theme == "marketplace"
        or "/" in theme
        or "\\" in theme
        or (WINDOWS and ":" in theme)
        or not theme_dir.is_dir()
    ):
        raise ValueError("Unknown theme.")
    schemes = parse_color_ini(theme_dir / "color.ini")
    if scheme not in schemes:
        raise ValueError("Unknown color scheme for this theme.")
    require_spicetify()

    target_theme = theme
    target_scheme = scheme
    customised = False

    if custom_colors is not None:
        if not isinstance(custom_colors, dict):
            raise ValueError("Invalid custom colors.")
        base_colors = schemes[scheme]
        merged = dict(base_colors)
        for key, value in custom_colors.items():
            if key not in merged:
                continue
            merged[key] = normalize_hex(value)
        customised = any(
            merged[key].lower() != base_colors[key].lower() for key in base_colors
        )
        if customised:
            if theme.endswith(" Custom"):
                target_theme = theme
                target_scheme = "Custom"
                write_custom_color_ini(theme_dir, merged)
            else:
                target_theme = f"{theme} Custom"
                target_scheme = "Custom"
                target_dir = THEMES_DIR / target_theme
                if target_dir.exists():
                    remove_tree(target_dir)
                shutil.copytree(theme_dir, target_dir)
                write_custom_color_ini(target_dir, merged)

    with APPLY_LOCK:
        print(
            f"[theme] Applying {title_case(target_theme)} / {title_case(target_scheme)}"
            + (" (custom colors)" if customised else ""),
            flush=True,
        )
        was_running = stop_spotify()
        print(f"[spotify] {'Stopped' if was_running else 'Was not running'}", flush=True)
        error = None
        try:
            for command in (
                [str(SPICETIFY), "config", "current_theme", target_theme],
                [str(SPICETIFY), "config", "color_scheme", target_scheme],
                apply_command(),
            ):
                result = run_command(command)
                if result.returncode != 0:
                    raise RuntimeError((result.stderr or result.stdout or "Spicetify failed.").strip())
            version = spotify_version()
            if version and not WINDOWS:
                STAMP.write_text(version + "\n")
            print(
                f"[theme] Applied {title_case(target_theme)} / {title_case(target_scheme)}",
                flush=True,
            )
        except Exception as exc:  # noqa: BLE001 - surface the error to the UI
            error = str(exc)
            print(f"[theme] Failed: {error}", flush=True)
            raise
        finally:
            print("[spotify] Launching", flush=True)
            launch_spotify()
        return {
            "ok": True,
            "was_running": was_running,
            "theme": target_theme,
            "scheme": target_scheme,
            "custom": customised,
            "error": error,
        }


def enabled_extensions() -> list[str]:
    value = read_config().get("extensions", "")
    return [item.strip() for item in value.split("|") if item.strip()]


def systemctl(*args: str) -> subprocess.CompletedProcess[str]:
    return run_command(["systemctl", "--user", *args], timeout=30)


def startup_shortcut() -> Path:
    # Asks Windows for the folder, since it can be redirected away from %APPDATA%.
    import ctypes

    buffer = ctypes.create_unicode_buffer(260)
    csidl_startup = 7
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl_startup, None, 0, buffer) != 0:
        raise RuntimeError("Windows did not return the Startup folder.")
    return Path(buffer.value) / ANIMATED_SHORTCUT.name


def helper_pid() -> int:
    """Process id of the running covers helper, or 0."""
    try:
        with LOCAL_OPENER.open(ANIMATED_HEALTH, timeout=1) as response:
            if response.headers.get("Server", "").startswith("AnimatedCovers/"):
                return int(json.loads(response.read())["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return 0


def find_ffmpeg() -> str | None:
    links = LOCAL_APPDATA / "Microsoft/WinGet/Links/ffmpeg.exe"
    return shutil.which("ffmpeg") or (str(links) if links.is_file() else None)


def set_windows_helper(enabled: bool) -> None:
    shortcut = startup_shortcut()
    if not enabled:
        shortcut.unlink(missing_ok=True)
        pid = helper_pid()
        if pid:
            run_command(["taskkill", "/F", "/T", "/PID", str(pid)], timeout=10)
        return
    shortcut.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ANIMATED_SHORTCUT, shortcut)
    if helper_pid():
        return
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen(
        [str(pythonw), "-X", "utf8", str(ANIMATED_HELPER)],
        cwd=ANIMATED_HELPER.parent,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **DETACHED,
    )
    deadline = time.time() + 10
    while time.time() < deadline:
        if helper_pid():
            return
        time.sleep(0.25)
    raise RuntimeError("The animated covers helper did not start. See helper.log in its folder.")


def windows_features_payload() -> dict:
    available = (
        (EXTENSIONS_DIR / ANIMATED_EXTENSION).is_file()
        and ANIMATED_HELPER.is_file()
        and ANIMATED_SHORTCUT.is_file()
        and find_ffmpeg() is not None
    )
    return {
        "animatedCovers": {
            "available": available,
            "enabled": ANIMATED_EXTENSION in enabled_extensions() and startup_shortcut().is_file(),
            "running": helper_pid() != 0,
        }
    }


def features_payload() -> dict:
    if WINDOWS:
        return windows_features_payload()
    has_systemd = shutil.which("systemctl") is not None
    available = (
        has_systemd
        and (EXTENSIONS_DIR / ANIMATED_EXTENSION).is_file()
        and ANIMATED_HELPER.is_file()
        and shutil.which("ffmpeg") is not None
    )
    extension_on = ANIMATED_EXTENSION in enabled_extensions()
    service_on = has_systemd and systemctl("is-enabled", "--quiet", ANIMATED_SERVICE).returncode == 0
    return {
        "animatedCovers": {
            "available": available,
            "enabled": extension_on and service_on,
            "running": has_systemd and systemctl("is-active", "--quiet", ANIMATED_SERVICE).returncode == 0,
        }
    }


def set_animated_covers(enabled: object) -> dict:
    if not isinstance(enabled, bool):
        raise ValueError("Invalid request.")
    if enabled and not features_payload()["animatedCovers"]["available"]:
        needs = "ffmpeg" if WINDOWS else "ffmpeg, systemd"
        raise ValueError(f"Animated covers need {needs} and the helper files.")
    require_spicetify()
    with APPLY_LOCK:
        print(f"[features] Animated covers {'on' if enabled else 'off'}", flush=True)
        if WINDOWS:
            set_windows_helper(enabled)
        else:
            result = systemctl("enable" if enabled else "disable", "--now", ANIMATED_SERVICE)
            if result.returncode != 0:
                raise RuntimeError((result.stderr or result.stdout or "systemctl failed.").strip())
        extension_on = ANIMATED_EXTENSION in enabled_extensions()
        was_running = False
        if extension_on != enabled:
            was_running = stop_spotify()
            try:
                for command in (
                    [str(SPICETIFY), "config", "extensions", ANIMATED_EXTENSION + ("" if enabled else "-")],
                    apply_command(),
                ):
                    output = run_command(command)
                    if output.returncode != 0:
                        raise RuntimeError((output.stderr or output.stdout or "Spicetify failed.").strip())
            finally:
                print("[spotify] Launching", flush=True)
                launch_spotify()
        return {"ok": True, "was_running": was_running, **features_payload()}


def restart_spotify() -> dict:
    if WINDOWS and not spotify_command():
        raise ValueError(STORE_MESSAGE if only_store_spotify() else "Spotify.exe was not found.")
    with APPLY_LOCK:
        print("[spotify] Restart requested", flush=True)
        stop_spotify()
        time.sleep(0.4)
        launch_spotify()
        return {"ok": True}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "ThemeStudio/1.0"

    def log_message(self, fmt: str, *args) -> None:
        message = fmt % args
        if "/api/status" in message or "/api/health" in message:
            return
        print(f"{self.address_string()} - {message}", flush=True)

    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_bytes(self, body: bytes, content_type: str, cache: bool = False) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if cache:
            self.send_header("Cache-Control", "public, max-age=3600")
        else:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path, cache: bool = False) -> None:
        if not path.is_file():
            self.send_json({"error": "Not found."}, 404)
            return
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_bytes(path.read_bytes(), content_type, cache=cache)

    def authorized(self) -> bool:
        return self.headers.get("X-Theme-Studio-Token", "") == TOKEN

    def read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid request.") from exc
        if length <= 0 or length > 200_000:
            raise ValueError("Invalid request.")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid request.") from exc

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/api/health":
            self.send_json({"ok": True})
            return
        if path == "/api/themes":
            self.send_json(build_theme_payload())
            return
        if path == "/api/features":
            self.send_json(features_payload())
            return
        if path == "/api/status":
            theme, scheme = read_current()
            self.send_json(
                {
                    "theme": theme,
                    "scheme": scheme,
                    "running": spotify_running(),
                    "version": spotify_version(),
                }
            )
            return
        if path == "/":
            print(f"[browser] Opened {URL}", flush=True)
            try:
                page = (WEB / "index.html").read_text(encoding="utf-8")
            except OSError:
                self.send_json({"error": "Theme Studio UI is missing."}, 500)
                return
            self.send_bytes(
                page.replace("__THEME_STUDIO_TOKEN__", TOKEN).encode("utf-8"),
                "text/html; charset=utf-8",
            )
            return
        if path in ("/favicon.ico", "/favicon.svg"):
            self.send_file(WEB / path.lstrip("/"), cache=True)
            return
        if path.startswith("/static/"):
            name = path[len("/static/") :]
            if name not in STATIC_FILES:
                self.send_json({"error": "Not found."}, 404)
                return
            self.send_file(WEB / name, cache=name.startswith("favicon"))
            return
        self.send_json({"error": "Not found."}, 404)

    def do_POST(self) -> None:
        if not self.authorized():
            self.send_json({"error": "Forbidden."}, 403)
            return
        parsed = urllib.parse.urlparse(self.path)
        try:
            body = self.read_json()
            if parsed.path == "/api/apply":
                result = apply_theme(
                    str(body.get("theme", "")),
                    str(body.get("scheme", "")),
                    body.get("colors"),
                )
                self.send_json(result)
                return
            if parsed.path == "/api/features":
                self.send_json(set_animated_covers(body.get("animatedCovers")))
                return
            if parsed.path == "/api/restart":
                self.send_json(restart_spotify())
                return
            self.send_json({"error": "Not found."}, 404)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001 - display failures in the UI
            self.send_json({"error": str(exc)}, 500)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let two servers share the port.
    allow_reuse_address = not WINDOWS


def studio_running() -> bool:
    try:
        with LOCAL_OPENER.open(URL + "api/health", timeout=1) as response:
            return response.headers.get("Server", "").startswith("ThemeStudio/")
    except OSError:
        return False


def main() -> None:
    if not WEB.exists():
        raise SystemExit(f"Theme Studio UI not found at {WEB}")
    open_page = WINDOWS and "--open" in sys.argv[1:]
    if WINDOWS and studio_running():
        print(f"Spotify Theme Studio is already running at {URL}", flush=True)
        if open_page:
            os.startfile(URL)
        return
    with Server((HOST, PORT), Handler) as server:
        if open_page:
            os.startfile(URL)
        print("=" * 68, flush=True)
        print("Spotify Theme Studio", flush=True)
        print(f"URL: {URL}", flush=True)
        print("Reopen this URL if you close the browser tab.", flush=True)
        print("Close this window to stop the server.", flush=True)
        print("=" * 68, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        if not WINDOWS:
            raise
        print(f"Spotify Theme Studio could not start: {exc}", flush=True)
        if "--open" in sys.argv[1:]:
            input("Press Enter to close this window.")
        raise SystemExit(1)
