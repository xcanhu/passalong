"""Render just the Codex composer with the same fictional message as the handoff illustration."""

import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from generate_draft_illustrations import LABELS, ROOT


def draw_composer(locale, chart):
    width, height, scale = 1080, 375, 2
    canvas = Image.new("RGB", (width * scale, height * scale), "white")
    draw = ImageDraw.Draw(canvas)
    ink = "#182023"
    muted = "#646b70"

    def coordinates(values):
        return tuple(round(v * scale) for v in values)

    def box(bounds, radius, fill, outline=None):
        draw.rounded_rectangle(coordinates(bounds), radius=radius * scale,
                               fill=fill, outline=outline, width=scale)

    def stroke(values, color=ink, size=1.8):
        draw.line(coordinates(values), fill=color, width=round(size * scale), joint="curve")

    def font(size):
        filename = "msyh.ttc" if locale == "zh" else "segoeui.ttf"
        return ImageFont.truetype(os.path.join(os.environ["WINDIR"], "Fonts", filename), size * scale)

    def label(x, y, value, size, color=ink, anchor="lm"):
        draw.text(coordinates((x, y)), value, fill=color, font=font(size), anchor=anchor)

    # A light shadow and an overlapping project strip reproduce the editor's shape.
    shadow = Image.new("L", canvas.size)
    ImageDraw.Draw(shadow).rounded_rectangle(coordinates((42, 56, 1038, 349)), 28 * scale, fill=16)
    canvas.paste("#36414c", mask=shadow.filter(ImageFilter.GaussianBlur(13 * scale)))
    box((60, 20, 1020, 98), 17, "#f5f5f5")
    box((83, 41, 99, 51), 2, None, "#3a4044")
    stroke((81, 54, 101, 54), size=1.5)
    label(111, 47, LABELS[locale][6], 16)
    folder_x = 217 if locale == "zh" else 179
    stroke((folder_x, 43, folder_x + 5, 43, folder_x + 8, 46, folder_x + 17, 46,
            folder_x + 17, 55, folder_x, 55, folder_x, 43), "#3a4044", 1.5)
    label(folder_x + 28, 48, "Atlas Analytics", 16)
    box((40, 63, 1040, 348), 25, "white", "#dfdfdf")

    # Preserve the chart's proportions inside a single local file thumbnail.
    tile_size = 134 * scale
    thumb = ImageOps.fit(chart.convert("RGB"), (tile_size, tile_size),
                         Image.Resampling.LANCZOS, centering=(0, 0.5))
    mask = Image.new("L", thumb.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, tile_size - 1, tile_size - 1), 13 * scale, fill=255)
    canvas.paste(thumb, coordinates((59, 80)), mask)

    message = LABELS[locale][5]
    rows = [""]
    separator = "" if locale == "zh" else " "
    for word in list(message) if locale == "zh" else message.split():
        next_line = separator.join((rows[-1], word)).lstrip()
        if rows[-1] and draw.textlength(next_line, font=font(22)) > 940 * scale:
            rows.append(word)
        else:
            rows[-1] = next_line
    for i, row in enumerate(rows):
        label(59, 245 + 29 * i, row, 22)

    stroke((61, 318, 76, 318))
    stroke((68.5, 310.5, 68.5, 325.5))
    label(92, 318, "请求批准" if locale == "zh" else "Ask for approval", 16, muted)
    label(937, 318, "模型" if locale == "zh" else "Model", 16, muted, anchor="rm")
    stroke((944, 316, 948, 320, 952, 316), muted, 1.5)
    box((967, 307, 975, 320), 4, None, muted)
    draw.arc(coordinates((964, 311, 978, 324)), 0, 180, fill=muted, width=scale * 2)
    stroke((971, 324, 971, 328), muted)
    box((989, 299, 1027, 337), 19, "#2b60bd")
    stroke((1008, 326, 1008, 310), "white", 2)
    stroke((1002, 316, 1008, 310, 1014, 316), "white", 2)
    canvas.resize((width, height), Image.Resampling.LANCZOS).save(
        ROOT / f"docs/images/codex-composer-{locale}.png", optimize=True
    )


if __name__ == "__main__":
    with Image.open(ROOT / "feedback_relay/assets/demo-chart.png") as chart:
        for locale in LABELS:
            draw_composer(locale, chart)
