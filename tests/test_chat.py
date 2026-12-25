"""Offline tests for the Twitch chat sidecar and the recording preference."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from chat_recorder import ChatRecorder
from stream_core import Task, Transfer, parse_target
from twitch_downloader import Window, application


class ChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or application()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.video = self.root / "Эфир.mkv"
        self.path = self.video.with_suffix(".chat.txt")
        self.chat = ChatRecorder("Example")
        self.addCleanup(self.chat.close)

    def test_subscribe_and_heartbeat(self):
        with patch.object(self.chat, "send") as send:
            self.chat.handle(":tmi.twitch.tv 001 guest :Welcome")
            send.assert_called_once_with("JOIN #example")
            self.chat.handle("PING :tmi.twitch.tv")
            send.assert_called_with("PONG :tmi.twitch.tv")

    def test_pending_messages_use_video_time(self):
        line = (r"@display-name=Имя\sФамилия;tmi-sent-ts=3723456;id=1 "
                ":name!user PRIVMSG #example :Привет: мир 👋")
        self.chat.handle(line)
        self.assertFalse(self.path.exists())
        self.chat.attach(str(self.video), 62)
        self.chat.handle(line)
        self.chat.handle("@tmi-sent-ts=3724000 :nick!test PRIVMSG #example :\x01ACTION танцует\x01")
        self.assertEqual(self.path.read_text(encoding="utf-8"),
                         "[01:01:01] Имя Фамилия: Привет: мир 👋\n[01:01:02] nick: /me танцует\n")
        self.assertEqual(self.chat.count, 2)

    def test_ignores_unrelated_data_and_stop(self):
        self.chat.attach(str(self.video), 10)
        self.chat.handle("@tmi-sent-ts=9000 :user PRIVMSG #example :before the video")
        self.chat.handle(":user PRIVMSG #other :wrong room")
        self.chat.handle(":server NOTICE #example :example notice")
        self.chat.handle("bad input")
        self.chat.close()
        self.chat.handle(":user PRIVMSG #example :too late")
        self.assertFalse(self.path.exists())

    def test_reconnect_keeps_file_and_deduplicates(self):
        self.chat.attach(str(self.video), 10)
        line = "@id=1;tmi-sent-ts=12000 :user PRIVMSG #example :hello"
        self.chat.handle(line)
        self.chat.handle(":tmi.twitch.tv RECONNECT")
        self.assertTrue(self.chat.reconnect.isActive())
        self.chat.reconnect.stop()
        self.chat.handle(":tmi.twitch.tv ROOMSTATE #example")
        self.chat.handle(line)
        self.chat.handle(line.replace("id=1", "id=2"))
        self.chat.close()
        self.assertFalse(self.chat.watchdog.isActive())
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 2)
        self.assertIn("пропусками", self.chat.state)

    def test_no_overwrite_or_video_abort(self):
        self.path.write_text("keep", encoding="utf-8")
        task = Task(parse_target("example"), "720p", False, self.root, record_chat=True)
        worker = Transfer(task)
        worker.chat = self.chat
        self.chat.changed.connect(worker.update_chat)
        self.chat.attach(str(self.video), 10)
        self.chat.handle(":user PRIVMSG #example :test")
        self.assertTrue(self.chat.closed)
        self.assertIn("Ошибка", task.chat_detail)
        self.assertFalse(task.chat_path)
        self.assertFalse(worker.ended)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "keep")

    def test_chat_time_for_each_recording_mode(self):
        for direct, from_start, index, origin in (
            (True, False, None, 1000), (False, False, 8, 990), (False, True, 0, 100),
        ):
            with self.subTest(direct=direct, from_start=from_start):
                task = Task(parse_target("example"), "720p", from_start, self.root,
                            direct=direct, record_chat=True)
                worker = Transfer(task)
                worker.clicked_at = 1000
                worker.archive_epoch = 990 if index == 8 else None
                worker.chat = ChatRecorder("example", worker)
                worker.chat.handle("@tmi-sent-ts=1012000 :viewer PRIVMSG #example :hello")
                with patch.object(worker.proc, "start"):
                    worker.launch_ffmpeg({"url": "https://example.org/live", "timestamp": 100}, index)
                worker.chat.close()
                self.assertEqual(worker.chat.origin, origin)
                self.assertEqual(worker.chat.destination, Path(task.path).with_suffix(".chat.txt"))
                self.assertEqual(worker.chat.count, 1)

    def test_toggle_is_saved_and_vod_skips_chat(self):
        path = self.root / "settings.json"
        window = Window(path)
        self.assertFalse(window.record_chat)

        def enable_chat():
            dialog = self.app.activeModalWidget()
            dialog.record_chat.setChecked(True)
            dialog.accept()

        QTimer.singleShot(0, enable_chat)
        window.settings()
        window.close()
        restored = Window(path)
        self.assertTrue(restored.record_chat)
        restored.directory = self.root
        with patch("stream_core.ytdlp_command", return_value=["test"]), \
                patch("stream_core.ffmpeg_path", return_value="ffmpeg"), \
                patch("stream_core.QProcess.start"), patch.object(ChatRecorder, "start") as start:
            for url in ("https://twitch.tv/videos/123", "https://clips.twitch.tv/Example"):
                restored.link.setText(url)
                restored.submit()
                start.assert_not_called()
                restored.running.end("Остановлено", "")
            restored.link.setText("example")
            restored.submit()
            start.assert_called_once()
            restored.running.end("Остановлено", "")
        restored.close()


if __name__ == "__main__":
    unittest.main()
