"""WebView2 本地窗口和桌面操作。"""
from dataclasses import asdict, replace
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
from queue import Empty, Queue
import sqlite3
import subprocess
from threading import Event, RLock
from urllib.parse import quote

from .agents import agent_command, codex_registered, codex_uri, open_feedback, workspace_path
from .capture_win import Listener, read_selection, recorder_running, wake_requested
from .language import resolve, translate
from .tray import Tray
from .inbox import EXAMPLE, make_draft
from .images import MISSING, Selection, png, preview, read_image
from .settings import configured_exe, load_settings, parse_hotkey, save_settings, source_files, validate_sources


def page_html():
    folder = Path(__file__).with_name("web")
    page = (folder / "index.html").read_text(encoding="utf-8")
    page = page.replace("/*LANG*/", (folder / "language.js").read_text(encoding="utf-8"))
    return page.replace("/*STYLE*/", (folder / "style.css").read_text(encoding="utf-8")).replace(
        "/*APP*/", (folder / "app.js").read_text(encoding="utf-8")
    )


def demo_inbox(inbox):
    now = datetime.now().astimezone()
    workspace = str(inbox.directory / "图表实验室")
    Path(workspace).mkdir(exist_ok=True)
    inbox.save_settings(workspace=workspace)
    examples = [
        ("企业微信", "演示甲", "导出图表时请保留图例\n周报里想看清两条线分别代表什么。"),
        ("飞书", "演示乙", "能把刻度间隔改成一周吗？\n月视图上的日期挨得太近了。"),
        ("钉钉", "演示丙", "图表的标题想分两行显示\n可以把时间范围放到第二行吗？"),
        ("企业微信", "演示丁", "想用虚线标记预测值\n这样在黑白打印时也容易分辨。"),
        ("Slack", "Demo E", "Could we export the chart as SVG?\nThe sample report needs a vector image."),
    ]
    for index, (source, sender, body) in enumerate(examples):
        stamp = now - timedelta(minutes=index * 37 + 3)
        text = f"{sender} {stamp:%Y-%m-%d %H:%M}\n{body}"
        if index == 0:
            from .images import parse_selection
            screenshot = Path(__file__).with_name("assets") / "demo-chart.png"
            if screenshot.is_file():
                text = parse_selection(text + "\n[图片]", bitmap=screenshot.read_bytes())
        inbox.add(source, text, workspace, "Codex", now=stamp)


class Desktop:
    def __init__(self, inbox, demo=False, instance=None):
        self.instance = instance
        self.paused = False
        self.tray = None
        self.inbox = inbox
        self.config = load_settings(inbox)
        self.demo = demo
        self.lock = RLock()
        self.stop = Event()
        self.listener = None
        self.error = ""
        self.requests = Queue(maxsize=1)
        self.window = None

    @property
    def language(self):
        return resolve(self.config.language)

    def tr(self, message):
        return translate(message, self.language)

    def install_tray(self):
        self.tray = Tray(self)

    def toggle_pause(self):
        with self.lock:
            self.paused = not self.paused
            if self.listener:
                self.listener.stop()
                self.listener = None
            if not self.paused:
                self.start_listener()
            self.tray.post(self.tray.update)
        self.window.run_js("window.onRestore?.()")

    def run(self):
        import webview

        self.window = webview.create_window(
            self.tr("捎一下"), html=page_html(), js_api=Bridge(self), width=1190, height=785,
            min_size=(875, 590), background_color="#f7f8fc", text_select=True,
        )
        if not self.demo:
            self.window.events.before_show += self.install_tray
        self.window.events.closed += self.close
        self.start_listener()
        webview.start(self.capture_loop, gui="edgechromium", private_mode=True)

    def close(self):
        self.stop.set()
        with self.lock:
            if self.listener:
                self.listener.stop()

    def listen(self, config):
        if self.demo or self.paused or not config.capture_enabled or not config.clients:
            return None
        listener = Listener(self.requests, middle=config.capture_mode == "middle",
                            hotkey=config.hotkey, clients=config.clients)
        listener.start()
        if listener.ready.wait(1) and not listener.error:
            return listener
        listener.stop()
        if "1409" in (listener.error or ""):
            raise ValueError(f"{config.hotkey} 已被占用，请换一组快捷键。")
        raise ValueError("无法启用采集，请切换触发方式后重试。")

    def start_listener(self):
        try:
            self.listener = self.listen(self.config)
            self.error = ""
        except ValueError as exc:
            self.error = str(exc)

    def commit(self, config, restart=False):
        if restart and self.listener:
            self.listener.stop()
            self.listener = None
        try:
            if restart:
                self.listener = self.listen(config)
            save_settings(self.inbox, config)
        except (ValueError, OSError, sqlite3.Error):
            if restart:
                if self.listener:
                    self.listener.stop()
                    self.listener = None
                self.start_listener()
            raise
        self.config = config
        if self.tray:
            self.tray.post(self.tray.update)
        if restart:
            self.error = ""

    def deliver(self, item_id, project, prompt=None):
        item = self.inbox.item(item_id)
        if not item or not project:
            raise ValueError("请重新选择反馈和目标项目。")
        target = replace(item, workspace=project.directory, agent=project.agent)
        open_feedback(self.inbox, target, executable=self.config.executable(project.agent),
                      language=self.language, prompt=self.config.prompt if prompt is None else prompt)
        self.inbox.mark_open_requested(item_id, project.directory, project.agent)

    def add(self, source, text, auto=False, choice=None):
        project = self.config.project(choice) if choice else self.config.destination(source)
        if choice and not project:
            raise ValueError("请重新选择反馈和目标项目。")
        item_id, created = self.inbox.add(source, text, project.directory if project else "",
                                          project.agent if project else "Codex")
        result = {"id": item_id, "message": self.tr("已保存到历史记录")}
        if not created:
            result["message"] = self.tr("这条反馈刚刚已收录")
        elif isinstance(text, Selection) and None in text.images and not self.inbox.item(item_id).has_content:
            result["message"] = self.tr(MISSING)
        elif auto and choice != "" and (self.config.auto_open or choice):
            if not project:
                result["message"] = self.tr("已保存，请先添加项目。")
            elif project.agent != "Codex" and not (choice or self.config.launch_cli):
                result["message"] = self.tr("已保存，未开启命令行自动启动。")
            else:
                try:
                    self.deliver(item_id, project)
                    result["launched"] = True
                    result["message"] = f'{project.name} → {project.agent}'
                except (ValueError, OSError, sqlite3.Error) as exc:
                    result["message"] += " " + self.tr(str(exc))
        return result

    def process(self, request, text=None, choice=None):
        try:
            if text is None:
                text = read_selection(request)
            with self.lock:
                if self.stop.is_set() or not self.listener or request.source not in self.config.clients.values():
                    return
                selected = text.text if isinstance(text, Selection) else text
                if selected.strip() and self.config.choose_on_capture and choice is None and self.tray:
                    self.tray.post(lambda: self.tray.choose(request, text))
                    return
                result = self.add(request.source, text, auto=True, choice=choice)
        except (OSError, ValueError, sqlite3.Error) as exc:
            result = {"message": self.tr(str(exc))}
        if self.stop.is_set():
            return
        if self.tray and not result.get("launched"):
            self.tray.post(lambda: self.tray.notify(result["message"]))
        self.window.run_js(f"window.onCaptured?.({json.dumps(result)})")

    def capture_loop(self):
        recorder = recorder_running()
        while not self.stop.is_set():
            if self.tray and wake_requested(self.instance):
                self.tray.post(self.tray.show)
            # 后启动的鼠标钩子先收到事件。记录器重启后重新挂接，保留 Shift + 中键。
            active = recorder_running()
            if active != recorder:
                recorder = active
                with self.lock:
                    if active and self.listener and self.config.capture_mode == "middle":
                        self.listener.stop()
                        self.listener = None
                        self.start_listener()
                self.window.run_js("window.onRestore?.()")
            try:
                request = self.requests.get(timeout=0.3)
            except Empty:
                continue
            self.process(request)


class Bridge:
    """仅向内嵌的本地页面开放明确列出的操作。"""

    def __init__(self, desktop):
        self._desktop = desktop

    def state(self):
        app = self._desktop
        with app.lock:
            config = app.config
            available = {"Codex": codex_registered()}
            for agent in ("Claude Code", "Pi"):
                available[agent] = bool(agent_command(agent, config.executable(agent)))
            return {"config": asdict(config), "demo": app.demo, "listening": bool(app.listener),
                    "available": available, "error": app.tr(app.error), "shortcut": app.tr(config.capture_shortcut),
                    "language": app.language, "paused": app.paused, "tray": bool(app.tray),
                    "recorder": recorder_running()}

    def records(self, query, status="all"):
        if self._desktop.language == "en":
            query = next((s.name for s in self._desktop.config.sources
                          if self._desktop.tr(s.name).lower() == query.lower()), query)
        return [{"id": item.id, "title": self._desktop.tr(item.title) if item.images and item.title == "图片反馈" else item.title,
                 "source": item.source, "imageCount": len(item.images), "missing": None in item.images,
                 "sender": item.sender, "time": item.captured_at, "opened": bool(item.opened_at)}
                for item in self._desktop.inbox.recent(query, status=status)]

    def detail(self, item_id, prompt=None):
        app = self._desktop
        item = app.inbox.item(item_id)
        if not item:
            raise ValueError("找不到这条反馈。")
        project = next((p for p in app.config.projects if p.directory.casefold() == item.workspace.casefold()),
                       app.config.destination(item.source))
        return {**asdict(item), "previews": [preview(path) for path in item.images],
                "draft": make_draft(item, app.language, app.config.prompt if prompt is None else prompt),
                "project": project.id if project else ""}

    def choose(self, folder):
        import webview

        dialog = webview.FileDialog.FOLDER if folder else webview.FileDialog.OPEN
        paths = self._desktop.window.create_file_dialog(
            dialog, file_types=() if folder else ("Windows (*.exe)",)
        )
        return str(paths[0]) if paths else ""

    def action(self, name, data):
        app = self._desktop
        try:
            if name == "fill_image":
                import webview

                paths = app.window.create_file_dialog(webview.FileDialog.OPEN,
                    file_types=("Images (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.gif)",))
                if paths:
                    app.inbox.fill_image(data["id"], int(data["slot"]), png(read_image(paths[0])))
                return {}
            if name == "view_image":
                item = app.inbox.item(data["id"])
                slot = int(data["slot"])
                if not item or not 1 <= slot <= len(item.images) or not item.images[slot-1]:
                    raise ValueError("无效图片位置。")
                os.startfile(item.images[slot-1])
                return {}
            if name == "probe":
                command = agent_command(data["agent"], configured_exe(data["path"]))
                if not command:
                    raise ValueError("没有找到程序，请指定可执行文件。")
                result = subprocess.run([*command, "--version"], timeout=8, capture_output=True,
                                        encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
                if result.returncode or not result.stdout.strip():
                    raise ValueError("未能读取版本，请检查安装。")
                return {"message": result.stdout.strip().splitlines()[0][:150]}
            if name == "hide" and app.tray:
                app.tray.post(app.tray.hide)
                return {}
            if name == "resume" and app.tray:
                if app.paused:
                    app.toggle_pause()
                return {}
            with app.lock:
                result = self._apply(name, data)
                if "message" in result:
                    result["message"] = app.tr(result["message"])
                return result
        except (OSError, ValueError, RuntimeError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
            return {"error": app.tr(str(exc))}

    def _apply(self, name, data):
        app = self._desktop
        config = app.config
        if name == "add":
            return app.add("手动录入", EXAMPLE if data.get("example") else data["text"])
        if name == "deliver":
            project = config.project(data["project"])
            app.deliver(data["id"], project, data.get("prompt"))
            return {"message": "已请求打开 Codex 草稿" if project.agent == "Codex" else f"→ {project.agent}"}
        if name == "directory":
            os.startfile(app.inbox.directory)
            return {}
        if name == "test":
            prompt = app.tr("捎一下 · 这是一条用于检查配置的示例草稿。")
            default = config.default_project
            uri = codex_uri(workspace_path(default.directory), prompt) if default else "codex://threads/new?prompt=" + quote(prompt)
            os.startfile(uri)
            return {"message": "请在 Codex 中查看测试草稿"}
        if name == "language" and data["value"] in ("system", "zh", "en"):
            updated = replace(config, language=data["value"])
        elif name == "prompt":
            updated = replace(config, prompt=data["value"].strip())
        elif name == "project":
            updated, project = config.with_project(data["id"], data["name"], data["directory"], data["agent"])
            if data["default"]:
                updated = replace(updated, default_id=project.id)
        elif name == "remove":
            updated = config.without_project(data["id"])
        elif name == "sources":
            if data["mode"] not in ("middle", "keyboard") or data["behavior"] not in ("direct", "choose", "save"):
                raise ValueError("操作失败，请检查设置。")
            sources = tuple(replace(source, enabled=row["enabled"], files=source_files(row["files"]),
                                    project_id=row["project_id"])
                            for source, row in zip(config.sources, data["sources"], strict=True))
            validate_sources(sources)
            updated = replace(config, sources=sources, capture_mode=data["mode"],
                              hotkey=parse_hotkey(data["hotkey"])[0], capture_enabled=data["enabled"],
                              auto_open=data["behavior"] != "save", choose_on_capture=data["behavior"] == "choose",
                              launch_cli=data["cli"])
        elif name == "agents":
            updated = replace(config, claude_exe=configured_exe(data["claude"]), pi_exe=configured_exe(data["pi"]))
        else:
            raise ValueError("未知操作")
        app.commit(updated, restart=name == "sources")
        if name == "language" and app.window and not app.tray:
            app.window.set_title(app.tr("捎一下"))
        return {"message": "已移除项目配置" if name == "remove" else "设置已保存"}
