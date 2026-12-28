#!/usr/bin/env python3
"""Local helper for the appleAnimatedCovers Spicetify extension.

Finds Apple Music motion artwork for an album, converts it once to VP9/WebM
(Spotify's Chromium build cannot decode Apple's H.264/HEVC video) and serves
the cached file to the Spotify client on 127.0.0.1.
"""

from __future__ import annotations

import http.server
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8792
WINDOWS = os.name == "nt"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "spotify-animated-covers"
if WINDOWS:
    CACHE = Path(__file__).resolve().parent / "cache"
INDEX_FILE = CACHE / "index.json"
ALLOWED_ORIGINS = {"https://xpui.app.spotify.com", "xpui://xpui.app.spotify.com"}
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/151.0 Safari/537.36"
)
COUNTRY = "us"
TARGET_WIDTH = 768
OUTPUT_WIDTH = 720
HIT_TTL = 90 * 86400
MISS_TTL = 3 * 86400
ERROR_RETRY = 20 * 60

lock = threading.Lock()
# (priority, sequence, key, album, artist, tracks); priority 0 = playing/open album, 1 = cards.
jobs: "queue.PriorityQueue[tuple[int, int, str, str, str, int]]" = queue.PriorityQueue()
sequence = 0
LOOKUP_VERSION = 2  # bump to retry albums that earlier lookups missed
queued: dict[str, int] = {}
errors: dict[str, float] = {}


def log(message: str) -> None:
    print(f"[animated-covers] {message}", flush=True)


def ffmpeg_command() -> list[str]:
    if not WINDOWS:
        return ["nice", "-n", "10", "ffmpeg"]
    # winget adds its links folder to PATH only for programs started later.
    links = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/ffmpeg.exe"
    return [shutil.which("ffmpeg") or str(links)]


def load_index() -> dict:
    try:
        return json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_index(index: dict) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = INDEX_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(index), encoding="utf-8")
    tmp.replace(INDEX_FILE)


INDEX = load_index()


def lookup_cached(key: str) -> dict | None:
    entry = INDEX.get(key)
    if not entry:
        return None
    age = time.time() - entry.get("t", 0)
    if entry.get("file"):
        if (CACHE / entry["file"]).is_file() and age < HIT_TTL:
            return entry
        return None
    return entry if age < MISS_TTL and entry.get("v") == LOOKUP_VERSION else None


def remember(key: str, file: str | None, apple_id: int | None = None) -> None:
    with lock:
        INDEX[key] = {"file": file, "apple": apple_id, "t": time.time(), "v": LOOKUP_VERSION}
        save_index(INDEX)


def fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or "").lower())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return value.replace("&", " and ")


def strict(value: str) -> str:
    value = re.sub(r"\s+-\s+(single|ep)$", "", fold(value))
    return re.sub(r"[^a-z0-9]+", "", value)


def loose_words(value: str) -> str:
    value = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", fold(value))
    value = re.sub(r"\s+-\s+.*$", "", value)
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def loose(value: str) -> str:
    return loose_words(value).replace(" ", "")


def score(result: dict, album: str, artist: str) -> int:
    a, b = strict(artist), strict(result.get("artistName", ""))
    if not a or not b or not (a in b or b in a):
        return 0
    if strict(result.get("collectionName", "")) == strict(album):
        return 4
    la, lb = loose(album), loose(result.get("collectionName", ""))
    if la and la == lb:
        return 3
    if la and lb and (la in lb or lb in la):
        return 1
    return 0


def http_get(url: str, timeout: int = 20) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.8"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


ITUNES_GAP = 2.5  # seconds between iTunes API calls; Apple rate-limits bursts
last_itunes = 0.0


def itunes(params: dict, path: str = "search") -> list[dict]:
    global last_itunes
    wait = last_itunes + ITUNES_GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    last_itunes = time.time()
    url = f"https://itunes.apple.com/{path}?" + urllib.parse.urlencode({**params, "country": COUNTRY})
    try:
        return json.loads(http_get(url)).get("results", [])
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            log("iTunes is rate limiting; pausing lookups for a minute")
            last_itunes = time.time() + 60
        raise


def search(album: str, artist: str, tracks: int = 0) -> list[dict]:
    """Candidate Apple albums, best first.

    iTunes Search often returns only the clean edition of an explicit album,
    and the clean edition usually has no motion artwork, so the artist's full
    album list (which includes every edition) is merged in as well.
    """
    found: dict[int, dict] = {}
    term = f"{artist} {loose_words(album)}".strip()
    results = itunes({"term": term, "entity": "album", "limit": 25})
    artist_ids = []
    for result in results:
        if result.get("collectionId"):
            found.setdefault(result["collectionId"], result)
        if score(result, album, artist) and result.get("artistId") and result["artistId"] not in artist_ids:
            artist_ids.append(result["artistId"])
    best = max((score(r, album, artist) for r in found.values()), default=0)
    have_explicit = any(
        score(r, album, artist) == best and best >= 3 and r.get("collectionExplicitness") != "cleaned"
        for r in found.values()
    )
    if have_explicit:
        artist_ids = []  # search already found a non-clean edition; skip the slower catalogue lookup
    elif not artist_ids:
        artists = itunes({"term": artist, "entity": "musicArtist", "limit": 5})
        artist_ids = [a["artistId"] for a in artists if strict(a.get("artistName", "")) == strict(artist)][:1]
    for artist_id in artist_ids[:1]:
        try:
            for result in itunes({"id": artist_id, "entity": "album", "limit": 200}, "lookup"):
                if result.get("wrapperType") == "collection" and result.get("collectionId"):
                    found.setdefault(result["collectionId"], result)
        except (OSError, ValueError):
            pass

    def rank(result: dict) -> tuple:
        return (
            score(result, album, artist),
            result.get("collectionExplicitness") == "explicit",
            bool(tracks) and result.get("trackCount") == tracks,
        )

    ranked = [r for r in found.values() if score(r, album, artist) > 0]
    ranked.sort(key=rank, reverse=True)
    if ranked:
        top = score(ranked[0], album, artist)
        ranked = [r for r in ranked if score(r, album, artist) == top]
    return ranked


def find_motion(node, depth: int = 0) -> str | None:
    if depth > 14:
        return None
    if isinstance(node, dict):
        motion = node.get("motionDetailSquare")
        if isinstance(motion, dict) and motion.get("video"):
            return motion["video"]
        children = node.values()
    elif isinstance(node, list):
        children = node
    else:
        return None
    for child in children:
        found = find_motion(child, depth + 1)
        if found:
            return found
    return None


def collect_sections(node, out: list, depth: int = 0) -> None:
    if depth > 8:
        return
    if isinstance(node, dict):
        if isinstance(node.get("sections"), list):
            out.extend(node["sections"])
        for child in node.values():
            collect_sections(child, out, depth + 1)
    elif isinstance(node, list):
        for child in node:
            collect_sections(child, out, depth + 1)


def album_motion_playlist(page_url: str) -> str | None:
    html = http_get(page_url.split("?")[0])
    match = re.search(r'<script[^>]*id="serialized-server-data"[^>]*>(.*?)</script>', html, re.S)
    if not match:
        raise RuntimeError("Apple Music page format not recognised")
    sections: list = []
    collect_sections(json.loads(match.group(1)), sections)
    header = next(
        (s for s in sections if isinstance(s, dict) and str(s.get("id", "")).startswith("album-detail-header-section")),
        None,
    )
    if header is None:
        raise RuntimeError("Album header section not found")
    # Only the header: other albums further down the page have their own artwork.
    return find_motion(header)


def h264_mp4(master_url: str) -> str | None:
    lines = http_get(master_url).splitlines()
    variants = []
    for i, line in enumerate(lines):
        if not line.startswith("#EXT-X-STREAM-INF:"):
            continue
        codecs = re.search(r'CODECS="([^"]+)"', line)
        res = re.search(r"RESOLUTION=(\d+)x\d+", line)
        uri = next((l.strip() for l in lines[i + 1 :] if l.strip() and not l.startswith("#")), "")
        if codecs and res and uri and codecs.group(1).startswith("avc1"):
            variants.append((abs(int(res.group(1)) - TARGET_WIDTH), urllib.parse.urljoin(master_url, uri)))
    if not variants:
        return None
    variant = min(variants)[1]
    try:
        mapping = re.search(r'#EXT-X-MAP:URI="([^"]+)"', http_get(variant))
        if mapping:
            return urllib.parse.urljoin(variant, mapping.group(1))
    except OSError:
        pass
    return re.sub(r"\.m3u8$", ".mp4", variant)


def convert(source: str, apple_id: int) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    name = f"{apple_id}.webm"
    target = CACHE / name
    if target.is_file():
        return name
    tmp = CACHE / f".{apple_id}.part.webm"
    command = [
        *ffmpeg_command(), "-hide_banner", "-loglevel", "error", "-y",
        "-i", source, "-an", "-t", "90",
        "-vf", f"scale={OUTPUT_WIDTH}:-2",
        "-c:v", "libvpx-vp9", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1",
        "-b:v", "0", "-crf", "32", str(tmp),
    ]
    options: dict = {}
    if WINDOWS:
        # The helper has no console, so ffmpeg would open one for every cover.
        options["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        options["stdin"] = subprocess.DEVNULL
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False, **options
    )
    if result.returncode != 0 or not tmp.is_file() or tmp.stat().st_size < 1000:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg failed: " + (result.stderr or "").strip()[-300:])
    tmp.replace(target)
    return name


def process(key: str, album: str, artist: str, tracks: int = 0) -> None:
    started = time.time()
    for candidate in search(album, artist, tracks)[:3]:
        playlist = album_motion_playlist(candidate["collectionViewUrl"])
        if not playlist:
            continue
        source = h264_mp4(playlist)
        if not source:
            continue
        name = convert(source, int(candidate["collectionId"]))
        remember(key, name, int(candidate["collectionId"]))
        log(f"Ready: {artist} - {album} ({time.time() - started:.1f}s)")
        return
    remember(key, None)
    log(f"No motion artwork: {artist} - {album}")


def worker() -> None:
    while True:
        _priority, _seq, key, album, artist, tracks = jobs.get()
        with lock:
            # A key can sit in the queue twice after being promoted; skip the copy.
            if key not in queued or lookup_cached(key):
                queued.pop(key, None)
                continue
        try:
            process(key, album, artist, tracks)
            errors.pop(key, None)
        except Exception as exc:  # noqa: BLE001 - keep the worker alive
            errors[key] = time.time()
            log(f"Error for {artist} - {album}: {exc}")
        finally:
            with lock:
                queued.pop(key, None)


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "AnimatedCovers/1.0"

    def log_message(self, fmt: str, *args) -> None:
        return

    def origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        return origin is None or origin in ALLOWED_ORIGINS

    def cors(self) -> None:
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204 if self.origin_ok() else 403)
        self.cors()
        self.send_header("Access-Control-Allow-Methods", "GET")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            self.send_json({"ok": True, "pid": os.getpid()} if WINDOWS else {"ok": True})
        elif parsed.path == "/lookup":
            self.lookup(urllib.parse.parse_qs(parsed.query))
        elif parsed.path.startswith("/video/"):
            self.video(parsed.path[len("/video/") :])
        else:
            self.send_json({"error": "Not found."}, 404)

    def lookup(self, query: dict) -> None:
        if not self.origin_ok():
            self.send_json({"error": "Forbidden."}, 403)
            return
        key = (query.get("key") or [""])[0].strip()
        album = (query.get("album") or [""])[0].strip()
        artist = (query.get("artist") or [""])[0].strip()
        tracks_raw = (query.get("tracks") or ["0"])[0].strip()
        tracks = int(tracks_raw) if tracks_raw.isdigit() and len(tracks_raw) < 5 else 0
        if not key or not album or not artist or max(len(key), len(album), len(artist)) > 300:
            self.send_json({"error": "Invalid request."}, 400)
            return
        entry = lookup_cached(key)
        if entry:
            if entry.get("file"):
                self.send_json({"status": "ready", "url": f"http://{HOST}:{PORT}/video/{entry['file']}"})
            else:
                self.send_json({"status": "none"})
            return
        failed = errors.get(key)
        if failed and time.time() - failed < ERROR_RETRY:
            self.send_json({"status": "error"})
            return
        with lock:
            global sequence
            priority = 0 if (query.get("priority") or ["1"])[0] == "0" else 1
            if key not in queued or priority < queued[key]:
                queued[key] = priority
                sequence += 1
                # Newest first within a priority: covers on the page being
                # viewed now beat cards from pages already left behind.
                jobs.put((priority, -sequence, key, album, artist, tracks))
        self.send_json({"status": "pending"})

    def video(self, name: str) -> None:
        if not re.fullmatch(r"\d+\.webm", name):
            self.send_json({"error": "Not found."}, 404)
            return
        path = CACHE / name
        if not path.is_file():
            self.send_json({"error": "Not found."}, 404)
            return
        size = path.stat().st_size
        start, end = 0, size - 1
        status = 200
        rng = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "") or "")
        if rng and (rng.group(1) or rng.group(2)):
            if rng.group(1):
                start = int(rng.group(1))
                end = min(int(rng.group(2)), size - 1) if rng.group(2) else size - 1
            else:
                start = max(0, size - int(rng.group(2)))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.cors()
        self.send_header("Content-Type", "video/webm")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "public, max-age=86400")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except ConnectionError:
                    return
                remaining -= len(chunk)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let two servers share the port.
    allow_reuse_address = not WINDOWS


def main() -> None:
    if WINDOWS and Path(sys.executable).stem.lower() == "pythonw":
        # pythonw.exe has no usable output streams.
        log_file = Path(__file__).resolve().parent / "helper.log"
        sys.stdout = sys.stderr = open(log_file, "w", encoding="utf-8")
    CACHE.mkdir(parents=True, exist_ok=True)
    for stale in CACHE.glob(".*.part.webm"):
        stale.unlink(missing_ok=True)
    threading.Thread(target=worker, daemon=True).start()
    with Server((HOST, PORT), Handler) as server:
        log(f"Listening on http://{HOST}:{PORT}/ (cache: {CACHE})")
        server.serve_forever()


if __name__ == "__main__":
    main()
