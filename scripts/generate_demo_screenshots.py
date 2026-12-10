"""Render the actual desktop frontend with synthetic, local-only records.

Run on Windows with the project's Python environment. The browser runs headless
with a temporary user-data directory and a read-only bridge. No desktop windows
or clipboard contents are captured.
"""

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from feedback_relay.desktop import Bridge, Desktop, page_html
from feedback_relay.images import MARK, Selection
from feedback_relay.inbox import Inbox
from feedback_relay.settings import Settings, save_settings


def draw_chart(path):
    """Draw a fictitious weekly traffic chart used as a sample attachment."""
    canvas = Image.new("RGB", (760, 306), "#112b35")
    pen = ImageDraw.Draw(canvas)
    fonts = Path(os.environ["WINDIR"]) / "Fonts"

    def label(position, value, size, color, bold=False):
        font = ImageFont.truetype(str(fonts / ("segoeuib.ttf" if bold else "segoeui.ttf")), size)
        pen.text(position, value, font=font, fill=color)

    label((32, 16), "ATLAS ANALYTICS", 13, "#8bafba", True)
    label((30, 41), "Weekly traffic", 34, "#ffffff", True)
    label((549, 24), "05–11 OCT", 14, "#b9d3d9")
    label((652, 24), "DEMO", 14, "#9fe3cc", True)
    for y in (98, 137, 176, 215):
        pen.line((32, y, 725, y), fill="#2b4650", width=1)
    for values, color in [
        ([178, 145, 158, 115, 138, 126, 94], "#83e2cc"),
        ([195, 187, 199, 167, 175, 150, 157], "#f4c392"),
    ]:
        points = [(36 + index * 114, y) for index, y in enumerate(values)]
        pen.line(points, fill=color, width=5, joint="curve")
        for x, y in points:
            pen.ellipse((x - 4, y - 4, x + 4, y + 4), fill=color)
    for x, day in ((32, "MON"), (354, "THU"), (689, "SUN")):
        label((x, 221), day, 12, "#9cbbc4")
    for x, name, color in ((32, "Organic", "#83e2cc"), (165, "Referral", "#f4c392")):
        pen.rounded_rectangle((x, 270, x + 24, 274), radius=2, fill=color)
        label((x + 33, 258), name, 18, "#e3eef0")
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, optimize=True)


COPY = {
    "zh": [
        ("企业微信", "阿禾", "导出周报时保留图例", "请在导出的图片里保留两条线的图例，方便读者区分自然流量和推荐流量。"),
        ("Slack", "Mika", "给图表加一个最近七天选项", "每周复盘时想直接选最近七天。"),
        ("飞书", "南星", "保存上次选择的日期范围", "重新打开报表后，希望还可以接着看。"),
        ("钉钉", "小陆", "仪表盘支持键盘切换标签", "用左右方向键切换会更顺手。"),
    ],
    "en": [
        ("企业微信", "Robin", "Keep the chart legend in exports", "Please include the legend in the exported image so readers can tell organic traffic from referrals."),
        ("Slack", "Mika", "Add a last seven days filter", "A seven-day preset would help with weekly reviews."),
        ("飞书", "Olive", "Remember the selected date range", "I'd like to pick up where I left off when I reopen a report."),
        ("钉钉", "Sam", "Switch tabs with the keyboard", "Left and right arrow keys would be useful here."),
    ],
}


def snapshot(profile, chart, locale):
    inbox = Inbox(profile / "inbox")
    config = Settings(language=locale)
    for name, agent in (("Atlas Analytics", "Codex"), ("Atlas Mobile", "Claude Code")):
        project = profile / name
        project.mkdir()
        config, _ = config.with_project("", name, str(project), agent)
    config = replace(config, sources=tuple(
        replace(source, project_id=config.projects[1].id) if source.name == "Slack" else source
        for source in config.sources
    ))
    save_settings(inbox, config)
    moment = datetime(2026, 10, 12, 10, 24, tzinfo=timezone(timedelta(hours=8)))
    for i, (source, sender, title, note) in enumerate(COPY[locale]):
        when = moment - timedelta(minutes=19 * i)
        body = f"{sender} {when:%Y-%m-%d %H:%M}\n{title}\n{note}"
        selection = Selection(body + "\n" + MARK, (chart,)) if i == 0 else body
        project = config.destination(source)
        inbox.add(source, selection, project.directory, project.agent, now=when)
    bridge = Bridge(Desktop(inbox, demo=True))
    rows = bridge.records("")
    return {
        "state": {"config": asdict(config), "demo": True, "language": locale, "paused": False,
                  "listening": False, "tray": False, "error": "", "recorder": False},
        "rows": rows, "details": {r["id"]: bridge.detail(r["id"]) for r in rows},
    }


def render(browser, temp, data, page, path):
    bridge_json = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    bridge_script = f"""<script>
const demoData = {bridge_json};
window.pywebview = {{api: {{
    state: async () => demoData.state,
    records: async () => demoData.rows,
    detail: async id => demoData.details[id]
}}}};
</script>"""
    html = page_html().replace("</head>", bridge_script + "</head>")
    html = html.replace("</body>", f"<script>addEventListener('load',()=>render('{page}'))</script></body>")
    document = temp / "demo.html"
    document.write_text(html, encoding="utf-8")
    subprocess.run([
        str(browser), "--headless=new", "--no-first-run", "--disable-background-networking",
        "--disable-extensions", "--disable-gpu", "--hide-scrollbars",
        f"--user-data-dir={temp / 'browser'}", "--window-size=1240,900",
        "--force-device-scale-factor=1", "--virtual-time-budget=2500",
        f"--screenshot={path}", document.as_uri(),
    ], check=True, timeout=60, capture_output=True)
    with Image.open(path) as screenshot:
        assert screenshot.size == (1240, 900)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, default=Path(os.environ["ProgramFiles(x86)"]) /
                        "Microsoft/Edge/Application/msedge.exe")
    args = parser.parse_args()
    chart = ROOT / "feedback_relay/assets/demo-chart.png"
    draw_chart(chart)
    outputs = ROOT / "docs/images"
    outputs.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        temp = Path(directory)
        for locale in COPY:
            data = snapshot(temp / locale, chart.read_bytes(), locale)
            for page, name in (("inbox", "history"), ("sources", "setup")):
                path = outputs / f"{name}-{locale}.png"
                render(args.browser, temp, data, page, path)
                print(path)


if __name__ == "__main__":
    main()
