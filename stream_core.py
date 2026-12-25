"""Twitch link handling and one asynchronous download at a time."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from chat_recorder import ChatRecorder
from live_archive import archive_position

SETTINGS_FILE = Path(os.environ.get("APPDATA", Path.home())) / "TwitchStreamDownloader" / "settings.json"
DEFAULT_DIR = Path.home() / "Videos" / "Twitch"
QUALITY = ("Лучшее качество", "1080p", "720p", "480p", "360p", "160p")
MODES = ("Сейчас через архив", "С начала эфира", "Прямой поток")
NO_ARCHIVE = "Архив эфира недоступен. В режиме «Прямой поток» возможна реклама."
RESERVED = set("videos directory downloads settings subscriptions wallet jobs login signup search "
               "messages friends inventory store drops turbo creatorcamp p dashboard clip clips "
               "collections schedule moderator following prime team teams products popout".split())


@dataclass(frozen=True)
class Target:
    url: str
    name: str
    kind: str

    @property
    def live(self):
        return self.kind == "LIVE"


def parse_target(value: str) -> Target | None:
    value = value.strip()
    if not value or re.search(r"[\s\\\x00-\x1f]", value):
        return None
    if re.fullmatch(r"@?[a-zA-Z0-9_]{1,25}", value):
        value = "twitch.tv/" + value.lstrip("@")
    try:
        link = urlsplit(value if "://" in value else "https://" + value)
    except ValueError:
        return None
    if link.scheme not in ("http", "https"):
        return None
    host, path = link.netloc.lower(), link.path.strip("/")
    if host == "clips.twitch.tv":
        slug = path
    elif host in {"twitch.tv", "www.twitch.tv", "m.twitch.tv"}:
        if re.fullmatch(r"[a-zA-Z0-9_]{1,25}", path) and path.lower() not in RESERVED:
            return Target("https://www.twitch.tv/" + path.lower(), path, "LIVE")
        if match := re.fullmatch(r"(?:videos|[\w]+/v(?:ideo)?)/([0-9]+)", path):
            return Target("https://www.twitch.tv/videos/" + match[1], "Видео " + match[1], "VOD")
        if not (match := re.fullmatch(r"[a-zA-Z0-9_]+/clip/([^/]+)", path)):
            return None
        slug = match[1]
    else:
        return None
    if re.fullmatch(r"[a-zA-Z0-9_-]{1,200}", slug):
        return Target("https://clips.twitch.tv/" + slug, slug, "Клип")
    return None


def load_settings(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(f".{os.getpid()}.tmp")
    scratch.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    scratch.replace(path)


def human_size(n: int | float) -> str:
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if n < 1024 or unit == "ТБ":
            return (f"{n:.0f}" if n >= 100 or n < 1 else f"{n:.1f}").replace(".", ",") + " " + unit
        n /= 1024


def duration(n: int) -> str:
    return f"{n//3600:02}:{n//60%60:02}:{n%60:02}"


@dataclass(eq=False)
class Task:
    target: Target
    quality: str
    from_start: bool
    directory: Path
    cookies: str = ""
    status: str = "В очереди"
    title: str = ""
    detail: str = ""
    path: str = ""
    percent: int = -1
    direct: bool = False
    record_chat: bool = False
    chat_path: str = ""
    chat_detail: str = ""

    @property
    def mode(self):
        return MODES[2] if self.direct else MODES[int(self.from_start)]


def ffmpeg_path() -> str | None:
    if getattr(sys, "frozen", False):
        binary = Path(__file__).parent / "tools" / "ffmpeg.exe"
        return str(binary) if binary.is_file() else None
    return shutil.which("ffmpeg")


def ytdlp_command() -> list[str]:
    # In one-file mode sys.executable is the GUI, not a Python interpreter.
    if getattr(sys, "frozen", False):
        binary = Path(__file__).parent / "tools" / "yt-dlp" / "yt-dlp.exe"
        return [str(binary)] if binary.is_file() else []
    if importlib.util.find_spec("yt_dlp"):
        python = Path(sys.executable)
        if python.name.lower() == "pythonw.exe":
            python = python.with_name("python.exe")
        return [str(python), "-B", "-u", "-m", "yt_dlp"]
    binary = shutil.which("yt-dlp")
    return [binary] if binary else []


def download_args(task: Task) -> list[str]:
    fmt = "b" if task.quality == QUALITY[0] else f"best[height<={int(task.quality[:-1])}]"
    args = ["--ignore-config", "--no-playlist", "--encoding", "utf-8", "--no-colors",
            "--socket-timeout", "20", "-f", fmt]
    if getattr(sys, "frozen", False) and (ffmpeg := ffmpeg_path()):
        args += ["--ffmpeg-location", ffmpeg]
    if task.cookies:
        args.extend(["--cookies", task.cookies])
    if task.target.live:
        args += ["--dump-single-json"]
        # Ask yt-dlp for the VOD associated with this *current* broadcast.
        # The start position is set separately when opening that playlist.
        if not task.direct:
            args.append("--live-from-start")
    else:
        args += [
            "--windows-filenames", "--newline", "--no-simulate", "--no-overwrites",
            "--progress", "--progress-delta", "0.4", "--downloader", "m3u8:native",
            "--print", "before_dl:TITLE:%(title)j", "--print", "after_move:FILE:%(filepath)j",
            "--progress-template", "download:DATA:%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
            "%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s",
            "-P", str(task.directory), "-o", "%(uploader).40s/%(title).100s [%(id)s].%(ext)s",
        ]
    return [*args, "--", task.target.url]


def error_text(raw: str) -> str:
    msg = raw.lower()
    if "not currently live" in msg or "offline" in msg or "is not live" in msg:
        return "Канал сейчас не в эфире. Для прошедшего стрима вставьте ссылку на видео."
    if "live-from-start" in msg:
        return NO_ARCHIVE
    if "format is not available" in msg:
        return "Это качество недоступно. Выберите «Лучшее качество»."
    if "403" in msg or "login" in msg or "subscriber" in msg or "logged in" in msg:
        return "Нет доступа к видео. Проверьте права и cookies в настройках."
    if "no space" in msg:
        return "На диске недостаточно места."
    if "does not exist" in msg or "not found" in msg or "404" in msg:
        return "Канал или видео не найдены. Проверьте ссылку."
    if any(w in msg for w in ("timed out", "network", "connection", "resolve", "getaddrinfo")):
        return "Ошибка подключения. Проверьте сеть и повторите попытку."
    return "Не удалось получить видео. Подробности в журнале."


class Transfer(QObject):
    """Run yt-dlp without a shell. Own FFmpeg directly for clean live stops."""
    updated = Signal()
    logged = Signal(str)
    done = Signal()

    def __init__(self, task: Task, parent=None):
        super().__init__(parent)
        self.task = task
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.read_stdout)
        self.proc.readyReadStandardError.connect(self.read_stderr)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.process_error)
        self.timeout = QTimer(self, singleShot=True)
        self.timeout.timeout.connect(self.proc.kill)
        self.tail_timer = QTimer(self, singleShot=True)
        self.tail_timer.timeout.connect(self.tail_expired)
        self.playlist_reply = None
        self.chat = None
        self.archive_epoch = None
        self.finish_at = None
        self.partial = False
        self.recording = False
        self.stopping = False
        self.ended = False
        self.buffer = bytearray()
        self.errors = b""
        self.seconds = self.size = 0

    def start(self):
        task = self.task
        self.clicked_at = time.time()
        task.chat_path = task.chat_detail = ""
        command = ytdlp_command()
        if not command:
            return self.end("Ошибка", "Установите yt-dlp по инструкции в README.")
        if task.cookies and not Path(task.cookies).is_file():
            return self.end("Ошибка", "Выберите существующий файл cookies.txt в настройках.")
        if task.target.live and not ffmpeg_path():
            return self.end("Ошибка", "Не найден FFmpeg для записи эфира.")
        try:
            task.directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return self.end("Ошибка", str(exc))
        task.status = "Ищу архив" if task.target.live and not task.direct else "Подключение"
        task.percent, task.detail, task.path = -1, "", ""
        if task.target.live and task.record_chat:
            self.chat = ChatRecorder(task.target.name, self)
            self.chat.changed.connect(self.update_chat)
            self.chat.warning.connect(self.logged)
            task.chat_detail = self.chat.state
            self.chat.start()
        self.updated.emit()
        self.logged.emit("Подключение  ·  " + task.target.url)
        self.proc.start(command[0], command[1:] + download_args(task))

    def update_chat(self):
        chat = self.chat
        self.task.chat_detail = chat.state or f"Чат · {chat.count} сообщ."
        if chat.count:
            self.task.chat_path = str(chat.destination)
        self.updated.emit()

    def start_recording(self, info):
        url = info.get("url", "")
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            return self.end("Ошибка", "Twitch не предоставил поток.")
        task = self.task
        if not task.direct:
            if not (info.get("is_from_start") and info.get("is_live")
                    and info.get("extractor_key") == "TwitchVod"):
                return self.end("Ошибка", NO_ARCHIVE)
            if not task.from_start:
                self.network = QNetworkAccessManager(self)
                request = QNetworkRequest(QUrl.fromEncoded(url.encode()))
                request.setTransferTimeout(12000)
                agent = (info.get("http_headers") or {}).get("User-Agent")
                if agent:
                    request.setRawHeader(b"User-Agent", agent.encode())
                reply = self.playlist_reply = self.network.get(request)
                reply.finished.connect(lambda: self.playlist_loaded(reply, info))
                return
        self.launch_ffmpeg(info, None if task.direct else 0)

    def playlist_loaded(self, reply, info):
        self.playlist_reply = None
        reply.deleteLater()
        if self.ended or self.stopping:
            return
        if reply.error() != QNetworkReply.NetworkError.NoError:
            return self.end("Ошибка", "Не удалось открыть архив. Проверьте сеть или доступ к видео.")
        try:
            index, self.archive_epoch = archive_position(
                bytes(reply.readAll()).decode("utf-8-sig"), self.clicked_at)
        except ValueError as error:
            return self.end("Ошибка", str(error) if type(error) is ValueError else NO_ARCHIVE)
        self.launch_ffmpeg(info, index)

    def launch_ffmpeg(self, info, archive_index):
        task = self.task
        channel = task.target.url.rsplit("/", 1)[1]
        folder = task.directory / ("@" + channel)
        try:
            folder.mkdir(exist_ok=True)
        except OSError as exc:
            return self.end("Ошибка", str(exc))
        task.path = str(folder / f"{channel} {datetime.now():%Y-%m-%d %H-%M-%S-%f}.mkv")
        task.title = info.get("title") or task.target.name
        if self.chat:
            origin = self.archive_epoch
            if task.from_start and not task.direct:
                origin = info.get("timestamp")
            if not isinstance(origin, (float, int)) or not 0 < origin <= self.clicked_at + 90:
                origin = self.clicked_at
            self.chat.attach(task.path, origin)
        args = ["-hide_banner", "-nostats", "-loglevel", "error", "-progress", "pipe:1",
                "-rw_timeout", "20000000", "-n"]
        if archive_index is not None:
            args.extend(["-live_start_index", str(archive_index), "-seg_max_retry", "3",
                         "-analyzeduration", "1000000", "-probesize", "3000000"])
        agent = (info.get("http_headers") or {}).get("User-Agent")
        if agent:
            args.extend(["-user_agent", agent])
        args.extend(["-dts_delta_threshold", "2", "-i", info["url"], "-map", "0:v:0",
                     "-map", "0:a:0?", "-c", "copy",
                     "-bsf:v", "setts=pts='if(gt(abs(PTS-DTS)*TB,2),DTS,PTS)'",
                     "-flush_packets", "1", task.path])
        self.recording = True
        self.errors = b""
        self.buffer.clear()
        task.status = "Запись" if task.direct else "Запись из архива"
        self.logged.emit(f"Источник  ·  {task.mode}  ·  {info.get('resolution') or task.quality}")
        self.updated.emit()
        self.proc.start(ffmpeg_path() or "ffmpeg", args)

    def read_stderr(self):
        self.errors = (self.errors + bytes(self.proc.readAllStandardError()))[-8192:]

    def read_stdout(self):
        self.buffer.extend(self.proc.readAllStandardOutput().data())
        if self.task.target.live and not self.recording:
            return  # Metadata may contain sensitive media URLs. Never log it.
        while b"\n" in self.buffer:
            line, _, self.buffer = self.buffer.partition(b"\n")
            self.parse_line(line.decode("utf-8", "replace").strip())

    def parse_line(self, line: str):
        task = self.task
        try:
            if self.recording:
                key, _, value = line.partition("=")
                if key == "out_time_us":
                    elapsed = max(0, int(value)) / 1_000_000
                    self.seconds = int(elapsed)
                    if self.finish_at is not None and elapsed >= self.finish_at:
                        self.finish_recording()
                elif key == "total_size":
                    self.size = int(value)
                elif key == "progress":
                    task.detail = f"{duration(self.seconds)}   ·   {human_size(self.size)}"
                    self.updated.emit()
                return
            if line.startswith("TITLE:"):
                task.title = json.loads(line[6:])
                task.status = "Загрузка"
            elif line.startswith("FILE:"):
                task.path = json.loads(line[5:])
            elif line.startswith("DATA:"):
                n, total, estimate, speed, eta = [
                    0 if v in ("NA", "None", "") else max(0, int(float(v)))
                    for v in line[5:].split("|")
                ]
                total = total or estimate
                task.percent = min(99, int(100 * n / total)) if total else -1
                parts = [human_size(n)]
                if total:
                    parts[0] += " из " + human_size(total)
                if speed:
                    parts.append(human_size(speed) + "/с")
                if eta:
                    parts.append("осталось " + duration(eta))
                task.detail = "   ·   ".join(parts)
            else:
                return
            self.updated.emit()
        except (ValueError, OverflowError):
            return

    def stop(self):
        if self.stopping or self.ended:
            return
        self.stopping = True
        if self.chat:
            self.chat.close()
        self.task.status = "Остановка"
        self.updated.emit()
        if self.playlist_reply is not None:
            self.playlist_reply.abort()
            self.end("Остановлено", "")
        elif self.recording:
            # The newest few seconds may not yet be available in the archive.
            # Finalize asynchronously once the segment covering Stop is written.
            if self.archive_epoch is not None:
                target = time.time() - self.archive_epoch
                if self.seconds < target <= self.seconds + 45:
                    self.finish_at = target
                    self.task.status = "Дописываю конец"
                    self.updated.emit()
                    self.tail_timer.start(32000)
                    return
            self.finish_recording()
        else:
            self.proc.kill()

    def tail_expired(self):
        self.partial = True
        self.finish_recording()

    def finish_recording(self):
        self.tail_timer.stop()
        self.finish_at = None
        if self.proc.state() == QProcess.ProcessState.Running:
            self.task.status = "Сохраняю файл"
            self.updated.emit()
            self.proc.write(b"q\n")
            self.timeout.start(15000)

    def process_error(self, code):
        if code == QProcess.ProcessError.FailedToStart:
            self.end("Ошибка", "Не удалось запустить " + self.proc.program())

    def finished(self, code, _status):
        self.timeout.stop()
        self.tail_timer.stop()
        self.read_stdout()
        self.read_stderr()
        if self.ended:
            return
        task = self.task
        if self.stopping and not (self.recording and code == 0 and self.seconds > 0):
            detail = "Проверьте неполный файл в папке записи." if self.recording and self.size else ""
            return self.end("Остановлено", detail)
        if code:
            raw = self.errors.decode("utf-8", "replace").strip()
            problem = error_text(raw)
            if raw and not self.recording:
                last = re.sub(r"https?://\S+", "[ссылка]", raw.splitlines()[-1])
                self.logged.emit(last[:400])
            return self.end("Ошибка", problem if not self.recording else "FFmpeg прервал запись. Проверьте сеть и папку.")
        if task.target.live and not self.recording:
            try:
                info = json.loads(self.buffer)
                if isinstance(info, dict):
                    return self.start_recording(info)
            except ValueError:
                pass
            return self.end("Ошибка", "Не удалось прочитать данные эфира.")
        try:
            size = Path(task.path).stat().st_size if task.path and Path(task.path).is_file() else 0
        except OSError:
            size = 0
        if not size:
            return self.end("Ошибка", "Не найден сохранённый файл.")
        task.percent = 100
        note = "  ·  Последний фрагмент не подтверждён" if self.partial or self.finish_at is not None else ""
        self.end("Готово", human_size(size) + note)

    def end(self, status, detail):
        if self.ended:
            return
        self.ended = True
        if self.chat:
            self.chat.close()
            self.logged.emit(self.task.chat_detail)
        self.task.status, self.task.detail = status, detail
        self.logged.emit(f"{status}  ·  {self.task.target.name}  ·  {detail}")
        self.done.emit()
