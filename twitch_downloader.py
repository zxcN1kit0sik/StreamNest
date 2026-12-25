"""StreamNest — desktop Twitch recorder."""
from __future__ import annotations

import shutil
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QLineEdit, QMainWindow, QMenu,
    QMessageBox, QPlainTextEdit, QProgressBar, QStackedWidget, QWidget,
)

from stream_core import (
    DEFAULT_DIR, MODES, QUALITY, SETTINGS_FILE, Task, Transfer, human_size, load_settings,
    ffmpeg_path, parse_target, save_settings, ytdlp_command,
)
from stream_ui import (
    ACCENT, CENTER, DIM, EXPAND, FIXED, STYLE, TEXT, Banner, Choice, Elided, ListArea,
    brand, button, column, frame, icon, inbox, label, line, picture, refresh, row, tool,
)


def ask(parent, title, message, confirm):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(message)
    yes = box.addButton(confirm, QMessageBox.ButtonRole.AcceptRole)
    no = box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(no)
    box.exec()
    return box.clickedButton() == yes


def directory_dialog(parent, initial):
    return QFileDialog.getExistingDirectory(parent, "Папка загрузок", str(initial))


class Settings(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("Настройки")
        self.setMinimumWidth(520)
        layout = column(self, 13, (24, 22, 24, 24))
        layout.addWidget(label("Настройки", 23, TEXT, 700))
        layout.addWidget(label("Папка загрузок", 14, DIM, 600))
        paths = row()
        self.folder = QLineEdit(str(window.directory))
        self.folder.setReadOnly(True)
        paths.addWidget(self.folder)
        paths.addWidget(button("Обзор", "folder", self.choose_folder))
        layout.addLayout(paths)
        self.remember = QCheckBox("Автоматически сохранять каналы при добавлении")
        self.remember.setChecked(window.auto_save)
        layout.addWidget(self.remember)
        layout.addWidget(line())
        chat = column(gap=5)
        self.record_chat = QCheckBox("Записывать чат эфира")
        self.record_chat.setChecked(window.record_chat)
        chat.addWidget(self.record_chat)
        hint = label("Новые сообщения попадут в файл .chat.txt рядом с видео.", 13, DIM)
        hint.setWordWrap(True)
        hint.setContentsMargins(27, 0, 0, 0)
        chat.addWidget(hint)
        layout.addLayout(chat)
        layout.addWidget(line())
        self.use_cookies = QCheckBox("Использовать cookies.txt для входа на Twitch")
        self.use_cookies.setChecked(window.use_cookies)
        layout.addWidget(self.use_cookies)
        files = row()
        self.cookies = QLineEdit(window.cookies_file)
        self.cookies.setPlaceholderText("Файл cookies.txt")
        browse = button("Обзор", "folder", self.choose_file)
        for w in (self.cookies, browse):
            files.addWidget(w)
            w.setEnabled(window.use_cookies)
            self.use_cookies.toggled.connect(w.setEnabled)
        layout.addLayout(files)
        layout.addWidget(label("Используйте только свой файл. В нём есть данные для входа.", 13, DIM))
        layout.addWidget(line())
        deps = row()
        for title, found in [("yt-dlp", ytdlp_command()), ("FFmpeg", ffmpeg_path())]:
            deps.addWidget(label("●  " + title + (" доступен" if found else " не найден"),
                                 13, "#75d7b0" if found else "#ff9aac"))
        layout.addLayout(deps)
        layout.addSpacing(4)
        actions = row()
        actions.addStretch()
        actions.addWidget(button("Отмена", action=self.reject, style="quiet"))
        actions.addWidget(button("Сохранить", "check", self.accept, "primary"))
        layout.addLayout(actions)

    def choose_folder(self):
        choice = directory_dialog(self, self.folder.text())
        if choice:
            self.folder.setText(choice)

    def choose_file(self):
        choice, _ = QFileDialog.getOpenFileName(self, "Файл cookies", "", "Cookies (*.txt);;Все файлы (*)")
        if choice:
            self.cookies.setText(choice)

    def accept(self):
        if self.use_cookies.isChecked() and not Path(self.cookies.text().strip()).is_file():
            QMessageBox.warning(self, "Файл не найден", "Выберите файл cookies.txt или отключите эту настройку.")
            return
        super().accept()


class Bookmark(QDialog):
    def __init__(self, window, url="", name="", editing=False):
        super().__init__(window)
        self.setWindowTitle("Мои каналы")
        self.setMinimumWidth(440)
        layout = column(self, 12, (24, 22, 24, 24))
        layout.addWidget(label("Изменить канал" if editing else "Добавить канал", 22, TEXT, 700))
        layout.addWidget(label("Имя канала или ссылка Twitch", 14, DIM))
        self.link = QLineEdit(url)
        self.link.setPlaceholderText("twitch.tv/…")
        layout.addWidget(self.link)
        layout.addWidget(label("Как показывать в списке", 14, DIM))
        self.alias = QLineEdit(name)
        self.alias.setPlaceholderText("По умолчанию — имя на Twitch")
        self.alias.setMaxLength(64)
        layout.addWidget(self.alias)
        self.error = label("", 13, "#ff96ac")
        self.error.hide()
        layout.addWidget(self.error)
        actions = row()
        actions.addStretch()
        actions.addWidget(button("Отмена", action=self.reject, style="quiet"))
        ok = button("Сохранить", "star", self.accept, "primary")
        ok.setDefault(True)
        actions.addWidget(ok)
        layout.addSpacing(6)
        layout.addLayout(actions)
        if url:
            self.alias.setFocus()

    def accept(self):
        self.target = parse_target(self.link.text())
        if not self.target:
            self.error.setText("Укажите канал, видео или клип Twitch.")
            self.error.show()
            self.link.setFocus()
            return
        super().accept()


class Window(QMainWindow):
    def __init__(self, settings_path=SETTINGS_FILE):
        super().__init__()
        self.setWindowTitle("StreamNest 1.1.0  ·  Загрузки Twitch")
        self.setWindowIcon(QIcon(brand()))
        self.setAcceptDrops(True)
        self.setMinimumSize(980, 610)
        available = self.screen().availableGeometry()
        self.resize(min(1180, available.width() - 32), min(780, available.height() - 52))
        self.settings_path = settings_path
        data = load_settings(settings_path)
        self.directory = Path(data.get("download_dir") or DEFAULT_DIR).expanduser()
        self.auto_save = data.get("remember_channels", True)
        self.record_chat = data.get("record_chat") is True
        self.use_cookies = data.get("use_cookies", False)
        self.cookies_file = data.get("cookies_file") or ""
        self.channels = {}
        for item in data.get("channels") or []:
            if isinstance(item, dict) and (target := parse_target(str(item.get("url", "")))):
                self.channels[target.url] = str(item.get("name") or target.name)
        self.history = [item for item in data.get("history") or [] if isinstance(item, dict)
                        and all(isinstance(item.get(k), str) for k in ("title", "path", "time", "url"))][:100]
        self.tasks = []
        self.cards = {}
        self.running = None
        self.closing = False
        self.save_failed = False

        base = QWidget()
        self.setCentralWidget(base)
        main = row(base, 0)
        self.pages = QStackedWidget()
        self.rail = self.sidebar()
        main.addWidget(self.rail)
        right = column(gap=0)
        main.addLayout(right, 1)
        right.addWidget(self.pages, 1)
        self.pages.addWidget(self.download_page(data))
        self.pages.addWidget(self.history_page())
        self.pages.addWidget(self.journal_page())
        right.addWidget(self.footer())
        self.go(0)
        self.show_channels()
        self.show_history()
        self.update_queue()
        self.update_disk()
        self.link.setFocus()
        self.disk_timer = QTimer(self, interval=30000)
        self.disk_timer.timeout.connect(self.update_disk)
        self.disk_timer.start()
        for keys, callback in [("Ctrl+L", self.focus_link), ("Ctrl+,", self.settings),
                               ("Ctrl+Return", self.enqueue), ("Ctrl+O", self.open_folder)]:
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.activated.connect(callback)
        if not ytdlp_command() or not ffmpeg_path():
            self.notice("Проверьте наличие yt-dlp и FFmpeg в настройках.", True)

    def sidebar(self):
        rail = frame("rail")
        rail.setFixedWidth(242)
        panel = column(rail, 6, (16, 24, 16, 18))
        logo = row(gap=10, pad=(10, 0, 0, 0))
        logo.addWidget(picture(brand()))
        logo.addWidget(label("StreamNest", 23, TEXT, 700))
        logo.addStretch()
        panel.addLayout(logo)
        panel.addSpacing(21)
        self.nav = []
        for i, (name, glyph) in enumerate([("Загрузки", "download"), ("История", "history"), ("Журнал", "log")]):
            b = button(name, glyph, lambda _, index=i: self.go(index), "nav", 45)
            b.setCheckable(True)
            self.nav.append((b, glyph))
            if i < 2:
                panel.addWidget(b)
        panel.addSpacing(12)
        panel.addWidget(line())
        panel.addSpacing(10)
        channels = row(pad=(10, 0, 2, 0))
        channels.addWidget(label("Мои каналы", 15, "#e1dfed", 600))
        channels.addStretch()
        self.add_channel = tool("add", "Добавить канал", self.new_channel, 30, ACCENT)
        channels.addWidget(self.add_channel)
        panel.addLayout(channels)
        self.channel_search = QLineEdit()
        self.channel_search.setPlaceholderText("Найти канал")
        self.channel_search.setClearButtonEnabled(True)
        self.channel_search.textChanged.connect(self.filter_channels)
        panel.addWidget(self.channel_search)
        self.channels_list = ListArea(4)
        panel.addWidget(self.channels_list, 1)
        panel.addWidget(line())
        panel.addSpacing(6)
        panel.addWidget(self.nav[2][0])
        panel.addWidget(button("Настройки", "settings", self.settings, "nav", 45))
        return rail

    def download_page(self, data):
        page = Banner()
        layout = column(page, 0, (32, 0, 32, 0))
        self.header = QWidget()
        self.header.setFixedHeight(188)
        heading = column(self.header, gap=5, pad=(0, 10, 0, 0))
        heading.addStretch()
        heading.addWidget(label("Новая загрузка", 33, TEXT, 700))
        heading.addWidget(label("Прямые эфиры, видео и клипы Twitch", 15, "#ded9ef"))
        heading.addStretch()
        layout.addWidget(self.header)
        composer = frame("composer")
        controls = column(composer, 15, (18, 18, 18, 18))
        self.field = frame("field")
        self.field.setFixedHeight(54)
        entry = row(self.field, 7, (15, 0, 8, 0))
        self.link_icon = picture(icon("link", ACCENT, 22).pixmap(22, 22))
        entry.addWidget(self.link_icon)
        self.link = QLineEdit()
        self.link.setObjectName("link")
        self.link.setAcceptDrops(False)
        self.link.setPlaceholderText("Ссылка на Twitch или имя канала")
        self.link.setAccessibleName("Канал, видео или клип Twitch")
        self.link.installEventFilter(self)
        self.link.textChanged.connect(self.link_changed)
        self.link.returnPressed.connect(self.submit)
        entry.addWidget(self.link, 1)
        self.clear_link = tool("close", "Очистить ссылку", self.link.clear, 30)
        entry.addWidget(self.clear_link)
        self.paste = button("Вставить", "paste", self.paste_link, "quiet", 34)
        entry.addWidget(self.paste)
        sep = frame("divider")
        sep.setFixedSize(1, 22)
        entry.addWidget(sep)
        self.favorite = tool("star", "Запомнить канал", self.new_channel, 34)
        entry.addWidget(self.favorite)
        controls.addWidget(self.field)
        second = row(gap=10)
        self.quality = Choice(QUALITY, data.get("quality"), "quality", 190)
        self.quality.setToolTip("Максимальное разрешение")
        second.addWidget(self.quality)
        mode = data.get("live_mode")
        self.mode = Choice(MODES, MODES[1] if mode == "С начала live" else mode, "clock", 205)
        self.mode.setToolTip("Архив сохраняет игру во время рекламных пауз Twitch, если канал его ведёт.\n"
                             "«Прямой поток» записывает то, что отдаёт Twitch, включая возможные вставки.")
        second.addWidget(self.mode)
        second.addStretch()
        self.queue_button = button("В очередь", "queue", self.enqueue, "", 42, "Добавить в очередь (Ctrl+Enter)")
        second.addWidget(self.queue_button)
        self.submit_button = button("Скачать", "download", self.submit, "primary", 42)
        self.submit_button.setMinimumWidth(142)
        second.addWidget(self.submit_button)
        controls.addLayout(second)
        self.hint = label("", 13, "#ff9bb1")
        self.hint.setWordWrap(True)
        self.hint.hide()
        controls.addWidget(self.hint)
        layout.addWidget(composer)
        layout.addSpacing(25)
        queue_head = row(gap=11)
        queue_head.addWidget(label("Очередь", 21, TEXT, 600))
        self.count = label("0")
        self.count.setFixedHeight(24)
        self.count.setAlignment(CENTER)
        self.count.setStyleSheet("background:#2b253c; color:#c8adff; border-radius:12px; padding:0px 9px; font:600 12px 'Segoe UI';")
        queue_head.addWidget(self.count)
        queue_head.addStretch()
        self.clear_done = button("Убрать готовые", "check", self.clear_completed, "quiet", 34)
        self.start_all = button("Запустить очередь", "play", self.start_next, "primary", 36)
        queue_head.addWidget(self.clear_done)
        queue_head.addWidget(self.start_all)
        layout.addLayout(queue_head)
        layout.addSpacing(15)
        layout.addWidget(line())
        layout.addSpacing(10)
        self.queue_area = ListArea()
        self.queue_empty = self.empty_page("Очередь пуста", "Вставьте ссылку выше или выберите канал слева.")
        layout.addWidget(self.queue_empty, 4)
        layout.addWidget(self.queue_area, 4)
        layout.addSpacing(12)
        self.quality.changed.connect(self.save)
        self.mode.changed.connect(self.save)
        self.mode.changed.connect(self.link_changed)
        self.link_changed()
        return page

    def empty_page(self, title, sub):
        page = QWidget()
        layout = column(page, 6)
        layout.addStretch(4)
        layout.addWidget(picture(inbox()), 0, CENTER)
        layout.addWidget(label(title, 19, TEXT, 600), 0, CENTER)
        layout.addWidget(label(sub, 14, DIM), 0, CENTER)
        layout.addStretch(5)
        return page

    def history_page(self):
        page = QWidget()
        layout = column(page, 20, (32, 36, 32, 20))
        head = row()
        head.addWidget(label("История", 30, TEXT, 700))
        head.addStretch()
        self.clear_history_button = button("Очистить историю", action=self.clear_history, style="quiet")
        head.addWidget(self.clear_history_button)
        layout.addLayout(head)
        self.history_empty = self.empty_page("История пуста", "Здесь появятся последние 100 сохранённых файлов.")
        layout.addWidget(self.history_empty, 1)
        self.history_list = ListArea()
        layout.addWidget(self.history_list, 1)
        return page

    def journal_page(self):
        page = QWidget()
        layout = column(page, 20, (32, 36, 32, 20))
        head = row()
        head.addWidget(label("Журнал", 30, TEXT, 700))
        head.addStretch()
        self.log_area = QPlainTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setMaximumBlockCount(1000)
        head.addWidget(button("Очистить", action=self.log_area.clear, style="quiet"))
        layout.addLayout(head)
        layout.addWidget(self.log_area)
        self.log("StreamNest запущен")
        return page

    def footer(self):
        footer = QWidget()
        panel = column(footer, 0, (32, 0, 32, 0))
        panel.addWidget(line())
        items = row(gap=10, pad=(0, 14, 0, 14))
        items.addWidget(button("Открыть папку", "folder", self.open_folder, "quiet", 34,
                               "Открыть папку загрузок (Ctrl+O)", ACCENT))
        self.path_text = Elided(size=13, color=DIM)
        items.addWidget(self.path_text, 1)
        items.addWidget(tool("pencil", "Изменить папку загрузок", self.change_folder, 32))
        items.addSpacing(14)
        items.addWidget(picture(icon("disk", DIM, 17).pixmap(17, 17)))
        self.free_space = label("", 13, DIM)
        items.addWidget(self.free_space)
        panel.addLayout(items)
        return footer

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "header"):
            self.header.setFixedHeight(min(202, max(136, round(self.height() * .245))))
            compact = self.width() < 1080
            self.rail.setFixedWidth(218 if compact else 242)
            self.queue_button.setText("" if compact else " В очередь")
            self.queue_button.setFixedWidth(44 if compact else 126)
            self.submit_button.setMinimumWidth(128 if compact else 142)

    def go(self, index):
        self.pages.setCurrentIndex(index)
        for i, (b, glyph) in enumerate(self.nav):
            b.setChecked(i == index)
            b.setIcon(icon(glyph, ACCENT if i == index else DIM))
        if index == 0:
            self.link.setFocus()

    def focus_link(self):
        self.go(0)
        self.link.selectAll()

    def eventFilter(self, obj, event):
        if obj is getattr(self, "link", None) and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.field.setProperty("focus", event.type() == QEvent.Type.FocusIn)
            refresh(self.field)
        return super().eventFilter(obj, event)

    def log(self, message):
        self.log_area.appendPlainText(f"{datetime.now():%H:%M:%S}   {message}")

    def save(self):
        data = dict(
            download_dir=str(self.directory), quality=self.quality.value, live_mode=self.mode.value,
            remember_channels=self.auto_save, cookies_file=self.cookies_file, use_cookies=self.use_cookies,
            record_chat=self.record_chat,
            channels=[dict(name=name, url=url) for url, name in self.channels.items()],
            history=self.history,
        )
        try:
            save_settings(self.settings_path, data)
            self.save_failed = False
        except OSError as exc:
            if not self.save_failed:
                self.save_failed = True
                QMessageBox.warning(self, "Настройки", f"Не удалось сохранить настройки.\n{exc}")

    def settings(self):
        dialog = Settings(self)
        if dialog.exec():
            self.directory = Path(dialog.folder.text())
            self.cookies_file = dialog.cookies.text().strip()
            self.auto_save = dialog.remember.isChecked()
            self.record_chat = dialog.record_chat.isChecked()
            self.use_cookies = dialog.use_cookies.isChecked()
            self.update_disk()
            self.update_queue()
            self.save()
        dialog.deleteLater()

    def update_disk(self):
        self.path_text.show_text(str(self.directory))
        try:
            path = self.directory
            while not path.exists() and path.parent != path:
                path = path.parent
            self.free_space.setText("Свободно " + human_size(shutil.disk_usage(path).free))
        except OSError:
            self.free_space.setText("Диск недоступен")

    def change_folder(self):
        selected = directory_dialog(self, self.directory)
        if selected:
            self.directory = Path(selected)
            self.update_disk()
            self.save()

    def open_folder(self):
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, "Папка загрузок", str(exc))
            return
        self.open_local(self.directory)

    def open_local(self, path):
        path = Path(path)
        allowed = (path.is_dir() or path.suffix.lower() in {".mkv", ".mp4", ".webm", ".ts", ".mov"}
                   or path.name.lower().endswith(".chat.txt"))
        if (not path.exists() or not allowed
                or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.absolute())))):
            QMessageBox.warning(self, "Открытие", "Не удалось открыть файл или папку.\n" + str(path))

    def paste_link(self):
        value = QApplication.clipboard().text().strip()
        if not parse_target(value):
            self.notice("Скопируйте ссылку Twitch или имя канала, затем нажмите «Вставить».", True)
            return
        self.link.setText(value)
        self.link.setFocus()

    @staticmethod
    def dropped_target(event):
        mime = event.mimeData()
        value = mime.urls()[0].toString() if mime.urls() else mime.text()
        return parse_target(value)

    def dragEnterEvent(self, event):
        if self.dropped_target(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        target = self.dropped_target(event)
        if target:
            self.use_channel(target.url)
            event.acceptProposedAction()

    def link_changed(self):
        target = parse_target(self.link.text())
        self.hint.hide()
        self.field.setProperty("error", False)
        refresh(self.field)
        live = bool(target and target.live)
        self.mode.setEnabled(target is None or live)
        if live and self.mode.value == MODES[2]:
            self.notice("Прямой поток может содержать рекламу Twitch. Для записи без вставок выберите архив.")
        self.clear_link.setVisible(bool(self.link.text()))
        saved = bool(target and target.url in self.channels)
        self.favorite.setIcon(icon("star", "#ffcf77" if saved else DIM, solid=saved))
        tip = "Изменить закладку" if saved else "Запомнить канал или ссылку"
        self.favorite.setToolTip(tip)
        self.favorite.setAccessibleName(tip)
        self.submit_button.setText(" В очередь" if self.running else (" Записать" if live else " Скачать"))
        self.submit_button.setIcon(icon("queue" if self.running else ("live" if live else "download"), TEXT))
        self.queue_button.setVisible(not self.running)
        self.submit_button.setToolTip("Добавить в конец очереди" if self.running else "Начать (Enter)")

    def notice(self, message, error=False):
        self.hint.setStyleSheet("font-size:13px;color:" + ("#ff9bb1" if error else ACCENT))
        self.hint.setText(message)
        self.hint.show()
        self.field.setProperty("error", error)
        refresh(self.field)

    def new_channel(self):
        target = parse_target(self.link.text())
        if target and target.url in self.channels:
            self.edit_channel(target.url)
        else:
            self.edit_channel("", self.link.text().strip())

    def edit_channel(self, old, initial=""):
        dialog = Bookmark(self, old or initial, self.channels.get(old, ""), bool(old))
        if dialog.exec():
            url = dialog.target.url
            if url != old and url in self.channels:
                self.use_channel(url)
                self.notice("Эта ссылка уже есть в «Моих каналах».")
            else:
                if old and old != url:
                    self.channels.pop(old, None)
                self.channels[url] = dialog.alias.text().strip() or dialog.target.name
                self.channel_search.clear()
                self.show_channels()
                self.use_channel(url)
                self.save()
        dialog.deleteLater()

    def show_channels(self):
        self.channels_list.clear()
        self.channel_rows = {}
        self.channel_search.setVisible(len(self.channels) > 5)
        if len(self.channels) <= 5:
            self.channel_search.clear()
        self.add_channel.setVisible(bool(self.channels))
        if not self.channels:
            empty = QWidget()
            panel = column(empty, 12, (9, 5, 9, 0))
            hint = label("Сохраните канал, чтобы быстро начать запись.", 13, DIM)
            hint.setWordWrap(True)
            panel.addWidget(hint)
            panel.addWidget(button("Добавить канал", "add", self.new_channel, "add", 38, color=ACCENT))
            self.channels_list.items.addWidget(empty)
        for url, name in self.channels.items():
            entry = QWidget()
            entry.setFixedHeight(42)
            layout = row(entry, 3, (7, 0, 1, 0))
            colors = [("#392d59", "#c4a1ff"), ("#243d47", "#71dfdf"), ("#4a2e43", "#ffa8cf"),
                      ("#423429", "#fac687"), ("#293853", "#93baff")]
            bg, fg = colors[sum(map(ord, name)) % len(colors)]
            avatar = label(name[:1].upper())
            avatar.setStyleSheet(f"background:{bg}; color:{fg}; font:700 14px 'Segoe UI'; border-radius:16px")
            avatar.setFixedSize(32, 32)
            avatar.setAlignment(CENTER)
            layout.addWidget(avatar)
            pick = button(name, action=lambda _, u=url: self.use_channel(u), style="channel", height=36, tip=url)
            pick.setText(pick.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 111))
            pick.setSizePolicy(EXPAND, FIXED)
            pick.setMinimumWidth(40)
            layout.addWidget(pick, 1)
            more = tool("more", "Действия с каналом", None, 29)
            more.clicked.connect(lambda _, u=url, w=more: self.channel_menu(u, w))
            layout.addWidget(more)
            self.channels_list.items.addWidget(entry)
            self.channel_rows[url] = entry
        self.filter_channels()

    def filter_channels(self):
        query = self.channel_search.text().casefold().strip()
        for url, widget in self.channel_rows.items():
            widget.setVisible(query in (self.channels[url] + " " + url).casefold())

    def use_channel(self, url):
        self.go(0)
        self.link.setText(url)
        self.link.selectAll()

    def channel_menu(self, url, anchor):
        menu = QMenu(self)
        target = parse_target(url)
        start = menu.addAction("Записать эфир" if target.live else "Скачать")
        copy_link = menu.addAction("Копировать ссылку")
        edit = menu.addAction("Изменить")
        menu.addSeparator()
        delete = menu.addAction("Удалить из списка")
        selected = menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        if selected == start:
            self.use_channel(url)
            self.submit()
        elif selected == copy_link:
            QApplication.clipboard().setText(url)
        elif selected == edit:
            self.edit_channel(url)
        elif selected == delete:
            if ask(self, "Мои каналы", f"Удалить «{self.channels[url]}» из списка?", "Удалить"):
                del self.channels[url]
                self.save()
                self.show_channels()
                self.link_changed()
        menu.deleteLater()

    def show_history(self):
        self.history_list.clear()
        self.history_empty.setVisible(not self.history)
        self.clear_history_button.setVisible(bool(self.history))
        self.history_list.setVisible(bool(self.history))
        for item in self.history:
            card = frame("card")
            layout = row(card, 14, (17, 14, 14, 14))
            layout.addWidget(picture(icon("check", "#78d9ab", 22).pixmap(22, 22)))
            body = column(gap=5)
            body.addWidget(Elided(item["title"], 15, TEXT, 600))
            body.addWidget(Elided(item["time"] + "   ·   " + Path(item["path"]).name, 13, DIM))
            layout.addLayout(body, 1)
            layout.addWidget(tool("play", "Открыть файл", lambda _, f=item["path"]: self.open_local(f)))
            chat_path = item.get("chat_path")
            if isinstance(chat_path, str) and chat_path.endswith(".chat.txt"):
                layout.addWidget(tool("chat", "Открыть чат", lambda _, f=chat_path: self.open_local(f), color=ACCENT))
            layout.addWidget(tool("folder", "Открыть папку", lambda _, f=item["path"]: self.open_local(Path(f).parent)))
            layout.addWidget(tool("link", "Вставить ссылку", lambda _, u=item["url"]: self.use_channel(u)))
            self.history_list.items.addWidget(card)

    def clear_history(self):
        if ask(self, "История", "Очистить историю загрузок? Файлы останутся на диске.", "Очистить"):
            self.history.clear()
            self.show_history()
            self.save()

    def enqueue(self):
        if self.pages.currentIndex() == 0:
            self.add_task(False)

    def submit(self):
        self.add_task(True)

    def add_task(self, now):
        target = parse_target(self.link.text())
        if not target:
            self.notice("Укажите имя канала, ссылку twitch.tv/имя или twitch.tv/videos/123456789.", True)
            self.link.setFocus()
            return
        for task in self.tasks:
            if task.target.url == target.url and task.status not in {"Ошибка", "Готово", "Остановлено"}:
                if now and task.status == "В очереди" and not self.running:
                    self.start(task)
                    self.link.clear()
                else:
                    self.notice("Эта ссылка уже в очереди.")
                    self.queue_area.ensureWidgetVisible(self.cards[task])
                return
        task = Task(target, self.quality.value, target.live and self.mode.value == MODES[1],
                    self.directory, self.cookies_file if self.use_cookies else "",
                    direct=target.live and self.mode.value == MODES[2])
        self.tasks.append(task)
        card = TaskCard(self, task)
        self.queue_area.items.addWidget(card)
        self.cards[task] = card
        if self.auto_save and target.live and target.url not in self.channels:
            self.channels[target.url] = target.name
            self.show_channels()
        self.save()
        self.log("В очереди  ·  " + target.url)
        self.link.clear()
        self.update_queue()
        if now and not self.running:
            self.start(task)
        elif self.running:
            self.notice("Добавлено в очередь. Загрузка начнётся после предыдущих задач.")

    def update_queue(self):
        self.queue_empty.setVisible(not self.tasks)
        self.queue_area.setVisible(bool(self.tasks))
        self.count.setText(str(len(self.tasks)))
        self.clear_done.setVisible(any(t.status == "Готово" for t in self.tasks))
        self.start_all.setVisible(not self.running and any(t.status == "В очереди" for t in self.tasks))
        for card in self.cards.values():
            card.update_task()

    def remove(self, task):
        if self.running and self.running.task is task:
            return
        card = self.cards.pop(task)
        self.tasks.remove(task)
        self.queue_area.items.removeWidget(card)
        card.deleteLater()
        self.update_queue()

    def clear_completed(self):
        for task in self.tasks.copy():
            if task.status == "Готово":
                self.remove(task)

    def start_next(self):
        if self.closing or self.running:
            return
        for task in self.tasks:
            if task.status == "В очереди":
                self.start(task)
                break

    def start(self, task):
        if self.running or self.closing or task not in self.tasks:
            return
        if task.status in ("Ошибка", "Остановлено"):
            task.directory = self.directory
            task.cookies = self.cookies_file if self.use_cookies else ""
            task.quality = self.quality.value
            task.from_start = task.target.live and self.mode.value == MODES[1]
            task.direct = task.target.live and self.mode.value == MODES[2]
        task.record_chat = task.target.live and self.record_chat
        self.running = Transfer(task, self)
        self.running.updated.connect(self.cards[task].update_task)
        self.running.done.connect(self.transfer_done)
        self.running.logged.connect(self.log)
        self.link_changed()
        self.update_queue()
        QTimer.singleShot(0, self.show_current_task)
        self.running.start()

    def show_current_task(self):
        if self.running:
            self.queue_area.ensureWidgetVisible(self.cards[self.running.task], 0, 10)

    def transfer_done(self):
        transfer = self.running
        task = transfer.task
        self.running = None
        transfer.deleteLater()
        if task.status == "Готово":
            self.history.insert(0, dict(title=task.title or task.target.name, path=task.path,
                                        chat_path=task.chat_path,
                                        time=datetime.now().strftime("%d.%m.%Y  %H:%M"), url=task.target.url))
            self.history = self.history[:100]
            self.save()
            self.show_history()
            self.update_disk()
        self.update_queue()
        self.link_changed()
        if self.closing:
            QTimer.singleShot(0, self.close)
        else:
            QTimer.singleShot(0, self.start_next)

    def closeEvent(self, event):
        if self.running or any(t.status == "В очереди" for t in self.tasks):
            if not self.closing:
                if not ask(self, "Выход", "Остановить загрузки и выйти? Очередь не сохранится.", "Выйти"):
                    event.ignore()
                    return
                self.closing = True
            if self.running:
                event.ignore()
                self.setEnabled(False)
                self.running.stop()
                return
        self.save()
        event.accept()


class TaskCard(QWidget):
    def __init__(self, window, task):
        super().__init__()
        self.window = window
        self.task = task
        self.setSizePolicy(EXPAND, FIXED)
        outer = column(self)
        card = frame("card")
        outer.addWidget(card)
        layout = row(card, 14, (16, 15, 15, 15))
        live = task.target.live
        badge = frame("avatar")
        badge.setFixedSize(44, 44)
        if live:
            badge.setStyleSheet("QFrame#avatar {background:#422437;}")
        glyph = icon("live" if live else "video", "#fe89a1" if live else ACCENT, 24)
        column(badge).addWidget(picture(glyph.pixmap(24, 24)), 0, CENTER)
        layout.addWidget(badge)
        body = column(gap=5)
        self.title = Elided("", 15, TEXT, 600)
        body.addWidget(self.title)
        self.detail = Elided("", 13, DIM)
        body.addWidget(self.detail)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(5)
        body.addWidget(self.progress)
        layout.addLayout(body, 1)
        self.status = label()
        layout.addWidget(self.status)
        self.stop = button("Стоп", "stop", self.stop_task, "danger", 34, color="#ff96ac")
        self.start = tool("play", "Начать загрузку", lambda: window.start(task), 34, ACCENT)
        self.retry = tool("history", "Повторить с текущими настройками", lambda: window.start(task), 34, ACCENT)
        self.chat = tool("chat", "Открыть чат", lambda: window.open_local(task.chat_path), 34, ACCENT)
        self.folder = tool("folder", "Открыть папку файла", lambda: window.open_local(Path(task.path).parent), 34)
        self.remove = tool("close", "Убрать из очереди", lambda: window.remove(task), 34)
        for b in (self.start, self.retry, self.stop, self.chat, self.folder, self.remove):
            layout.addWidget(b)
        self.update_task()

    def stop_task(self):
        if self.window.running and self.window.running.task is self.task:
            self.window.running.stop()

    def update_task(self):
        job = self.window.running
        t = self.task
        active = job is not None and job.task is t
        self.title.show_text(t.title or t.target.name)
        quality = t.quality if t.quality != QUALITY[0] else "Лучшее"
        info = f"{t.target.kind}   ·   {quality}"
        if t.target.live and t.status == "В очереди":
            info += "   ·   " + t.mode
            if self.window.record_chat:
                info += "   ·   С чатом"
        if t.detail:
            info += "   ·   " + t.detail
        if t.chat_detail:
            info += "   ·   " + t.chat_detail
        self.detail.show_text(t.detail if t.status == "Ошибка" else info)
        self.progress.setVisible(active and t.percent >= 0)
        self.progress.setValue(max(0, t.percent))
        self.status.setText(f"{t.percent} %" if active and t.percent >= 0 else t.status)
        color = {"Готово": "#72dbac", "Ошибка": "#ff8aa4", "Запись": "#ff8aa4"}.get(t.status, ACCENT if active else DIM)
        self.status.setStyleSheet(f"font-size:13px; font-weight:600; color:{color};")
        self.start.setVisible(not job and t.status == "В очереди")
        self.retry.setVisible(not job and t.status in {"Остановлено", "Ошибка"})
        self.stop.setVisible(active and not job.stopping)
        self.chat.setVisible(bool(t.chat_path) and not active)
        self.folder.setVisible(t.status == "Готово")
        self.remove.setVisible(not active)


def application():
    app = QApplication(sys.argv)
    app.setApplicationName("StreamNest")
    app.setStyle("Fusion")
    palette = app.palette()
    for role, value in [("PlaceholderText", "#9493aa"), ("Window", "#101016"), ("WindowText", TEXT),
                        ("Button", "#292935"), ("ButtonText", TEXT), ("Base", "#191923"),
                        ("Text", TEXT), ("Highlight", "#7248cb"), ("HighlightedText", "#ffffff")]:
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(value))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    return app


def self_test(app):
    """Offline startup check. Leave the user's settings untouched."""
    from tempfile import TemporaryDirectory
    from PySide6.QtCore import QProcess
    from PySide6.QtNetwork import QSslSocket
    from chat_recorder import ChatRecorder
    from live_archive import archive_position
    from stream_core import download_args

    if not QSslSocket.supportsSsl():
        return 6
    channel = Task(parse_target("example"), QUALITY[0], False, DEFAULT_DIR)
    if "--live-from-start" not in download_args(channel):
        return 7
    example = ("#EXTM3U\n#EXT-X-PLAYLIST-TYPE:EVENT\n#EXT-X-PROGRAM-DATE-TIME:1970-01-01T00:00:00Z\n"
               "#EXTINF:10,\none.ts\n#EXTINF:10,\ntwo.ts\n")
    if archive_position(example, 14) != (1, 10):
        return 8

    with TemporaryDirectory() as scratch:
        window = Window(Path(scratch) / "settings.json")
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.show()
        app.processEvents()
        if window.grab().isNull() or window.pages.widget(0).cover.isNull():
            return 1
        settings = Settings(window)
        if settings.record_chat.isChecked():
            return 9
        chat = ChatRecorder("example")
        chat.handle("@id=test;tmi-sent-ts=64000 :user!test PRIVMSG #example :Привет")
        chat.attach(str(Path(scratch) / "example.mkv"), 2)
        chat.close()
        if chat.count != 1 or chat.destination.read_text(encoding="utf-8") != "[00:01:02] user: Привет\n":
            return 10
        window.link.setText("https://www.twitch.tv/videos/123")
        if window.mode.isEnabled():
            return 2
        window.enqueue()
        if len(window.tasks) != 1 or window.tasks[0].target.kind != "VOD":
            return 2
        window.remove(window.tasks[0])
        window.close()
        ffmpeg = ffmpeg_path()
        ytdlp = ytdlp_command()
        if not ffmpeg or not ytdlp:
            return 3
        for command, expected in (([ffmpeg, "-version"], b"ffmpeg version"),
                                  ([*ytdlp, "--ignore-config", "--list-extractors"], b"twitch:stream")):
            proc = QProcess()
            proc.start(command[0], command[1:])
            if not proc.waitForFinished(30000) or proc.exitCode() != 0:
                return 4
            if expected not in bytes(proc.readAllStandardOutput()).lower():
                return 5
        return 0


if __name__ == "__main__":
    app = application()
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test(app))
    window = Window()
    window.show()
    sys.exit(app.exec())
