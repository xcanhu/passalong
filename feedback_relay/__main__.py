import argparse
from pathlib import Path
from queue import Queue
import os
import sqlite3
import sys
from tempfile import TemporaryDirectory

from .agents import agent_command
from .inbox import Inbox
from .settings import Settings, load_settings


def diagnose(config):
    from .capture_win import Listener, executable, foreground

    print(f"Python {sys.version.split()[0]} · 当前前台进程 {executable(foreground()) or '未知'}")
    passed = True
    for mode, middle in ((config.hotkey, False), ("鼠标中键", True)):
        listener = Listener(Queue(), middle=middle, hotkey=config.hotkey, clients=config.clients)
        listener.start()
        ready = listener.ready.wait(timeout=2) and not listener.error
        print(f"{mode}：{'已通过' if ready else listener.error or '启动超时'}")
        passed = passed and ready
        listener.stop()
    for agent in ("Claude Code", "Pi"):
        print(f"{agent}：{'已找到' if agent_command(agent, config.executable(agent)) else '未找到'}")
    return 0 if passed else 1


def default_data_directory():
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    current = base / "PassAlong"
    legacy = base / "FeedbackRelay"
    # 保留旧数据库及其中引用的绝对图片路径。
    if not (current / "inbox.sqlite3").is_file() and (legacy / "inbox.sqlite3").is_file():
        return legacy
    return current


def main(argv=None):
    parser = argparse.ArgumentParser(description="PassAlong · 捎一下")
    parser.add_argument("--demo", action="store_true", help="用临时收件箱查看示例")
    parser.add_argument("--diagnose", action="store_true", help="检查本机热键、鼠标钩子和 CLI")
    parser.add_argument("--data-dir", type=Path, help="覆盖默认数据目录")
    args = parser.parse_args(argv)
    if sys.platform != "win32":
        print("当前桌面客户端支持 Windows。", file=sys.stderr)
        return 1
    data_dir = (args.data_dir or default_data_directory()).expanduser().resolve()
    if args.diagnose:
        configured = load_settings(Inbox(data_dir)) if (data_dir / "inbox.sqlite3").exists() else Settings()
        return diagnose(configured)

    import ctypes

    from .capture_win import acquire_instance, release_instance
    from .language import resolve

    handle = None
    temp = None
    language = resolve("system")
    try:
        from .desktop import Desktop, demo_inbox

        if not args.demo:
            handle = acquire_instance()
            if not handle:
                return 0
        if args.demo:
            temp = TemporaryDirectory(prefix="passalong_demo_")
            data_dir = Path(temp.name)
        inbox = Inbox(data_dir)
        if args.demo:
            demo_inbox(inbox)
        app = Desktop(inbox, demo=args.demo, instance=handle)
        language = app.language
        app.run()
    except Exception as exc:
        title = "PassAlong" if language == "en" else "捎一下"
        hint = ("Could not start PassAlong. Check WebView2 and the app dependencies."
                if language == "en" else "无法启动捎一下。请检查 WebView2 运行时和应用依赖。")
        message = f"{hint}\n\n{exc}"
        if sys.stderr:
            print(message, file=sys.stderr)
        ctypes.windll.user32.MessageBoxW(None, message, title, 16)
        return 1
    finally:
        if handle:
            release_instance(handle)
        if temp:
            temp.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
