"""Read public Twitch chat over TLS, independently of the video download."""
from __future__ import annotations

import random
import re
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QSslSocket


def parse_irc(line: str):
    tags = {}
    if line.startswith("@"):
        fields, _, line = line[1:].partition(" ")
        for field in fields.split(";"):
            key, _, value = field.partition("=")
            tags[key] = value
    prefix = ""
    if line.startswith(":"):
        prefix, _, line = line[1:].partition(" ")
    command, _, params = line.partition(" ")
    return tags, prefix.split("!", 1)[0], command, params


def chat_message(tags, login, text):
    escapes = {"s": " ", ":": ";", "\\": "\\", "r": " ", "n": " "}
    name = re.sub(r"\\(.)", lambda m: escapes.get(m[1], m[1]), tags.get("display-name", ""))
    name = name.strip() or login
    if text.startswith("\x01ACTION ") and text.endswith("\x01"):
        text = "/me " + text[8:-1]
    stamp = tags.get("tmi-sent-ts", "")
    sent = int(stamp) / 1000 if re.fullmatch(r"[0-9]{1,15}", stamp) else time.time()
    return sent, " ".join(f"{name}: {text}".splitlines())


class ChatRecorder(QObject):
    changed = Signal()
    warning = Signal(str)

    def __init__(self, channel: str, parent=None):
        super().__init__(parent)
        self.room = "#" + channel.lower()
        self.socket = QSslSocket(self)
        self.socket.encrypted.connect(self.identify)
        self.socket.readyRead.connect(self.read_lines)
        self.socket.errorOccurred.connect(self.retry)
        self.socket.disconnected.connect(self.retry)
        self.watchdog = QTimer(self, singleShot=True)
        self.watchdog.timeout.connect(self.retry)
        self.reconnect = QTimer(self, singleShot=True)
        self.reconnect.timeout.connect(self.start)
        self.refresh = QTimer(self, singleShot=True)
        self.refresh.timeout.connect(self.changed)
        self.delay = 2
        self.closed = False
        self.joined = False
        self.interrupted = False
        self.state = "Подключаю чат"
        self.count = 0
        self.recent = {}
        self.pending = deque(maxlen=5000)
        self.origin = None
        self.destination = None
        self.file = None

    def start(self):
        if self.closed:
            return
        self.watchdog.start(15000)
        self.socket.connectToHostEncrypted("irc.chat.twitch.tv", 6697)

    def identify(self):
        self.send("CAP REQ :twitch.tv/tags twitch.tv/commands")
        self.send(f"NICK justinfan{random.randrange(100000, 10000000)}")

    def send(self, line):
        self.socket.write((line + "\r\n").encode("utf-8"))

    def retry(self):
        if self.closed or self.reconnect.isActive():
            return
        self.watchdog.stop()
        self.reconnect.start(self.delay * 1000)
        self.delay = min(30, self.delay * 2)
        self.interrupted |= self.joined
        self.joined = False
        self.socket.abort()
        if self.state != "Чат переподключается":
            self.state = "Чат переподключается"
            self.warning.emit("Связь с чатом потеряна. Повторяю подключение.")
            self.changed.emit()

    def read_lines(self):
        while not self.closed and not self.reconnect.isActive() and self.socket.canReadLine():
            line = bytes(self.socket.readLine()).decode("utf-8", "replace").rstrip("\r\n")
            self.handle(line)

    def handle(self, line):
        if self.closed:
            return
        tags, login, command, params = parse_irc(line)
        if self.joined:
            self.watchdog.start(360000)
        if command == "PING":
            self.send("PONG " + params)
        elif command == "RECONNECT":
            self.retry()
        elif command == "001":
            self.send("JOIN " + self.room)
        elif command in {"JOIN", "ROOMSTATE", "PRIVMSG"}:
            room, sep, text = params.partition(" :")
            if room.lower() != self.room:
                return
            if not self.joined:
                self.joined = True
                self.delay = 2
                self.watchdog.start(360000)
                self.state = ""
                self.changed.emit()
            if command != "PRIVMSG" or not sep or not login:
                return
            msg_id = tags.get("id")
            if msg_id:
                if msg_id in self.recent:
                    return
                self.recent[msg_id] = None
                if len(self.recent) > 2000:
                    del self.recent[next(iter(self.recent))]
            message = chat_message(tags, login, text)
            if self.destination is None:
                # The archive's first segment is known only after the HLS request.
                if len(self.pending) == self.pending.maxlen:
                    self.interrupted = True
                self.pending.append(message)
            else:
                self.write(*message)

    def attach(self, video: str, origin: float):
        self.destination = Path(video).with_suffix(".chat.txt")
        self.origin = origin
        while self.pending and not self.closed:
            self.write(*self.pending.popleft())

    def write(self, sent, message):
        if sent < self.origin:
            return
        seconds = int(sent - self.origin)
        stamp = f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"
        try:
            if self.file is None:
                self.file = self.destination.open("x", encoding="utf-8", buffering=1)
            self.file.write(f"[{stamp}] {message}\n")
        except OSError:
            self.close(failed=True)
            return
        self.count += 1
        if not self.refresh.isActive():
            self.refresh.start(500)

    def close(self, failed=False):
        if self.closed:
            return
        self.closed = True
        self.watchdog.stop()
        self.reconnect.stop()
        self.refresh.stop()
        self.socket.abort()
        self.pending.clear()
        if self.file:
            try:
                self.file.close()
            except OSError:
                failed = True
        if failed:
            self.state = "Ошибка записи чата"
            self.warning.emit("Не удалось сохранить чат. Проверьте папку записи и свободное место.")
        elif self.interrupted:
            self.state = f"Чат с пропусками · {self.count} сообщ."
        elif not self.joined:
            self.state = "Чат недоступен"
        else:
            self.state = "" if self.count else "Чат без сообщений"
        self.changed.emit()
