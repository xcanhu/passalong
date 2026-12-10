"""Draw bilingual README illustrations using only synthetic text and the demo chart."""

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]
SCALE = 2
WIDTH, HEIGHT = 1440, 540
# Match the app's typography, sidebar, primary button and selected message colors.
INK, MUTED, LINE = "#1a2031", "#636d80", "#e7eaf1"
PAPER, SOFT = "#f6f7fb", "#f6f8fc"
ACCENT, WASH = "#405ce5", "#eef2ff"
SELECTION, SELECTED_INK = "#dbe3ff", "#273a9a"

LABELS = {
    "en": ("WeCom", "Selected message", "Robin", "Middle click", "Unsent draft",
           "Please include the legend in the exported image so readers can tell organic traffic from referrals.",
           "Local", "Illustration with sample content"),
    "zh": ("企业微信", "已选中的消息", "阿禾", "鼠标中键", "待发送草稿",
           "请在导出的图片里保留两条线的图例，方便读者区分自然流量和推荐流量。",
           "此计算机", "模拟消息 · 回填效果示意"),
}


def draw_example(locale, chart, output):
    source, selected, sender, gesture, draft, message, local, caption = LABELS[locale]
    canvas = Image.new("RGB", (WIDTH * SCALE, HEIGHT * SCALE), PAPER)
    draw = ImageDraw.Draw(canvas)
    fonts = Path(os.environ["WINDIR"]) / "Fonts"

    def font(size, bold=False):
        families = {"zh": ("msyh.ttc", "msyhbd.ttc"), "en": ("segoeui.ttf", "segoeuib.ttf")}
        return ImageFont.truetype(str(fonts / families[locale][int(bold)]), size * SCALE)

    def points(coords):
        return tuple(round(n * SCALE) for n in coords)

    def box(coords, color, radius=0, outline=None):
        draw.rounded_rectangle(points(coords), radius=radius * SCALE, fill=color, outline=outline, width=SCALE)

    def line(coords, color, width=2):
        draw.line(points(coords), fill=color, width=width * SCALE, joint="curve")

    def label(x, y, value, size, color=INK, bold=False, anchor="lm"):
        draw.text(points((x, y)), value, font=font(size, bold), fill=color, anchor=anchor)

    def body(x, y, max_width, highlighted):
        words = message.split(" ") if locale == "en" else list(message)
        joiner = " " if locale == "en" else ""
        current = []
        rows = []
        face = font(23)
        for word in words:
            if current and draw.textlength(joiner.join(current + [word]), font=face) > max_width * SCALE:
                rows.append(joiner.join(current))
                current = []
            current.append(word)
        rows.append(joiner.join(current))
        for i, row in enumerate(rows):
            yy = y + i * 33
            if highlighted:
                width = draw.textlength(row, font=face) / SCALE
                box((x - 2, yy - 14, x + width + 2, yy + 16), SELECTION, 2)
            label(x, yy, row, 23, SELECTED_INK if highlighted else INK)

    def thumbnail(x, y, w, h):
        tile = ImageOps.fit(chart, (w * SCALE, h * SCALE), method=Image.Resampling.LANCZOS)
        mask = Image.new("L", tile.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, tile.width - 1, tile.height - 1), 8 * SCALE, fill=255)
        canvas.paste(tile, points((x, y)), mask)

    # Each panel depicts only the relevant part of its application.
    box((30, 35, 612, 482), "#ffffff", 22, LINE)
    box((755, 35, 1410, 482), "#ffffff", 22, LINE)
    for x, title, subtitle in ((57, source, selected), (782, "Codex", draft)):
        label(x, 77, title, 29, bold=True)
        label(584 if x == 57 else 1382, 78, subtitle, 18, MUTED, anchor="rm")
    line((31, 117, 611, 117), LINE, 1)
    line((756, 117, 1409, 117), LINE, 1)

    box((56, 148, 96, 188), WASH, 11)
    label(76, 167, sender[0], 20, ACCENT, True, "mm")
    label(111, 165, sender, 20, bold=True)
    label(193, 166, "10:24", 17, MUTED)
    box((108, 194, 586, 448), SOFT, 16)
    body(128, 223, 429, True)
    thumbnail(128, 326, 250, 101)

    # Mouse wheel and direction of the shortcut.
    line((622, 260, 741, 260), ACCENT)
    line((732, 253, 741, 260, 732, 267), ACCENT)
    box((652, 232, 708, 288), ACCENT, 28)
    draw.rounded_rectangle(points((671, 243, 689, 275)), radius=9*SCALE, outline="white", width=2*SCALE)
    box((678, 247, 682, 257), "white", 2)
    label(681, 312, gesture, 16, ACCENT, True, "mm")

    # Project context and an editable Codex composer with attachment and send control.
    box((782, 140, 1382, 186), "#f0f3f8", 12)
    line((803, 155, 819, 155, 819, 166, 803, 166, 803, 155), MUTED)
    line((808, 170, 815, 170), MUTED)
    label(829, 162, local, 16)
    line((938, 154, 944, 154, 947, 157, 956, 157, 956, 168, 938, 168, 938, 154), MUTED)
    label(967, 162, "Atlas Analytics", 17)
    box((781, 177, 1383, 453), "#ffffff", 19, "#dce1ea")
    thumbnail(805, 198, 182, 74)
    body(805, 307, 541, False)
    line((807, 420, 824, 420), MUTED)
    line((815, 412, 815, 429), MUTED)
    box((1322, 400, 1364, 442), ACCENT, 21)
    line((1343, 430, 1343, 413), "white")
    line((1336, 420, 1343, 413, 1350, 420), "white")
    label(1408, 510, caption, 15, MUTED, anchor="rm")

    canvas.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS).save(output, optimize=True)


def main():
    with Image.open(ROOT / "feedback_relay/assets/demo-chart.png") as chart:
        for locale in LABELS:
            draw_example(locale, chart, ROOT / f"docs/images/codex-draft-{locale}.png")


if __name__ == "__main__":
    main()
