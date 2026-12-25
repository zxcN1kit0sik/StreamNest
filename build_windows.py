"""Create the standalone Windows x64 executable from pinned binary inputs."""
from __future__ import annotations

import argparse
import hashlib
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
YTDLP = (
    "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp_win.zip",
    "838224680e56894d2873fad6441c29a6f52641d96f7ecfd03dd3c799be53a9d7",
)
FFMPEG_WHEEL = (
    "https://files.pythonhosted.org/packages/d9/07/73b19acba7237928a8199c5526d9370b842bf51db457c4cbe835d7d2b9cd/imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl",
    "c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7",
)


def fetch(cache, url, sha256):
    path = cache / url.rsplit("/", 1)[1]
    if not path.exists():
        print("Downloading", path.name, flush=True)
        with urllib.request.urlopen(url, timeout=90) as response, path.open("xb") as output:
            shutil.copyfileobj(response, output)
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        raise RuntimeError(f"Unexpected SHA256 for {path.name}. Check the build cache.")
    return path


def build(work, dist):
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("Build on Windows x64 using 64-bit Python.")
    from PySide6.QtWidgets import QApplication
    from stream_ui import brand

    work.mkdir(parents=True, exist_ok=True)
    ytdlp = fetch(work, *YTDLP)
    wheel = fetch(work, *FFMPEG_WHEEL)
    with TemporaryDirectory(dir=work) as temp:
        stage = Path(temp)
        tools = stage / "tools"
        tools.mkdir()
        with zipfile.ZipFile(ytdlp) as archive:
            archive.extractall(tools / "yt-dlp")
        with zipfile.ZipFile(wheel) as archive:
            source = "imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe"
            with archive.open(source) as src, (tools / "ffmpeg.exe").open("xb") as dst:
                shutil.copyfileobj(src, dst)
        app = QApplication([])
        ico = stage / "StreamNest.ico"
        if not brand().save(str(ico), "ICO"):
            raise RuntimeError("Unable to save the app icon")
        subprocess.run([
            sys.executable, "-B", "-m", "PyInstaller", "--noconfirm", "--noupx",
            "--name", "StreamNest", "--onefile", "--windowed", "--icon", str(ico),
            "--specpath", str(stage), "--workpath", str(work / "pyinstaller"),
            "--distpath", str(dist), "--log-level", "WARN",
            "--add-data", f"{ROOT / 'sunset.png'}:.",
            "--add-data", f"{ROOT / 'licenses'}:licenses",
            "--add-data", f"{tools}:tools",
            "--exclude-module", "yt_dlp", "--exclude-module", "tkinter",
            "--exclude-module", "numpy", "--exclude-module", "PIL",
            str(ROOT / "twitch_downloader.py"),
        ], check=True, cwd=ROOT)
        app.quit()
    binary = dist / "StreamNest.exe"
    subprocess.run([str(binary), "--self-test"], check=True, timeout=90)
    print(f"Verified {binary} ({binary.stat().st_size:,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, default=ROOT / "build")
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    build(args.work.resolve(), args.dist.resolve())
