"""核对企业微信的文字表情与实际图片槽位。"""

from base64 import b64encode
from io import BytesIO
import unittest

from PIL import Image

from feedback_relay.images import MARK, Selection, emoji_placeholder_slots, parse_selection, png


class EmojiImageTests(unittest.TestCase):
    def setUp(self):
        buffer = BytesIO()
        Image.new("RGB", (10, 10), "blue").save(buffer, "PNG")
        self.image = buffer.getvalue()
        self.tag = '<img src="data:image/png;base64,' + b64encode(self.image).decode() + '">'

    def test_html_face_and_screenshot_match_plain_text(self):
        for face_tag in ('<img src="cid:face">', '<img alt="[破涕为笑]" src="cid:face">'):
            for text in ("说明[破涕为笑]\n[图片]", "说明[破涕为笑][图片]\n[图片]"):
                with self.subTest(face=face_tag, text=text):
                    rich = ("说明" + face_tag + "<br>" + self.tag).encode()
                    result = parse_selection(text, html=rich)
                    self.assertEqual(result, Selection("说明[破涕为笑]\n" + MARK, (png(self.image),)))

    def test_duplicate_html_text_and_face_then_screenshot(self):
        html = ('说明[破涕为笑]<img alt="[破涕为笑]" src="cid:face"><br>' + self.tag).encode()
        self.assertEqual(parse_selection("", html=html), Selection("说明[破涕为笑]\n" + MARK, (png(self.image),)))

    def test_one_missing_photo_after_an_emoji_really_is_missing(self):
        text = "说明[破涕为笑][图片]\n[图片]"
        html = ('说明[破涕为笑]<img src="cid:missing-photo"><br>' + self.tag).encode()
        expected = Selection("说明[破涕为笑]" + MARK + "\n" + MARK, (None, png(self.image)))
        self.assertEqual(parse_selection(text, html=html), expected)

    def test_inline_face_already_has_text_and_no_alt(self):
        html = ('说明[破涕为笑]<img src="cid:unknown"><br>' + self.tag).encode()
        result = parse_selection("说明[破涕为笑]\n[图片]", html=html)
        self.assertEqual(result, Selection("说明[破涕为笑]\n" + MARK, (png(self.image),)))

    def test_rtf_can_repeat_the_html_face_slot(self):
        rtf = 2 * (b"{\\pict\\pngblip " + self.image.hex().encode() + b"}")
        html = ('说明<img title="[破涕为笑]" src="cid:face"><br>' + self.tag).encode()
        result = parse_selection("说明[破涕为笑]\n[图片]", html=html, rtf=rtf)
        self.assertEqual(result, Selection("说明[破涕为笑]\n" + MARK, (png(self.image),)))

    def test_legacy_shape_only_removes_inline_absent_face(self):
        text = "说明[破涕为笑]" + MARK + "\n" + MARK + "\n" + MARK
        self.assertEqual(emoji_placeholder_slots(text, (None, "02.png", None)), (0,))
        self.assertEqual(emoji_placeholder_slots(text, ("01.png", "02.png", None)), ())
        self.assertEqual(emoji_placeholder_slots(text, (None, None, "03.png")), ())
        self.assertEqual(emoji_placeholder_slots(text.replace("[破涕为笑]", "[设计图]"), (None, "02.png", None)), ())
        self.assertEqual(emoji_placeholder_slots(text.replace("[破涕为笑]", "[破涕为笑]\n"), (None, "02.png", None)), ())
