"""使用合成图片验证企业微信剪贴板与交办，不接触用户的聊天或剪贴板。"""
from base64 import b64encode
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from PIL import Image

from feedback_relay.agents import open_feedback
from feedback_relay.images import MARK, MISSING, MAX_IMAGES, Selection, parse_selection, png, preview
from feedback_relay.inbox import Inbox, make_draft


def sample(color, fmt="PNG"):
    data = BytesIO()
    Image.new("RGB", (48, 32), color).save(data, fmt)
    return data.getvalue()


def html_image(data):
    return '<img src="data:image/png;base64,' + b64encode(data).decode() + '">'


class ImageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.box = Inbox(self.root)
        self.red = sample("red")
        self.blue = sample("blue")

    def add(self, selection):
        return self.box.add("企业微信", selection, str(self.root), "Codex")

    def test_html_byte_offsets_and_order(self):
        fragment = ("之前" + html_image(self.red) + "之后" + html_image(self.blue)).encode()
        header = b"Version:1.0\r\nStartFragment:%010d\r\nEndFragment:%010d\r\n"
        before = ("不选中" + html_image(self.blue)).encode()
        start = len(header % (0, 0)) + len(before)
        html = header % (start, start + len(fragment)) + before + fragment + b"<img>"
        selection = parse_selection("之前之后", html=html, bitmap=self.red)
        self.assertEqual(selection.text, f"之前{MARK}之后{MARK}")
        self.assertEqual(selection.images, (png(self.red), png(self.blue)))
        key, _ = self.add(selection)
        item = Inbox(self.root).item(key)
        self.assertEqual([Path(p).read_bytes() for p in item.images], list(selection.images))
        self.assertTrue(preview(item.images[0]).startswith("data:image/png;base64,"))
        self.assertIn("之前[图片 1]之后[图片 2]", make_draft(item))
        self.assertIn("[Image 2] " + item.images[1], make_draft(item, "en"))

    def test_file_and_bitmap_variants(self):
        first = self.root / "错误 截图.png"
        first.write_bytes(self.red)
        second = self.root / "2.jpg"
        second.write_bytes(sample("blue", "JPEG"))
        rich = parse_selection("演示甲 2026-12-09 10:32\r\n[图片]和[图片]", files=[first, second])
        self.assertEqual(rich.images, (png(self.red), png(second.read_bytes())))
        self.assertEqual(self.box.item(self.add(rich)[0]).sender, "演示甲")
        dib = sample("red", "BMP")[14:]
        self.assertEqual(parse_selection("", bitmap=dib), Selection(MARK, (png(self.red),)))
        self.assertEqual(parse_selection("说明", bitmap=self.red).text, "说明\n" + MARK)
        self.assertEqual(parse_selection("[图片]", rtf=b"{\\pict\\pngblip " + self.red.hex().encode() + b"}").images,
                         (png(self.red),))

    def test_html_path_policy_and_malformed_image(self):
        file = self.root / "中文.png"
        file.write_bytes(self.red)
        html = f'<img src="{file.as_uri()}">'.encode()
        self.assertEqual(parse_selection("", html=html).images, (None,))
        with patch("feedback_relay.images.cache_roots", return_value=[self.root]):
            self.assertEqual(parse_selection("", html=html).images, (png(self.red),))
            if sys.platform == "win32":
                for local_uri in ("file:///" + str(file), "file://" + file.as_posix()):
                    html = f'<img src="{local_uri}">'.encode()
                    self.assertEqual(parse_selection("", html=html).images, (png(self.red),))
        for src in ("https://example.invalid/a.png", "file://server/share/x.png", "data:image/png;base64,xxx"):
            self.assertEqual(parse_selection("abc", html=f'<img src="{src}">'.encode()).images, (None,))
        self.assertRaises(ValueError, parse_selection, "[图片]" * (MAX_IMAGES+1))

    def test_multiformat_copy_recovers_second_image_from_rtf(self):
        rtf = b"".join(b"{\\pict\\pngblip " + img.hex().encode() + b"}" for img in (self.red, self.blue))
        file = self.root / "仅第二张.png"
        file.write_bytes(self.blue)
        selection = parse_selection("前[图片]后[图片]", bitmap=self.red, files=[file], rtf=rtf)
        self.assertEqual(selection.images, (png(self.red), png(self.blue)))
        self.assertEqual(selection.text, "前" + MARK + "后" + MARK)

    def test_identity_depends_on_image_and_order(self):
        one = parse_selection("错误", bitmap=self.red)
        two = parse_selection("错误", bitmap=self.blue)
        key, created = self.add(one)
        self.assertTrue(created)
        self.assertEqual(self.add(one), (key, False))
        self.assertTrue(self.add(two)[1])
        self.assertTrue(self.add("错误")[1])

    def test_partial_write_rolls_back_database_and_image(self):
        original = self.box._write_image

        def fail_second(key, slot, data):
            if slot == 2:
                raise OSError("disk full")
            original(key, slot, data)

        with patch.object(self.box, "_write_image", side_effect=fail_second):
            self.assertRaises(OSError, self.add, Selection(MARK * 2, (self.red, self.blue)))
        self.assertFalse(self.box.recent())
        self.assertFalse(list(self.root.rglob("*.png")))

    @patch("feedback_relay.agents.attach_to_draft")
    @patch("feedback_relay.agents.os.startfile", create=True)
    def test_codex_draft_uses_native_attachments(self, launch, attach):
        item = self.box.item(self.add(parse_selection("导出失败[图片]", bitmap=self.red))[0])
        open_feedback(self.box, item)
        prompt = parse_qs(urlsplit(launch.call_args.args[0]).query)["prompt"][0]
        attach.assert_called_once_with(prompt, "导出失败", item.images)
        self.assertFalse((self.root / "drafts").exists())
        Path(item.images[0]).unlink()
        self.assertRaises(ValueError, open_feedback, self.box, item)
        launch.assert_called_once()

    @patch("feedback_relay.agents.attach_to_draft")
    @patch("feedback_relay.agents.os.startfile", create=True)
    def test_image_only_long_caption_and_missing_slots(self, launch, attach):
        for text, images, prompt, expected in (
            (MARK, (self.red,), "", ""),
            (MARK, (self.red,), "描述图片", "描述图片"),
            (MARK + "\n请看[图片 1]\n\n下一段", (self.red,), "", "请看[图片 1]\n\n下一段"),
            ("说明\n\n下一段\n" + MARK, (self.red,), "请分析", "请分析\n\n说明\n\n下一段"),
            ("问题" + MARK + "\n处理结果" + MARK, (self.red, self.blue), "", "问题[图片 1]\n处理结果[图片 2]"),
            ("长" * 2000 + MARK * 2, (None, self.red), "", "长" * 2000 + "[图片 1 · 未采集][图片 2]"),
        ):
            with self.subTest(prompt=prompt, slots=len(images)):
                item = self.box.item(self.add(Selection(text, images))[0])
                open_feedback(self.box, item, prompt=prompt)
                marker = parse_qs(urlsplit(launch.call_args.args[0]).query)["prompt"][0]
                attach.assert_called_with(marker, expected, tuple(p for p in item.images if p))
        self.assertFalse((self.root / "drafts").exists())

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop")
    def test_missing_images_use_available_content_and_allow_repair(self):
        from feedback_relay.desktop import Desktop, Bridge
        from dataclasses import replace

        app = Desktop(self.box)
        app.config, _ = app.config.with_project("", "工作区", str(self.root), "Codex")
        app.config = replace(app.config, language="zh")
        with (patch("feedback_relay.agents.os.startfile") as launch,
              patch("feedback_relay.agents.attach_to_draft") as attach):
            result = app.add("企业微信", parse_selection("错误[图片]"), auto=True)
            self.assertTrue(result["launched"])
            draft = parse_qs(urlsplit(launch.call_args.args[0]).query)["prompt"][0]
            self.assertEqual(draft, "错误[图片 1 · 未采集]")
            key = result["id"]
            self.box.fill_image(key, 1, png(self.red))
            self.assertTrue(Bridge(app).detail(key)["previews"][0])
            self.assertRaises(ValueError, self.box.fill_image, key, 1, png(self.blue))
            self.assertRaises(ValueError, self.box.fill_image, "../data", 1, png(self.red))
            partial = Selection("说明" + MARK + "后" + MARK, (png(self.blue), None))
            result = app.add("企业微信", partial, auto=True)
            self.assertTrue(result["launched"])
            item = self.box.item(result["id"])
            self.assertEqual(attach.call_args.args[2], (item.images[0],))
            self.assertIn(item.images[0], make_draft(item))
            self.assertIn("说明[图片 1]后[图片 2 · 未采集]", make_draft(item))
            for text in ("[图片]", "演示甲 2026-12-09 10:32\n[图片]"):
                result = app.add("企业微信", parse_selection(text), auto=True)
                self.assertEqual(result["message"], MISSING)
                self.assertRaisesRegex(ValueError, "未取得图片内容", app.deliver, result["id"], app.config.default_project)
            self.assertEqual(launch.call_count, 2)
            attach.side_effect = ValueError("timeout")
            failure = app.add("企业微信", Selection("重试" + MARK, (png(self.red),)), auto=True)
            self.assertNotIn("launched", failure)
            self.assertIsNone(self.box.item(failure["id"]).opened_at)

    @unittest.skipUnless(sys.platform == "win32", "Windows clipboard")
    def test_late_image_format_is_read_from_same_copy(self):
        from feedback_relay import capture_win as win
        with (patch.object(win, "foreground", return_value=1), patch.object(win, "_key_state", return_value=0),
              patch.object(win, "_key_event"), patch.object(win, "_clipboard_owner", return_value=1),
              patch.object(win, "_process_id", return_value=7),
              patch.object(win, "_sequence", side_effect=[1,2,2,2,3,3,3]),
              patch.object(win, "_read_clipboard", side_effect=[("说明[图片]", {}), ("说明[图片]", {"bitmap": self.red})])):
            item = win.read_selection(win.CaptureRequest(1, "企业微信"))
            self.assertEqual(item.images, (png(self.red),))

    @unittest.skipUnless(sys.platform == "win32", "Windows clipboard")
    def test_read_selection_is_scoped_and_checks_owner(self):
        from feedback_relay import capture_win as win
        with (patch.object(win, "foreground", return_value=1), patch.object(win, "_key_state", return_value=0),
              patch.object(win, "_key_event"), patch.object(win, "_clipboard_owner", return_value=1),
              patch.object(win, "_process_id", side_effect=lambda hwnd: hwnd),
              patch.object(win, "_sequence", side_effect=[1,2,2,2,3,4,4,5,6]),
              patch.object(win, "_read_clipboard", side_effect=[("测试", {"bitmap": self.red}), ("text", {})]) as read):
            item = win.read_selection(win.CaptureRequest(1, "企业微信"))
            self.assertEqual(item.images, (png(self.red),))
            read.assert_called_with(True)
            self.assertEqual(win.read_selection(win.CaptureRequest(1, "飞书")), "text")
            read.assert_called_with(False)
            win._clipboard_owner.return_value = 2
            self.assertEqual(win.read_selection(win.CaptureRequest(1, "企业微信")), "")
            self.assertEqual(read.call_count, 2)
