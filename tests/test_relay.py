from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from feedback_relay import agents
from feedback_relay.inbox import EXAMPLE, Inbox, make_draft, message_header


class RelayTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="测试接力 ")
        self.addCleanup(area.cleanup)
        self.root = Path(area.name).resolve()
        self.inbox = Inbox(self.root / "收件箱")
        self.now = datetime(2026, 12, 9, 11, 0).astimezone()

    def add(self, text=EXAMPLE, agent="Codex", source="企业微信"):
        return self.inbox.add(source, text, str(self.root), agent, now=self.now)

    def test_status_filter_precedes_limit_and_combines_with_search(self):
        original, _ = self.add()
        latest, _ = self.inbox.add("钉钉", "另一条反馈", str(self.root), "Codex",
                                   now=self.now + timedelta(seconds=10))
        self.inbox.mark_open_requested(latest, str(self.root), "Codex")
        self.assertEqual(self.inbox.recent(limit=1, status="pending")[0].id, original)
        self.assertEqual(self.inbox.recent("钉钉", status="opened")[0].id, latest)
        self.assertFalse(self.inbox.recent("企业微信", status="opened"))

    def test_source_text_is_kept_separate_from_instruction(self):
        self.add(EXAMPLE + "\n@其他用户\n> 已引用的聊天")
        item = self.inbox.recent()[0]
        self.assertEqual(item.sender, "演示甲")
        self.assertEqual(item.sent_at, "2026-12-09 10:32")
        self.assertEqual(item.title, "演示图表导出时请保留图例。")
        self.assertEqual(make_draft(item), item.text)
        self.assertEqual(make_draft(item, prompt="  \n"), item.text)
        self.assertEqual(make_draft(item, prompt="写验收标准"), "写验收标准\n\n" + item.text)
        self.assertEqual(message_header("明天 10:00\n回来看", self.now), ("", ""))
        self.assertEqual(message_header("某人 2026-04-31 11:01\n问题", self.now), ("", ""))
        self.assertEqual(message_header("某人 昨天 11:01\n问题", self.now)[1], "2026-12-08 11:01")

    def test_repeated_trigger_preserves_one_row_even_with_concurrent_writers(self):
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _: self.add(), range(10)))
        self.assertEqual(len({item_id for item_id, _ in results}), 1)
        self.assertEqual(sum(created for _, created in results), 1)
        self.assertTrue(self.inbox.add(
            "企业微信", EXAMPLE, str(self.root), "Codex", now=self.now + timedelta(seconds=31)
        )[1])
        self.assertTrue(self.add(source="飞书")[1])

    def test_search_and_settings_survive_restart(self):
        item_id, _ = self.add()
        self.inbox.save_settings(workspace=str(self.root), agent="Pi")
        self.inbox.mark_open_requested(item_id, str(self.root), "Claude Code")
        other = Inbox(self.inbox.directory)
        self.assertEqual(other.settings()["agent"], "Pi")
        self.assertEqual(other.recent("导出")[0].id, item_id)
        self.assertEqual(other.recent(item_id[:8])[0].agent, "Claude Code")
        self.assertEqual(other.recent("并不存在"), [])
        self.assertIsNotNone(other.recent()[0].opened_at)

    def test_unusable_capture_is_rejected(self):
        for text in ("\r\n \t", "\x00", "坏\x00消息", "超" * 100_001):
            with self.subTest(length=len(text)), self.assertRaises(ValueError):
                self.add(text)
        self.assertEqual(self.inbox.recent(), [])

    def test_small_codex_draft_carries_project_and_source_text(self):
        self.add("导出失败 & #50")
        item = self.inbox.recent()[0]
        with patch.object(agents.os, "startfile", create=True) as launch:
            agents.open_feedback(self.inbox, item)
        url = urlsplit(launch.call_args.args[0])
        self.assertEqual((url.scheme, url.netloc, url.path), ("codex", "threads", "/new"))
        self.assertEqual(parse_qs(url.query)["path"], [str(self.root)])
        self.assertEqual(parse_qs(url.query)["prompt"], [make_draft(item)])

    def test_large_codex_draft_opens_a_bounded_link_to_the_complete_file(self):
        self.add("测试长文 " * 1600)
        item = self.inbox.recent()[0]
        with patch.object(agents.os, "startfile", create=True) as launch:
            agents.open_feedback(self.inbox, item)
        url = launch.call_args.args[0]
        draft = self.inbox.directory / "drafts" / f"{item.id}.md"
        self.assertLessEqual(len(url), agents.MAX_CODEX_URI)
        self.assertIn(str(draft), parse_qs(urlsplit(url).query)["prompt"][0])
        self.assertEqual(draft.read_text(encoding="utf-8"), make_draft(item))

    def test_target_errors_leave_feedback_retryable(self):
        self.add()
        item = self.inbox.recent()[0]
        with patch.object(agents.os, "startfile", create=True, side_effect=OSError):
            with self.assertRaisesRegex(OSError, "Windows 无法打开"):
                agents.open_feedback(self.inbox, item)
        with self.assertRaisesRegex(ValueError, "目录不存在"):
            agents.open_feedback(self.inbox, replace(item, workspace=str(self.root / "不存在")))
        self.assertIsNone(self.inbox.recent()[0].opened_at)

    def test_cli_launch_passes_only_a_safe_file_reference(self):
        self.add("客户原文 & echo test", agent="Claude Code")
        item = self.inbox.recent()[0]
        with (
            patch.object(agents, "agent_command", return_value=["claude.exe"]),
            patch.object(agents.subprocess, "Popen") as launch,
            patch.object(agents.subprocess, "CREATE_NEW_CONSOLE", create=True, new=16),
        ):
            agents.open_feedback(self.inbox, item)
        args, kwargs = launch.call_args
        self.assertEqual(args[0][0], "claude.exe")
        self.assertNotIn("客户原文", args[0][1])
        self.assertIs(kwargs["shell"], False)
        self.assertEqual(kwargs["cwd"], self.root)
        self.assertIn("客户原文 & echo test", (self.inbox.directory / "drafts" / f"{item.id}.md")
                      .read_text(encoding="utf-8"))

    def test_resolves_pi_from_official_npm_shim_without_a_batch_shell(self):
        folder = self.root / "node_modules" / "@earendil-works" / "pi-coding-agent"
        script = folder / "dist" / "bundle" / "cli.js"
        script.parent.mkdir(parents=True)
        script.touch()
        (folder / "package.json").write_text(json.dumps({"bin": {"pi": "dist/bundle/cli.js"}}))
        for shim_dir in (self.root, self.root / "node_modules" / ".bin"):
            with self.subTest(shim_dir=shim_dir), patch.object(agents.shutil, "which", side_effect={
                "node.exe": "node.exe", "pi.cmd": str(shim_dir / "pi.cmd"), "pi.exe": None,
            }.get):
                self.assertEqual(agents.agent_command("Pi"), ["node.exe", str(script)])


if __name__ == "__main__":
    unittest.main()
