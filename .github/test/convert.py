"""Loads the covers helper from argv[1], converts a generated clip and makes one HTTPS request."""

import importlib.util
import subprocess
import sys
import urllib.error
from pathlib import Path

spec = importlib.util.spec_from_file_location("helper", sys.argv[1])
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)

helper.CACHE.mkdir(parents=True, exist_ok=True)
clip = helper.CACHE / "clip.mp4"
subprocess.run(
    ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=768x768:rate=24:duration=1", str(clip)],
    check=True,
)
name = helper.convert(str(clip), 1)
data = (Path(helper.CACHE) / name).read_bytes()
assert data[:4] == b"\x1a\x45\xdf\xa3", "not a WebM file"
print(f"converted {len(data)} bytes")

try:
    helper.http_get("https://itunes.apple.com/search?term=test&entity=album&limit=1")
except urllib.error.HTTPError as exc:
    print(f"Apple answered with {exc.code}")
print("HTTPS works")
