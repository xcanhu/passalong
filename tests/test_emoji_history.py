"""用旧版的图片位置验证历史预览、交办和补图。"""

from dataclasses import replace
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from feedback_relay.images import MARK, Selection
from feedback_relay.inbox import Inbox, make_draft


class EmojiHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.inbox = Inbox(self.root)
        image = BytesIO()
        Image.new("RGB", (12, 8), "red").save(image, format="PNG")
        self.png = image.getvalue()

    def add(self, text, images, *, legacy=True):
        key, _ = self.inbox.add("企业微信", Selection(text, images), str(self.root), "Codex")
        if legacy:
            with self.inbox.connect() as con:
                con.execute("UPDATE feedback SET image_layout_version=0 WHERE id=?", (key,))
        return key

    def test_old_placeholder_is_filtered_without_changing_stored_text_or_slots(self):
        old = f"请查看[破涕为笑]{MARK}\n{MARK}"
        key = self.add(old, (None, self.png))
        item = self.inbox.item(key)
        path = self.root / "attachments" / key / "02.png"
        self.assertEqual(item.images, (str(path),))
        self.assertEqual(self.inbox.recent()[0], item)
        self.assertEqual(path.read_bytes(), self.png)
        self.assertEqual(make_draft(item, include_paths=False), "请查看[破涕为笑]")
        self.assertIn("[图片 1] " + str(path), make_draft(item))
        with self.inbox.connect() as con:
            self.assertEqual(con.execute("SELECT text FROM feedback WHERE id=?", (key,)).fetchone()[0], old)
            rows = con.execute("SELECT slot, present FROM attachments WHERE feedback_id=? ORDER BY slot", (key,))
            self.assertEqual([tuple(row) for row in rows], [(1, 0), (2, 1)])

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop")
    def test_history_lists_one_image_and_opens_the_original_file(self):
        from feedback_relay.desktop import Bridge, Desktop

        key = self.add(f"说明[破涕为笑]{MARK}\n{MARK}", (None, self.png))
        app = Desktop(self.inbox)
        app.config = replace(app.config, language="zh")
        bridge = Bridge(app)
        record, = bridge.records("")
        self.assertEqual(record["imageCount"], 1)
        self.assertFalse(record["missing"])
        preview, = bridge.detail(key)["previews"]
        self.assertTrue(preview.startswith("data:image/png;base64,"))
        with patch("feedback_relay.desktop.os.startfile") as launch:
            self.assertNotIn("error", bridge.action("view_image", {"id": key, "slot": 1}))
            launch.assert_called_once_with(str(self.root / "attachments" / key / "02.png"))

    def test_fill_visible_slot_writes_its_original_physical_slot(self):
        key = self.add(f"说明[破涕为笑]{MARK}\n{MARK}\n{MARK}", (None, self.png, None))
        before = self.inbox.item(key)
        self.assertEqual(len(before.images), 2)
        self.assertIsNone(before.images[1])
        self.assertIn("[图片 2 · 未采集]", make_draft(before))
        self.inbox.fill_image(key, 2, self.png)
        second, third = self.inbox.item(key).images
        self.assertEqual((Path(second).name, Path(third).name), ("02.png", "03.png"))
        self.assertEqual(Path(third).read_bytes(), self.png)
        self.assertFalse((Path(third).parent / "01.png").exists())

    def test_standalone_missing_picture_after_emoji_remains_repairable(self):
        key = self.add(f"说明[破涕为笑]\n{MARK}\n{MARK}", (None, self.png))
        self.assertIsNone(self.inbox.item(key).images[0])
        self.inbox.fill_image(key, 1, self.png)
        self.assertEqual([Path(path).name for path in self.inbox.item(key).images], ["01.png", "02.png"])

    def test_new_capture_keeps_missing_slot_confirmed_by_parser(self):
        key = self.add(f"说明[破涕为笑]{MARK}\n{MARK}", (None, self.png), legacy=False)
        item = self.inbox.item(key)
        self.assertEqual(len(item.images), 2)
        self.assertIsNone(item.images[0])
        self.assertIn("[图片 1 · 未采集]", make_draft(item))

    def test_upgrading_old_database_applies_compatibility_on_each_restart(self):
        key = self.add(f"旧消息[破涕为笑]{MARK}\n{MARK}", (None, self.png), legacy=False)
        with self.inbox.connect() as con:
            con.execute("ALTER TABLE feedback DROP COLUMN image_layout_version")
        for _ in range(2):
            restored = Inbox(self.root).item(key)
            self.assertEqual(restored.images, (str(self.root / "attachments" / key / "02.png"),))
