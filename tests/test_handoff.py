"""验证聊天触发、语言持久化和托盘交办，不启动真实智能体。"""

import ctypes
from dataclasses import replace
from pathlib import Path
from queue import Queue
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from feedback_relay.inbox import Inbox
from feedback_relay.settings import load_settings

if sys.platform == "win32":
    from feedback_relay import capture_win as win
    from feedback_relay.desktop import Bridge, Desktop
    from feedback_relay.language import resolve


@unittest.skipUnless(sys.platform == "win32", "Windows desktop")
class HandoffTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.box = Inbox(self.root)
        self.app = Desktop(self.box)
        self.api = Bridge(self.app)
        self.app.config, self.project = self.app.config.with_project("", "示例", temp.name, "Codex")
        self.app.config = replace(self.app.config, language="zh")
        self.app.window = Mock()

    def test_system_language_and_explicit_override(self):
        with patch("feedback_relay.language.ctypes.windll.kernel32.GetUserDefaultUILanguage", return_value=0x409):
            self.assertEqual(resolve("system"), "en")
            self.assertEqual(resolve("zh"), "zh")
        with patch("feedback_relay.language.ctypes.windll.kernel32.GetUserDefaultUILanguage", return_value=0x804):
            self.assertEqual(resolve("system"), "zh")
        self.api.action("language", {"value": "en"})
        self.assertEqual(load_settings(self.box).language, "en")
        item = self.app.add("飞书", "原文 <script>")
        draft = self.api.detail(item["id"])["draft"]
        self.assertEqual(draft, "原文 <script>")
        self.assertEqual(self.api.records("Feishu")[0]["source"], "飞书")
        self.assertIn("error", self.api.action("language", {"value": "bad"}))
        self.assertEqual(self.app.config.language, "en")

    @patch("feedback_relay.agents.os.startfile")
    def test_raw_optional_prompt_and_single_message_override(self, launch):
        def prefill():
            return parse_qs(urlsplit(launch.call_args.args[0]).query)["prompt"][0]

        raw = "演示星图的网格线可以调细一些吗？"
        self.app.add("企业微信", raw, auto=True)
        self.assertEqual(prefill(), raw)
        self.api.action("prompt", {"value": "  整理成验收标准  "})
        self.assertEqual(load_settings(self.box).prompt, "整理成验收标准")
        text = "希望可以批量导出 & 分享"
        key = self.app.add("企业微信", text, auto=True)["id"]
        self.assertEqual(prefill(), "整理成验收标准\n\n" + text)
        for prompt in ("", "列出待确认的问题"):
            self.api.action("deliver", {"id": key, "project": self.project.id, "prompt": prompt})
            self.assertEqual(prefill(), self.api.detail(key, prompt)["draft"])
            self.assertEqual(prefill(), (prompt + "\n\n" if prompt else "") + text)
        self.assertEqual(self.api.detail(key)["draft"], "整理成验收标准\n\n" + text)
        self.api.action("prompt", {"value": ""})
        self.assertEqual(load_settings(self.box).prompt, "")
        self.assertEqual(self.api.detail(key)["draft"], text)

    @patch("feedback_relay.desktop.open_feedback")
    def test_direct_and_duplicate(self, launch):
        self.assertEqual(self.app.config.capture_mode, "middle")
        for _ in range(2):
            self.app.add("企业微信", "duplicate", auto=True)
        launch.assert_called_once()
        self.assertEqual(launch.call_args.args[1].workspace, str(self.root))
        self.assertIsNotNone(self.box.recent()[0].opened_at)

    @patch("feedback_relay.desktop.open_feedback")
    def test_cli_requires_opt_in_or_explicit_choice(self, launch):
        self.app.config, cli = self.app.config.with_project("", "CLI", str(self.root.parent), "Pi")
        self.app.config = replace(self.app.config, default_id=cli.id)
        self.app.add("飞书", "first", auto=True)
        self.app.add("飞书", "second", auto=True, choice="")
        launch.assert_not_called()
        self.app.add("飞书", "third", auto=True, choice=cli.id)
        self.assertEqual(launch.call_args.args[1].agent, "Pi")
        self.app.config = replace(self.app.config, launch_cli=True)
        self.app.add("飞书", "fourth", auto=True)
        self.assertEqual(launch.call_count, 2)

    @patch("feedback_relay.desktop.open_feedback", side_effect=OSError("failed"))
    def test_failed_handoff_and_save_only_are_recoverable(self, launch):
        result = self.app.add("钉钉", "test", auto=True)
        self.assertIn("failed", result["message"])
        self.assertIsNone(self.box.item(result["id"]).opened_at)
        self.app.config = replace(self.app.config, auto_open=False)
        self.app.add("钉钉", "another", auto=True)
        launch.assert_called_once()
        self.assertEqual(len(self.box.recent()), 2)

    @patch("feedback_relay.agents.os.startfile")
    def test_slack_capture_uses_its_project_and_preserves_the_selection(self, launch):
        self.app.config, slack_project = self.app.config.with_project("", "Slack 项目", str(self.root.parent), "Codex")
        sources = tuple(replace(s, project_id=slack_project.id) if s.name == "Slack" else s
                        for s in self.app.config.sources)
        self.app.config = replace(self.app.config, sources=sources)
        self.app.listener = win.Listener(Queue(), clients=self.app.config.clients)
        raw = "Please add CSV export\n保留自定义字段 & emoji 🎉"
        request = win.CaptureRequest(10, "Slack")
        with patch("feedback_relay.desktop.read_selection", return_value=raw):
            self.app.process(request)
        query = parse_qs(urlsplit(launch.call_args.args[0]).query)
        self.assertEqual(query["prompt"], [raw])
        self.assertEqual(query["path"], [slack_project.directory])
        record, = self.api.records("Slack")
        self.assertEqual(record["source"], "Slack")
        self.assertEqual(self.api.detail(record["id"])["draft"], raw)

    def test_recorder_retains_plain_wecom_click(self):
        queue = Queue()
        hook = win.Listener(queue, middle=True)
        point = win.wt.POINT(40, 50)
        ptr = ctypes.addressof(point)
        with (patch.object(win, "_at_point", return_value=1), patch.object(win, "_ancestor", return_value=1),
              patch.object(win, "foreground", return_value=1), patch.object(win, "_next_hook", return_value=0),
              patch.object(win, "recorder_running", return_value=True), patch.object(win, "_key_state") as key,
              patch.object(win, "executable", return_value="wxwork.exe") as exe):
            key.return_value = 0
            self.assertEqual(hook._on_mouse(0, win._WM_MBUTTONDOWN, ptr), 0)
            self.assertEqual(hook._on_mouse(0, win._WM_MBUTTONUP, ptr), 0)
            self.assertTrue(queue.empty())
            key.return_value = 0x8000
            self.assertEqual(hook._on_mouse(0, win._WM_MBUTTONDOWN, ptr), 1)
            hook._on_mouse(0, win._WM_MBUTTONUP, ptr)
            self.assertEqual(queue.get_nowait().source, "企业微信")
            key.return_value = 0
            for filename, source in (("feishu.exe", "飞书"), ("slack.exe", "Slack")):
                exe.return_value = filename
                hook._on_mouse(0, win._WM_MBUTTONDOWN, ptr)
                hook._on_mouse(0, win._WM_MBUTTONUP, ptr)
                self.assertEqual(queue.get_nowait().source, source)
            exe.return_value = "another.exe"
            self.assertEqual(hook._on_mouse(0, win._WM_MBUTTONDOWN, ptr), 0)
