# StreamNest for Windows — bundled software

The standalone executable contains unmodified third-party programs and libraries. The notices below apply to those components.

- [Python 3.11](https://www.python.org/downloads/source/) — Python Software Foundation license. The Python license is included by PyInstaller.
- [Qt and PySide6 Essentials 6.12.0](https://download.qt.io/archive/qt/6.12/6.12.0/) — The Qt Company Ltd. and contributors, LGPL version 3. The Qt libraries are dynamically loaded. The build script supports rebuilding with a compatible installation.
- [FFmpeg 9.0.2](https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz) — FFmpeg contributors, GPL version 3 or later for the included [Gyan essentials build](https://www.gyan.dev/ffmpeg/builds/), distributed via [imageio-ffmpeg 0.8.2](https://pypi.org/project/imageio-ffmpeg/0.8.2/). Run FFmpeg with -buildconf for the exact build configuration.
- [yt-dlp 2026.12.12](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12) — [source code](https://github.com/yt-dlp/yt-dlp/tree/2026.12.12) under the Unlicense. The upstream Windows bundle also includes third-party software under its own licenses, including GPL components.
- [PyInstaller](https://github.com/pyinstaller/pyinstaller/tree/v6.22.3) — GPL with the PyInstaller bootloader exception.

See the adjacent license texts and the upstream projects for more information.
